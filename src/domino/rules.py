"""The checks. Pure functions: values and site limits in, a result out. No model calls here."""

from __future__ import annotations

from dataclasses import dataclass

from domino import units
from domino.schemas import (
    CheckResult,
    CheckStatus,
    FieldStatus,
    FieldValue,
    Limit,
    Remediation,
    SiteConstraints,
)

_TO_SPARE = "to spare"


@dataclass(frozen=True)
class CheckDef:
    id: str
    title: str
    field: str
    limit: str
    kind: str  # "blocking" or "remediable"
    direction: str  # "max": value must be <= limit. "min": value must be >= limit. "match": must be equal.
    rule: str
    action: str


CHECKS: list[CheckDef] = [
    CheckDef(
        "CAPACITY", "Cooling capacity", "capacity", "required_capacity", "blocking", "min",
        "Substitute capacity at or above the required capacity, less any tolerance the site states.",
        "Look for a unit with at least {limit} of capacity at the project's conditions.",
    ),
    CheckDef(
        "POWER_SUPPLY", "Power supply", "power_supply", "supply", "blocking", "match",
        "Unit voltage, frequency and phase equal to the site supply.",
        "Choose a unit built for the site supply, or ask an engineer about a transformer or converter.",
    ),
    CheckDef(
        "WEIGHT", "Operating weight", "operating_weight", "allowable_weight", "remediable", "max",
        "Operating weight at or below the allowable weight.",
        "Ask the structural engineer whether the support can take {value}, or plan additional support.",
    ),
    CheckDef(
        "ACCESS_WIDTH", "Width on the route", "width", "clear_width", "remediable", "max",
        "Unit width at or below the clear width on the route.",
        "Walk the delivery route with the site team, or plan a wider opening.",
    ),
    CheckDef(
        "ACCESS_HEIGHT", "Height on the route", "height", "clear_height", "remediable", "max",
        "Unit height at or below the clear height on the route.",
        "Walk the delivery route with the site team, or plan a taller opening.",
    ),
    CheckDef(
        "ELECTRICAL_CABLE", "Feeder cable", "mca", "cable_ampacity", "remediable", "max",
        "MCA (minimum circuit ampacity) at or below the feeder cable's ampacity.",
        "Have the electrician confirm the feeder, or plan a cable upgrade.",
    ),
    CheckDef(
        "ELECTRICAL_BREAKER", "Breaker protection", "mop", "breaker_rating", "remediable", "min",
        "Existing breaker rating at or below the unit's MOP (maximum overcurrent protection).",
        "Replace the breaker with one rated at or below the unit's MOP, or confirm with the electrician.",
    ),
]

CHECK_BY_ID = {check.id: check for check in CHECKS}


def limit_of(site: SiteConstraints, name: str) -> Limit | None:
    return getattr(site, name, None)


def _result(check: CheckDef, status: CheckStatus, finding: str, **extra: object) -> CheckResult:
    return CheckResult(
        id=check.id,
        title=check.title,
        kind=check.kind,  # type: ignore[arg-type]
        status=status,
        rule=check.rule,
        finding=finding,
        **extra,  # type: ignore[arg-type]
    )


def _clashes_with_limit(value: float, limit_value: float, direction: str) -> bool:
    if direction == "max":
        return value > limit_value
    return value < limit_value


