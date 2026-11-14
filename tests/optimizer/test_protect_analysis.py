"""Exact small-enumeration oracle and adversarial independent Protect v2 checks."""

from copy import deepcopy
from decimal import Decimal
from itertools import combinations

import pytest
from cargopulse_contracts import (
    ProtectAnalysisRequest,
    ProtectAwb,
    ProtectPoint,
    ProtectScenario,
    canonical_hash,
)
from cargopulse_protect.analysis import make_protect_scenario, run_protect_analysis
from cargopulse_validation.protect_analysis import validate_protect_point

D = Decimal


def awb(id, mass, volume="0", **kwargs):
    return ProtectAwb(id=id, actual_mass_kg=D(mass), volume_m3=D(volume), **kwargs)


def scenario(rows, mass="10", volume="10", **kwargs):
    return ProtectScenario(awbs=rows, payload_kg=D(mass), volume_m3=D(volume), **kwargs)


def run(s, cap="1", max_points=12):
    return run_protect_analysis(ProtectAnalysisRequest(
        scenario=s, offload_cap=D(cap), max_points=max_points, max_solver_seconds=10,
    ))


def oracle(s):
    """No model or production checker reuse: enumerate exact feasible subsets."""
    result = []
    for length in range(len(s.awbs) + 1):
        for selected in combinations(s.awbs, length):
            ids = {a.id for a in selected}
            if any((a.guaranteed or a.frozen_loaded) and a.id not in ids for a in s.awbs):
                continue
            if any(not a.eligible for a in selected):
                continue
            mass = s.fixed_tare_kg + sum((a.actual_mass_kg + a.packaging_mass_kg for a in selected), D(0))
            volume = sum((a.volume_m3 for a in selected), D(0))
            if mass > s.payload_kg or volume > s.volume_m3:
                continue
            chargeable = sum((max(a.actual_mass_kg + a.packaging_mass_kg,
                                  a.volume_m3 * s.volumetric_kg_per_m3) for a in selected), D(0))
            priority = sum(a.service_priority for a in selected)
            churn = sum((a.id in ids) != a.previous_loaded for a in s.awbs)
            result.append((ids, (length, priority, chargeable, -churn)))
    return result


def point(result, id):
    return next(p for p in result.points if p.id == id)


def test_modes_match_brute_force_with_real_two_objective_tradeoff():
    # Two small AWBs carry more units; one dense/large AWB carries more chargeable kg.
    s = scenario([awb("small-a", "4"), awb("small-b", "4"), awb("large", "10")])
    result = run(s, ".8", max_points=6)
    exact = oracle(s)
    minimum = point(result, result.minimum_point_id)
    best_a = max(score for _, score in exact)
    assert minimum.selected_awb_ids == ["small-a", "small-b"]
    assert (3 - minimum.metrics.offloaded_awb_count, sum(a.service_priority for a in s.awbs if a.id in minimum.selected_awb_ids), minimum.metrics.carried_chargeable_kg, -sum((a.id in minimum.selected_awb_ids) != a.previous_loaded for a in s.awbs)) == best_a
    capped = point(result, result.under_cap_point_id)
    best_b = max((score[2], score[0], score[1], score[3]) for _, score in exact if D(3 - score[0]) < D(".8") * 3)
    assert capped.metrics.carried_chargeable_kg == best_b[0] == D(10)
    frontier = [point(result, id) for id in result.frontier_point_ids]
    assert {(p.metrics.offloaded_awb_count, p.metrics.carried_chargeable_kg) for p in frontier} == {(1, D(8)), (2, D(10))}
    assert all(validate_protect_point(s, p, D(".8")) == [] for p in [*result.points, result.baseline])
    assert result.status == "COMPLETED" and result.minimum_offload_proven
    assert all(p.solve.proven_optimal for p in result.points)
    assert len(result.points) <= 6


def test_service_priority_precedes_chargeable_only_for_mode_a():
    s = scenario([awb("priority", "3", service_priority=10), awb("weight", "10", service_priority=1)])
    result = run(s, ".9", max_points=4)
    assert point(result, result.minimum_point_id).selected_awb_ids == ["priority"]
    assert point(result, result.under_cap_point_id).selected_awb_ids == ["weight"]
    assert [point(result, id).metrics.carried_chargeable_kg for id in result.frontier_point_ids] == [D(10)]


