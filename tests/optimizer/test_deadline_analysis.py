"""Known-answer count, event-search, cohort and current-evidence regressions."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from time import monotonic
from uuid import UUID

import highspy
import pytest
from cargopulse_contracts import ScenarioSnapshot, canonical_hash
from cargopulse_contracts.analysis import RecoverAnalysisRequest
from cargopulse_optimizer import build_feasible_paths, run_solver
from cargopulse_optimizer.deadlines import run_recover_analysis
from cargopulse_validation import validate_solution_independently

from packages.domain_fixtures.analysis_profiles import PROFILES, make_recover_profile
from packages.domain_fixtures.generator import make_snapshot

AT = datetime(2026, 11, 14, tzinfo=timezone.utc)
SID = UUID("10000000-0000-4000-8000-000000000099")


def request(**changes):
    values = dict(scenario_id=SID, deadlines_hours=["0", "2", "4", "6", "8"],
                  horizon_hours="10", max_solver_seconds=10)
    values.update(changes)
    return RecoverAnalysisRequest(**values)


def edit(snapshot, fn):
    data = snapshot.model_dump(mode="json")
    fn(data)
    return ScenarioSnapshot.model_validate(data)


def point(result, hour):
    return next(p for p in result.points if p.deadline_hours == Decimal(str(hour)))


@pytest.mark.parametrize("milestone,earliest,previous", [
    ("PROPOSED_LAST_ARRIVAL", 8, 6), ("PROPOSED_FIRST_DEPARTURE", 6, 4),
])
def test_known_three_uld_minimum_and_previous_actual_event(milestone, earliest, previous):
    snapshot = make_recover_profile("BALANCED_FEASIBLE", count=3, as_of=AT)
    result = run_recover_analysis(snapshot, request(milestone=milestone))
    assert result.status == "COMPLETED"
    assert result.earliest_complete_hours == earliest
    assert result.earliest_complete_proven is True
    assert result.previous_event_hours == previous
    earlier = point(result, previous)
    assert earlier.selected_cohort.numerator == 2
    assert earlier.solve.proven_optimal
    assert not earlier.full_coverage
    assert result.previous_event_point_id == earlier.id
    assert point(result, earliest).selected_cohort.numerator == 3
    assert point(result, 0).selected_cohort.numerator == 0
    assert not point(result, 0).full_coverage
    assert result.baseline_plan.independent_validation.status == "PASS"
    for p in result.points:
        assert p.plan is not None
        assert validate_solution_independently(snapshot, p.plan, decision_time=AT).status == "PASS"
        assert p.all_affected.denominator == p.initially_eligible.denominator == 3


def test_shorter_deadline_and_two_milestones_have_genuine_different_counts():
    snapshot = make_recover_profile("BALANCED_FEASIBLE", count=3, as_of=AT)
    arrival = run_recover_analysis(snapshot, request())
    departure = run_recover_analysis(snapshot, request(milestone="PROPOSED_FIRST_DEPARTURE"))
    assert point(arrival, 4).selected_cohort.numerator == 1
    assert point(departure, 4).selected_cohort.numerator == 2
    for result in (arrival, departure):
        counts = [p.selected_cohort.numerator for p in result.points]
        assert counts == sorted(counts)
        fixed = [p.numerator for p in result.fixed_plan_curve]
        assert fixed == sorted(fixed)
        fixed_plan = next(p.plan for p in result.points if p.id == result.fixed_plan_point_id)
        flights = {f.id: f for f in snapshot.flights}
        for p in result.fixed_plan_curve:
            deadline = AT + timedelta(hours=float(p.deadline_hours))
            expected = sum((flights[a.legs[0].flight_id].departure_at
                if result.milestone == "PROPOSED_FIRST_DEPARTURE"
                else flights[a.legs[-1].flight_id].arrival_at) <= deadline
                for a in fixed_plan.assignments)
            assert p.numerator == expected


def test_capacity_pressure_cannot_claim_all_affected_completion():
    snapshot = make_recover_profile("CAPACITY_PRESSURE", count=6, as_of=AT)
    result = run_recover_analysis(snapshot, request())
    assert result.status == "NOT_FEASIBLE_WITHIN_HORIZON"
    assert result.earliest_complete_hours is None
    assert result.earliest_complete_proven is False
    assert max(p.selected_cohort.numerator for p in result.points) == 5
    assert all(p.selected_cohort.denominator == 6 and not p.full_coverage for p in result.points)
    last = point(result, 8)
    assert last.remaining_reasons
    assert all("SHARED_RESOURCE_TRADEOFF" in rs for rs in last.remaining_reasons.values())


def test_fixed_initial_eligibility_is_distinct_from_all_affected():
    snapshot = make_recover_profile("DG_COLD_CHAIN_RESTRICTED", count=3, as_of=AT)
    affected = run_recover_analysis(snapshot, request())
    eligible = run_recover_analysis(snapshot, request(denominator_scope="INITIAL_ELIGIBLE_ULD"))
    assert len(affected.initially_eligible_ids) == len(eligible.cohort_ids) == 2
    assert all(p.all_affected.denominator == 3 and p.initially_eligible.denominator == 2
               for p in affected.points + eligible.points)
    assert not any(p.full_coverage for p in affected.points)
    assert eligible.earliest_complete_proven
    assert max(p.selected_cohort.numerator for p in eligible.points) == 2
    blocked = snapshot.cargo_units[-1].id
    assert any("COLD_CHAIN_NOT_VERIFIED" in p.remaining_reasons.get(blocked, [])
               for p in affected.points)


def test_current_evidence_expiry_never_shrinks_initial_cohort():
    snapshot = make_recover_profile("BALANCED_FEASIBLE", count=3, as_of=AT)
    snapshot = edit(snapshot, lambda d: d["cargo_units"][0]["security"].update(
        observed_at=(AT - timedelta(seconds=3599)).isoformat()))
    now = AT + timedelta(seconds=2)
    result = run_recover_analysis(snapshot, request(denominator_scope="INITIAL_ELIGIBLE_ULD"),
                                  decision_time=now)
    assert len(result.cohort_ids) == len(result.initially_eligible_ids) == 3
    assert not any(p.full_coverage for p in result.points)
    assert max(p.selected_cohort.numerator for p in result.points) == 2
    for p in result.points:
        assert p.initially_eligible.denominator == 3
        assert p.plan is not None
        assert validate_solution_independently(snapshot, p.plan, decision_time=now).status == "PASS"
        assert snapshot.cargo_units[0].id not in {a.cargo_unit_id for a in p.plan.assignments}


def test_shared_count_objective_is_not_weighted_service_substitution():
    snapshot = make_recover_profile("BALANCED_FEASIBLE", count=3, as_of=AT)
    def change(data):
        for index, unit in enumerate(data["cargo_units"]):
            unit.update(actual_mass_kg="2000" if index == 0 else "1000",
                        service_weight="100" if index == 0 else "1")
            unit["pieces"][0]["mass_kg"] = "1950" if index == 0 else "950"
        flight = data["flights"][0]
        flight.update(free_mass_kg="2000", free_volume_m3="24")
        flight["positions"][0].update(slot_count=3, free_mass_kg="2000", free_volume_m3="24")
        data["handling_windows"][0]["capacity_units"] = 3
    snapshot = edit(snapshot, change)
    result = run_recover_analysis(snapshot, request())
    p = point(result, 4)
    assert p.selected_cohort.numerator == 2
    on_first = {a.cargo_unit_id for a in p.plan.assignments
                if a.legs[0].flight_id == snapshot.flights[0].id}
    assert on_first == {snapshot.cargo_units[1].id, snapshot.cargo_units[2].id}


def test_hard_obligation_outside_eligible_cohort_is_not_discarded():
    snapshot = make_recover_profile("BALANCED_FEASIBLE", count=3, as_of=AT)
    def change(data):
        data["cargo_units"][0]["frozen_path_id"] = "P-not-a-valid-available-path"
    snapshot = edit(snapshot, change)
    result = run_recover_analysis(snapshot, request(denominator_scope="INITIAL_ELIGIBLE_ULD"))
    assert len(result.cohort_ids) == 2
    assert result.status == "BLOCKED"
    assert result.earliest_complete_hours is None
    assert all(not p.full_coverage and p.plan is None for p in result.points)
    assert all(p.selected_cohort.rate is None and p.selected_cohort.status == "UNDEFINED"
               for p in result.points)


def test_frozen_valid_assignment_remains_exact_at_every_deadline():
    snapshot = make_recover_profile("BALANCED_FEASIBLE", count=3, as_of=AT)
    chosen = build_feasible_paths(snapshot).paths[0]
    snapshot = edit(snapshot, lambda d: d["cargo_units"][0].update(frozen_path_id=chosen.id))
    result = run_recover_analysis(snapshot, request())
    assert result.earliest_complete_proven
    for p in result.points:
        assignment = next(a for a in p.plan.assignments if a.cargo_unit_id == chosen.cargo_unit_id)
        assert assignment.path_id == chosen.id


def test_no_routes_zero_eligible_is_undefined_not_full():
    snapshot = make_recover_profile("ADVERSARIAL_EDGE_CASES", seed=2, count=3, as_of=AT)
    result = run_recover_analysis(snapshot, request(denominator_scope="INITIAL_ELIGIBLE_ULD"))
    assert result.status == "UNDEFINED"
    assert result.earliest_complete_hours is None
    assert not result.earliest_complete_proven
    assert not result.cohort_ids
    assert all(not p.full_coverage and p.selected_cohort.rate is None
               and p.selected_cohort.status == "UNDEFINED" for p in result.points)


def test_pruning_does_not_create_global_earliest_or_optimality_proof():
    snapshot = make_recover_profile("BALANCED_FEASIBLE", count=3, as_of=AT)
    snapshot = edit(snapshot, lambda d: d["policy"].update(max_paths_per_unit=1))
    result = run_recover_analysis(snapshot, request())
    assert result.pruned_paths > 0
    assert not result.earliest_complete_proven
    assert all(not p.solve.proven_optimal for p in result.points)
    assert result.status != "NOT_FEASIBLE_WITHIN_HORIZON"


def test_stale_real_decision_time_is_blocked_not_a_held_evidence_plan():
    snapshot = make_recover_profile("BALANCED_FEASIBLE", count=3, as_of=AT)
    result = run_recover_analysis(snapshot, request(), decision_time=AT + timedelta(hours=2))
    assert result.status == "BLOCKED"
    assert not result.earliest_complete_proven
    assert all(p.plan is None and not p.full_coverage for p in result.points)


def test_missed_handling_cutoff_is_evaluated_at_real_decision_time():
    snapshot = make_recover_profile("BALANCED_FEASIBLE", count=3, as_of=AT)
    def change(data):
        data["valid_until"] = (AT + timedelta(hours=10)).isoformat()
        data["policy"]["source_max_age_seconds"] = 604800
    snapshot = edit(snapshot, change)
    result = run_recover_analysis(snapshot, request(), decision_time=AT + timedelta(hours=1.3))
    assert not any(p.full_coverage for p in result.points)
    assert max(p.selected_cohort.numerator for p in result.points) == 2
    assert all(snapshot.flights[0].id not in {leg.flight_id for a in p.plan.assignments for leg in a.legs}
               for p in result.points if p.plan is not None)


def test_budget_exhaustion_during_preparation_never_fabricates_zero_coverage(monkeypatch):
    from cargopulse_optimizer import deadlines
    snapshot = make_recover_profile("BALANCED_FEASIBLE", count=3, as_of=AT)
    ticks = iter([0.0, 2.0])
    monkeypatch.setattr(deadlines, "monotonic", lambda: next(ticks, 2.0))
    result = run_recover_analysis(snapshot, request(max_solver_seconds=1))
    assert result.status == "PARTIAL"
    assert not result.points
    assert result.earliest_complete_hours is None
    assert len(result.cohort_ids) == 3
    assert "PREPARATION_EXHAUSTED_TOTAL_BUDGET" in result.limitations


@pytest.mark.parametrize("profile", sorted(PROFILES))
def test_all_profiles_are_valid_seeded_sources_without_legacy_mutation(profile):
    original = canonical_hash(make_snapshot(3, 109, AT))
    a = make_recover_profile(profile, 109, 3, AT)
    b = make_recover_profile(profile, 109, 3, AT)
    assert a == b
    assert a.provenance.source_id == "recover-analysis-profiles-v2"
    assert len(a.cargo_units) == 3
    assert canonical_hash(make_snapshot(3, 109, AT)) == original
    ScenarioSnapshot.model_validate_json(a.model_dump_json())


def test_same_seed_analysis_is_deterministic_and_legacy_solver_still_validates():
    snapshot = make_recover_profile("BALANCED_FEASIBLE", count=3, as_of=AT)
    a = run_recover_analysis(snapshot, request())
    b = run_recover_analysis(snapshot, request())
    assert [(p.deadline_hours, p.selected_cohort.numerator,
             [x.path_id for x in p.plan.assignments]) for p in a.points] == [
                 (p.deadline_hours, p.selected_cohort.numerator,
                  [x.path_id for x in p.plan.assignments]) for p in b.points]
    old = run_solver(make_snapshot(8, 109, AT))
    assert old.independent_validation.status == "PASS"


def test_event_timestamp_is_exact_when_display_hours_require_upward_rounding():
    snapshot = make_recover_profile("BALANCED_FEASIBLE", count=3, as_of=AT)
    exact = AT + timedelta(hours=8, microseconds=1)
    snapshot = edit(snapshot, lambda d: d["flights"][-1].update(arrival_at=exact.isoformat()))
    result = run_recover_analysis(snapshot, request())
    assert result.earliest_complete_hours == Decimal("8.000001")
    assert result.earliest_complete_proven
    selected = next(p for p in result.points if p.id == result.earliest_point_id)
    assert selected.deadline_at == exact
    assert selected.selected_cohort.numerator == 3
    assert point(result, 8).selected_cohort.numerator == 2
    assert any("3.6 ms" in limitation for limitation in result.limitations)


def test_small_real_sweep_shares_one_budget_and_reports_progress():
    snapshot = make_recover_profile("BALANCED_FEASIBLE", count=30, as_of=AT)
    updates = []
    began = monotonic()
    result = run_recover_analysis(snapshot, request(max_solver_seconds=2), progress=updates.append)
    assert monotonic() - began < 3  # Includes ordinary preparation/validation overhead, not a hard deadline.
    assert updates[0] == 5 and updates[-1] == 100
    assert updates == sorted(updates)
    assert result.points
    assert all(p.plan is None or p.independent_validation == "PASS" for p in result.points)


def test_rejected_secondary_count_row_cannot_produce_an_earliest_time_proof(monkeypatch):
    original = highspy.Highs.addRow
    rejected = []

    def reject_count_row(self, lower, upper, count, columns, values):
        # The actual first count solve reaches three ULDs. Reject only its
        # subsequent count-fixing row, leaving legacy hard-model rows untouched.
        if lower == upper == 3:
            rejected.append(True)
            return highspy.HighsStatus.kError
        return original(self, lower, upper, count, columns, values)

    monkeypatch.setattr(highspy.Highs, "addRow", reject_count_row)
    snapshot = make_recover_profile("BALANCED_FEASIBLE", count=3, as_of=AT)
    result = run_recover_analysis(snapshot, request())
    assert rejected
    assert result.status == "BLOCKED"
    assert result.earliest_complete_hours is None
    assert result.previous_event_point_id is None
    assert not result.earliest_complete_proven
    assert not any(p.solve.proven_optimal or p.full_coverage for p in result.points)
    assert any("HIGHS_SDK_REJECTED_FIX_COVERAGE_COUNT" in item for item in result.limitations)


def test_secondary_warning_retains_valid_count_incumbent_without_claiming_optimality(monkeypatch):
    original_run = highspy.Highs.run
    original_status = highspy.Highs.getModelStatus
    original_solution = highspy.Highs.getSolution
    calls, interrupted = {}, set()

    def warning_on_secondary(self):
        status = original_run(self)
        calls[self] = calls.get(self, 0) + 1
        if calls[self] == 2:
            interrupted.add(self)
            return highspy.HighsStatus.kWarning
        return status

    def termination(self):
        return highspy.HighsModelStatus.kTimeLimit if self in interrupted else original_status(self)

    def no_secondary_solution(self):
        # A secondary presolve timeout may clear its solution. The real primary
        # solution captured before adding the count equality must remain usable.
        return highspy.HighsSolution() if self in interrupted else original_solution(self)

    monkeypatch.setattr(highspy.Highs, "run", warning_on_secondary)
    monkeypatch.setattr(highspy.Highs, "getModelStatus", termination)
    monkeypatch.setattr(highspy.Highs, "getSolution", no_secondary_solution)
    snapshot = make_recover_profile("BALANCED_FEASIBLE", count=3, as_of=AT)
    result = run_recover_analysis(snapshot, request())
    warned = [p for p in result.points if "SECONDARY_RUN_WARNING" in p.solve.reason]
    assert warned
    assert all(p.plan is not None and p.independent_validation == "PASS" for p in warned)
    assert all(p.solve.status == "FEASIBLE" and not p.solve.proven_optimal for p in warned)
    assert point(result, 8).selected_cohort.numerator == 3
    assert not any("HIGHS_SDK_REJECTED_RUN" in item for item in result.limitations)


def test_real_140_uld_eight_second_sweep_retains_time_limited_valid_points(monkeypatch):
    original = highspy.Highs.run
    warnings = []

    def observe(self):
        status = original(self)
        if status == highspy.HighsStatus.kWarning:
            warnings.append(self.getModelStatus())
        return status

    monkeypatch.setattr(highspy.Highs, "run", observe)
    snapshot = make_snapshot(140, 109, AT)
    result = run_recover_analysis(snapshot, request(
        deadlines_hours=["0", "12", "48"], horizon_hours="48", max_solver_seconds=8))
    assert result.points
    assert any(p.plan is not None for p in result.points)
    assert not any("HIGHS_SDK_REJECTED_RUN" in item for item in result.limitations)
    for p in result.points:
        if "RUN_WARNING" in p.solve.reason:
            assert not p.solve.proven_optimal
        if p.plan is not None:
            assert validate_solution_independently(snapshot, p.plan, decision_time=AT).status == "PASS"
    # This real workload exercises normal limit warnings on the pinned runtime.
    assert highspy.HighsModelStatus.kTimeLimit in warnings
