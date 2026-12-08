"""Assemble a verdict from the checks: decision, confidence, impact and next actions."""

from __future__ import annotations

from domino.rules import CHECKS, baseline_conflicts, evaluate
from domino.schemas import (
    Assumptions,
    CheckResult,
    CheckStatus,
    Confidence,
    Decision,
    FieldStatus,
    Impact,
    Prices,
    Remediation,
    RunInfo,
    SiteConstraints,
    SpecRecord,
    Verdict,
)

CAVEATS: list[str] = [
    "Capacities are the nominal values stated in each catalogue. Rating conditions were not compared.",
    "Access covers unit width and height only. Corner-turning, lifting and route length are not checked.",
    "Costs and durations come from the assumptions file supplied with the run. None is read from a datasheet.",
    "This quantifies a substitution. It does not approve a purchase.",
]

_FIELD_LABELS = {check.id: check.title.lower() for check in CHECKS}


def _remediation_for(check_id: str, assumptions: Assumptions | None) -> Remediation | None:
    if assumptions is None:
        return None
    return next((item for item in assumptions.items if item.check == check_id), None)


def run_checks(
    baseline: SpecRecord,
    substitute: SpecRecord,
    site: SiteConstraints,
    assumptions: Assumptions | None,
) -> list[CheckResult]:
    return [
        evaluate(
            check,
            substitute.fields.get(check.field),
            site,
            baseline.fields.get(check.field),
            _remediation_for(check.id, assumptions),
        )
        for check in CHECKS
    ]


def confidence_of(results: list[CheckResult]) -> Confidence:
    """Verified required inputs divided by required inputs. A check counts as required when a site limit exists."""
    required = verified = 0
    for result in results:
        if result.status is CheckStatus.NOT_APPLICABLE:
            continue
        required += 1
        if result.substitute is not None and result.substitute.status is FieldStatus.VERIFIED:
            verified += 1
    score = verified / required if required else 0.0
    return Confidence(score=round(score, 4), verified_required_inputs=verified, required_inputs=required)


def decide(
    results: list[CheckResult], conflicts: list[str]
) -> tuple[Decision, list[str], bool]:
    """Precedence: site limits suspect, then blocked, then incomplete, then clashes, then clear."""
    if conflicts:
        return Decision.INCOMPLETE, [f"SITE_LIMITS_SUSPECT: {text}" for text in conflicts], True
    if not any(result.status is not CheckStatus.NOT_APPLICABLE for result in results):
        return Decision.INCOMPLETE, ["NO_SITE_LIMITS: no site limits were supplied, so nothing was checked."], True
    blocking = [r for r in results if r.kind == "blocking" and r.status is CheckStatus.CLASH]
    if blocking:
        return Decision.BLOCKED, [f"{r.id}: {r.finding}" for r in blocking], True
    unknown = [r for r in results if r.status is CheckStatus.UNKNOWN]
    if unknown:
        return Decision.INCOMPLETE, [f"{r.id}: {r.finding}" for r in unknown], True
    clashes = [r for r in results if r.status is CheckStatus.CLASH]
    if clashes:
        return Decision.CLASHES_FOUND, [f"{r.id}: {r.finding}" for r in clashes], True
    return Decision.CLEAR, [], False


def impact_of(
    results: list[CheckResult], assumptions: Assumptions | None, prices: Prices | None
) -> Impact:
    used = [r.remediation for r in results if r.status is CheckStatus.CLASH and r.remediation is not None]
    unpriced = [r for r in results if r.status is CheckStatus.CLASH and r.remediation is None]
    rework = sum(item.cost_inr for item in used) if used else None
    days = max(item.days for item in used) if used else None
    price_delta = None
    if prices is not None and prices.baseline is not None and prices.substitute is not None:
        price_delta = prices.substitute - prices.baseline
    delay_cost = None
    if days is not None and assumptions is not None and assumptions.delay_cost_per_day_inr is not None:
        delay_cost = days * assumptions.delay_cost_per_day_inr
    parts = [part for part in (rework, price_delta, delay_cost) if part is not None]
    notes = []
    if days is not None:
        notes.append("Schedule impact is the longest single remediation, assuming the trades work in parallel.")
    if unpriced:
        names = ", ".join(r.id for r in unpriced)
        notes.append(f"No cost was estimated for {names}: the assumptions file has no entry for them.")
    if price_delta is not None:
        notes.append("Price difference is the substitute price minus the approved unit's price, as supplied.")
    if not notes:
        notes.append("No remediation is needed, so no cost was estimated.")
    return Impact(
        rework_cost_inr=rework,
        schedule_days=days,
        price_delta_inr=price_delta,
        delay_cost_inr=delay_cost,
        total_delta_inr=sum(parts) if parts else None,
        assumption_ids=sorted({item.id for item in used}),
        note=" ".join(notes),
    )


def actions_for(decision: Decision, results: list[CheckResult], substitute: SpecRecord) -> list[str]:
    actions = []
    for result in results:
        if result.status is CheckStatus.CLASH and result.next_action:
            actions.append(result.next_action)
        if result.status is CheckStatus.UNKNOWN:
            page = result.substitute.source.page if result.substitute and result.substitute.source else None
            where = f"page {page} of " if page else ""
            actions.append(
                f"Have an engineer read the {result.title.lower()} from {where}{substitute.document.file} "
                f"for model {substitute.model}, or ask the vendor."
            )
    if decision is Decision.CLEAR:
        actions.append("The substitute meets every stated site limit. Normal procurement approval still applies.")
    return actions


def assemble(
    baseline: SpecRecord,
    substitute: SpecRecord,
    site: SiteConstraints,
    assumptions: Assumptions | None,
    prices: Prices | None,
    run: RunInfo,
) -> Verdict:
    results = run_checks(baseline, substitute, site, assumptions)
    conflicts = baseline_conflicts(results, baseline.fields)
    decision, reasons, human = decide(results, conflicts)
    actions = actions_for(decision, results, substitute)
    if conflicts:
        actions.insert(0, "Confirm the site limits, or the approved unit's data, with the engineer.")
    return Verdict(
        decision=decision,
        requires_human_review=human,
        reasons=reasons,
        caveats=CAVEATS,
        confidence=confidence_of(results),
        project_name=site.project_name,
        baseline=baseline,
        substitute=substitute,
        checks=results,
        impact=impact_of(results, assumptions, prices),
        next_actions=actions,
        run=run,
    )