def test_equal_objective_alignment_has_one_nondominated_point_not_an_invented_curve():
    s = scenario([awb("a", "1"), awb("b", "1"), awb("c", "1")], mass="3")
    result = run(s, ".05")
    assert result.minimum_possible_offloaded == 0
    assert len(result.frontier_point_ids) == 1
    assert point(result, result.frontier_point_ids[0]).metrics.carried_chargeable_kg == D(3)
    assert "SAMPLED" in result.frontier_scope


@pytest.mark.parametrize("seed", range(8))
def test_small_random_profiles_match_exhaustive_lexicographic_oracle(seed):
    s = make_protect_scenario("CAPACITY_PRESSURE", seed, 7, D(1))
    exact = oracle(s)
    result = run(s, ".8", max_points=5)
    minimum = point(result, result.minimum_point_id)
    picked = set(minimum.selected_awb_ids)
    score = next(score for ids, score in exact if ids == picked)
    assert score == max(score for _, score in exact)
    capped = point(result, result.under_cap_point_id)
    capped_score = next(score for ids, score in exact if ids == set(capped.selected_awb_ids))
    expected = max((v[2], v[0], v[1], v[3]) for _, v in exact if D(7 - v[0]) < D(".8") * 7)
    assert (capped_score[2], capped_score[0], capped_score[1], capped_score[3]) == expected


@pytest.mark.parametrize(("capacity", "expected_offloaded", "cap_ok"), [("951", 49, True), ("950", 50, False)])
def test_49_of_1000_passes_and_50_fails_strict_five_percent(capacity, expected_offloaded, cap_ok):
    s = scenario([awb(f"awb-{i}", "1") for i in range(1000)], mass=capacity)
    result = run(s, ".05", max_points=2)
    minimum = point(result, result.minimum_point_id)
    assert minimum.metrics.offloaded_awb_count == expected_offloaded
    assert minimum.cap_compliant is cap_ok
    assert result.minimum_possible_offloaded == expected_offloaded
    assert (result.under_cap_point_id is not None) is cap_ok
    assert result.status == ("COMPLETED" if cap_ok else "CAP_INFEASIBLE")


def test_zero_denominator_and_zero_capacity_have_distinct_truthful_statuses():
    empty = run(scenario([], mass="0", volume="0"))
    assert empty.status == "UNDEFINED" and empty.points == [] and empty.baseline is None
    s = scenario([awb("a", "1")], mass="0", volume="0")
    zero = run(s, ".05")
    assert zero.status == "CAP_INFEASIBLE" and zero.minimum_possible_offloaded == 1
    assert point(zero, zero.minimum_point_id).metrics.offload_awb_rate == D(1)


@pytest.mark.parametrize("kwargs", [{"guaranteed": True}, {"frozen_loaded": True}])
def test_infeasible_obligations_are_not_silently_relaxed(kwargs):
    s = scenario([awb("required", "11", **kwargs)])
    result = run(s)
    assert result.status == "INFEASIBLE" and result.points == [] and result.baseline is None


def test_frozen_loaded_and_packaging_tare_are_hard_actual_mass_constraints():
    s = scenario([awb("fixed", "4", frozen_loaded=True, packaging_mass_kg=D(1)), awb("other", "5")], fixed_tare_kg=D(2))
    result = run(s)
    minimum = point(result, result.minimum_point_id)
    assert minimum.selected_awb_ids == ["fixed"]
    assert minimum.metrics.actual_loaded_mass_kg == D(7)
    assert minimum.metrics.carried_chargeable_kg == D(5)
    assert minimum.metrics.uld_count is None and minimum.metrics.position_capacity is None
    assert result.baseline.selected_awb_ids == ["fixed"]


def test_chargeable_tariff_and_volume_cannot_be_used_as_structural_mass():
    s = scenario([awb("volumetric", "1", "2"), awb("dense", "6", "0")], mass="5", volume="2")
    result = run(s)
    p = point(result, result.minimum_point_id)
    assert p.selected_awb_ids == ["volumetric"]
    assert p.metrics.carried_chargeable_kg == D(334)
    assert p.metrics.actual_loaded_mass_kg == D(1)


def test_eligibility_missing_evidence_remains_in_original_denominator_and_omissions():
    s = scenario([awb("ok", "1"), awb("unknown", "1", eligible=False, exclusion_reasons=["MISSING_EVIDENCE"])])
    result = run(s, ".05")
    p = point(result, result.minimum_point_id)
    assert p.metrics.booked_awb_count == 2 and p.metrics.offloaded_awb_count == 1
    assert p.omitted_reasons["unknown"] == ["MISSING_EVIDENCE"]
    assert result.status == "CAP_INFEASIBLE"


