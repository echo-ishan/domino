"""Command line: domino <command>."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

from domino import __version__, report
from domino.extract import extract_spec
from domino.locator import Locator
from domino.pipeline import (
    CACHE_DIR,
    DATA_DIR,
    DOCUMENTS,
    fetch_documents,
    pages_for,
    run_check,
    save_run,
)
from domino.schemas import Assumptions, Prices, SiteConstraints, Verdict, to_jsonable
from domino.tables import load_tables

EXAMPLES_DIR = DATA_DIR / "examples"


def _pages(text: str | None) -> list[int] | None:
    return [int(part) for part in text.split(",") if part.strip()] if text else None


def _expand(path: str) -> Path:
    path = Path(path).expanduser()
    if not path.exists():
        raise SystemExit(f"File not found: {path}")
    return path


def _read_model(path: Path | None, model: type, what: str):
    if path is None:
        return None
    try:
        return model.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"Could not read the {what} file {path}: {exc}") from exc


def _print(verdict: Verdict, as_json: bool, out: Path | None) -> int:
    payload = json.dumps(to_jsonable(verdict), indent=2, ensure_ascii=False)
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(payload + "\n", encoding="utf-8")
    if as_json:
        print(payload)
        return 0
    print(report.render(verdict))
    saved = out or save_run(verdict)
    print(f"\nFull verdict JSON: {saved}")
    return 0


def _add_check_args(target: argparse.ArgumentParser) -> None:
    target.add_argument("--baseline", required=True, help="datasheet of the approved unit")
    target.add_argument("--baseline-model", required=True, help="model code as printed in that datasheet")
    target.add_argument("--substitute", required=True, help="datasheet of the proposed substitute")
    target.add_argument("--substitute-model", required=True, help="model code as printed in that datasheet")
    target.add_argument("--site", required=True, help="site limits, JSON")
    target.add_argument("--assumptions", help="remediation costs and durations, JSON")
    target.add_argument("--prices", help="prices, JSON")
    target.add_argument("--baseline-pages", help="1-based page numbers to read, comma separated")
    target.add_argument("--substitute-pages", help="1-based page numbers to read, comma separated")
    target.add_argument("--twice", action="store_true", help="locate every cell twice, by two prompts, and compare")
    target.add_argument("--json", action="store_true", help="print JSON only")
    target.add_argument("--no-cache", action="store_true", help="do not use cached extractions")
    target.add_argument("--out", help="also write the verdict JSON to this path")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="domino",
        description=(
            "Checks whether a proposed substitute chiller can replace the approved unit on a site. "
            "A model locates cells in the datasheets; code reads the values and makes every decision."
        ),
    )
    parser.add_argument("--version", action="version", version=f"domino {__version__}")
    parser.add_argument("-v", "--verbose", action="store_true", help="show what the tool is doing")
    sub = parser.add_subparsers(dest="command", required=True)

    fetch = sub.add_parser("fetch-docs", help="download the public example catalogues from the vendor's site")
    fetch.add_argument("--warm", action="store_true", help="also read their tables now, so later runs are quick")

    tables = sub.add_parser("tables", help="list the tables found in a PDF")
    tables.add_argument("pdf")
    tables.add_argument("--pages", help="1-based page numbers, comma separated")

    extract = sub.add_parser("extract", help="read one model's specification from a datasheet")
    extract.add_argument("pdf")
    extract.add_argument("--model", required=True, help="model code as printed in the datasheet")
    extract.add_argument("--supply", help="supply to prefer for electrical data, like 380/60/3")
    extract.add_argument("--pages", help="1-based page numbers, comma separated")
    extract.add_argument("--twice", action="store_true", help="locate every cell twice and compare")
    extract.add_argument("--json", action="store_true", help="print JSON only")
    extract.add_argument("--no-cache", action="store_true", help="do not use cached extractions")

    check = sub.add_parser("check", help="check a proposed substitute against the site limits")
    _add_check_args(check)

    example = sub.add_parser("example", help="run a bundled scenario from start to finish")
    example.add_argument("name", nargs="?", default="heavier-unit", help="scenario name (default: heavier-unit)")
    example.add_argument("--list", action="store_true", help="list the bundled scenarios")
    example.add_argument("--twice", action="store_true", help="locate every cell twice and compare")
    example.add_argument("--json", action="store_true", help="print JSON only")
    example.add_argument("--no-cache", action="store_true", help="do not use cached extractions")
    example.add_argument("--out")

    mcp = sub.add_parser("mcp", help="run the MCP server over stdio (default) or HTTP")
    mcp.add_argument("--http", action="store_true", help="serve over HTTP instead of stdio")
    mcp.add_argument("--host", default="127.0.0.1")
    mcp.add_argument("--port", type=int, default=8000)
    return parser


def _run_check_args(args: argparse.Namespace, baseline: Path, baseline_model: str, substitute: Path, substitute_model: str, site_path: Path, assumptions_path: Path | None, prices_path: Path | None) -> Verdict:
    return run_check(
        baseline,
        baseline_model,
        substitute,
        substitute_model,
        _read_model(site_path, SiteConstraints, "site limits"),
        _read_model(assumptions_path, Assumptions, "assumptions"),
        _read_model(prices_path, Prices, "prices"),
        twice=getattr(args, "twice", False),
        use_cache=not getattr(args, "no_cache", False),
        baseline_pages=_pages(getattr(args, "baseline_pages", None)),
        substitute_pages=_pages(getattr(args, "substitute_pages", None)),
    )


def _document(name_or_path: str) -> Path:
    """A known catalogue name (rtaf-2015, ascend-2022) or a path to a PDF."""
    if name_or_path in DOCUMENTS:
        return fetch_documents([name_or_path])[0]
    return _expand(name_or_path)


def _scenario(name: str) -> dict[str, Any]:
    path = EXAMPLES_DIR / f"{name}.json"
    if not path.exists():
        available = sorted(p.stem for p in EXAMPLES_DIR.glob("*.json"))
        raise SystemExit(f"No scenario named '{name}'. Available: {', '.join(available)}")
    return json.loads(path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING, format="%(levelname)s %(name)s: %(message)s"
    )
    use_cache = not getattr(args, "no_cache", False)
    twice = getattr(args, "twice", False)

    if args.command == "fetch-docs":
        for path in fetch_documents():
            print(f"ready: {path}")
        if args.warm:
            for path in fetch_documents():
                tables, info = load_tables(path, pages_for(path), CACHE_DIR)
                print(f"read {len(tables)} tables from {path.name} in {info.get('seconds')}s")
        return 0

    if args.command == "tables":
        path = _expand(args.pdf)
        tables, info = load_tables(path, _pages(args.pages) or pages_for(path), CACHE_DIR)
        print(json.dumps({"info": info, "tables": [t.to_json() for t in tables]}, indent=1, ensure_ascii=False))
        return 0

    if args.command == "extract":
        path = _expand(args.pdf)
        record = extract_spec(
            path,
            args.model,
            Locator(),
            pages=_pages(args.pages) or pages_for(path),
            cache_dir=CACHE_DIR,
            twice=twice,
            supply_hint=args.supply,
            use_cache=use_cache,
        )
        if args.json:
            print(json.dumps(to_jsonable(record), indent=2, ensure_ascii=False))
            return 0
        for key, field in record.fields.items():
            if field.status.value == "verified" and field.value is not None:
                print(
                    f"{key:<18} {field.value:g} {field.unit or '':<3} from {field.raw} {field.raw_unit}   "
                    f"{report.where(field)}"
                )
            else:
                print(f"{key:<18} {field.status.value}{': ' + field.reason if field.reason else ''}")
        log = record.extraction
        print(
            f"model {log.model}: {log.calls} call(s), {log.input_tokens}/{log.output_tokens} tokens in/out, "
            f"{log.latency_ms} ms"
        )
        for note in record.notes:
            print(f"note: {note}")
        return 0

    if args.command == "check":
        verdict = _run_check_args(
            args,
            _expand(args.baseline),
            args.baseline_model,
            _expand(args.substitute),
            args.substitute_model,
            _expand(args.site),
            _expand(args.assumptions) if args.assumptions else None,
            _expand(args.prices) if args.prices else None,
        )
        return _print(verdict, args.json, Path(args.out) if args.out else None)

    if args.command == "example":
        if args.list:
            for path in sorted(EXAMPLES_DIR.glob("*.json")):
                scenario = json.loads(path.read_text(encoding="utf-8"))
                print(f"{path.stem:<22} {scenario.get('title', '')}")
            return 0
        scenario = _scenario(args.name)
        print(f"Scenario: {scenario['title']}", file=sys.stderr)
        verdict = _run_check_args(
            args,
            _document(scenario["baseline"]["document"]),
            scenario["baseline"]["model"],
            _document(scenario["substitute"]["document"]),
            scenario["substitute"]["model"],
            _expand(DATA_DIR / scenario["site"]),
            _expand(DATA_DIR / scenario["assumptions"]) if scenario.get("assumptions") else None,
            _expand(DATA_DIR / scenario["prices"]) if scenario.get("prices") else None,
        )
        return _print(verdict, args.json, Path(args.out) if args.out else None)

    if args.command == "mcp":
        from domino.mcp_server import mcp

        if args.http:
            mcp.run(transport="http", host=args.host, port=args.port)
        else:
            mcp.run()
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
