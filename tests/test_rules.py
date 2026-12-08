from __future__ import annotations

import pytest

from domino.rules import CHECK_BY_ID, CHECKS, baseline_conflicts, evaluate
from domino.schemas import (
    Assumptions,
    Basis,
    CheckStatus,
    Decision,
    FieldStatus,
    FieldValue,
    Limit,
    Remediation,
    RunInfo,
    SiteConstraints,
    SpecRecord,
    Verdict,
)
from domino.units import FIELDS
from domino.verdict import assemble, confidence_of, decide, impact_of, run_checks


def verified(key: str, value: float, unit: str | None = None) -> FieldValue:
    spec = FIELDS[key]
    return FieldValue(
        field=key, quantity=spec.quantity, value=value, unit=unit or spec.si_unit,
        raw=f"{value:g}", raw_unit=unit or spec.si_unit, status=FieldStatus.VERIFIED,
    )


def supply(voltage: float, frequency: float, phase: float, status: FieldStatus = FieldStatus.VERIFIED) -> FieldValue:
    return FieldValue(
        field="power_supply", quantity="supply", status=status,
        raw=f"{voltage:g}/{frequency:g}/{phase:g}",
        structured={"voltage": voltage, "frequency": frequency, "phase": phase},
    )


def limit(value: float, unit: str) -> Limit:
    return Limit(value=value, unit=unit, basis=Basis(kind="assumption", assumption_id="S1"))


def site(**limits: tuple[float, str]) -> SiteConstraints:
    return SiteConstraints(**{name: limit(*value) for name, value in limits.items()})


def record(model: str, **fields: FieldValue) -> SpecRecord:
    return SpecRecord(model=model, document={"file": f"{model}.pdf", "sha256": "0" * 64}, fields=fields)


RUN = RunInfo(timestamp="2026-12-08T00:00:00+00:00", cost_note="test")


def check_result(check_id: str, *args, **kwargs):
    return evaluate(CHECK_BY_ID[check_id], *args, **kwargs)


# --- single checks -----------------------------------------------------------------------------


def test_weight_within_limit_passes_with_margin():
    result = check_result("WEIGHT", verified("operating_weight", 3670), site(allowable_weight=(4000, "kg")))
    assert result.status is CheckStatus.PASS
    assert result.margin == 330
    assert "3,670 kg" in result.finding and "4,000 kg" in result.finding


def test_weight_over_limit_clashes_with_margin_and_action():
    result = check_result("WEIGHT", verified("operating_weight", 4367), site(allowable_weight=(4000, "kg")))
    assert result.status is CheckStatus.CLASH
    assert result.margin == -367
    assert "exceeds the site limit of 4,000 kg by 367 kg" in result.finding
    assert result.next_action and "4,367 kg" in result.next_action


def test_site_limit_in_another_unit_is_converted():
    result = check_result("WEIGHT", verified("operating_weight", 4367), site(allowable_weight=(4.0, "t")))
    assert result.status is CheckStatus.CLASH and result.margin == -367


def test_unverified_value_is_unknown_never_a_pass():
    for status in (FieldStatus.SUSPECT, FieldStatus.DISPUTED, FieldStatus.MISSING):
        field = verified("operating_weight", 3000).model_copy(update={"status": status, "reason": "read again"})
        result = check_result("WEIGHT", field, site(allowable_weight=(4000, "kg")))
        assert result.status is CheckStatus.UNKNOWN
        assert "read again" in result.finding


def test_missing_value_is_unknown():
    result = check_result("WEIGHT", None, site(allowable_weight=(4000, "kg")))
    assert result.status is CheckStatus.UNKNOWN


def test_no_site_limit_is_not_applicable():
    result = check_result("WEIGHT", verified("operating_weight", 4367), SiteConstraints())
    assert result.status is CheckStatus.NOT_APPLICABLE


def test_bad_site_limit_unit_is_unknown():
    result = check_result("WEIGHT", verified("operating_weight", 4367), site(allowable_weight=(4000, "A")))
    assert result.status is CheckStatus.UNKNOWN


