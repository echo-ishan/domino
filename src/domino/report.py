"""A verdict as a person reads it in a terminal."""

from __future__ import annotations

from domino.schemas import CheckResult, CheckStatus, Decision, FieldValue, Verdict

_MARK = {
    CheckStatus.PASS: "PASS    ",
    CheckStatus.CLASH: "CLASH   ",
    CheckStatus.UNKNOWN: "UNKNOWN ",
    CheckStatus.NOT_APPLICABLE: "n/a     ",
}

_EXPLAIN = {
    Decision.CLEAR: "Every check with a site limit passed.",
    Decision.BLOCKED: "A blocking check failed. This unit cannot be used as proposed.",
    Decision.CLASHES_FOUND: "The unit can work only if someone accepts the cost and delay below.",
    Decision.INCOMPLETE: "The tool could not verify everything it needed. A person has to read the datasheet.",
}


def _inr(value: float | None) -> str:
    return "not estimated" if value is None else f"₹{value:,.0f}"


def where(field: FieldValue) -> str:
    source = field.source
    if source is None:
        return "no cell located"
    label = " / ".join(part for part in (source.row_label, source.column_label) if part)
    where = f"page {source.page}, table {source.table}, R{source.row}C{source.column}"
    return f"{where}  \"{source.cell_text}\"" + (f"  [{label}]" if label else "")


def basis(site) -> str:
    basis = site.basis
    detail = basis.source or basis.assumption_id or ""
    return f"{basis.kind}" + (f": {detail}" if detail else "")


def render_spec(title: str, verdict: Verdict, which: str) -> str:
    record = getattr(verdict, which)
    lines = [f"{title}: {record.model}   ({record.document.file})"]
    for key, field in record.fields.items():
        if field.status.value == "verified":
            if field.structured:
                lines.append(f"    {key:<18} {field.raw}   ({field.status.value})  {where(field)}")
            else:
                lines.append(f"    {key:<18} {field.value:g} {field.unit}   (from {field.raw} {field.raw_unit})  {where(field)}")
        else:
            reason = f": {field.reason}" if field.reason else ""
            lines.append(f"    {key:<18} {field.status.value}{reason}")
    return "\n".join(lines)


def render_check(result: CheckResult) -> list[str]:
    lines = [f" [{_MARK[result.status]}] {result.id:<18} {result.finding}"]
    if result.substitute is not None and result.substitute.source is not None:
        lines.append(f"             substitute: {where(result.substitute)}")
    if result.site is not None:
        lines.append(
            f"             site limit: {result.site.value:g} {result.site.unit}  ({basis(result.site)})"
        )
    if result.remediation is not None:
        item = result.remediation
        lines.append(
            f"             remediation: {item.label}: {_inr(item.cost_inr)} and {item.days:g} days "
            f"(assumption {item.id})"
        )
    return lines


def render(verdict: Verdict) -> str:
    out = [
        "Domino Substitution Checker",
        "=" * 72,
        f"Project:        {verdict.project_name or 'not named'}",
        f"Decision:       {verdict.decision.value}"
        + ("   (goes to a person)" if verdict.requires_human_review else ""),
        f"                {_EXPLAIN[verdict.decision]}",
        f"Confidence:     {verdict.confidence.score:.2f}  "
        f"({verdict.confidence.verified_required_inputs} of {verdict.confidence.required_inputs} "
        "required inputs verified)",
        "",
        render_spec("Approved unit ", verdict, "baseline"),
        render_spec("Proposed unit ", verdict, "substitute"),
        "",
        "CHECKS",
    ]
    for result in verdict.checks:
        out.extend(render_check(result))
    impact = verdict.impact
    out += [
        "",
        "IMPACT",
        f"    remediation cost:   {_inr(impact.rework_cost_inr)}",
        f"    schedule impact:    {'not estimated' if impact.schedule_days is None else f'{impact.schedule_days:g} days'}",
        f"    price difference:   {_inr(impact.price_delta_inr)}",
        f"    delay cost:         {_inr(impact.delay_cost_inr)}",
        f"    total difference:   {_inr(impact.total_delta_inr)}",
    ]
    if impact.note:
        out.append(f"    {impact.note}")
    out += ["", "NEXT ACTIONS"]
    out += [f"    - {action}" for action in verdict.next_actions] or ["    (none)"]
    out += ["", "CAVEATS"]
    out += [f"    - {note}" for note in verdict.caveats]
    run = verdict.run
    out += [
        "",
        "RUN",
        f"    model: {run.model}   calls: {run.calls}   tokens in/out: {run.input_tokens}/{run.output_tokens}   "
        f"time: {run.latency_ms / 1000:.1f} s",
        f"    {run.cost_note}",
    ]
    return "\n".join(out)
