"""Bounded, exact-integer, aggregate synthetic Protect analysis (additive v2).

Mode A: carried AWB count, service priority, chargeable kg, then minimum churn.
Modes B/C: chargeable kg under an exact offload budget, count, priority, churn.
All phases share one wall deadline. A sampled frontier is not an exhaustive Pareto
proof. Existing sandbox generation and planning remain independent and unchanged.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from time import monotonic

import highspy
from cargopulse_contracts import (
    AnalysisSolveEvidence,
    ProtectAnalysisRequest,
    ProtectAnalysisResult,
    ProtectAwb,
    ProtectPoint,
    ProtectScenario,
    canonical_hash,
    strict_offload_limit,
)
from cargopulse_optimizer.solver import scale_exact
from cargopulse_validation.protect_analysis import (
    check_protect_selection,
    validate_protect_point,
)

VERSION = "protect-analysis-v2"
GENERATOR_VERSION = "protect-profiles-v2"
SCOPE = "AGGREGATE_SYNTHETIC_ONLY; FULL_AWB_ONLY; no packing, positions, balance or clearance"
MICRO = Decimal("0.000001")
LIMITATIONS = [
    "Synthetic aggregate AWB selection only; no ULD build-up, positions, geometry, balance, "
    "DG segregation, cold-chain validation, aircraft clearance or external writes.",
    "Eligibility flags/exclusions are declared synthetic inputs, not verified physical gates. "
    "Guaranteed and frozen-loaded AWBs are hard obligations; no partial AWBs are allowed.",
    "AWB gross mass is actual plus packaging; fixed tare is structural mass only. "
    "Chargeable kg is max(AWB gross kg, volume times the versioned synthetic tariff).",
    "Rate decimals are rounded to six places; distinct booked/offloaded counts are authoritative. "
    "Strict cap compliance uses exact counts, never the rounded percentage.",
    "Frontier contains nondominated returned feasible selections over a bounded sampled budget "
    "grid, not a guarantee that all Pareto-efficient budgets were enumerated.",
    "HiGHS proofs concern the declared exact-integer aggregate model and objective ordering, "
    "not operational certification. Unfinished lexicographic stages remain FEASIBLE.",
]


def make_protect_scenario(
    profile: str, seed: int, count: int, capacity_factor: Decimal
) -> ProtectScenario:
    """Generate a versioned immutable cohort without touching the legacy generator."""
    if isinstance(count, bool) or not isinstance(count, int) or not 0 <= count <= 1200:
        raise ValueError("AWB_COUNT_OUT_OF_RANGE")
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 1_000_000:
        raise ValueError("SEED_OUT_OF_RANGE")
    if (not isinstance(capacity_factor, Decimal) or not capacity_factor.is_finite()
            or not 0 <= capacity_factor <= 30 or capacity_factor.as_tuple().exponent < -6):
        raise ValueError("CAPACITY_FACTOR_OUT_OF_RANGE")
    profiles = {
        "BALANCED_FEASIBLE", "CAPACITY_PRESSURE", "CONNECTION_SHOCK",
        "DG_COLD_CHAIN_RESTRICTED", "MISSING_EVIDENCE", "ADVERSARIAL_EDGE_CASES",
    }
    if profile not in profiles:
        raise ValueError("UNKNOWN_PROTECT_PROFILE")
    rng = random.Random(seed)  # noqa: S311 - reproducible synthetic data, not credentials.
    awbs = []
    for i in range(count):
        reasons = []
        if profile == "CONNECTION_SHOCK" and i % 7 == 0:
            reasons = ["SYNTHETIC_MISSED_HANDLING_CUTOFF"]
        elif profile == "DG_COLD_CHAIN_RESTRICTED" and i % 9 == 0:
            reasons = ["DG_COMPATIBILITY_NOT_MODELLED", "COLD_CHAIN_EVIDENCE_UNKNOWN"]
        elif profile == "MISSING_EVIDENCE" and i % 3 == 0:
            reasons = ["STALE_OR_MISSING_AGGREGATE_EVIDENCE"]
        elif profile == "ADVERSARIAL_EDGE_CASES" and i == 0:
            reasons = ["CONTRADICTORY_SYNTHETIC_COMMITMENT"]
        awbs.append(ProtectAwb(
            id=f"AWB-{seed:06d}-{i + 1:04d}",
            actual_mass_kg=Decimal(rng.randint(50, 1000)),
            packaging_mass_kg=Decimal(rng.randint(1, 10)),
            volume_m3=Decimal(rng.randint(10, 500)) / 100,
            service_priority=rng.choice([1, 1, 1, 2, 3]),
            guaranteed=(not reasons and i % 29 == 0)
            or (profile == "ADVERSARIAL_EDGE_CASES" and i == 0),
            frozen_loaded=not reasons and i % 37 == 0,
            previous_loaded=i % 3 != 0,
            eligible=not reasons,
            exclusion_reasons=reasons,
        ))
    gross = sum((a.actual_mass_kg + a.packaging_mass_kg for a in awbs), Decimal(0))
    volume = sum((a.volume_m3 for a in awbs), Decimal(0))
    ratio = Decimal("0.72") if profile == "CAPACITY_PRESSURE" else Decimal("1.08")
    tare = Decimal(50) if count else Decimal(0)
    return ProtectScenario(
        profile=profile, seed=seed, generator_version=GENERATOR_VERSION, awbs=awbs,
        payload_kg=((gross * ratio + tare) * capacity_factor).quantize(MICRO),
        volume_m3=(volume * ratio * capacity_factor).quantize(MICRO), fixed_tare_kg=tare,
        assumptions=[
            f"Profile {profile}; capacity multiplier {capacity_factor}; local seeded generator.",
            "BALANCED_FEASIBLE at multiplier 1 has spare aggregate mass/volume for all AWBs; "
            "capacity pressure may make the cap infeasible. No target rate is manufactured.",
            "CONNECTION_SHOCK/DG/cold-chain/missing-evidence restrictions are explicit eligibility "
            "proxies only: no timed routes or physical safety certification are modelled.",
            "ADVERSARIAL_EDGE_CASES deliberately conflicts an ineligible AWB with a guarantee.",
            *LIMITATIONS[:3],
        ],
    )


def _policy_hash(scenario: ProtectScenario) -> str:
    return canonical_hash({
        "version": scenario.policy_version,
        "tariff": scenario.tariff_version,
        "volumetric_kg_per_m3": str(scenario.volumetric_kg_per_m3),
        "scope": scenario.scope,
        "split_rule": scenario.split_rule,
    })


def _decimal_time(seconds: float) -> Decimal:
    return Decimal(str(max(0, seconds) * 1000)).quantize(MICRO)


@dataclass
class _Budget:
    deadline: float
    progress: Callable[[int], None] | None = None
    calls: int = 0
    high_water: int = 0

    def remaining(self) -> float:
        return max(0, self.deadline - monotonic() - 0.05)  # Reserve result materialisation time.

    def notify(self, percent: int) -> None:
        self.high_water = max(self.high_water, min(100, percent))
        if self.progress is not None:
            self.progress(self.high_water)  # Cancellation exceptions must propagate unchanged.


@dataclass
class _Solved:
    selected: list[str] | None
    evidence: AnalysisSolveEvidence
    primary_proven: bool = False


def _evidence(status, started, reason, objective=None, bound=None, gap=None):
    return AnalysisSolveEvidence(
        status=status, proven_optimal=status == "OPTIMAL", objective_value=objective,
        best_bound=bound, gap=gap, wall_time_ms=_decimal_time(monotonic() - started),
        solver_version=highspy.Highs().version(), reason=reason, scope=SCOPE,
    )


def _coefficients(scenario: ProtectScenario):
    masses = [a.actual_mass_kg + a.packaging_mass_kg for a in scenario.awbs]
    weights = [max(mass, a.volume_m3 * scenario.volumetric_kg_per_m3)
               for a, mass in zip(scenario.awbs, masses, strict=True)]
    # The frozen wire format preserves at most six decimal places and bounded totals.
    # Reject unsupported precision/ranges rather than silently round objectives or KPIs.
    if any(w.normalize().as_tuple().exponent < -6 for w in weights):
        raise ValueError("UNREPRESENTABLE_EXACT_TARIFF_PRECISION")
    if sum(weights, Decimal(0)) > Decimal("1000000000"):
        raise ValueError("CHARGEABLE_TOTAL_OUTSIDE_CONTRACT_RANGE")
    mass, _ = scale_exact(masses + [scenario.payload_kg - scenario.fixed_tare_kg])
    volume, _ = scale_exact([a.volume_m3 for a in scenario.awbs] + [scenario.volume_m3])
    chargeable, weight_scale = scale_exact(weights)
    return mass, volume, chargeable, weight_scale


def _solve(scenario, offload_budget, objective, budget: _Budget, coefficients) -> _Solved:
    started = monotonic()
    if budget.remaining() <= 0:
        return _Solved(None, _evidence("TIME_LIMIT_NO_FEASIBLE", started, "TOTAL_WALL_BUDGET_EXHAUSTED"))
    mass, volume, chargeable, weight_scale = coefficients
    h = highspy.Highs()
    for key, value in {
        "output_flag": False, "threads": 1, "random_seed": 0,
        "mip_rel_gap": 0.0, "mip_abs_gap": 0.0,
        "mip_feasibility_tolerance": 1e-9, "primal_feasibility_tolerance": 1e-9,
    }.items():
        if h.setOptionValue(key, value) != highspy.HighsStatus.kOk:
            return _Solved(None, _evidence("ERROR", started, "SOLVER_CONFIGURATION_REJECTED"))
    n = len(scenario.awbs)
    cols = list(range(n))
    for i, a in enumerate(scenario.awbs):
        if h.addVar(1 if a.guaranteed or a.frozen_loaded else 0, 1 if a.eligible else 0) != highspy.HighsStatus.kOk:
            return _Solved(None, _evidence("ERROR", started, "SOLVER_VARIABLE_REJECTED"))
        if h.changeColIntegrality(i, highspy.HighsVarType.kInteger) != highspy.HighsStatus.kOk:
            return _Solved(None, _evidence("ERROR", started, "SOLVER_INTEGRALITY_REJECTED"))
    for lower, upper, values in [
        (-highspy.kHighsInf, mass[-1], mass[:-1]),
        (-highspy.kHighsInf, volume[-1], volume[:-1]),
        (n - offload_budget, n, [1] * n),
    ]:
        if h.addRow(lower, upper, n, cols, values) != highspy.HighsStatus.kOk:
            return _Solved(None, _evidence("ERROR", started, "SOLVER_HARD_CONSTRAINT_REJECTED"))
    if h.changeObjectiveSense(highspy.ObjSense.kMaximize) != highspy.HighsStatus.kOk:
        return _Solved(None, _evidence("ERROR", started, "SOLVER_OBJECTIVE_REJECTED"))
    count = [1] * n
    priority = [a.service_priority for a in scenario.awbs]
    # Maximising this coefficient sum minimises symmetric assignment changes; the
    # omitted constant is the number previously loaded, identical for every plan.
    churn = [1 if a.previous_loaded else -1 for a in scenario.awbs]
    stages = [count, priority, chargeable, churn] if objective == "MIN_OFFLOAD" else [
        chargeable, count, priority, churn
    ]
    incumbent = None
    primary_proven = False
    primary_bound = None
    primary_gap = None
    complete = True
    reason = "LEXICOGRAPHIC_OPTIMUM"
    for stage, costs in enumerate(stages):
        budget.notify(min(95, 5 + budget.calls))
        remaining = budget.remaining()
        if remaining <= 0:
            complete, reason = False, "TOTAL_WALL_BUDGET_EXHAUSTED"
            break
        if any(h.changeColCost(i, cost) != highspy.HighsStatus.kOk for i, cost in enumerate(costs)):
            complete, reason = False, "SOLVER_OBJECTIVE_REJECTED"
            break
        # Conservative shared remaining allowance (HiGHS may also retain prior run time).
        if h.setOptionValue("time_limit", remaining) != highspy.HighsStatus.kOk:
            complete, reason = False, "SOLVER_TIME_LIMIT_REJECTED"
            break
        budget.calls += 1
        if h.run() == highspy.HighsStatus.kError:
            complete, reason = False, "SOLVER_EXECUTION_ERROR"
            break
        status = h.getModelStatus()
        if stage == 0 and status == highspy.HighsModelStatus.kInfeasible:
            return _Solved(None, _evidence("INFEASIBLE", started, "DECLARED_BUDGET_PROVEN_INFEASIBLE"))
        solution = h.getSolution()
        valid = solution.value_valid and all(abs(x - round(x)) <= 1e-6 for x in solution.col_value)
        selected = [a.id for a, x in zip(scenario.awbs, solution.col_value, strict=True) if x > 0.5] if valid else None
        if selected is not None and not check_protect_selection(scenario, selected, offload_budget).findings:
            incumbent = selected
        elif status == highspy.HighsModelStatus.kOptimal:
            complete, reason = False, "SOLVER_SELECTION_FAILED_INDEPENDENT_CHECK"
            break
        if stage == 0:
            primary_proven = status == highspy.HighsModelStatus.kOptimal and incumbent is not None
            info = h.getInfo()
            if math.isfinite(info.mip_dual_bound):
                divisor = Decimal(1) if objective == "MIN_OFFLOAD" else weight_scale
                primary_bound = (Decimal(str(info.mip_dual_bound)) / divisor).quantize(MICRO)
            if math.isfinite(info.mip_gap):
                primary_gap = Decimal(str(max(0, info.mip_gap))).quantize(MICRO)
        if status != highspy.HighsModelStatus.kOptimal:
            complete, reason = False, f"LEXICOGRAPHIC_STAGE_NOT_PROVEN:{h.modelStatusToString(status)}"
            break
        optimum = sum(cost for cost, x in zip(costs, solution.col_value, strict=True) if x > 0.5)
        if h.addRow(optimum, optimum, n, cols, costs) != highspy.HighsStatus.kOk:
            complete, reason = False, "SOLVER_LEXICOGRAPHIC_LOCK_REJECTED"
            break
    if incumbent is None:
        failure = "ERROR" if reason.startswith("SOLVER_") else "TIME_LIMIT_NO_FEASIBLE"
        return _Solved(None, _evidence(failure, started, reason))
    checked = check_protect_selection(scenario, incumbent, offload_budget)
    value = Decimal(n - checked.metrics.offloaded_awb_count) if objective == "MIN_OFFLOAD" else checked.metrics.carried_chargeable_kg
    status = "OPTIMAL" if complete else "FEASIBLE"
    if complete:
        primary_bound, primary_gap = value, Decimal(0)
    return _Solved(incumbent, _evidence(status, started, reason, value, primary_bound, primary_gap), primary_proven)


def _point(scenario, selected, objective, offload_budget, cap, evidence):
    selected = sorted(selected)
    check = check_protect_selection(scenario, selected, offload_budget)
    point = ProtectPoint(
        id="protect-" + canonical_hash({
            "model": VERSION, "scenario_hash": canonical_hash(scenario), "offload_cap": str(cap),
            "objective": objective, "offload_budget": offload_budget, "selected_awb_ids": selected,
        })[:40],
        objective=objective, offload_budget=offload_budget, selected_awb_ids=selected,
        omitted_reasons={a.id: a.exclusion_reasons if not a.eligible else ["CAPACITY_OR_OBJECTIVE_TRADEOFF"]
                         for a in scenario.awbs if a.id not in set(selected)},
        metrics=check.metrics,
        cap_compliant=bool(scenario.awbs) and Decimal(check.metrics.offloaded_awb_count) < cap * len(scenario.awbs),
        independent_validation="FAIL" if check.findings else "PASS",
        constraint_findings=check.findings, solve=evidence,
    )
    if validate_protect_point(scenario, point, cap):
        raise ValueError("PROTECT_POINT_FAILED_INDEPENDENT_VALIDATION")
    return point


def _baseline(scenario, cap, budget):
    started = monotonic()
    selected = [a.id for a in scenario.awbs if a.guaranteed or a.frozen_loaded]
    initial = check_protect_selection(scenario, selected)
    if initial.findings:
        return None
    mass, volume = initial.metrics.actual_loaded_mass_kg, initial.metrics.volume_m3
    for a in sorted(scenario.awbs, key=lambda a: (-a.service_priority, a.id)):
        if budget.remaining() <= 0:
            return None  # Never publish an interrupted greedy prefix as a matched baseline.
        if not a.eligible or a.id in set(selected):
            continue
        gross = a.actual_mass_kg + a.packaging_mass_kg
        if mass + gross <= scenario.payload_kg and volume + a.volume_m3 <= scenario.volume_m3:
            selected.append(a.id)
            mass, volume = mass + gross, volume + a.volume_m3
    metrics = check_protect_selection(scenario, selected).metrics
    evidence = _evidence("FEASIBLE", started, "MATCHED_PRIORITY_FILL_GREEDY_REFERENCE_NOT_AN_OPTIMUM",
                         metrics.carried_chargeable_kg)
    return _point(scenario, selected, "PRIORITY_FILL", len(scenario.awbs), cap, evidence)


def _frontier(points):
    """Nondominance uses exact returned count/weight, never sampled display percentages."""
    unique = {}
    for p in points:
        key = (p.metrics.offloaded_awb_count, p.metrics.carried_chargeable_kg)
        # Prefer the more specific A/B point when a grid point duplicates its metrics.
        unique.setdefault(key, p)
    return [p.id for key, p in sorted(unique.items()) if not any(
        other[0] <= key[0] and other[1] >= key[1] and other != key for other in unique
    )]


def run_protect_analysis(request: ProtectAnalysisRequest, progress=None) -> ProtectAnalysisResult:
    """Run one bounded analysis; publish only independently validated selections."""
    budget = _Budget(monotonic() + request.max_solver_seconds, progress)
    budget.notify(0)
    s = request.scenario
    result = dict(
        scenario_hash=canonical_hash(s), policy_hash=_policy_hash(s),
        solver_version=highspy.Highs().version(), generator_version=s.generator_version,
        scenario=s, offload_cap=request.offload_cap, minimum_possible_offloaded=None,
        minimum_offload_proven=False, minimum_point_id=None, under_cap_point_id=None,
        frontier_point_ids=[], baseline=None, points=[],
        frontier_scope="SAMPLED_BOUNDED_NONDOMINATED_RETURNED_POINTS; discrete AWB offload budgets",
        limitations=LIMITATIONS.copy(),
    )
    if not s.awbs:
        budget.notify(100)
        return ProtectAnalysisResult(status="UNDEFINED", **result)
    try:
        coefficients = _coefficients(s)
    except ValueError as error:
        result["limitations"].append(str(error))
        budget.notify(100)
        return ProtectAnalysisResult(status="PARTIAL", **result)
    mandatory = [a.id for a in s.awbs if a.guaranteed or a.frozen_loaded]
    if check_protect_selection(s, mandatory).findings:
        result["limitations"].append("Hard guaranteed/frozen obligations or fixed tare are infeasible; no obligation was relaxed.")
        budget.notify(100)
        return ProtectAnalysisResult(status="INFEASIBLE", **result)
    result["baseline"] = _baseline(s, request.offload_cap, budget)
    if result["baseline"] is None:
        result["limitations"].append("Matched baseline unavailable within the shared wall budget; no partial greedy prefix is reported as a complete reference.")
    n = len(s.awbs)
    cap_limit = strict_offload_limit(n, request.offload_cap)
    points = []
    primary = _solve(s, n, "MIN_OFFLOAD", budget, coefficients)
    if primary.selected is None:
        result["limitations"].append(primary.evidence.reason)
        budget.notify(100)
        return ProtectAnalysisResult(status="INFEASIBLE" if primary.evidence.status == "INFEASIBLE" else "PARTIAL", **result)
    minimum = _point(s, primary.selected, "MIN_OFFLOAD", n, request.offload_cap, primary.evidence)
    points.append(minimum)
    result["minimum_point_id"] = minimum.id
    result["minimum_offload_proven"] = primary.primary_proven
    if primary.primary_proven:
        result["minimum_possible_offloaded"] = minimum.metrics.offloaded_awb_count
    budget.notify(20)
    under_cap = _solve(s, cap_limit, "MAX_CHARGEABLE_UNDER_CAP", budget, coefficients)
    if under_cap.selected is not None:
        point = _point(s, under_cap.selected, "MAX_CHARGEABLE_UNDER_CAP", cap_limit,
                       request.offload_cap, under_cap.evidence)
        points.append(point)
        result["under_cap_point_id"] = point.id
    lower = minimum.metrics.offloaded_awb_count if primary.primary_proven else 0
    # At most max_points - 2 grid points; reserve slots for explicit A/B endpoints.
    slots = max(0, request.max_points - 2)
    grid = sorted({lower + (n - lower) * i // max(1, slots - 1) for i in range(slots)})
    complete = primary.evidence.proven_optimal and under_cap.evidence.status in {"OPTIMAL", "INFEASIBLE"}
    for i, offload_budget in enumerate(grid):
        budget.notify(25 + int(65 * i / max(1, len(grid))))
        if budget.remaining() <= 0:
            complete = False
            break
        solved = _solve(s, offload_budget, "FRONTIER", budget, coefficients)
        if solved.selected is not None:
            points.append(_point(s, solved.selected, "FRONTIER", offload_budget,
                                 request.offload_cap, solved.evidence))
        if solved.evidence.status not in {"OPTIMAL", "INFEASIBLE"}:
            complete = False
    result["points"] = points
    result["frontier_point_ids"] = _frontier(points)
    cap_impossible = primary.primary_proven and minimum.metrics.offloaded_awb_count > cap_limit
    status = "CAP_INFEASIBLE" if cap_impossible else "COMPLETED" if complete else "PARTIAL"
    if not complete:
        result["limitations"].append("One or more requested objectives/grid solves were not completed/proven within the total budget.")
    budget.notify(100)
    return ProtectAnalysisResult(status=status, **result)
