from decimal import Decimal

import pytest
from cargopulse_contracts import (
    ProtectAnalysisRequest,
    ProtectAwb,
    ProtectScenario,
    RecoverAnalysisRequest,
    strict_offload_limit,
)
from pydantic import ValidationError


def test_strict_cap_boundary_and_empty_denominator():
    assert strict_offload_limit(1000, Decimal("0.05")) == 49
    assert strict_offload_limit(20, Decimal("0.05")) == 0
    assert strict_offload_limit(0, Decimal("0.05")) == -1


def test_full_awb_distinct_cohort_and_decimal_boundary():
    awb = ProtectAwb(id="AWB-1", actual_mass_kg="5", volume_m3="1")
    with pytest.raises(ValidationError):
        ProtectScenario(awbs=[awb, awb], payload_kg="10", volume_m3="2")
    with pytest.raises(ValidationError):
        ProtectAwb(id="AWB-1", actual_mass_kg=5.0, volume_m3="1")
    with pytest.raises(ValidationError):
        ProtectAwb(id="AWB-1", actual_mass_kg="5", volume_m3="1", eligible=False)
    scenario = ProtectScenario(awbs=[awb], payload_kg="10", volume_m3="2")
    req = ProtectAnalysisRequest(scenario=scenario)
    assert req.model_dump(mode="json")["offload_cap"] == "0.05"
    assert scenario.split_rule == "FULL_AWB_ONLY"
    assert scenario.scope == "AGGREGATE_SYNTHETIC_ONLY"


def test_server_compute_bounds_and_fixed_horizon():
    scenario = ProtectScenario(awbs=[], payload_kg="0", volume_m3="0")
    for override in ({"max_points": 25}, {"max_solver_seconds": 61}, {"offload_cap": "0"}):
        with pytest.raises(ValidationError):
            ProtectAnalysisRequest(scenario=scenario, **override)
    base = {"scenario_id": "10000000-0000-4000-8000-000000000001"}
    for override in ({"horizon_hours": "169"}, {"deadlines_hours": ["0", "0"]},
                     {"deadlines_hours": ["49"]}, {"milestone": "ACTUALLY_DELIVERED"}):
        with pytest.raises(ValidationError):
            RecoverAnalysisRequest(**base, **override)
    request = RecoverAnalysisRequest(**base)
    assert request.denominator_scope == "ALL_AFFECTED_ULD"
    assert request.milestone == "PROPOSED_LAST_ARRIVAL"
