"""Independent exact-Decimal validation of aggregate synthetic Protect v2 points.

This module never imports the planner or its model builder. Counts, tariff totals,
physical totals and policy limits are reconstructed from the immutable AWB cohort.
A PASS concerns this aggregate model only, never physical packing or clearance.
"""

from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_EVEN, Decimal

from cargopulse_contracts import (
    ProtectMetrics,
    ProtectPoint,
    ProtectScenario,
    canonical_hash,
)
from pydantic import ValidationError

MICRO = Decimal("0.000001")


@dataclass(frozen=True)
class SelectionCheck:
    metrics: ProtectMetrics | None
    findings: list[str]


def check_protect_selection(
    scenario: ProtectScenario, selected_awb_ids: list[str], offload_budget: int | None = None
) -> SelectionCheck:
    """Recompute feasibility/totals without trusting MILP variables or reported KPIs."""
    findings: list[str] = []
    selected = set(selected_awb_ids)
    known = {a.id for a in scenario.awbs}
    if len(selected) != len(selected_awb_ids):
        findings.append("DUPLICATE_SELECTED_AWB")
    if selected - known:
        findings.append("UNKNOWN_SELECTED_AWB")
    carried = [a for a in scenario.awbs if a.id in selected]
    if any(not a.eligible for a in carried):
        findings.append("INELIGIBLE_AWB_SELECTED")
    breaches = sum(a.guaranteed and a.id not in selected for a in scenario.awbs)
    if breaches:
        findings.append("GUARANTEED_AWB_OMITTED")
    if any(a.frozen_loaded and a.id not in selected for a in scenario.awbs):
        findings.append("FROZEN_LOADED_AWB_OMITTED")
    mass = scenario.fixed_tare_kg + sum(
        (a.actual_mass_kg + a.packaging_mass_kg for a in carried), Decimal(0)
    )
    volume = sum((a.volume_m3 for a in carried), Decimal(0))
    chargeable = sum(
        (max(a.actual_mass_kg + a.packaging_mass_kg,
             a.volume_m3 * scenario.volumetric_kg_per_m3) for a in carried), Decimal(0)
    )
    if mass > scenario.payload_kg:
        findings.append("PAYLOAD_MASS_EXCEEDED")
    if volume > scenario.volume_m3:
        findings.append("VOLUME_EXCEEDED")
    count = len(scenario.awbs)
    offloaded = count - len(carried)
    if offload_budget is not None and offloaded > offload_budget:
        findings.append("OFFLOAD_BUDGET_EXCEEDED")
    try:
        metrics = ProtectMetrics(
            booked_awb_count=count,
            offloaded_awb_count=offloaded,
            offload_awb_rate=(Decimal(offloaded) / count).quantize(MICRO, rounding=ROUND_HALF_EVEN)
            if count else None,
            rate_status="COMPUTED" if count else "UNDEFINED",
            carried_chargeable_kg=chargeable,
            actual_loaded_mass_kg=mass,
            volume_m3=volume,
            position_capacity=None,
            uld_count=None,
            guaranteed_service_breach_count=breaches,
            constraint_violations=findings.copy(),
        )
    except ValidationError:
        findings.append("EXACT_METRICS_OUTSIDE_CONTRACT_RANGE")
        metrics = None
    return SelectionCheck(metrics, findings)


def validate_protect_point(
    scenario: ProtectScenario, point: ProtectPoint, offload_cap: Decimal
) -> list[str]:
    """Return fixed finding codes; do not trust producer metrics or PASS/status flags.

    This checker proves selection feasibility and evidence consistency, not a MIP
    optimality theorem. Solver proof remains separately identified in solve evidence.
    """
    checked = check_protect_selection(scenario, point.selected_awb_ids, point.offload_budget)
    findings = checked.findings.copy()
    if checked.metrics is None:
        return findings
    if point.metrics != checked.metrics:
        findings.append("METRICS_DO_NOT_MATCH_SELECTION")
    count = checked.metrics.booked_awb_count
    if point.offload_budget > count:
        findings.append("OFFLOAD_BUDGET_OUTSIDE_COHORT")
    if point.objective in {"MIN_OFFLOAD", "PRIORITY_FILL"} and point.offload_budget != count:
        findings.append("OBJECTIVE_BUDGET_DOES_NOT_MATCH_COHORT")
    exact_cap_limit = int((offload_cap * count).to_integral_value(rounding=ROUND_CEILING)) - 1
    if point.objective == "MAX_CHARGEABLE_UNDER_CAP" and point.offload_budget != exact_cap_limit:
        findings.append("UNDER_CAP_BUDGET_DOES_NOT_MATCH_POLICY")
    # Rational comparison by cross multiplication, independent of rounded rate.
    compliant = count > 0 and Decimal(checked.metrics.offloaded_awb_count) < offload_cap * count
    if point.cap_compliant != compliant:
        findings.append("CAP_COMPLIANCE_DOES_NOT_MATCH_COUNTS")
    if point.objective == "MAX_CHARGEABLE_UNDER_CAP" and not compliant:
        findings.append("UNDER_CAP_POINT_VIOLATES_STRICT_CAP")
    omitted = {
        a.id: a.exclusion_reasons if not a.eligible else ["CAPACITY_OR_OBJECTIVE_TRADEOFF"]
        for a in scenario.awbs if a.id not in set(point.selected_awb_ids)
    }
    if point.omitted_reasons != omitted:
        findings.append("OMITTED_REASONS_DO_NOT_MATCH_COHORT")
    if point.constraint_findings != checked.findings:
        findings.append("CONSTRAINT_FINDINGS_DO_NOT_MATCH_SELECTION")
    if point.independent_validation != ("FAIL" if checked.findings else "PASS"):
        findings.append("VALIDATION_MARKER_DOES_NOT_MATCH_SELECTION")
    if point.solve.status not in {"OPTIMAL", "FEASIBLE"}:
        findings.append("NONFEASIBLE_SOLVE_STATUS_HAS_SELECTION")
    if point.solve.proven_optimal != (point.solve.status == "OPTIMAL"):
        findings.append("INCONSISTENT_SOLVER_PROOF_MARKER")
    if point.objective == "PRIORITY_FILL" and point.solve.proven_optimal:
        findings.append("GREEDY_BASELINE_CANNOT_CLAIM_OPTIMUM")
    expected_objective = (
        Decimal(count - checked.metrics.offloaded_awb_count)
        if point.objective == "MIN_OFFLOAD" else checked.metrics.carried_chargeable_kg
    )
    if point.solve.objective_value != expected_objective:
        findings.append("SOLVER_OBJECTIVE_DOES_NOT_MATCH_SELECTION")
    if point.solve.best_bound is not None and point.solve.best_bound + MICRO < expected_objective:
        findings.append("MAXIMISATION_BOUND_BELOW_INCUMBENT")
    if point.solve.proven_optimal and (
        point.solve.best_bound != expected_objective or point.solve.gap != Decimal(0)
    ):
        findings.append("OPTIMAL_EVIDENCE_BOUND_OR_GAP_MISMATCH")
    expected_id = "protect-" + canonical_hash({
        "model": "protect-analysis-v2",
        "scenario_hash": canonical_hash(scenario),
        "offload_cap": str(offload_cap),
        "objective": point.objective,
        "offload_budget": point.offload_budget,
        "selected_awb_ids": sorted(point.selected_awb_ids),
    })[:40]
    if point.id != expected_id:
        findings.append("POINT_ID_DOES_NOT_BIND_SELECTION_AND_INPUT")
    return list(dict.fromkeys(findings))