def test_churn_breaks_equal_count_priority_and_weight_ties():
    s = scenario([awb("a-new", "5"), awb("z-kept", "5", previous_loaded=True)], mass="5")
    result = run(s)
    assert point(result, result.minimum_point_id).selected_awb_ids == ["z-kept"]


def test_capacity_contraction_changes_input_hash_and_requires_new_selection():
    original = scenario([awb("a", "5"), awb("b", "5")])
    reduced = original.model_copy(update={"payload_kg": D(5)})
    a, b = run(original), run(reduced)
    assert a.scenario_hash != b.scenario_hash
    assert point(a, a.minimum_point_id).metrics.offloaded_awb_count == 0
    assert point(b, b.minimum_point_id).metrics.offloaded_awb_count == 1
    assert validate_protect_point(reduced, point(a, a.minimum_point_id), D(1))


def test_identical_inputs_are_deterministic_and_policy_hash_is_exact_contract():
    s = make_protect_scenario("CAPACITY_PRESSURE", 109, 12, D(1))
    a, b = run(s, ".3", max_points=5), run(s, ".3", max_points=5)
    assert [(p.id, p.selected_awb_ids, p.metrics) for p in a.points] == [(p.id, p.selected_awb_ids, p.metrics) for p in b.points]
    assert a.frontier_point_ids == b.frontier_point_ids
    assert a.policy_hash == canonical_hash({"version": s.policy_version, "tariff": s.tariff_version, "volumetric_kg_per_m3": str(s.volumetric_kg_per_m3), "scope": s.scope, "split_rule": s.split_rule})


@pytest.mark.parametrize("profile", ["BALANCED_FEASIBLE", "CAPACITY_PRESSURE", "CONNECTION_SHOCK", "DG_COLD_CHAIN_RESTRICTED", "MISSING_EVIDENCE", "ADVERSARIAL_EDGE_CASES"])
def test_profiles_are_seeded_versioned_and_explicitly_scoped(profile):
    a = make_protect_scenario(profile, 42, 12, D(1))
    assert a == make_protect_scenario(profile, 42, 12, D(1))
    assert a.scope == "AGGREGATE_SYNTHETIC_ONLY" and a.generator_version == "protect-profiles-v2"
    result = run(a, ".05", max_points=3)
    if profile == "BALANCED_FEASIBLE":
        assert result.minimum_possible_offloaded == 0
    if profile == "ADVERSARIAL_EDGE_CASES":
        assert result.status == "INFEASIBLE"
    if profile in {"DG_COLD_CHAIN_RESTRICTED", "MISSING_EVIDENCE", "CONNECTION_SHOCK"}:
        assert any(not x.eligible for x in a.awbs)
        assert result.minimum_possible_offloaded > 0


@pytest.mark.parametrize("kwargs", [{"count": 1201}, {"count": -1}, {"count": True}, {"seed": -1}, {"capacity_factor": D("NaN")}, {"capacity_factor": D(31)}, {"profile": "UNKNOWN"}])
def test_generator_rejects_unsafe_dimensions(kwargs):
    args = dict(profile="BALANCED_FEASIBLE", seed=1, count=4, capacity_factor=D(1))
    with pytest.raises(ValueError):
        make_protect_scenario(**(args | kwargs))


@pytest.mark.parametrize("mutation", [
    lambda p: p["selected_awb_ids"].append("forged"),
    lambda p: p["selected_awb_ids"].append(p["selected_awb_ids"][0]),
    lambda p: p["metrics"].update(carried_chargeable_kg="999"),
    lambda p: p["metrics"].update(actual_loaded_mass_kg="0"),
    lambda p: p["metrics"].update(offloaded_awb_count=2),
    lambda p: p.update(cap_compliant=False),
    lambda p: p.update(independent_validation="FAIL"),
    lambda p: p.update(omitted_reasons={"invented": ["FAKE"]}),
    lambda p: p["solve"].update(status="INFEASIBLE"),
    lambda p: p["solve"].update(gap="1"),
    lambda p: p.update(id="forged-point"),
    lambda p: p.update(offload_budget=999),
    lambda p: p["solve"].update(best_bound="0"),
])
def test_public_validator_rejects_mutated_point_without_trusting_producer(mutation):
    s = scenario([awb("a", "2"), awb("b", "2")])
    result = run(s, ".05", max_points=2)
    data = deepcopy(point(result, result.minimum_point_id).model_dump(mode="json"))
    mutation(data)
    forged = ProtectPoint.model_validate(data)
    assert validate_protect_point(s, forged, D(".05"))


