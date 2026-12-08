"""Numbers, units and field definitions.

Plain code only. The model never converts, rounds or computes a value: it points at a cell, and the functions
here read that cell.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

LB_TO_KG = 0.45359237
INCH_TO_MM = 25.4
FOOT_TO_MM = 304.8
TON_TO_KW = 3.5168525  # one ton of refrigeration is 12,000 BTU/h

# quantity -> {unit: factor to the SI unit}. The first key is the SI unit.
_FACTORS: dict[str, dict[str, float]] = {
    "mass": {"kg": 1.0, "lb": LB_TO_KG, "t": 1000.0},
    "length": {"mm": 1.0, "cm": 10.0, "in": INCH_TO_MM, "ft": FOOT_TO_MM, "m": 1000.0},
    "power": {"kW": 1.0, "W": 0.001},
    "capacity": {"kW": 1.0, "ton": TON_TO_KW},
    "current": {"A": 1.0},
    "voltage": {"V": 1.0, "kV": 1000.0},
    "frequency": {"Hz": 1.0},
    "phase": {"": 1.0},
}

_ALIASES: dict[str, str] = {
    "lbs": "lb", "pound": "lb", "pounds": "lb", "kgs": "kg",
    "inch": "in", "inches": "in", '"': "in", "”": "in", "″": "in",
    "ft": "ft", "feet": "ft", "'": "ft", "’": "ft", "′": "ft",
    "a": "A", "amp": "A", "amps": "A", "ampere": "A", "amperes": "A",
    "v": "V", "volt": "V", "volts": "V", "kv": "kV",
    "hz": "Hz",
    "tons": "ton", "ton": "ton", "tr": "ton",
    "kw": "kW", "kilowatt": "kW", "kilowatts": "kW", "w": "W",
    "mm": "mm", "cm": "cm", "m": "m", "kg": "kg", "lb": "lb", "t": "t",
}
_KNOWN = {u for table in _FACTORS.values() for u in table}


@dataclass(frozen=True)
class FieldSpec:
    key: str
    label: str
    quantity: str
    low: float  # sanity range for the value in its SI unit
    high: float

    @property
    def si_unit(self) -> str:
        return next(iter(_FACTORS[self.quantity]))


FIELDS: dict[str, FieldSpec] = {
    "capacity": FieldSpec("capacity", "nominal cooling capacity", "capacity", 50, 20000),
    "operating_weight": FieldSpec(
        "operating_weight", "operating weight (not shipping weight)", "mass", 200, 80000
    ),
    "width": FieldSpec("width", "overall unit width", "length", 300, 6000),
    "height": FieldSpec("height", "overall unit height", "length", 300, 6000),
    "length": FieldSpec("length", "overall unit length", "length", 500, 25000),
    "mca": FieldSpec("mca", "minimum circuit ampacity (MCA)", "current", 5, 5000),
    "mop": FieldSpec(
        "mop", "maximum overcurrent protection (MOP, also written MOCP or maximum fuse/breaker size)", "current", 5, 6000
    ),
}
POWER_SUPPLY = "power_supply"
ALL_FIELD_KEYS = [POWER_SUPPLY, *FIELDS]

_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?|\d+[.,]\d+")
_QUANTITY = re.compile(r"(?P<num>\d[\d,]*(?:\.\d+)?|\d+[.,]\d+)\s*(?P<unit>[A-Za-z\"”“″’′']+)?")
_SUPPLY = re.compile(r"(\d{2,3})\s*/\s*(\d{1,3})\s*/\s*(\d{1,3})")


def parse_number(text: str | None) -> float | None:
    """The first number in a cell: '12,904', '3.5', '89,2' and '8,091 lb' all work."""
    if not text:
        return None
    match = _NUMBER.search(text)
    if not match:
        return None
    token = match.group(0).rstrip(",.")
    if "," in token and "." in token:
        decimal = "," if token.rfind(",") > token.rfind(".") else "."
        other = "." if decimal == "," else ","
        token = token.replace(other, "").replace(decimal, ".")
    elif "," in token:
        head, _, tail = token.partition(",")
        token = f"{head}.{tail}" if len(tail) in (1, 2) else token.replace(",", "")
    try:
        return float(token)
    except ValueError:
        return None


def normalise_unit(text: str | None) -> str | None:
    """A unit as written in a table to the canonical unit, or None if it is not one we know."""
    if not text:
        return None
    unit = text.strip().strip("(). ").lower() or text.strip()
    unit = text.strip().strip("(). ") if unit in ('"', "”", "″", "'", "’", "′") else unit
    unit = _ALIASES.get(unit, unit)
    return unit if unit in _KNOWN else None


def find_quantities(text: str | None) -> list[tuple[float, str | None]]:
    """Every number in a cell with the unit written next to it, if any."""
    if not text:
        return []
    found = []
    for match in _QUANTITY.finditer(text):
        value = parse_number(match.group("num"))
        if value is not None:
            found.append((value, normalise_unit(match.group("unit"))))
    return found


def to_si(value: float, unit: str, quantity: str) -> tuple[float, str]:
    """Convert a value to the SI unit of its quantity. Raises ValueError for a unit that does not fit."""
    table = _FACTORS[quantity]
    unit = unit.strip()
    unit = _ALIASES.get(unit.lower(), unit)
    if unit not in table:
        raise ValueError(f"'{unit}' is not a {quantity} unit")
    return value * table[unit], next(iter(table))


def parse_supply(text: str | None) -> tuple[float, float, float, str] | None:
    """Read a supply such as '380/60/3' (volts, hertz, phases) or '400/3/50' (volts, phases, hertz)."""
    match = _SUPPLY.search(text or "")
    if not match:
        return None
    numbers = [float(group) for group in match.groups()]
    frequency = next((n for n in numbers if n in (50.0, 60.0)), None)
    phase = next((n for n in numbers if n in (1.0, 3.0)), None)
    voltage = next((n for n in numbers if n is not frequency and n is not phase), None)
    if frequency is None or phase is None or voltage is None:
        return None
    code = "/".join(str(int(n)) for n in numbers)
    return voltage, frequency, phase, code


def fmt(value: float | None, unit: str | None = None) -> str:
    """A number for a sentence: 4,367 kg rather than 4367.0."""
    if value is None:
        return "not stated"
    text = f"{value:,.0f}" if abs(value - round(value)) < 1e-9 else f"{value:,.2f}"
    return f"{text} {unit}".strip()
