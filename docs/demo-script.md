# Domino — Demo Video Script (Target: ~3.5–4.5 minutes, ≤ 5 min)

**Setup before recording:**
- Terminal open in `domino/` with large, readable font.
- Run `uv run --no-sync domino fetch-docs` beforehand so the two PDFs are ready.

---

### 0:00 – 0:40 | The Problem (Slides 1–2)
- "On construction sites, procurement teams often swap a specified HVAC chiller for a cheaper or faster-to-deliver substitute."
- "On paper, the substitute looks ₹4,00,000 cheaper. On site, it's 53 kg heavier than the rooftop slab limit and draws 7 Amps more than the existing feeder cable — triggering structural steelwork, cable replacement, and a 7-day delay."
- "We built **Domino**, a Track 03 vertical agent that catches these downstream clashes *before* the PO is signed."

### 0:40 – 1:15 | Architecture: "The model reads; the code decides" (Slide 3)
- "In construction engineering, a hallucinated number is dangerous. So our LLM **never outputs a number**."
- "Docling extracts PDF tables into grids locally. Gemini (`gemini-3.5-flash-lite`) only returns **cell coordinates** (`table, row, column`). Pure Python reads the cell text, converts units to SI, runs 7 deterministic engineering checks, and attaches exact provenance — file, page, table, row, column — to every finding."

### 1:15 – 2:30 | Live Demo 1: Hidden Domino Cost (`heavier-unit`)
- Run: `uv run --no-sync domino example heavier-unit`
- Point out:
  1. **Exact citations** on every extracted spec (`page 33, table 7, R10C5 "4453"`).
  2. **Two clashes caught**: `WEIGHT` (+53 kg) and `ELECTRICAL_CABLE` (+7 A), while `ELECTRICAL_BREAKER` and `POWER_SUPPLY` pass.
  3. **Domino impact**: Equipment quote is `-₹4,00,000`, but rework (`₹9,30,000`) + 7-day delay (`₹10,50,000`) = **`+₹15,80,000` net extra cost** — every assumption tagged (`A1`, `A2`, `D1`).

### 2:30 – 3:15 | Live Demo 2: Honest Human Hand-off (`missing-dimensions` & `clean-swap`)
- Run: `uv run --no-sync domino example missing-dimensions`
- Point out: "Neither Trane catalogue tabulates overall unit width/height — they're in CAD drawings. Instead of guessing, Domino returns `INCOMPLETE`, confidence `0.67`, and tells the engineer exactly what to check."
- Run: `uv run --no-sync domino example clean-swap` → `CLEAR` (confidence `1.00`).

### 3:15 – 3:50 | MCP Integration & Evaluation Results
- Show `uv run --no-sync domino mcp --help` (FastMCP server exposing `check_substitution`, `extract_spec`, `list_tables`, `verdict_schema`).
- Run `uv run --no-sync python evals/run_evals.py` (or show the summary):
  - **28 / 28 (100%)** field extraction accuracy across 7 models and 2 catalogues, **0 wrong values**.
  - **4 / 4 (100%)** end-to-end verdicts, **63 / 63** unit tests passing.
  - ~11 seconds per run on Gemini free tier ($0).

### 3:50 – 4:15 | Wrap-up
- "Domino is open, reproducible in 3 commands, MCP-ready for any orchestrator, and honest when data is missing. Thank you!"
