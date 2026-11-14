"""Replay sampling and held-evidence acceleration match full gate enumeration."""

from datetime import timedelta
from decimal import Decimal

import pytest
from cargopulse_optimizer import compute_urgency_delta, urgency_decision_times
from cargopulse_optimizer.candidates import _build_feasible_paths

from packages.domain_fixtures.generator import make_snapshot


def assert_matches_enumeration(snapshot, times, held):
    evidence = snapshot.as_of if held else None
    base = _build_feasible_paths(snapshot, prune=False, evidence_time=evidence)
    actual = {(p.cargo_unit_id, p.decision_at): p for p in compute_urgency_delta(
        snapshot, times, hold_evidence=held
    )}
    for at in times:
        current = _build_feasible_paths(snapshot, at, prune=False, evidence_time=evidence)
        for unit in snapshot.cargo_units:
            before = [p.weighted_delay_hours for p in base.paths if p.cargo_unit_id == unit.id]
            after = [p.weighted_delay_hours for p in current.paths if p.cargo_unit_id == unit.id]
            point = actual[unit.id, at]
            assert point.status == ("COMPLIANT_PATH" if after else "NO_COMPLIANT_PATH")
            expected = max(Decimal(0), min(after) - min(before)) if after and before else None
            assert point.delta_weighted_hours == expected


@pytest.mark.parametrize("seed", [1, 42, 101, 777])
@pytest.mark.parametrize("held", [False, True])
def test_replay_matches_full_gates_at_actual_deadlines(seed, held):
    snapshot = make_snapshot(8, seed)
    paths = _build_feasible_paths(snapshot, prune=False).paths
    deadlines = sorted({p.cutoff_at for p in paths})[:4]
    times = sorted({snapshot.as_of, snapshot.valid_until,
                    *(t + timedelta(microseconds=1) for t in deadlines)})
    assert_matches_enumeration(snapshot, times, held)
    sampled = urgency_decision_times(snapshot, hold_evidence=held)
    assert all(t + timedelta(microseconds=1) in sampled for t in deadlines)


def test_held_equipment_must_still_cover_handling_completion():
    snapshot = make_snapshot(8, 101)
    path = _build_feasible_paths(snapshot, prune=False).paths[0]
    window = next(w for w in snapshot.handling_windows if w.id == path.legs[0].handling_window_id)
    unit = next(u for u in snapshot.cargo_units if u.id == path.cargo_unit_id)
    boundary = max(unit.ready_at, window.start_at, snapshot.as_of) + timedelta(minutes=1)
    duration = timedelta(seconds=snapshot.policy.handling_seconds)
    assert boundary < path.cutoff_at
    changed = window.model_copy(update={"equipment_verification":
        window.equipment_verification.model_copy(update={"valid_until": boundary + duration})})
    snapshot = snapshot.model_copy(update={"handling_windows": [
        changed if w.id == window.id else w for w in snapshot.handling_windows
    ]})
    assert boundary in urgency_decision_times(snapshot, hold_evidence=True)
    assert_matches_enumeration(snapshot, [snapshot.as_of, boundary - timedelta(microseconds=1),
                                         boundary, boundary + timedelta(microseconds=1)], True)


def test_dense_replay_is_explicitly_rejected_not_silently_sampled():
    snapshot = make_snapshot(8)
    window = snapshot.handling_windows[0]
    windows = [window.model_copy(update={"id": f"DENSE-{i}",
        "end_at": snapshot.as_of + timedelta(minutes=60 + i)}) for i in range(70)]
    snapshot = snapshot.model_copy(update={"handling_windows": windows})
    with pytest.raises(ValueError, match="URGENCY_EVENT_LIMIT"):
        urgency_decision_times(snapshot, hold_evidence=True)


def test_supported_maximum_held_replay_has_one_result_per_unit_and_time():
    snapshot = make_snapshot(1200, 101)
    times = urgency_decision_times(snapshot, hold_evidence=True)
    points = compute_urgency_delta(snapshot, times, hold_evidence=True)
    assert len(points) == len(times) * 1200
    assert all(p.delta_weighted_hours is None or p.delta_weighted_hours.is_finite() for p in points)
