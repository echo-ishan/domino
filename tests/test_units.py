from __future__ import annotations

import pytest

from domino import units


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("12,904", 12904.0),
        ("8,091 lb", 8091.0),
        ("3.5", 3.5),
        ("89,2", 89.2),
        ("1,234,567", 1234567.0),
        ('83” (2108mm)', 83.0),
        ("4,367.25", 4367.25),
        ("RTAF 150", 150.0),
        ("", None),
        ("none", None),
    ],
)
def test_parse_number(text, expected):
    assert units.parse_number(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("lb", "lb"), ("lbs", "lb"), ("kgs", "kg"), ("KG", "kg"),
        ("in", "in"), ("”", "in"), ("inch", "in"), ("mm", "mm"),
        ("A", "A"), ("Amps", "A"), ("V", "V"), ("Volts", "V"),
        ("kW", "kW"), ("KW", "kW"), ("tons", "ton"), ("Hz", "Hz"),
        ("no", None), ("150", None), ("", None), (None, None),
    ],
)
def test_normalise_unit(text, expected):
    assert units.normalise_unit(text) == expected


def test_to_si_conversions():
    assert units.to_si(12904, "lb", "mass") == (pytest.approx(5853.2, abs=0.1), "kg")
    assert units.to_si(88.4, "in", "length") == (pytest.approx(2245.36, abs=0.01), "mm")
    assert units.to_si(150, "ton", "capacity") == (pytest.approx(527.53, abs=0.02), "kW")
    assert units.to_si(4800, "KG", "mass") == (4800.0, "kg")


def test_to_si_rejects_a_unit_of_the_wrong_quantity():
    with pytest.raises(ValueError):
        units.to_si(1, "kg", "current")


def test_find_quantities_prefers_nothing_but_returns_all():
    assert units.find_quantities('83” (2108mm)') == [(83.0, "in"), (2108.0, "mm")]
    assert units.find_quantities("12,904 lb") == [(12904.0, "lb")]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("380/60/3", (380.0, 60.0, 3.0, "380/60/3")),
        ("400/3/50", (400.0, 50.0, 3.0, "400/3/50")),
        ("Power Supply V/ph/Hz 380/60/3", (380.0, 60.0, 3.0, "380/60/3")),
        ("n/a", None),
        (None, None),
    ],
)
def test_parse_supply(text, expected):
    assert units.parse_supply(text) == expected


def test_fmt():
    assert units.fmt(4367.0, "kg") == "4,367 kg"
    assert units.fmt(3.516, "kW") == "3.52 kW"
    assert units.fmt(None, "kg") == "not stated"
