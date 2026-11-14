"""Additive, budgeted Recover count/deadline analysis using the original hard model.

All units remain in the MILP, including hard obligations outside the selected
cohort. A deadline changes which path variables earn coverage, not route safety
or resource constraints. No held-evidence replay is used here. The enclosing
analysis worker supplies a process deadline for non-cooperative Python preparation
and validation; this module shares one monotonic solver budget across all points.
"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import ROUND_CEILING, ROUND_HALF_EVEN, Decimal
from time import monotonic

import highspy
from cargopulse_contracts import (
    Assignment,
    ScenarioSnapshot,
    SolutionPlan,
    SolverStatus,
    SolverTelemetry,
    Unassigned,
    canonical_hash,
)
from cargopulse_contracts.analysis import (
    AnalysisSolveEvidence,
    CoverageCount,
    CumulativeCoveragePoint,
    RecoverAnalysisRequest,
    RecoverAnalysisResult,
    RecoverDeadlinePoint,
)
from cargopulse_validation import validate_solution_independently
from cargopulse_validation.metrics import eligible_units

from .candidates import MICRO, build_feasible_paths, decision
from .solver import (
    _metrics,
    _validation_placeholder,
    build_milp,
    capacities,
    path_cost,
    resources,
    total_secondary_cost,
)

MODEL_VERSION = "recover-deadline-count-v2"
SCOPE = (
    "SYNTHETIC_CONSERVATIVE_ENVELOPE; exact covered-ULD count first, then "
    "weighted lateness + handling + churn + published unassigned penalties; "
    "current evidence at fixed decision time; proposed movements only"
)


def _checked(status, operation):
    """A rejected or warning-bearing model mutation is never accepted silently."""
    if status != highspy.HighsStatus.kOk:
        raise ValueError(f"HIGHS_SDK_REJECTED_{operation}: {status}")


def _run_checked(highs, operation):
    """Separate a model rejection from a limit-stopped run with usable evidence.

    HiGHS v1.15.1 Highs.cpp:4614-4665 explicitly maps time/iteration/solution
    limits and interrupts to kWarning, with a primal solution possibly available:
    https://github.com/ERGO-Code/HiGHS/blob/v1.15.1/highs/lp_data/Highs.cpp#L4614-L4665
    A warning never proves optimality. Its incumbent still needs binary checks,
    independent physical validation, and any stage-one count equality below.
    """
    status = highs.run()
    termination = highs.getModelStatus()
    warning_terminations = {
        highspy.HighsModelStatus.kOptimal,
        highspy.HighsModelStatus.kTimeLimit,
        highspy.HighsModelStatus.kIterationLimit,
        highspy.HighsModelStatus.kSolutionLimit,
        highspy.HighsModelStatus.kInterrupt,
        highspy.HighsModelStatus.kHighsInterrupt,
        highspy.HighsModelStatus.kObjectiveBound,
        highspy.HighsModelStatus.kObjectiveTarget,
    }
    if status not in {highspy.HighsStatus.kOk, highspy.HighsStatus.kWarning} or (
        status == highspy.HighsStatus.kWarning and termination not in warning_terminations
    ):
        raise ValueError(f"HIGHS_SDK_REJECTED_{operation}: {status}; {termination}")
    return status, termination


def _hours(at: datetime, origin: datetime) -> Decimal:
    span = at - origin
    microseconds = ((span.days * 86400 + span.seconds) * 1_000_000 + span.microseconds)
    return Decimal(microseconds) / Decimal(3_600_000_000)


def _at(origin: datetime, hours: Decimal) -> datetime:
    return origin + timedelta(microseconds=int(hours * Decimal(3_600_000_000)))


def _coverage(numerator: int, denominator: int, known: bool = True) -> CoverageCount:
    return CoverageCount(
        numerator=numerator, denominator=denominator,
        rate=(Decimal(numerator) / denominator).quantize(MICRO, rounding=ROUND_HALF_EVEN)
             if denominator and known else None,
        status="PROPOSED" if denominator and known else "UNDEFINED",
    )


def _remaining(snapshot, candidates, selected, cohort, by_deadline, proven_count):
    selected_ids = {p.cargo_unit_id for p in selected}
    covered = {p.cargo_unit_id for p in selected if p.id in by_deadline}
    options = defaultdict(list)
    exclusions = defaultdict(set)
    for path in candidates.paths:
        options[path.cargo_unit_id].append(path)
    for exclusion in candidates.excluded:
        exclusions[exclusion.cargo_unit_id].update(exclusion.reason_codes)
    reasons = {}
    for uid in sorted(cohort - covered):
        if uid in selected_ids:
            reasons[uid] = ["PROPOSED_MILESTONE_AFTER_DEADLINE"]
        elif not options[uid]:
            reasons[uid] = sorted(exclusions[uid]) or ["NO_COMPLIANT_PATH"]
        elif not any(p.id in by_deadline for p in options[uid]):
            reasons[uid] = ["NO_COMPLIANT_PATH_BY_DEADLINE"]
        else:
            reasons[uid] = ["SHARED_RESOURCE_TRADEOFF" if proven_count
                            else "COVERAGE_SEARCH_INCOMPLETE"]
    return reasons


def _make_plan(snapshot, candidates, selected, telemetry, initial_eligible, at):
    """Construct legacy-compatible evidence, then independently check at real time.

    The embedded legacy 48h eligible denominator retains its original as-of
    definition. Current route eligibility can shrink; it must not rewrite that
    historical denominator or the analysis cohort.
    """
    units = {u.id: u for u in snapshot.cargo_units}
    chosen = {p.cargo_unit_id for p in selected}
    metrics = _metrics(snapshot, candidates, selected, telemetry.engine)
    metrics = [m.model_copy(update={
        "denominator": Decimal(len(initial_eligible)),
        "value": (m.numerator / len(initial_eligible)).quantize(MICRO)
                 if initial_eligible else None,
        "status": "COMPUTED" if initial_eligible else "UNDEFINED",
    }) if m.name == "proposed_departure_48h_eligible_uld_rate" else m for m in metrics]
    reasons = _remaining(snapshot, candidates, selected, set(units),
                         {p.id for p in candidates.paths}, False)
    proposal = SolutionPlan(
        snapshot_hash=canonical_hash(snapshot), policy_hash=canonical_hash(snapshot.policy),
        solver=telemetry,
        assignments=[Assignment(
            cargo_unit_id=p.cargo_unit_id, path_id=p.id, legs=p.legs,
            arrival_at=p.arrival_at, delay_hours=p.delay_hours,
            weighted_delay_hours=p.weighted_delay_hours,
            changed_from_previous=bool(units[p.cargo_unit_id].previous_path_id
                and units[p.cargo_unit_id].previous_path_id != p.id),
            reason_codes=p.reason_codes + ["GLOBAL_RESOURCE_ALLOCATION"],
        ) for p in selected],
        unassigned=[Unassigned(cargo_unit_id=u.id,
            reason_codes=["UNRESOLVED_HARD_OBLIGATION"]
            if u.frozen_path_id or u.contractual_latest_arrival else reasons[u.id])
            for u in snapshot.cargo_units if u.id not in chosen],
        independent_validation=_validation_placeholder(snapshot), metrics=metrics,
        model_scope=f"{candidates.model_scope}; {MODEL_VERSION}",
    )
    validation = validate_solution_independently(snapshot, proposal, decision_time=at)
    return proposal.model_copy(update={"independent_validation": validation})


def _baseline(snapshot, candidates, initial_eligible, at, seconds, started):
    """Same earliest-feasible reference rule, using this run's current candidates."""
    options = defaultdict(list)
    for path in candidates.paths:
        options[path.cargo_unit_id].append(path)
    used = defaultdict(Decimal)
    limits = capacities(snapshot)
    order = sorted(snapshot.cargo_units, key=lambda u: (
        not bool(u.frozen_path_id or u.contractual_latest_arrival),
        min((p.arrival_at.timestamp() for p in options[u.id]), default=float("inf")),
        u.commitment_at, u.id,
    ))
    selected = []
    for unit in order:
        if monotonic() - started >= seconds:
            return None
        for path in sorted(options[unit.id], key=lambda p: (p.arrival_at, path_cost(p), p.id)):
            consumption = resources(snapshot, path)
            if all(used[k] + v <= limits[k] for k, v in consumption.items()):
                selected.append(path)
                for key, value in consumption.items():
                    used[key] += value
                break
    telemetry = SolverTelemetry(
        engine="EARLIEST_FEASIBLE", version="reference-v1",
        status=SolverStatus.FEASIBLE,
        wall_time_ms=Decimal(str((monotonic() - started) * 1000)).quantize(MICRO),
        time_limit_seconds=seconds, objective_value=total_secondary_cost(snapshot, selected),
        best_bound=None, optimality_gap=None, variable_count=0,
        candidate_count=len(candidates.paths),
        termination_reason="GREEDY_REFERENCE_NO_OPTIMALITY_CLAIM; matched current candidates",
    )
    plan = _make_plan(snapshot, candidates, selected, telemetry, initial_eligible, at)
    return plan if plan.independent_validation.status == "PASS" else None


