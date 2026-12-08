"""Data contracts.

Every input and output of the tool is one of these models. They are also the "shared data formats" the
hackathon brief asks for: a future specialist (spec compliance, bid leveling) can consume a SpecRecord or a
Verdict unchanged.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class FieldStatus(str, Enum):
    """How much a field value can be trusted.

    Only ``VERIFIED`` values take part in a decision.
    """

    VERIFIED = "verified"
    SUSPECT = "suspect"
    DISPUTED = "disputed"
    MISSING = "missing"


class DocumentInfo(BaseModel):
    file: str
    sha256: str
    pages: int | None = None


class SourceRef(BaseModel):
    """Where a value came from, down to the cell."""

    page: int
    table: int
    row: int
    column: int
    row_label: str | None = None
    column_label: str | None = None
    table_caption: str | None = None
    cell_text: str | None = None


class FieldValue(BaseModel):
    field: str
    quantity: str
    value: float | None = None
    unit: str | None = None
    raw: str | None = None
    raw_unit: str | None = None
    structured: dict[str, float] | None = None
    status: FieldStatus = FieldStatus.MISSING
    reason: str | None = None
    source: SourceRef | None = None


class Supply(BaseModel):
    voltage: float
    frequency: float
    phase: float
    code: str


class CallLog(BaseModel):
    model: str | None = None
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0


class SpecRecord(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    manufacturer: str | None = None
    model: str
    document: DocumentInfo
    fields: dict[str, FieldValue] = Field(default_factory=dict)
    supply: Supply | None = None
    extraction: CallLog = Field(default_factory=CallLog)
    notes: list[str] = Field(default_factory=list)


# --- site limits and assumptions ---------------------------------------------------------------


class Basis(BaseModel):
    """Why a number is what it is. Every site limit and cost carries one."""

    kind: Literal["document", "user", "assumption"]
    source: str | None = None
    assumption_id: str | None = None


class Limit(BaseModel):
    value: float
    unit: str
    basis: Basis


class SiteConstraints(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    project_name: str | None = None
    required_capacity: Limit | None = None  # kW
    supply_voltage: Limit | None = None  # V
    supply_frequency: Limit | None = None  # Hz
    supply_phase: Limit | None = None
    allowable_weight: Limit | None = None  # kg
    clear_width: Limit | None = None  # mm
    clear_height: Limit | None = None  # mm
    cable_ampacity: Limit | None = None  # A
    breaker_rating: Limit | None = None  # A
    capacity_tolerance_pct: float = Field(default=0.0, ge=0.0, le=50.0)


class Remediation(BaseModel):
    id: str
    label: str
    check: str
    cost_inr: float
    days: float
    basis: Basis


class Prices(BaseModel):
    currency: str = "INR"
    baseline: float | None = None
    substitute: float | None = None
    basis: Basis | None = None


class Assumptions(BaseModel):
    """Costs and durations that no datasheet contains. Labelled, never defaults."""

    delay_cost_per_day_inr: float | None = None
    delay_cost_basis: Basis | None = None
    items: list[Remediation] = Field(default_factory=list)


# --- verdict -----------------------------------------------------------------------------------


class CheckStatus(str, Enum):
    PASS = "PASS"
    CLASH = "CLASH"
    UNKNOWN = "UNKNOWN"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class CheckResult(BaseModel):
    id: str
    title: str
    kind: Literal["blocking", "remediable"]
    status: CheckStatus
    rule: str
    rule_ok: bool | None = None
    substitute: FieldValue | None = None
    baseline: FieldValue | None = None
    site: Limit | None = None
    margin: float | None = None
    margin_unit: str | None = None
    finding: str
    reason: str | None = None
    remediation: Remediation | None = None
    next_action: str | None = None


class Decision(str, Enum):
    CLEAR = "CLEAR"
    BLOCKED = "BLOCKED"
    CLASHES_FOUND = "CLASHES_FOUND"
    INCOMPLETE = "INCOMPLETE"


class Confidence(BaseModel):
    score: float
    verified_required_inputs: int
    required_inputs: int
    definition: str = (
        "verified required inputs divided by required inputs; only verified values take part in a decision"
    )


class Impact(BaseModel):
    rework_cost_inr: float | None = None
    schedule_days: float | None = None
    price_delta_inr: float | None = None
    delay_cost_inr: float | None = None
    total_delta_inr: float | None = None
    assumption_ids: list[str] = Field(default_factory=list)
    note: str | None = None


class RunInfo(CallLog):
    provider: str = "google-gemini"
    timestamp: str
    cost_note: str


class Verdict(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    tool: str = "domino_substitution_checker"
    decision: Decision
    requires_human_review: bool
    reasons: list[str] = Field(default_factory=list)
    caveats: list[str] = Field(default_factory=list)
    confidence: Confidence
    project_name: str | None = None
    baseline: SpecRecord
    substitute: SpecRecord
    checks: list[CheckResult]
    impact: Impact = Field(default_factory=Impact)
    next_actions: list[str] = Field(default_factory=list)
    run: RunInfo


def to_jsonable(model: BaseModel) -> dict[str, Any]:
    """A plain-dict form safe for JSON, used by the MCP server and the CLI."""
    return model.model_dump(mode="json")
