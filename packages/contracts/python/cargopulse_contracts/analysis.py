"""Additive v2 synthetic analysis contracts; legacy plans remain unchanged."""

from datetime import datetime
from decimal import ROUND_CEILING, Decimal
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from .models import (
    Contract,
    Digest,
    Identifier,
    Nonnegative,
    Number,
    Positive,
    ScenarioSnapshot,
    SolutionPlan,
)

Profile = Literal[
    "BALANCED_FEASIBLE", "CAPACITY_PRESSURE", "CONNECTION_SHOCK",
    "DG_COLD_CHAIN_RESTRICTED", "MISSING_EVIDENCE", "ADVERSARIAL_EDGE_CASES",
]
Milestone = Literal["PROPOSED_FIRST_DEPARTURE", "PROPOSED_LAST_ARRIVAL"]
Cohort = Literal["ALL_AFFECTED_ULD", "INITIAL_ELIGIBLE_ULD"]


def strict_offload_limit(count: int, cap: Decimal) -> int:
    """Exact integer interpretation of offloaded / booked < cap; empty is undefined."""
    return int((cap * count).to_integral_value(rounding=ROUND_CEILING)) - 1


class ProtectAwb(Contract):
    id: Identifier
    actual_mass_kg: Nonnegative
    packaging_mass_kg: Nonnegative = Decimal(0)
    volume_m3: Nonnegative
    service_priority: int = Field(default=1, ge=0, le=100)
    guaranteed: bool = False
    frozen_loaded: bool = False
    previous_loaded: bool = False
    eligible: bool = True
    exclusion_reasons: list[Identifier] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def explain_exclusion(self):
        if not self.eligible and not self.exclusion_reasons:
            raise ValueError("Excluded AWBs require explicit reasons")
        return self


class ProtectScenario(Contract):
    schema_version: Literal["protect-analysis-v2"] = "protect-analysis-v2"
    profile: Profile = "BALANCED_FEASIBLE"
    seed: int = Field(default=109, ge=0, le=1_000_000)
    generator_version: str = Field(default="protect-profiles-v2", max_length=100)
    awbs: list[ProtectAwb] = Field(max_length=1200)
    payload_kg: Nonnegative
    volume_m3: Nonnegative
    fixed_tare_kg: Nonnegative = Decimal(0)
    volumetric_kg_per_m3: Positive = Decimal(167)
    tariff_version: Identifier = "synthetic-tariff-167-v1"
    policy_version: Identifier = "synthetic-protect-policy-v2"
    scope: Literal["AGGREGATE_SYNTHETIC_ONLY"] = "AGGREGATE_SYNTHETIC_ONLY"
    split_rule: Literal["FULL_AWB_ONLY"] = "FULL_AWB_ONLY"
    assumptions: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def unique_awbs(self):
        if len({a.id for a in self.awbs}) != len(self.awbs):
            raise ValueError("Distinct AWB identifiers required")
        return self


class ProtectAnalysisRequest(Contract):
    kind: Literal["PROTECT"] = "PROTECT"
    scenario: ProtectScenario
    offload_cap: Number = Field(default=Decimal("0.05"), gt=0, le=1)
    max_points: int = Field(default=12, ge=2, le=24)
    max_solver_seconds: int = Field(default=30, ge=1, le=60)


class RecoverAnalysisRequest(Contract):
    kind: Literal["RECOVER"] = "RECOVER"
    scenario_id: UUID
    milestone: Milestone = "PROPOSED_LAST_ARRIVAL"
    denominator_scope: Cohort = "ALL_AFFECTED_ULD"
    deadlines_hours: list[Nonnegative] = Field(
        default_factory=lambda: [Decimal(x) for x in (0, 2, 4, 6, 8, 12, 16, 20, 24, 36, 48)],
        min_length=1, max_length=24,
    )
    horizon_hours: Positive = Field(default=Decimal(48), le=168)
    max_solver_seconds: int = Field(default=30, ge=1, le=60)

    @model_validator(mode="after")
    def bounded_deadlines(self):
        if any(d > self.horizon_hours for d in self.deadlines_hours):
            raise ValueError("Deadlines must be within the declared horizon")
        if len(set(self.deadlines_hours)) != len(self.deadlines_hours):
            raise ValueError("Deadlines must be unique")
        return self


class AnalysisSolveEvidence(Contract):
    status: Literal["OPTIMAL", "FEASIBLE", "INFEASIBLE", "TIME_LIMIT_NO_FEASIBLE", "ERROR"]
    proven_optimal: bool
    objective_value: Number | None = None
    best_bound: Number | None = None
    gap: Nonnegative | None = None
    wall_time_ms: Nonnegative
    solver_version: str
    reason: str
    scope: str


class ProtectMetrics(Contract):
    booked_awb_count: int = Field(ge=0)
    offloaded_awb_count: int = Field(ge=0)
    offload_awb_rate: Nonnegative | None
    rate_status: Literal["COMPUTED", "UNDEFINED"]
    carried_chargeable_kg: Nonnegative
    actual_loaded_mass_kg: Nonnegative
    volume_m3: Nonnegative
    position_capacity: int | None = None
    uld_count: int | None = None
    guaranteed_service_breach_count: int = Field(ge=0)
    constraint_violations: list[str]