def test_capacity_honours_the_stated_tolerance():
    tight = site(required_capacity=(101, "kW"))
    loose = tight.model_copy(update={"capacity_tolerance_pct": 2.0})
    unit = verified("capacity", 100)
    assert check_result("CAPACITY", unit, tight).status is CheckStatus.CLASH
    assert check_result("CAPACITY", unit, loose).status is CheckStatus.PASS


def test_breaker_above_mop_clashes():
    unit = verified("mop", 700)
    assert check_result("ELECTRICAL_BREAKER", unit, site(breaker_rating=(800, "A"))).status is CheckStatus.CLASH
    assert check_result("ELECTRICAL_BREAKER", unit, site(breaker_rating=(700, "A"))).status is CheckStatus.PASS


def test_mca_above_cable_ampacity_clashes():
    unit = verified("mca", 659)
    assert check_result("ELECTRICAL_CABLE", unit, site(cable_ampacity=(600, "A"))).status is CheckStatus.CLASH
    assert check_result("ELECTRICAL_CABLE", unit, site(cable_ampacity=(800, "A"))).status is CheckStatus.PASS


def test_power_supply_must_match_on_all_three():
    limits = {"supply_voltage": (400, "V"), "supply_frequency": (50, "Hz"), "supply_phase": (3, "")}
    assert check_result("POWER_SUPPLY", supply(380, 60, 3), site(**limits)).status is CheckStatus.CLASH
    matching = check_result("POWER_SUPPLY", supply(400, 50, 3), site(**limits))
    assert matching.status is CheckStatus.PASS
    assert check_result("POWER_SUPPLY", supply(380, 60, 3), SiteConstraints()).status is CheckStatus.NOT_APPLICABLE


# --- verdict assembly --------------------------------------------------------------------------


def full_unit(weight: float = 3670, width: float = 2200, height: float = 2500, mca: float = 300, mop: float = 400, **supply_args) -> SpecRecord:
    args = {"voltage": 400, "frequency": 50, "phase": 3, **supply_args}
    return record(
        "SUB",
        capacity=verified("capacity", 500),
        operating_weight=verified("operating_weight", weight),
        width=verified("width", width),
        height=verified("height", height),
        mca=verified("mca", mca),
        mop=verified("mop", mop),
        power_supply=supply(**args),
    )


def full_site(**overrides) -> SiteConstraints:
    limits = {
        "required_capacity": (500, "kW"), "supply_voltage": (400, "V"), "supply_frequency": (50, "Hz"),
        "supply_phase": (3, ""), "allowable_weight": (4000, "kg"), "clear_width": (2300, "mm"),
        "clear_height": (2600, "mm"), "cable_ampacity": (400, "A"), "breaker_rating": (400, "A"),
    }
    limits.update(overrides)
    return site(**limits)


ASSUMPTIONS = Assumptions(
    delay_cost_per_day_inr=150000,
    delay_cost_basis=Basis(kind="assumption", assumption_id="D1"),
    items=[
        Remediation(
            id="A1", label="Steel support frame", check="WEIGHT", cost_inr=800000, days=7,
            basis=Basis(kind="assumption", assumption_id="A1"),
        ),
        Remediation(
            id="A2", label="Wider opening", check="ACCESS_WIDTH", cost_inr=250000, days=4,
            basis=Basis(kind="assumption", assumption_id="A2"),
        ),
    ],
)


def test_clear_when_everything_fits():
    verdict = assemble(record("BASE", operating_weight=verified("operating_weight", 3000)), full_unit(), full_site(), ASSUMPTIONS, None, RUN)
    assert verdict.decision is Decision.CLEAR
    assert verdict.requires_human_review is False
    assert verdict.confidence.score == 1.0 and verdict.confidence.required_inputs == 7
    assert verdict.impact.total_delta_inr is None


def test_clashes_found_when_a_remediable_check_fails():
    verdict = assemble(record("BASE"), full_unit(weight=4500, width=2400), full_site(), ASSUMPTIONS, None, RUN)
    assert verdict.decision is Decision.CLASHES_FOUND
    assert verdict.requires_human_review is True
    ids = {c.id for c in verdict.checks if c.status is CheckStatus.CLASH}
    assert ids == {"WEIGHT", "ACCESS_WIDTH"}
    assert verdict.impact.rework_cost_inr == 1050000
    assert verdict.impact.schedule_days == 7  # the longest single remediation
    assert verdict.impact.delay_cost_inr == 7 * 150000
    assert sorted(verdict.impact.assumption_ids) == ["A1", "A2"]
    assert verdict.confidence.score == 1.0


