"""Evaluation suite: extraction accuracy (Set A) and end-to-end verdicts (Set B).

Run from the domino/ directory:
    uv run --no-sync python evals/run_evals.py
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from domino.extract import extract_spec
from domino.locator import Locator
from domino.pipeline import CACHE_DIR, DATA_DIR, DOCUMENTS, DOCUMENTS_DIR, load_json_model, pages_for, run_check
from domino.schemas import Assumptions, FieldStatus, Prices, SiteConstraints

# Set A: gold values verified directly from the two Trane catalogues.
EXTRACTION_GOLD = [
    {
        "doc": "rtaf-2015",
        "model": "150",
        "supply": "460/60/3",
        "expected": {"operating_weight": 4367.0, "mca": 295.0, "mop": 400.0, "power_supply": (460.0, 60.0, 3.0)},
    },
    {
        "doc": "rtaf-2015",
        "model": "180",
        "supply": "460/60/3",
        "expected": {"operating_weight": 4537.0, "mca": 342.0, "mop": 450.0, "power_supply": (460.0, 60.0, 3.0)},
    },
    {
        "doc": "rtaf-2015",
        "model": "200",
        "supply": "460/60/3",
        "expected": {"operating_weight": 4995.0, "mca": 383.0, "mop": 500.0, "power_supply": (460.0, 60.0, 3.0)},
    },
    {
        "doc": "rtaf-2015",
        "model": "150",
        "supply": "400/50/3",
        "expected": {"operating_weight": 4367.0, "mca": 342.0, "mop": 450.0, "power_supply": (400.0, 50.0, 3.0)},
    },
    {
        "doc": "ascend-2022",
        "model": "ACX 160",
        "supply": "460/60/3",
        "expected": {"operating_weight": 4453.0, "mca": 317.0, "mop": 400.0, "power_supply": (460.0, 60.0, 3.0)},
    },
    {
        "doc": "ascend-2022",
        "model": "ACS 180",
        "supply": "460/60/3",
        "expected": {"operating_weight": 4343.0, "mca": 367.0, "mop": 450.0, "power_supply": (460.0, 60.0, 3.0)},
    },
    {
        "doc": "ascend-2022",
        "model": "ACS 200",
        "supply": "460/60/3",
        "expected": {"operating_weight": 4343.0, "mca": 401.0, "mop": 500.0, "power_supply": (460.0, 60.0, 3.0)},
    },
]

# Set B: end-to-end verdict scenarios.
VERDICT_GOLD = [
    ("heavier-unit", "CLASHES_FOUND"),
    ("clean-swap", "CLEAR"),
    ("wrong-frequency", "INCOMPLETE"),
    ("missing-dimensions", "INCOMPLETE"),
]


def _resolve_doc(ref: str) -> Path:
    if ref in DOCUMENTS:
        return DOCUMENTS_DIR / DOCUMENTS[ref]["file"]
    return Path(ref)


def main() -> None:
    locator = Locator()
    started = time.time()

    print("=== SET A: Field Extraction Accuracy ===")
    total_fields = 0
    correct_fields = 0
    wrong_values = 0
    unverified_fields = 0
    total_in = 0
    total_out = 0
    total_calls = 0

    for case in EXTRACTION_GOLD:
        pdf = _resolve_doc(case["doc"])
        rec = extract_spec(
            pdf,
            case["model"],
            locator,
            pages=pages_for(pdf),
            cache_dir=CACHE_DIR,
            supply_hint=case["supply"],
            use_cache=True,
        )
        total_in += rec.extraction.input_tokens
        total_out += rec.extraction.output_tokens
        total_calls += rec.extraction.calls

        row_status = []
        for key, expected in case["expected"].items():
            total_fields += 1
            f = rec.fields.get(key)
            if f is None or f.status is not FieldStatus.VERIFIED:
                unverified_fields += 1
                row_status.append(f"{key}=UNVERIFIED({f.status.value if f else 'none'})")
                continue
            if key == "power_supply":
                got = (
                    f.structured.get("voltage"),
                    f.structured.get("frequency"),
                    f.structured.get("phase"),
                ) if f.structured else None
                ok = got == expected
            else:
                ok = f.value is not None and abs(f.value - expected) <= 1.0
            if ok:
                correct_fields += 1
                row_status.append(f"{key}=OK")
            else:
                wrong_values += 1
                row_status.append(f"{key}=WRONG(got={f.value or f.structured}, exp={expected})")
        print(f"  {case['doc']} | {case['model']:<8} @ {case['supply']}: " + ", ".join(row_status))

    print(
        f"\nSet A summary: {correct_fields}/{total_fields} correct "
        f"({100 * correct_fields / total_fields:.1f}%), "
        f"wrong={wrong_values}, unverified={unverified_fields}"
    )

    print("\n=== SET B: End-to-End Verdicts ===")
    verdict_ok = 0
    for name, expected_decision in VERDICT_GOLD:
        scenario = json.loads((DATA_DIR / "examples" / f"{name}.json").read_text(encoding="utf-8"))
        site = load_json_model(DATA_DIR / scenario["site"], SiteConstraints, "site")
        assumptions = load_json_model(
            DATA_DIR / scenario["assumptions"] if scenario.get("assumptions") else None, Assumptions, "assumptions"
        )
        prices = load_json_model(
            DATA_DIR / scenario["prices"] if scenario.get("prices") else None, Prices, "prices"
        )
        verdict = run_check(
            _resolve_doc(scenario["baseline"]["document"]),
            scenario["baseline"]["model"],
            _resolve_doc(scenario["substitute"]["document"]),
            scenario["substitute"]["model"],
            site,
            assumptions,
            prices,
            locator=locator,
            use_cache=True,
        )
        ok = verdict.decision.value == expected_decision
        verdict_ok += int(ok)
        mark = "OK" if ok else "FAIL"
        print(
            f"  [{mark}] {name:<20} got={verdict.decision.value:<14} "
            f"expected={expected_decision:<14} conf={verdict.confidence.score:.2f}"
        )

    elapsed = time.time() - started
    print(f"\nSet B summary: {verdict_ok}/{len(VERDICT_GOLD)} correct ({100 * verdict_ok / len(VERDICT_GOLD):.1f}%)")
    print(
        f"Model: {locator.model} | Set A calls={total_calls} | "
        f"tokens in/out={total_in}/{total_out} | total wall time={elapsed:.1f}s"
    )


if __name__ == "__main__":
    main()