class ProtectPoint(Contract):
    id: Identifier
    objective: Literal["MIN_OFFLOAD", "MAX_CHARGEABLE_UNDER_CAP", "FRONTIER", "PRIORITY_FILL"]
    offload_budget: int = Field(ge=0)
    selected_awb_ids: list[Identifier]
    omitted_reasons: dict[str, list[str]]
    metrics: ProtectMetrics
    cap_compliant: bool
    independent_validation: Literal["PASS", "FAIL"]
    constraint_findings: list[str]
    solve: AnalysisSolveEvidence


class ProtectAnalysisResult(Contract):
    kind: Literal["PROTECT"] = "PROTECT"
    scenario_hash: Digest
    policy_hash: Digest
    solver_version: str
    generator_version: str
    status: Literal["COMPLETED", "CAP_INFEASIBLE", "INFEASIBLE", "PARTIAL", "UNDEFINED"]
    minimum_possible_offloaded: int | None
    minimum_offload_proven: bool
    minimum_point_id: Identifier | None
    under_cap_point_id: Identifier | None
    frontier_point_ids: list[Identifier]
    baseline: ProtectPoint | None
    points: list[ProtectPoint]
    scenario: ProtectScenario
    offload_cap: Number
    frontier_scope: str
    limitations: list[str]


class CoverageCount(Contract):
    numerator: int = Field(ge=0)
    denominator: int = Field(ge=0)
    rate: Nonnegative | None
    status: Literal["PROPOSED", "UNDEFINED"]


class RecoverDeadlinePoint(Contract):
    id: Identifier
    deadline_hours: Nonnegative
    deadline_at: datetime
    all_affected: CoverageCount
    initially_eligible: CoverageCount
    selected_cohort: CoverageCount
    full_coverage: bool
    independent_validation: Literal["PASS", "FAIL", "NOT_AVAILABLE"]
    pruned_paths: int = Field(ge=0)
    solve: AnalysisSolveEvidence
    plan: SolutionPlan | None
    remaining_reasons: dict[str, list[str]]


class CumulativeCoveragePoint(Contract):
    deadline_hours: Nonnegative
    numerator: int = Field(ge=0)
    denominator: int = Field(ge=0)


class RecoverAnalysisResult(Contract):
    kind: Literal["RECOVER"] = "RECOVER"
    scenario_hash: Digest
    policy_hash: Digest
    generator_version: str
    solver_version: str
    milestone: Milestone
    denominator_scope: Cohort
    cohort_ids: list[Identifier]
    initially_eligible_ids: list[Identifier]
    status: Literal["COMPLETED", "NOT_FEASIBLE_WITHIN_HORIZON", "PARTIAL", "BLOCKED", "UNDEFINED"]
    earliest_complete_hours: Nonnegative | None
    earliest_complete_proven: bool
    previous_event_hours: Nonnegative | None
    previous_event_point_id: Identifier | None
    earliest_point_id: Identifier | None
    fixed_plan_point_id: Identifier | None
    fixed_plan_curve: list[CumulativeCoveragePoint]
    points: list[RecoverDeadlinePoint]
    baseline_plan: SolutionPlan | None
    event_count: int = Field(ge=0)
    candidate_count: int = Field(ge=0)
    pruned_paths: int = Field(ge=0)
    limitations: list[str]


class AnalysisRecord(Contract):
    id: UUID
    kind: Literal["PROTECT", "RECOVER"]
    status: Literal["QUEUED", "RUNNING", "COMPLETED", "FAILED", "CANCELLED"]
    progress: int = Field(ge=0, le=100)
    request_hash: Digest
    scenario_hash: Digest
    policy_hash: Digest
    requested_by: str
    created_at: datetime
    finished_at: datetime | None
    error_code: str | None
    request: ProtectAnalysisRequest | RecoverAnalysisRequest
    result: ProtectAnalysisResult | RecoverAnalysisResult | None
    evidence_tier: Literal["TEAM_SYNTHETIC_UNVERIFIED"] = "TEAM_SYNTHETIC_UNVERIFIED"
    has_external_write_permission: Literal[False] = False


class AnalysisSummary(Contract):
    id: UUID
    kind: Literal["PROTECT", "RECOVER"]
    status: Literal["QUEUED", "RUNNING", "COMPLETED", "FAILED", "CANCELLED"]
    progress: int = Field(ge=0, le=100)
    request_hash: Digest
    scenario_hash: Digest
    policy_hash: Digest
    requested_by: str
    created_at: datetime
    finished_at: datetime | None
    error_code: str | None


class AnalysisExportRecord(AnalysisRecord):
    input_snapshot: ScenarioSnapshot | None


class AnalysisPage(Contract):
    items: list[AnalysisSummary]
