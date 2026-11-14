"""Metric mutations cannot hide behind a valid underlying movement plan."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

import pytest
from cargopulse_contracts import RecoverAnalysisRequest
from cargopulse_optimizer.deadlines import run_recover_analysis
from cargopulse_validation.deadline_analysis import validate_deadline_analysis

from packages.domain_fixtures.analysis_profiles import make_recover_profile


@pytest.fixture(scope="module")
def evidence():
    snapshot = make_recover_profile("BALANCED_FEASIBLE", 109, 3, datetime(2026, 11, 14, tzinfo=timezone.utc))
    request = RecoverAnalysisRequest(scenario_id=UUID(int=1), deadlines_hours=["0", "4", "6", "8"],
                                     horizon_hours="8", max_solver_seconds=5)
    result = run_recover_analysis(snapshot, request)
    assert validate_deadline_analysis(snapshot, request, result, snapshot.as_of) == []
    return snapshot, request, result


@pytest.mark.parametrize("mutation", ["count", "denominator", "full", "deadline", "curve", "cohort", "previous"])
def test_independent_analysis_metric_mutations(evidence, mutation):
    snapshot, request, original = evidence
    result = original.model_copy(deep=True)
    point = result.points[-1]
    if mutation == "count":
        object.__setattr__(point.selected_cohort, "numerator", 1)
    elif mutation == "denominator":
        object.__setattr__(point.all_affected, "denominator", 100)
    elif mutation == "full":
        object.__setattr__(point, "full_coverage", False)
    elif mutation == "deadline":
        object.__setattr__(point, "deadline_hours", Decimal(99))
    elif mutation == "curve":
        object.__setattr__(result.fixed_plan_curve[-1], "numerator", 0)
    elif mutation == "cohort":
        object.__setattr__(result, "cohort_ids", [])
    else:
        object.__setattr__(result, "previous_event_point_id", result.earliest_point_id)
    assert validate_deadline_analysis(snapshot, request, result, snapshot.as_of)
