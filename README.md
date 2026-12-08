# Domino — Construction Equipment Substitution Checker

**Kaya AI Grand Challenge (Edition 2) · Track 03: Vertical Agents**

Domino is an MCP-callable vertical specialist for construction procurement and MEP engineering. Given an **approved chiller datasheet**, a **proposed substitute datasheet**, and **site constraints**, Domino checks whether the substitute triggers hidden downstream ("domino") clashes across structural load, electrical feeder ampacity (MCA), breaker protection (MOP), power supply, capacity, and physical access — and quantifies the rework cost and schedule delay before a purchase order is signed.

> **Core design principle: "The model reads; the code decides."**
> The LLM never returns a number. Docling extracts PDF tables into grids; Gemini returns **cell coordinates** (`table, row, column`); deterministic Python reads the cell text, converts units to SI, validates sanity ranges, runs the engineering rules, and attaches exact provenance (`file, page, table, row, column, cell_text`) to every finding.

---

## Quickstart (3 commands)

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
# 1. Install dependencies
uv sync

# 2. Add your free-tier Gemini API key
cp .env.example .env
# Edit .env and set GEMINI_API_KEY=...

# 3. Download the two public example catalogues (SHA-256 verified) and run the default example
uv run --no-sync domino fetch-docs
uv run --no-sync domino example
```

### Other bundled scenarios

```bash
uv run --no-sync domino example --list
uv run --no-sync domino example heavier-unit        # CLASHES_FOUND (weight + cable clash, net +₹15.8L)
uv run --no-sync domino example clean-swap          # CLEAR (all checks pass)
uv run --no-sync domino example wrong-frequency     # INCOMPLETE (60 Hz catalogue on 50 Hz site -> refuses to guess)
uv run --no-sync domino example missing-dimensions  # INCOMPLETE (dimensions not in tables -> human hand-off)
```

### Run on your own PDFs

```bash
uv run --no-sync domino check \
  --baseline path/to/approved.pdf --baseline-model "150" \
  --substitute path/to/substitute.pdf --substitute-model "ACX 160" \
  --site data/constraints/site_60hz.json \
  --assumptions data/assumptions/example_assumptions.json
```

---

## Example Output (`domino example heavier-unit`)

```text
Domino Substitution Checker
========================================================================
Project:        Example Site — 460V/60Hz Rooftop Chiller Plant (Assumed Limits)
Decision:       CLASHES_FOUND   (goes to a person)
                The unit can work only if someone accepts the cost and delay below.
Confidence:     1.00  (4 of 4 required inputs verified)

CHECKS
 [PASS    ] POWER_SUPPLY       Power supply 460/60/3 matches the site supply 460/60/3.
             substitute: page 28, table 6, R13C0  "460/60/3"
 [CLASH   ] WEIGHT             Operating weight 4,453 kg exceeds the site limit of 4,400 kg by 53 kg.
             substitute: page 33, table 7, R10C5  "4453"  [ACX / Standard Unit > Operating]
             remediation: Structural steel spreader frame & slab reinforcement: ₹650,000 and 7 days (assumption A1)
 [CLASH   ] ELECTRICAL_CABLE   Feeder cable 317 A exceeds the site limit of 310 A by 7 A.
             substitute: page 28, table 6, R13C8  "317"  [460/60/3 / No Pump > MCA EC Fan AC Fan]
             remediation: Upgrade feeder cable run from main panel to chiller: ₹280,000 and 4 days (assumption A2)
 [PASS    ] ELECTRICAL_BREAKER Breaker protection 400 A is within the site limit of 400 A (0 A to spare).
             substitute: page 28, table 6, R13C10  "400"  [460/60/3 / No Pump]

IMPACT
    remediation cost:   ₹930,000
    schedule impact:    7 days
    price difference:   ₹-400,000
    delay cost:         ₹1,050,000
    total difference:   ₹1,580,000
