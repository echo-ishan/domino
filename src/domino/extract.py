"""Turn located cells into a spec record. Reads values from the document; never from the model."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from domino import units
from domino.locator import PROMPT_VERSION, CellRef, Locator, LocatorResult
from domino.schemas import (
    CallLog,
    DocumentInfo,
    FieldStatus,
    FieldValue,
    SourceRef,
    SpecRecord,
    Supply,
)
from domino.tables import TableGrid, choose_tables, load_tables, sha256_of

log = logging.getLogger("domino.extract")

_CODE = re.compile(r"[^a-z0-9]+")


def _safe(text: str) -> str:
    return _CODE.sub("-", text.lower()).strip("-") or "x"


def _scan_unit(table: TableGrid, ref: CellRef, quantity: str) -> str | None:
    """The nearest unit cell for the quantity: to the left in the row, then above in the column header."""
    candidates = [(ref.row, c) for c in range(ref.column - 1, -1, -1)]
    candidates += [(r, ref.column) for r in range(ref.row - 1, max(-1, ref.row - 4), -1)]
    for row, column in candidates:
        unit = units.normalise_unit(table.text(row, column))
        if unit is not None:
            try:
                units.to_si(1.0, unit, quantity)
            except ValueError:
                continue
            return unit
    return None


def _missing(key: str, reason: str | None = None) -> FieldValue:
    quantity = "supply" if key == units.POWER_SUPPLY else units.FIELDS[key].quantity
    return FieldValue(field=key, quantity=quantity, status=FieldStatus.MISSING, reason=reason)


def read_field(key: str, tables: list[TableGrid], ref: CellRef | None) -> FieldValue:
    """Read one field out of the cell the locator pointed at. Only a clean read is VERIFIED."""
    if key == units.POWER_SUPPLY:
        spec = None
        field = FieldValue(field=key, quantity="supply")
    else:
        spec = units.FIELDS[key]
        field = FieldValue(field=key, quantity=spec.quantity)
    if ref is None:
        return _missing(key, "not found in the document")
    table = next((item for item in tables if item.index == ref.table), None)
    if table is None:
        return _missing(key, "the located table was not sent")

    text = table.text(ref.row, ref.column)
    source = SourceRef(
        page=table.page,
        table=table.index,
        row=ref.row,
        column=ref.column,
        row_label=table.row_label(ref.row, ref.column),
        column_label=table.column_label(ref.row, ref.column),
        table_caption=table.caption,
        cell_text=text,
    )
    field = field.model_copy(update={"source": source, "raw": text})
    if not text:
        return field.model_copy(update={"status": FieldStatus.SUSPECT, "reason": "the located cell is empty"})

    if key == units.POWER_SUPPLY:
        supply = units.parse_supply(text)
        if supply is None:
            return field.model_copy(
                update={"status": FieldStatus.SUSPECT, "reason": f"no voltage/hertz/phase in '{text}'"}
            )
        voltage, frequency, phase, _code = supply
        return field.model_copy(
            update={
                "status": FieldStatus.VERIFIED,
                "structured": {"voltage": voltage, "frequency": frequency, "phase": phase},
            }
        )

    assert spec is not None
    quantities = units.find_quantities(text)
    if not quantities:
        return field.model_copy(
            update={"status": FieldStatus.SUSPECT, "reason": f"no number in the cell '{text}'"}
        )
    value, unit = next(((v, u) for v, u in quantities if u == spec.si_unit), quantities[0])
    if unit is None and ref.unit_row is not None and ref.unit_column is not None:
        unit = units.normalise_unit(table.text(ref.unit_row, ref.unit_column))
    if unit is None:
        unit = _scan_unit(table, ref, spec.quantity)
    if unit is None and key in ("mca", "mop"):
        header = f"{source.column_label} {source.table_caption}".lower()
        if any(token in header for token in ("mca", "mop", "amp", "electrical")):
            unit = "A"
    if unit is None:
        return field.model_copy(update={"status": FieldStatus.SUSPECT, "reason": "no unit found for the value"})
    try:
        si_value, si_unit = units.to_si(value, unit, spec.quantity)
    except ValueError:
        return field.model_copy(
            update={"status": FieldStatus.SUSPECT, "reason": f"'{unit}' is not a {spec.quantity} unit"}
        )
    if not spec.low <= si_value <= spec.high:
        return field.model_copy(
            update={
                "status": FieldStatus.SUSPECT,
                "reason": (
                    f"{units.fmt(si_value, si_unit)} is outside the expected range for this field "
                    f"({units.fmt(spec.low, si_unit)} to {units.fmt(spec.high, si_unit)})"
                ),
            }
        )
    return field.model_copy(
        update={
            "status": FieldStatus.VERIFIED,
            "value": round(si_value, 3),
            "unit": si_unit,
            "raw": f"{value:g}",
            "raw_unit": unit,
        }
    )


def _cache_path(cache_dir: Path, digest: str, model_code: str, supply_hint: str | None, locator: Locator, twice: bool) -> Path:
    name = f"spec-{digest[:16]}-{_safe(model_code)}-{_safe(supply_hint or 'any')}-{_safe(locator.model)}-p{PROMPT_VERSION}{'-twice' if twice else ''}.json"
    return cache_dir / name


def extract_spec(
    pdf_path: Path | str,
    model_code: str,
    locator: Locator,
    pages: list[int] | None = None,
    cache_dir: Path | None = None,
    twice: bool = False,
    supply_hint: str | None = None,
    fast: bool = True,
    use_cache: bool = True,
) -> SpecRecord:
    pdf_path = Path(pdf_path)
    digest = sha256_of(pdf_path)
    cache_file = _cache_path(cache_dir, digest, model_code, supply_hint, locator, twice) if cache_dir else None
    if use_cache and cache_file is not None and cache_file.exists():
        record = SpecRecord.model_validate_json(cache_file.read_text(encoding="utf-8"))
        record.extraction.calls = 0
        record.extraction.latency_ms = 0
        record.notes.append("loaded from the extraction cache; no model call was made")
        return record

    tables, info = load_tables(pdf_path, pages, cache_dir, fast=fast)
    chosen = choose_tables(tables)
    if not chosen:
        raise ValueError(f"No tables were found in {pdf_path.name}.")
    first: LocatorResult = locator.locate(chosen, model_code, units.ALL_FIELD_KEYS, supply_hint)
    fields = {key: read_field(key, chosen, first.cells.get(key)) for key in units.ALL_FIELD_KEYS}
    total = CallLog(
        model=first.model, calls=first.calls, input_tokens=first.input_tokens,
        output_tokens=first.output_tokens, latency_ms=first.latency_ms,
    )
    notes = [f"{key}: {note}" for key, note in sorted(first.notes.items())]
    if twice:
        second = locator.locate(chosen, model_code, units.ALL_FIELD_KEYS, supply_hint, variant=1)
        total.calls += second.calls
        total.input_tokens += second.input_tokens
        total.output_tokens += second.output_tokens
        total.latency_ms += second.latency_ms
        for key, ref in first.cells.items():
            other = second.cells.get(key)
            if ref is None or other is None:
                continue
            if (ref.table, ref.row, ref.column) != (other.table, other.row, other.column):
                fields[key] = fields[key].model_copy(
                    update={
                        "status": FieldStatus.DISPUTED,
                        "reason": (
                            f"two independent passes pointed at different cells: "
                            f"table {ref.table} R{ref.row}C{ref.column} and table {other.table} R{other.row}C{other.column}"
                        ),
                        "value": None,
                    }
                )
    supply = None
    structured = fields[units.POWER_SUPPLY].structured
    if structured is not None:
        code = fields[units.POWER_SUPPLY].source.cell_text if fields[units.POWER_SUPPLY].source else None
        supply = Supply(
            voltage=structured["voltage"], frequency=structured["frequency"], phase=structured["phase"],
            code=units.parse_supply(code)[3] if code and units.parse_supply(code) else (code or ""),
        )
    record = SpecRecord(
        model=model_code,
        document=DocumentInfo(file=pdf_path.name, sha256=digest, pages=info.get("pages")),
        fields=fields,
        supply=supply,
        extraction=total,
        notes=notes,
    )
    if cache_file is not None:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(record.model_dump_json(), encoding="utf-8")
    return record