def test_clash_without_an_assumption_has_no_cost():
    verdict = assemble(record("BASE"), full_unit(height=3000), full_site(), ASSUMPTIONS, None, RUN)
    assert verdict.decision is Decision.CLASHES_FOUND
    assert verdict.impact.rework_cost_inr is None and "no cost was estimated" in (verdict.impact.note or "").lower()


def test_blocked_when_the_supply_does_not_match():
    verdict = assemble(record("BASE"), full_unit(voltage=380, frequency=60), full_site(), ASSUMPTIONS, None, RUN)
    assert verdict.decision is Decision.BLOCKED
    assert verdict.reasons and verdict.reasons[0].startswith("POWER_SUPPLY")


def test_blocked_wins_over_unknown():
    unit = full_unit(voltage=380, frequency=60)
    unit.fields["mca"] = verified("mca", 300).model_copy(update={"status": FieldStatus.SUSPECT, "reason": "x"})
    verdict = assemble(record("BASE"), unit, full_site(), None, None, RUN)
    assert verdict.decision is Decision.BLOCKED


def test_incomplete_when_a_required_value_is_unverified():
    unit = full_unit()
    unit.fields["mca"] = verified("mca", 300).model_copy(update={"status": FieldStatus.MISSING, "reason": "not found"})
    verdict = assemble(record("BASE"), unit, full_site(), None, None, RUN)
    assert verdict.decision is Decision.INCOMPLETE
    assert verdict.confidence.score == pytest.approx(6 / 7, abs=1e-4)
    assert verdict.confidence.verified_required_inputs == 6
    assert any("read the feeder cable" in action for action in verdict.next_actions)


def test_site_limits_that_the_approved_unit_breaks_stop_everything():
    base = record("BASE", operating_weight=verified("operating_weight", 5000))
    verdict = assemble(base, full_unit(weight=4500), full_site(), ASSUMPTIONS, None, RUN)
    assert verdict.decision is Decision.INCOMPLETE
    assert verdict.reasons[0].startswith("SITE_LIMITS_SUSPECT")
    assert "Confirm the site limits" in verdict.next_actions[0]


def test_no_site_limits_is_incomplete_not_clear():
    verdict = assemble(record("BASE"), full_unit(), SiteConstraints(), None, None, RUN)
    assert verdict.decision is Decision.INCOMPLETE
    assert verdict.reasons[0].startswith("NO_SITE_LIMITS")


def test_checks_not_needed_because_no_limit_do_not_count_against_confidence():
    results = run_checks(record("BASE"), full_unit(weight=4500), site(allowable_weight=(4000, "kg")), None)
    confidence = confidence_of(results)
    assert confidence.required_inputs == 1 and confidence.score == 1.0
    assert decide(results, [])[0] is Decision.CLASHES_FOUND


def test_every_check_is_listed():
    assert [c.id for c in CHECKS] == [
        "CAPACITY", "POWER_SUPPLY", "WEIGHT", "ACCESS_WIDTH", "ACCESS_HEIGHT", "ELECTRICAL_CABLE", "ELECTRICAL_BREAKER",
    ]


def test_baseline_conflicts_reports_the_broken_limit():
    results = run_checks(record("BASE"), full_unit(), full_site(), None)
    conflicts = baseline_conflicts(results, {"operating_weight": verified("operating_weight", 5000)})
    assert len(conflicts) == 1 and "Operating weight" in conflicts[0]


def test_impact_is_empty_without_clashes():
    results = run_checks(record("BASE"), full_unit(), full_site(), None)
    assert impact_of(results, ASSUMPTIONS, None).rework_cost_inr is None


def test_schema_round_trip():
    verdict = assemble(record("BASE"), full_unit(weight=4500), full_site(), ASSUMPTIONS, None, RUN)
    assert Verdict.model_validate_json(verdict.model_dump_json()).decision is Decision.CLASHES_FOUND