```

Even though the substitute chiller quote is **₹4,00,000 cheaper**, the hidden structural and feeder-cable rework plus 7-day schedule impact turn it into a **₹15,80,000 net loss**.

---

## MCP Server (Track 03 Requirement)

Domino exposes a [FastMCP](https://github.com/jlowin/fastmcp) server over `stdio` (default) or `http`:

```bash
uv run --no-sync domino mcp                         # stdio transport
uv run --no-sync domino mcp --http --port 8000      # HTTP transport
```

**Exposed MCP tools:**
- `check_substitution(baseline_pdf, baseline_model, substitute_pdf, substitute_model, site, assumptions?, prices?)` — full verdict JSON with provenance, checks, confidence, impact, and human next actions.
- `extract_spec(pdf, model, supply?)` — structured `SpecRecord` JSON for a single unit.
- `list_tables(pdf, pages?)` — list Docling-extracted tables from a PDF.
- `verdict_schema()` — returns the JSON Schema for `Verdict`.

---

## Evaluation & Tests

```bash
uv run --no-sync pytest -q                 # 63 unit tests (units, rules, verdict, schema)
uv run --no-sync python evals/run_evals.py # Gold-value extraction + end-to-end verdict eval
```

| Suite | Score | Notes |
|---|---:|---|
| Unit tests (`tests/`) | **63 / 63 (100%)** | Unit conversions, 7 rules, decision precedence, baseline-consistency check, schema round-trip |
| Set A — Field extraction (`evals/run_evals.py`) | **28 / 28 (100%)** | 7 chiller models across 2 Trane catalogues × 4 fields (`operating_weight`, `mca`, `mop`, `power_supply`); **0 wrong values** |
| Set B — End-to-end verdicts (`evals/run_evals.py`) | **4 / 4 (100%)** | `CLASHES_FOUND`, `CLEAR`, `INCOMPLETE` (missing dimensions), `INCOMPLETE` (50 Hz vs 60 Hz catalogue) |

---

## Models, Cost & Latency

| Component | Model / Engine | Typical Calls / Run | Tokens (in / out) | Latency | Cost |
|---|---|---:|---:|---:|---|
| Table extraction | Docling 2.153 (`TableFormerMode.FAST`, MIT, local) | Local | — | ~5 s/page uncached (cached on disk) | $0 (local) |
| Cell locator | Google Gemini `gemini-3.5-flash-lite` (override via `GEMINI_MODEL`) | 2 (1 per PDF) | ~27,400 / ~900 | ~11 s (cached tables) | $0 on Gemini free tier |
| Rule engine & verdict | Pure Python (`rules.py`, `verdict.py`) | 0 | 0 | <10 ms | $0 |

---

## Data Provenance & Honesty

- **Manufacturer catalogues** are public PDFs downloaded directly from Trane's website via `domino fetch-docs` and verified by SHA-256 (not committed to git). See `docs/sources.md` for full citations.
- **Site constraints, remediation costs, and vendor prices** in `data/` are explicitly tagged with `basis.kind = "assumption"` and an `assumption_id` (`S1–S6`, `A1–A3`, `D1`, `P1`). No cost or site limit is ever invented from a datasheet.
- **Honest hand-off:** Any field that is `missing`, `suspect`, or `disputed` never enters a `PASS` decision — it produces `UNKNOWN` → `INCOMPLETE` and tells the engineer which page to check.

## Known Limitations

1. **Chiller-focused rules:** The 7 checks target air-cooled chillers / HVAC equipment (capacity, power supply, weight, access width/height, MCA, MOP). Other equipment classes (pumps, transformers) require adding their domain rules.
2. **CAD drawing dimensions:** Catalogues that place overall unit width/height only inside engineering drawings (rather than tables) will return `missing` for `width`/`height` and trigger an honest `INCOMPLETE` hand-off.
3. **Nominal capacity only:** Capacity checks compare nominal catalogue values, not AHRI part-load or ambient-derated curves.