def test_cancellation_callback_propagates_without_a_completed_result():
    class Cancelled(Exception):
        pass
    def progress(percent):
        if percent > 0:
            raise Cancelled("cancelled")
    with pytest.raises(Cancelled):
        run_protect_analysis(ProtectAnalysisRequest(scenario=scenario([awb("a", "1")])), progress)


def test_total_budget_exhaustion_is_partial_not_an_optimum(monkeypatch):
    import cargopulse_protect.analysis as engine
    tick = iter([0, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70])
    monkeypatch.setattr(engine, "monotonic", lambda: next(tick, 100))
    result = run(scenario([awb("a", "1")]), ".05", max_points=2)
    assert result.status == "PARTIAL" and not result.minimum_offload_proven
    assert result.minimum_possible_offloaded is None and result.under_cap_point_id is None


def test_unrepresentable_tariff_precision_is_explicit_not_silently_rounded():
    s = scenario([awb("precise", "0", ".000001")], volumetric_kg_per_m3=D(".000001"))
    result = run(s)
    assert result.status == "PARTIAL" and result.points == []
    assert any("UNREPRESENTABLE_EXACT_TARIFF_PRECISION" in reason for reason in result.limitations)


def test_progress_is_monotone_across_lexicographic_stages_and_grid_points():
    values = []
    request = ProtectAnalysisRequest(scenario=scenario([awb("a", "1"), awb("b", "2")]), max_points=4)
    run_protect_analysis(request, values.append)
    assert values == sorted(values) and values[0] == 0 and values[-1] == 100


def test_solver_row_rejection_cannot_silently_remove_hard_constraints(monkeypatch):
    import highspy
    monkeypatch.setattr(highspy.Highs, "addRow", lambda *args: highspy.HighsStatus.kError)
    result = run(scenario([awb("a", "4"), awb("b", "4")], mass="5"))
    assert result.status == "PARTIAL" and result.points == []
    assert result.minimum_possible_offloaded is None
    assert any("SOLVER_HARD_CONSTRAINT_REJECTED" in message for message in result.limitations)


def test_feasible_incumbents_never_claim_an_optimum_when_solver_is_time_limited(monkeypatch):
    import highspy
    # Keep actual feasible solver assignments; inject only the termination evidence.
    monkeypatch.setattr(highspy.Highs, "getModelStatus", lambda _: highspy.HighsModelStatus.kTimeLimit)
    result = run(scenario([awb("a", "1"), awb("b", "2")]), max_points=3)
    assert result.status == "PARTIAL" and result.points
    assert not result.minimum_offload_proven and result.minimum_possible_offloaded is None
    assert all(p.solve.status == "FEASIBLE" and not p.solve.proven_optimal for p in result.points)


def test_independent_validator_rejects_exact_mass_violation_without_float_tolerance():
    from cargopulse_validation.protect_analysis import check_protect_selection
    s = scenario([awb("almost", "1.000001")], mass="1")
    check = check_protect_selection(s, ["almost"])
    assert "PAYLOAD_MASS_EXCEEDED" in check.findings


def test_unrepresentable_mutated_selection_is_rejected_with_a_finding_not_an_exception():
    s = scenario([awb("large-a", "999999999"), awb("large-b", "999999999")], mass="999999999")
    normal = run(scenario([awb("large-a", "1"), awb("large-b", "1")]))
    forged = point(normal, normal.minimum_point_id)
    assert "EXACT_METRICS_OUTSIDE_CONTRACT_RANGE" in validate_protect_point(s, forged, D(1))


def test_under_cap_budget_cannot_be_forged_even_when_selection_happens_to_comply():
    s = scenario([awb("a", "1"), awb("b", "1")])
    result = run(s, ".05", max_points=2)
    data = point(result, result.under_cap_point_id).model_dump(mode="json")
    data["offload_budget"] = 1
    assert "UNDER_CAP_BUDGET_DOES_NOT_MATCH_POLICY" in validate_protect_point(s, ProtectPoint.model_validate(data), D(".05"))


def test_required_ineligible_awb_is_infeasible_instead_of_loading_without_evidence():
    s = scenario([awb("blocked", "1", guaranteed=True, eligible=False, exclusion_reasons=["STALE_EVIDENCE"])])
    result = run(s)
    assert result.status == "INFEASIBLE" and result.points == []
