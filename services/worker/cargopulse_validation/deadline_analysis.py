"""Independently reconstruct v2 time/count metrics from original flight events.

This checker does not import the deadline optimizer. The existing independent
route/resource checker remains the authority for each underlying movement plan.
"""

from datetime import timedelta
from decimal import Decimal

from . import validate_solution_independently
from .metrics import eligible_units


def validate_deadline_analysis(snapshot, request, result, decision_time):
    findings = []
    all_ids = {u.id for u in snapshot.cargo_units}
    eligible = eligible_units(snapshot)
    cohort = all_ids if request.denominator_scope == "ALL_AFFECTED_ULD" else eligible
    if set(result.cohort_ids) != cohort or set(result.initially_eligible_ids) != eligible:
        findings.append("FIXED_COHORT_MISMATCH")
    if result.milestone != request.milestone or result.denominator_scope != request.denominator_scope:
        findings.append("REQUEST_SEMANTICS_MISMATCH")
    flights = {f.id: f for f in snapshot.flights}
    points = {p.id: p for p in result.points}
    if len(points) != len(result.points):
        findings.append("DUPLICATE_POINT_ID")

    def completed(assignment):
        return (flights[assignment.legs[0].flight_id].departure_at
                if request.milestone == "PROPOSED_FIRST_DEPARTURE"
                else flights[assignment.legs[-1].flight_id].arrival_at)

    for point in result.points:
        horizon = snapshot.as_of + timedelta(microseconds=int(request.horizon_hours * 3_600_000_000))
        if not snapshot.as_of <= point.deadline_at <= horizon:
            findings.append("DEADLINE_OUTSIDE_HORIZON")
        exact_seconds = Decimal(str((point.deadline_at - snapshot.as_of).total_seconds()))
        if not Decimal(0) <= point.deadline_hours * 3600 - exact_seconds < Decimal("0.003601"):
            findings.append("DISPLAY_DEADLINE_MISMATCH")
        if point.plan is None:
            if (point.full_coverage or point.independent_validation != "NOT_AVAILABLE" or
                    any(c.rate is not None or c.status != "UNDEFINED" for c in (
                        point.all_affected, point.initially_eligible, point.selected_cohort))):
                findings.append("UNKNOWN_POINT_CLAIMS_COVERAGE")
            continue
        check = validate_solution_independently(snapshot, point.plan, decision_time=decision_time)
        if check.status != "PASS" or point.independent_validation != "PASS":
            findings.append("PLAN_INDEPENDENT_VALIDATION_FAILED")
        try:
            covered = {a.cargo_unit_id for a in point.plan.assignments if completed(a) <= point.deadline_at}
        except KeyError:
            findings.append("UNKNOWN_FLIGHT")
            continue
        for actual, ids in ((point.all_affected, all_ids), (point.initially_eligible, eligible),
                            (point.selected_cohort, cohort)):
            n, d = len(covered & ids), len(ids)
            if actual.numerator != n or actual.denominator != d:
                findings.append("COVERAGE_COUNTS_MISMATCH")
            if d:
                if (actual.rate is None or abs(actual.rate - Decimal(n) / d) > Decimal("0.000001")
                        or actual.status != "PROPOSED"):
                    findings.append("COVERAGE_RATE_MISMATCH")
            elif actual.rate is not None or actual.status != "UNDEFINED":
                findings.append("EMPTY_COHORT_NOT_UNDEFINED")
        full = bool(cohort) and covered >= cohort
        if point.full_coverage != full:
            findings.append("FULL_COVERAGE_MISMATCH")
        if set(point.remaining_reasons) != cohort - covered:
            findings.append("REMAINING_COHORT_MISMATCH")
        if point.pruned_paths and (point.solve.proven_optimal or point.solve.status == "OPTIMAL"):
            findings.append("PRUNED_GLOBAL_OPTIMALITY_CLAIM")

    fixed = points.get(result.fixed_plan_point_id)
    if result.fixed_plan_curve and (fixed is None or fixed.plan is None):
        findings.append("FIXED_PLAN_REFERENCE_MISSING")
    elif fixed is not None and fixed.plan is not None:
        for item in result.fixed_plan_curve:
            deadline = snapshot.as_of + timedelta(microseconds=int(item.deadline_hours * 3_600_000_000))
            count = sum(a.cargo_unit_id in cohort and completed(a) <= deadline for a in fixed.plan.assignments)
            if item.numerator != count or item.denominator != len(cohort):
                findings.append("FIXED_PLAN_CURVE_MISMATCH")
    if result.earliest_complete_proven:
        first, previous = points.get(result.earliest_point_id), points.get(result.previous_event_point_id)
        if (result.pruned_paths or first is None or not first.full_coverage or
                first.independent_validation != "PASS"):
            findings.append("EARLIEST_PROOF_INVALID")
        if first is not None and first.deadline_at > snapshot.as_of:
            if (previous is None or previous.deadline_at >= first.deadline_at or previous.full_coverage
                    or previous.plan is None or previous.independent_validation != "PASS"
                    or previous.solve.best_bound != Decimal(previous.selected_cohort.numerator)
                    or previous.selected_cohort.numerator >= len(cohort)):
                findings.append("PREVIOUS_EVENT_PROOF_MISSING")
    return sorted(set(findings))
