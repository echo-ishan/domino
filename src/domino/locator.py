"""The only place a model is called. It returns cell positions, never values.

The model reads the tables and says which cell holds a field. Plain code then reads that cell, so a value can
only ever be what the document says.
"""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, Field

from domino import units
from domino.tables import TableGrid

log = logging.getLogger("domino.locator")

DEFAULT_MODEL = "gemini-3.5-flash-lite"
PROVIDER = "google-gemini"
PROMPT_VERSION = "3"


class CellRef(BaseModel):
    table: int
    row: int
    column: int
    unit_row: int | None = None
    unit_column: int | None = None


class Located(BaseModel):
    field: str
    cell: CellRef | None = None
    note: str | None = None


class Locations(BaseModel):
    locations: list[Located] = Field(default_factory=list)


@dataclass
class LocatorResult:
    cells: dict[str, CellRef | None]
    notes: dict[str, str] = field(default_factory=dict)
    model: str = DEFAULT_MODEL
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0


class LocatorError(RuntimeError):
    pass


def build_prompt(
    tables: list[TableGrid], model_code: str, keys: list[str], supply_hint: str | None, variant: int
) -> str:
    wanted = []
    for key in keys:
        if key == units.POWER_SUPPLY:
            wanted.append(f'- "{key}": the power supply, written like 380/60/3 (volts/hertz/phase).')
        else:
            spec = units.FIELDS[key]
            wanted.append(f'- "{key}": {spec.label}. Unit wanted: {spec.si_unit}.')
    wanted_text = "\n".join(wanted)
    tables_text = "\n\n".join(table.serialise() for table in tables)
    second = (
        "This is a second, independent pass. Derive every position again from the table text."
        if variant
        else ""
    )
    return f"""You locate cells in equipment datasheets. You never report a value. You report where a value sits, and a program reads the cell.

Below are tables from one manufacturer catalogue. Row and column numbers are 0-based (R3 is the fourth row).

MODEL CODE: "{model_code}"
SUPPLY TO PREFER FOR ELECTRICAL DATA: {supply_hint or "none given; use the first row for this model"}

Find the cell holding each of these fields for that model:
{wanted_text}

How these catalogues are laid out:
- In "general data" tables the model is a column header and each row is one property. The unit is often its own cell in the same row, just left of the values.
- In "weights" tables each size is a row and units are columns (for example separate "lb" and "kg" columns). Prefer the unit named above.
- In "electrical data" tables a model often has one row per voltage option. Use the row for the preferred supply.
- A model code may be a bare size such as 150, or a code such as 225P or ACS150.

Rules:
- Match the model code exactly as a label, ignoring case and spaces. A size of 150 must match "150", not "1150" or "1500". If the model is not in a table, do not use that table.
- For each field give "table", "row" and "column" of the cell that holds the NUMBER for this model.
- If a unit cell exists for that value (for example the "kg" cell in the same row or a column header), give "unit_row" and "unit_column"; otherwise null.
- If the field is not in the tables for this model, set "cell" to null and explain in "note".
- "mca" is minimum circuit ampacity. Do not use RLA, FLA or LRA. "mop" is maximum overcurrent protection (also written MOCP, or maximum fuse or breaker size). Do not use a starting or locked-rotor current.
- "operating_weight" is the operating (working) weight, not the shipping weight.
- Do not guess. A missing field is fine; a wrong cell is a serious error.
{second}

{tables_text}

Return JSON: {{"locations": [{{"field": "...", "cell": {{"table": 0, "row": 0, "column": 0, "unit_row": 0, "unit_column": 0}}, "note": null}}]}} with one entry per field, and "cell" set to null where the field is absent."""


def _load_dotenv() -> None:
    if os.environ.get("GEMINI_API_KEY"):
        return
    candidates = [Path.cwd() / ".env", Path(__file__).resolve().parents[2] / ".env"]
    for path in candidates:
        if not path.is_file():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
        return


class Locator:
    def __init__(self, model: str | None = None, api_key: str | None = None) -> None:
        _load_dotenv()
        self.model = model or os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL
        self._api_key = api_key or os.environ.get("GEMINI_API_KEY")
        self._client = None

    def _call(self, prompt: str, use_schema: bool) -> tuple[str, int, int]:
        if self._client is None:
            if not self._api_key:
                raise LocatorError(
                    "No Gemini API key. Set GEMINI_API_KEY in the environment or in a .env file (see .env.example)."
                )
            from google import genai

            self._client = genai.Client(api_key=self._api_key)
        from google.genai import types

        config = {"temperature": 0, "response_mime_type": "application/json"}
        if use_schema:
            config["response_json_schema"] = Locations.model_json_schema()
        last_error: Exception | None = None
        for attempt in range(5):
            try:
                response = self._client.models.generate_content(
                    model=self.model, contents=prompt, config=types.GenerateContentConfig(**config)
                )
                usage = response.usage_metadata
                input_tokens = getattr(usage, "prompt_token_count", 0) or 0
                output_tokens = getattr(usage, "candidates_token_count", 0) or 0
                text = response.text or ""
                if not text.strip():
                    raise LocatorError("The model returned an empty answer.")
                return text, int(input_tokens), int(output_tokens)
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                message = str(exc)
                if use_schema and any(word in message.lower() for word in ("schema", "400")):
                    log.warning("schema rejected, retrying without it: %s", message[:200])
                    config.pop("response_json_schema", None)
                    continue
                wait = 2**attempt * 2
                log.warning("model call failed (%s), retrying in %ss", message[:200], wait)
                time.sleep(wait)
        raise LocatorError(f"The model call failed after several attempts: {last_error}")

    def locate(
        self,
        tables: list[TableGrid],
        model_code: str,
        keys: list[str],
        supply_hint: str | None = None,
        variant: int = 0,
    ) -> LocatorResult:
        started = time.time()
        ordered = list(reversed(tables)) if variant else list(tables)
        prompt = build_prompt(ordered, model_code, keys, supply_hint, variant)
        calls = 1
        text, input_tokens, output_tokens = self._call(prompt, use_schema=True)
        try:
            parsed = Locations.model_validate_json(text)
        except Exception as exc:  # noqa: BLE001
            log.warning("answer was not valid JSON (%s), asking again without a schema", str(exc)[:200])
            calls += 1
            text, more_in, more_out = self._call(prompt, use_schema=False)
            input_tokens += more_in
            output_tokens += more_out
            try:
                parsed = Locations.model_validate(json.loads(text))
            except Exception as inner:  # noqa: BLE001
                raise LocatorError(f"The model's answer could not be read: {inner}") from inner

        by_index = {table.index: table for table in tables}
        result = LocatorResult(cells={}, model=self.model)
        for item in parsed.locations:
            ref = item.cell
            if item.note:
                result.notes[item.field] = item.note
            if ref is None:
                result.cells[item.field] = None
                continue
            table = by_index.get(ref.table)
            if table is None or ref.row >= table.n_rows or ref.column >= len(table.grid[ref.row]):
                log.warning("field %s pointed outside the tables (%s); treating as missing", item.field, ref)
                result.cells[item.field] = None
                result.notes[item.field] = f"the model pointed at a cell that does not exist ({ref})"
                continue
            result.cells[item.field] = ref
        result.calls = calls
        result.input_tokens = input_tokens
        result.output_tokens = output_tokens
        result.latency_ms = int((time.time() - started) * 1000)
        return result