def evaluate(
    check: CheckDef,
    substitute: FieldValue | None,
    site: SiteConstraints,
    baseline: FieldValue | None = None,
    remediation: Remediation | None = None,
) -> CheckResult:
    """Run one check. Only a verified substitute value can produce PASS or CLASH."""
    if check.id == "POWER_SUPPLY":
        return _evaluate_supply(check, substitute, site, baseline)
    limit = limit_of(site, check.limit)
    if limit is None:
        return _result(
            check, CheckStatus.NOT_APPLICABLE,
            "No site limit was supplied, so this was not checked.", substitute=substitute, baseline=baseline,
        )
    if substitute is None:
        return _result(
            check, CheckStatus.UNKNOWN, "No value was extracted for the substitute, so this was not checked.",
            site=limit, baseline=baseline,
        )
    if substitute.status is not FieldStatus.VERIFIED or substitute.value is None:
        return _result(
            check, CheckStatus.UNKNOWN,
            f"The substitute's value is {substitute.status.value}"
            + (f" ({substitute.reason})" if substitute.reason else "")
            + ", so a person has to read it.",
            site=limit, substitute=substitute, baseline=baseline,
        )
    try:
        limit_value, limit_unit = units.to_si(limit.value, limit.unit, substitute.quantity)
    except ValueError:
        return _result(
            check, CheckStatus.UNKNOWN,
            f"The site limit is in '{limit.unit}', which is not a {substitute.quantity} unit.",
            site=limit, substitute=substitute, baseline=baseline,
        )
    value = substitute.value
    tolerance = 0.0
    if check.id == "CAPACITY":
        tolerance = limit_value * site.capacity_tolerance_pct / 100.0
    ok = not _clashes_with_limit(value, limit_value - tolerance, check.direction)
    margin = (limit_value - value) if check.direction == "max" else (value - limit_value)
    stated = units.fmt(limit.value, limit.unit)
    shown = units.fmt(value, substitute.unit)
    if ok:
        finding = f"{check.title} {shown} is within the site limit of {stated} ({units.fmt(margin, limit_unit)} {_TO_SPARE})."
        status = CheckStatus.PASS
    else:
        finding = (
            f"{check.title} {shown} exceeds the site limit of {stated} by {units.fmt(abs(margin), limit_unit)}."
            if check.direction == "max"
            else f"{check.title} {shown} falls short of the site requirement of {stated} by {units.fmt(abs(margin), limit_unit)}."
        )
        status = CheckStatus.CLASH
    action = check.action.format(limit=stated, value=shown) if status is CheckStatus.CLASH else None
    return _result(
        check, status, finding, rule_ok=ok, substitute=substitute, site=limit, baseline=baseline,
        margin=round(margin, 3), margin_unit=limit_unit,
        remediation=remediation if status is CheckStatus.CLASH else None, next_action=action,
    )


def _evaluate_supply(
    check: CheckDef, substitute: FieldValue | None, site: SiteConstraints, baseline: FieldValue | None
) -> CheckResult:
    parts = [site.supply_voltage, site.supply_frequency, site.supply_phase]
    if any(part is None for part in parts):
        return _result(
            check, CheckStatus.NOT_APPLICABLE,
            "The site supply was not given in full, so this was not checked.",
            substitute=substitute, baseline=baseline,
        )
    wanted = {
        "voltage": site.supply_voltage.value if site.supply_voltage else None,
        "frequency": site.supply_frequency.value if site.supply_frequency else None,
        "phase": site.supply_phase.value if site.supply_phase else None,
    }
    if substitute is None or substitute.status is not FieldStatus.VERIFIED or not substitute.structured:
        reason = substitute.reason if substitute and substitute.reason else "not found in the datasheet"
        return _result(
            check, CheckStatus.UNKNOWN,
            f"The substitute's power supply could not be verified ({reason}), so a person has to read it.",
            substitute=substitute, baseline=baseline,
        )
    wrong = [name for name, value in wanted.items() if value is not None and substitute.structured.get(name) != value]
    site_code = f"{wanted['voltage']:g}/{wanted['frequency']:g}/{wanted['phase']:g}"  # type: ignore[union-attr]
    unit_code = substitute.structured.get("code", "") if False else substitute.raw or ""
    if wrong:
        finding = (
            f"Power supply {unit_code} does not match the site supply {site_code} "
            f"(differs in {', '.join(wrong)})."
        )
        return _result(
            check, CheckStatus.CLASH, finding, rule_ok=False, substitute=substitute, baseline=baseline,
            next_action=check.action,
        )
    finding = f"Power supply {unit_code} matches the site supply {site_code}."
    return _result(check, CheckStatus.PASS, finding, rule_ok=True, substitute=substitute, baseline=baseline)


def baseline_conflicts(checks: list[CheckResult], baseline_values: dict[str, FieldValue]) -> list[str]:
    """The approved unit must satisfy every site limit. If it does not, the limits or the data are suspect."""
    conflicts = []
    for check in CHECKS:
        result = next((item for item in checks if item.id == check.id), None)
        if result is None or result.site is None or check.direction == "match":
            continue
        field = baseline_values.get(check.field)
        if field is None or field.status is not FieldStatus.VERIFIED or field.value is None:
            continue
        assert result.site is not None
        try:
            limit_value, limit_unit = units.to_si(result.site.value, result.site.unit, field.quantity)
        except ValueError:
            continue
        if _clashes_with_limit(field.value, limit_value, check.direction):
            conflicts.append(
                f"{check.title}: the approved unit's {units.fmt(field.value, field.unit)} "
                f"{'exceeds' if check.direction == 'max' else 'falls short of'} the site limit of "
                f"{units.fmt(result.site.value, result.site.unit)}."
            )
    return conflicts