def run_recover_analysis(
    snapshot: ScenarioSnapshot,
    request: RecoverAnalysisRequest,
    decision_time: datetime | None = None,
    progress=None,
) -> RecoverAnalysisResult:
    """Solve a finite grid and bounded event search under one request budget.

    Pure offline calls default to snapshot.as_of. Runtime callers must explicitly
    supply actual UTC decision time. Each returned plan is independently checked
    at that time; horizon/deadline time never substitutes for the decision time.
    """
    started = monotonic()
    at = decision(snapshot, decision_time)
    if at < snapshot.as_of:
        raise ValueError("Analysis decision time cannot precede source availability")
    seconds = request.max_solver_seconds
    end = started + seconds
    version = highspy.Highs().version()
    all_ids = {u.id for u in snapshot.cargo_units}
    limitations = [SCOPE, f"model={MODEL_VERSION}; decision_at={at.isoformat()}",
        "Initial eligibility is fixed at snapshot.as_of; no deadline silently shrinks either cohort.",
        "Per-deadline plans may include later movements to preserve all-unit hard obligations.",
        "Display hours round upward to six decimals (at most 3.6 ms); deadline_at is the authoritative event timestamp.",
        "Non-cooperative preparation/validation requires the enclosing worker process deadline."]
    points = {}
    proofs = {}
    initial = set()
    cohort = all_ids if request.denominator_scope == "ALL_AFFECTED_ULD" else set()
    candidates = model = baseline = None
    earliest = previous = None
    earliest_proven = False
    events = []

    def remaining():
        return end - monotonic()

    def update(value):
        if progress is not None:
            progress(value)

    def result(status):
        ordered = sorted(points.values(), key=lambda p: p.deadline_at)
        validated = [p for p in ordered if p.plan is not None
                     and p.independent_validation == "PASS"]
        selected = points.get(earliest) if earliest is not None else None
        if selected is None and validated:
            selected = max(validated, key=lambda p: (
                p.selected_cohort.numerator, -p.deadline_hours,
            ))
        curve_times = sorted(set(request.deadlines_hours) | {Decimal(0), request.horizon_hours})
        flights = {f.id: f for f in snapshot.flights}
        curve = []
        if selected is not None and selected.plan is not None:
            for hour in curve_times:
                deadline = _at(snapshot.as_of, hour)
                count = sum(a.cargo_unit_id in cohort and (
                    flights[a.legs[0].flight_id].departure_at
                    if request.milestone == "PROPOSED_FIRST_DEPARTURE"
                    else flights[a.legs[-1].flight_id].arrival_at
                ) <= deadline for a in selected.plan.assignments)
                curve.append(CumulativeCoveragePoint(deadline_hours=hour,
                                                     numerator=count, denominator=len(cohort)))
        return RecoverAnalysisResult(
            scenario_hash=canonical_hash(snapshot), policy_hash=canonical_hash(snapshot.policy),
            generator_version=snapshot.provenance.source_id, solver_version=version,
            milestone=request.milestone, denominator_scope=request.denominator_scope,
            cohort_ids=sorted(cohort), initially_eligible_ids=sorted(initial), status=status,
            earliest_complete_hours=earliest.quantize(MICRO, rounding=ROUND_CEILING)
                                    if earliest is not None else None,
            earliest_complete_proven=earliest_proven,
            previous_event_hours=previous.quantize(MICRO, rounding=ROUND_CEILING)
                                 if previous is not None else None,
            previous_event_point_id=points[previous].id if previous in points else None,
            earliest_point_id=points[earliest].id if earliest in points else None,
            fixed_plan_point_id=selected.id if selected else None, fixed_plan_curve=curve,
            points=ordered, baseline_plan=baseline, event_count=len(events),
            candidate_count=len(candidates.paths) if candidates else 0,
            pruned_paths=candidates.pruned_path_count if candidates else 0,
            limitations=list(limitations),
        )

    try:
        # Independent initial denominator also matches legacy embedded metric checks.
        initial = eligible_units(snapshot)
        cohort = all_ids if request.denominator_scope == "ALL_AFFECTED_ULD" else initial
        candidates = build_feasible_paths(snapshot, decision_time=at)
        if candidates.pruned_path_count:
            limitations.append("PRUNED_CANDIDATES: no global optimality or earliest-time proof.")
        update(5)
        if remaining() <= 0:
            limitations.append("PREPARATION_EXHAUSTED_TOTAL_BUDGET")
            return result("PARTIAL")
        flights = {f.id: f for f in snapshot.flights}

        def milestone(path):
            return (flights[path.legs[0].flight_id].departure_at
                    if request.milestone == "PROPOSED_FIRST_DEPARTURE" else path.arrival_at)

        event_times = {_hours(milestone(p), snapshot.as_of): milestone(p) for p in candidates.paths
                       if p.cargo_unit_id in cohort and snapshot.as_of <= milestone(p)
                       <= _at(snapshot.as_of, request.horizon_hours)}
        event_times[Decimal(0)] = snapshot.as_of
        events = sorted(event_times)
        model = build_milp(snapshot, candidates)
        baseline = _baseline(snapshot, candidates, initial, at, seconds, started)
        if baseline is None:
            limitations.append("Matched earliest-feasible reference unavailable or independently rejected.")

        def solve(hour, remaining_work):
            if hour in points:
                return points[hour]
            if remaining() <= 0.02:
                return None
            began = monotonic()
            deadline = event_times.get(hour, _at(snapshot.as_of, hour))
            qualifies = {p.id for p in candidates.paths if milestone(p) <= deadline}
            count_columns = [j for p, j in zip(model.paths, model.path_columns, strict=True)
                             if p.cargo_unit_id in cohort and p.id in qualifies]
            count_column_set = set(count_columns)
            h = highspy.Highs()
            for key, value in {"output_flag": False, "threads": 1, "random_seed": 0,
                               "mip_rel_gap": 0.0, "mip_abs_gap": 0.0,
                               "mip_feasibility_tolerance": 1e-9,
                               "primal_feasibility_tolerance": 1e-9}.items():
                _checked(h.setOptionValue(key, value), f"SET_OPTION_{key}")
            _checked(h.passModel(model.highs.getModel()), "PASS_MODEL")
            for col in range(h.getNumCol()):
                _checked(h.changeColCost(col, -1.0 if col in count_column_set else 0.0),
                         "SET_COVERAGE_COST")
            if remaining() <= 0.02:
                return None
            # Leave budget for later event/grid checks and independent validation.
            allowance = max(0.000001, remaining() / max(1, remaining_work + 1))
            _checked(h.setOptionValue("time_limit", allowance), "SET_COUNT_TIME_LIMIT")
            run_status, termination = _run_checked(h, "RUN_COUNT")
            incumbent = h.getSolution()
            count_proven = run_status == highspy.HighsStatus.kOk \
                and termination == highspy.HighsModelStatus.kOptimal
            secondary_proven = False
            selected = []
            point_status = "ERROR"
            reason = f"COUNT_{termination.name}"
            if run_status == highspy.HighsStatus.kWarning:
                reason += "; COUNT_RUN_WARNING_NO_OPTIMALITY_PROOF"
            if incumbent.value_valid:
                values = list(incumbent.col_value)
                optimum = round(sum(values[j] for j in count_columns))
                if count_proven and remaining() > 0.02:
                    _checked(h.addRow(optimum, optimum, len(count_columns), count_columns,
                                      [1.0] * len(count_columns)), "FIX_COVERAGE_COUNT")
                    for j, cost in zip(model.path_columns, model.integer_costs, strict=True):
                        _checked(h.changeColCost(j, cost), "SET_SECONDARY_PATH_COST")
                    for j, cost in zip(model.unassigned_columns,
                                       model.integer_unassigned_costs, strict=True):
                        _checked(h.changeColCost(j, cost), "SET_SECONDARY_UNASSIGNED_COST")
                    _checked(h.setOptionValue("time_limit", max(0.000001,
                        min(allowance, remaining() / max(1, remaining_work + 1)))),
                        "SET_SECONDARY_TIME_LIMIT")
                    secondary_status, second = _run_checked(h, "RUN_SECONDARY")
                    secondary = h.getSolution()
                    if secondary.value_valid:
                        values = list(secondary.col_value)
                    if abs(sum(values[j] for j in count_columns) - optimum) > 1e-7:
                        raise ValueError("SECONDARY_COVERAGE_COUNT_CHANGED")
                    secondary_proven = secondary_status == highspy.HighsStatus.kOk \
                        and second == highspy.HighsModelStatus.kOptimal
                    reason += f"; SECONDARY_{second.name}"
                    if secondary_status == highspy.HighsStatus.kWarning:
                        reason += "; SECONDARY_RUN_WARNING_NO_OPTIMALITY_PROOF"
                if len(values) != h.getNumCol() or any(
                    not math.isfinite(x) or abs(x - round(x)) > 1e-7
                    or not -1e-7 <= x <= 1 + 1e-7 for x in values
                ):
                    raise ValueError("CORRUPT_NONBINARY_SOLVER_OUTPUT")
                selected = [p for p, j in zip(model.paths, model.path_columns, strict=True)
                            if values[j] > 0.5]
                point_status = "OPTIMAL" if count_proven and secondary_proven \
                    and not candidates.pruned_path_count else "FEASIBLE"
            elif termination == highspy.HighsModelStatus.kInfeasible:
                point_status = "INFEASIBLE"
            elif termination == highspy.HighsModelStatus.kTimeLimit:
                point_status = "TIME_LIMIT_NO_FEASIBLE"
            if candidates.pruned_path_count:
                reason += "; RETAINED_PATHS_ONLY"
            telemetry = SolverTelemetry(
                engine="HiGHS", version=version,
                status=SolverStatus(point_status),
                wall_time_ms=Decimal(str((monotonic() - began) * 1000)).quantize(MICRO),
                time_limit_seconds=seconds,
                objective_value=total_secondary_cost(snapshot, selected) if incumbent.value_valid else None,
                best_bound=None, optimality_gap=None, variable_count=h.getNumCol(),
                candidate_count=len(candidates.paths), termination_reason=reason,
            )
            proposal = None
            validation_status = "NOT_AVAILABLE"
            if incumbent.value_valid:
                proposal = _make_plan(snapshot, candidates, selected, telemetry, initial, at)
                validation_status = proposal.independent_validation.status
                if validation_status != "PASS":
                    reason += "; INDEPENDENT_VALIDATION_FAILED"
                    point_status, count_proven = "ERROR", False
                    selected = []
                    proposal = None
            covered = {p.cargo_unit_id for p in selected if p.id in qualifies}
            count = len(covered & cohort)
            evidence = AnalysisSolveEvidence(
                status=point_status, proven_optimal=point_status == "OPTIMAL",
                objective_value=Decimal(count) if proposal is not None else None,
                best_bound=Decimal(count) if count_proven and proposal is not None else None,
                gap=Decimal(0) if count_proven and proposal is not None else None,
                wall_time_ms=Decimal(str((monotonic() - began) * 1000)).quantize(MICRO),
                solver_version=version, reason=reason,
                scope=f"{SCOPE}; count optimality restricted to retained paths when pruned",
            )
            point = RecoverDeadlinePoint(
                id="RECOVER-" + canonical_hash({"source": canonical_hash(snapshot),
                    "hours": str(hour), "milestone": request.milestone,
                    "cohort": request.denominator_scope})[:20],
                deadline_hours=hour.quantize(MICRO, rounding=ROUND_CEILING), deadline_at=deadline,
                all_affected=_coverage(len(covered), len(all_ids), proposal is not None),
                initially_eligible=_coverage(len(covered & initial), len(initial), proposal is not None),
                selected_cohort=_coverage(count, len(cohort), proposal is not None),
                full_coverage=bool(cohort) and count == len(cohort) and proposal is not None,
                independent_validation=validation_status, pruned_paths=candidates.pruned_path_count,
                solve=evidence, plan=proposal,
                remaining_reasons=_remaining(snapshot, candidates, selected, cohort,
                    qualifies, count_proven) if proposal is not None else {
                        uid: ["HARD_OBLIGATIONS_OR_RESOURCES_INFEASIBLE"]
                        if point_status == "INFEASIBLE" else ["NO_VALIDATED_INCUMBENT"]
                        for uid in sorted(cohort)},
            )
            points[hour] = point
            proofs[hour] = count_proven and proposal is not None and not candidates.pruned_path_count
            update(min(95, 10 + len(points) * 2))
            return point

        # Binary search actual milestone events, never an arbitrary display grid.
        # The explicit origin boundary supplies a lower-bound proof before the
        # first flight event when needed; no positive event is silently skipped.
        if cohort:
            upper = solve(events[-1], len(request.deadlines_hours) + 3)
            if upper is not None and upper.full_coverage:
                lo, hi = -1, len(events) - 1
                while hi - lo > 1 and remaining() > 0.02:
                    mid = (lo + hi) // 2
                    point = solve(events[mid], len(request.deadlines_hours) + 2)
                    if point is None:
                        break
                    if point.full_coverage:
                        hi = mid
                    elif proofs[events[mid]]:
                        lo = mid
                    else:
                        break  # An incumbent below 100% cannot prove a negative.
                earliest = events[hi]
                previous = events[hi - 1] if hi > 0 else None
                if previous is not None:
                    solve(previous, len(request.deadlines_hours) + 1)
                earliest_proven = not candidates.pruned_path_count and (
                    hi == 0 or previous in proofs and proofs[previous]
                    and not points[previous].full_coverage
                )
        for index, hour in enumerate(sorted(request.deadlines_hours)):
            solve(hour, len(request.deadlines_hours) - index)
        if not cohort:
            limitations.append("Empty initial eligible cohort: coverage is undefined, never vacuous 100%.")
            status = "UNDEFINED"
        elif earliest is not None:
            status = "COMPLETED" if earliest_proven else "PARTIAL"
        elif any(p.independent_validation == "PASS" for p in points.values()):
            upper = points.get(events[-1])
            status = "NOT_FEASIBLE_WITHIN_HORIZON" if upper is not None \
                and proofs.get(events[-1], False) and not upper.full_coverage else "PARTIAL"
        else:
            status = "BLOCKED"
        if status not in {"BLOCKED", "UNDEFINED"} and (
            any(hour not in points for hour in request.deadlines_hours)
            or any(p.solve.status in {"ERROR", "TIME_LIMIT_NO_FEASIBLE"} for p in points.values())
        ):
            status = "PARTIAL"
        if remaining() <= 0:
            limitations.append("TOTAL_REQUEST_BUDGET_EXHAUSTED; unresolved points/proofs remain unknown.")
            if status not in {"BLOCKED", "UNDEFINED"}:
                status = "PARTIAL"
        update(100)
        return result(status)
    except (ValueError, RuntimeError, OverflowError) as error:
        limitations.append(f"ANALYSIS_PREPARATION_OR_MODEL_REJECTED: {error}")
        return result("PARTIAL" if points else "BLOCKED")
