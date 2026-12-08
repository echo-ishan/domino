"""One call that does everything: read both datasheets, run the checks, return a verdict."""

from __future__ import annotations

import json
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from domino.extract import extract_spec
from domino.locator import PROVIDER, Locator
from domino.schemas import (
    Assumptions,
    Prices,
    RunInfo,
    SiteConstraints,
    Verdict,
)
from domino.tables import sha256_of
from domino.verdict import assemble

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
DOCUMENTS_DIR = DATA_DIR / "documents"
CACHE_DIR = DATA_DIR / "cache"
RUNS_DIR = ROOT / "runs"

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
)

# Public manufacturer catalogues used in the examples and the evaluation. They are downloaded from the vendor's
# own site and are not committed to this repository (see docs/sources.md, section 4).
DOCUMENTS: dict[str, dict[str, Any]] = {
    "rtaf-2015": {
        "file": "RLC-PRC049C-EN_09152015.pdf",
        "title": "Trane product catalog: Sintesis Air-Cooled Chillers, Model RTAF, 115 to 500 nominal tons (2015)",
        "url": (
            "https://www.trane.com/content/dam/Trane/Commercial/lar/br/produtos-sistemas/equipamentos/"
            "Chillers/Chillers_Parafuso/Condensacao_Ar/Sintesis/RLC-PRC049C-EN_09152015.pdf"
        ),
        "sha256": "f0a35829927a947d28364014367142a1d37e50a5b8e81a9939dfaac51d7c918e",
        "pages": [16, 17, 24, 25, 46],
    },
    "ascend-2022": {
        "file": "AC-PRC002F-EN_12032022.pdf",
        "title": "Trane product catalog: Ascend Air-Cooled Chiller, Models ACS and ACX, 140 to 230 nominal tons (2022)",
        "url": (
            "https://www.trane.com/content/dam/Trane/Commercial/global/products-systems/equipment/"
            "chillers/air-cooled/ascend/AC-PRC002F-EN_12032022.pdf"
        ),
        "sha256": "d778892e92644e1dc3858386ca9ba86af48770e883e37b5815537db2d83bae9d",
        "pages": [16, 17, 18, 19, 20, 28, 33],
    },
}


def _digests() -> dict[str, str]:
    return {info["sha256"]: name for name, info in DOCUMENTS.items()}


def known_document(path: Path) -> dict[str, Any] | None:
    name = _digests().get(sha256_of(path))
    return DOCUMENTS[name] if name else None


def pages_for(path: Path) -> list[int] | None:
    """Pages that hold specification tables, for catalogues we know. Unknown documents are read in full."""
    known = known_document(path)
    return list(known["pages"]) if known else None


def fetch_documents(names: list[str] | None = None, directory: Path = DOCUMENTS_DIR) -> list[Path]:
    """Download the public example catalogues from the vendor's site and check their hash."""
    directory.mkdir(parents=True, exist_ok=True)
    fetched = []
    for name in names or list(DOCUMENTS):
        info = DOCUMENTS[name]
        target = directory / info["file"]
        if target.exists() and sha256_of(target) == info["sha256"]:
            fetched.append(target)
            continue
        request = urllib.request.Request(info["url"], headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=120) as response, target.open("wb") as out:  # noqa: S310
            out.write(response.read())
        digest = sha256_of(target)
        if digest != info["sha256"]:
            target.unlink()
            raise RuntimeError(
                f"{info['file']} downloaded from {info['url']} does not match the recorded hash. "
                "The vendor may have replaced the file; see docs/sources.md."
            )
        fetched.append(target)
    return fetched


def supply_hint_of(site: SiteConstraints) -> str | None:
    if site.supply_voltage and site.supply_frequency and site.supply_phase:
        return f"{site.supply_voltage.value:g}/{site.supply_frequency.value:g}/{site.supply_phase.value:g}"
    return None


def load_json_model(path: Path | str | None, model: type, what: str):
    if path is None:
        return None
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return model.model_validate(data)
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"Could not read the {what} file {path}: {exc}") from exc


def run_check(
    baseline_pdf: Path | str,
    baseline_model: str,
    substitute_pdf: Path | str,
    substitute_model: str,
    site: SiteConstraints,
    assumptions: Assumptions | None = None,
    prices: Prices | None = None,
    *,
    locator: Locator | None = None,
    twice: bool = False,
    use_cache: bool = True,
    baseline_pages: list[int] | None = None,
    substitute_pages: list[int] | None = None,
    cache_dir: Path = CACHE_DIR,
) -> Verdict:
    started = time.time()
    locator = locator or Locator()
    baseline_pdf, substitute_pdf = Path(baseline_pdf), Path(substitute_pdf)
    for path in (baseline_pdf, substitute_pdf):
        if not path.exists():
            raise SystemExit(f"Document not found: {path}")
    hint = supply_hint_of(site)
    common = {"locator": locator, "cache_dir": cache_dir, "twice": twice, "supply_hint": hint, "use_cache": use_cache}
    baseline = extract_spec(
        baseline_pdf, baseline_model, pages=baseline_pages or pages_for(baseline_pdf), **common
    )
    substitute = extract_spec(
        substitute_pdf, substitute_model, pages=substitute_pages or pages_for(substitute_pdf), **common
    )
    log = baseline.extraction.model_copy(deep=True)
    other = substitute.extraction
    run = RunInfo(
        model=locator.model,
        provider=PROVIDER,
        calls=log.calls + other.calls,
        input_tokens=log.input_tokens + other.input_tokens,
        output_tokens=log.output_tokens + other.output_tokens,
        latency_ms=int((time.time() - started) * 1000),
        timestamp=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        cost_note=(
            "Model calls were made on the Gemini free tier, which has no charge. Token counts are reported so "
            "the cost can be worked out on a paid tier."
        ),
    )
    verdict = assemble(baseline, substitute, site, assumptions, prices, run)
    return verdict


def save_run(verdict: Verdict, directory: Path = RUNS_DIR) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = directory / f"verdict-{stamp}.json"
    path.write_text(json.dumps(verdict.model_dump(mode="json"), indent=2, ensure_ascii=False), encoding="utf-8")
    return path
