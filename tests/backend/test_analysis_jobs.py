"""Analysis commands use real sessions, SQL persistence and the worker process."""

from datetime import timedelta

from cargopulse_api.analysis_tables import AnalysisRun
from cargopulse_api.analysis_worker import _leased, claim_analysis, process_one_analysis
from cargopulse_api.db import TENANT_A, scope, utcnow
from cargopulse_api.tables import AuditRow
from sqlalchemy import select

from .conftest import login, post, scenario


def protect_body():
    return {"scenario": {"awbs": [
        {"id": "AWB-A", "actual_mass_kg": "5", "volume_m3": "1"},
        {"id": "AWB-B", "actual_mass_kg": "4", "volume_m3": "1"},
    ], "payload_kg": "10", "volume_m3": "2"}, "max_solver_seconds": 5, "max_points": 3}


def test_analysis_session_csrf_rbac_and_development_boundary(client):
    from cargopulse_api.main import principal
    from cargopulse_contracts import Principal
    assert client.get("/api/v1/analysis").status_code == 401
    login(client, "auditor")
    assert post(client, "/analysis/protect/frontiers", protect_body()).status_code == 403
    login(client, "controller")
    client.headers["X-CSRF-Token"] = "forged"
    assert post(client, "/analysis/protect/frontiers", protect_body()).status_code == 403
    login(client, "controller")
    client.app.dependency_overrides[principal] = lambda: Principal(
        subject="test-manager", tenant_id=TENANT_A, roles=["manager"], auth_mode="oidc",
    )
    object.__setattr__(client.app.state.settings, "environment", "production")
    assert post(client, "/analysis/protect/frontiers", protect_body()).status_code == 404
    assert client.get("/api/v1/analysis/protect/fixture").status_code == 404


def test_analysis_idempotency_tenant_scope_cancel_and_audit(client):
    login(client, "controller")
    first = post(client, "/analysis/protect/frontiers", protect_body())
    assert first.status_code == 202, first.text
    run = first.json()
    assert post(client, "/analysis/protect/frontiers", protect_body()).json() == run
    changed = protect_body() | {"offload_cap": "0.1"}
    assert post(client, "/analysis/protect/frontiers", changed).status_code == 409
    assert client.get(f"/api/v1/analysis/{run['id']}/export").status_code == 409
    login(client, "controller-b")
    assert client.get(f"/api/v1/analysis/{run['id']}").status_code == 404
    assert post(client, f"/analysis/{run['id']}/cancel").status_code == 404
    assert client.get("/api/v1/analysis").json()["items"] == []
    login(client, "controller")
    cancelled = post(client, f"/analysis/{run['id']}/cancel", key="cancel")
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "CANCELLED"
    assert not process_one_analysis(client.app.state.factory)
    with client.app.state.factory() as db:
        events = list(db.scalars(select(AuditRow.action)))
        assert "analysis.protect.create" in events and "analysis.cancel" in events


def test_expired_lease_fences_old_worker_and_retries_from_sql(client):
    login(client, "controller")
    run = post(client, "/analysis/protect/frontiers", protect_body()).json()
    factory = client.app.state.factory
    tenant, id, old_lease = claim_analysis(factory, "same-worker")
    assert id == run["id"]
    with factory.begin() as db:
        scope(db, tenant)
        db.get(AnalysisRun, id).lease_until = utcnow() - timedelta(seconds=1)
    _, _, new_lease = claim_analysis(factory, "same-worker")
    assert new_lease != old_lease
    with factory.begin() as db:
        scope(db, tenant)
        assert _leased(db, tenant, id, old_lease) is None
        assert _leased(db, tenant, id, new_lease).attempt == 2
    post(client, f"/analysis/{id}/cancel", key="cancel")
    with factory.begin() as db:
        scope(db, tenant)
        assert _leased(db, tenant, id, new_lease) is None


def test_analysis_queue_is_bounded_and_contract_limits_rejected(client):
    login(client)
    for i in range(4):
        assert post(client, "/analysis/protect/frontiers", protect_body(), key=f"q{i}").status_code == 202
    assert post(client, "/analysis/protect/frontiers", protect_body(), key="overflow").status_code == 429
    assert post(client, "/analysis/protect/frontiers", protect_body() | {"max_points": 1000}).status_code == 422


def test_protect_real_process_persists_points_and_export(client):
    login(client)
    run = post(client, "/analysis/protect/frontiers", protect_body()).json()
    assert process_one_analysis(client.app.state.factory, "test-analysis")
    completed = client.get(f"/api/v1/analysis/{run['id']}").json()
    assert completed["status"] == "COMPLETED", completed
    result = completed["result"]
    assert result["minimum_possible_offloaded"] == 0
    assert result["minimum_offload_proven"]
    point = result["points"][0]
    assert client.get(f"/api/v1/analysis/{run['id']}/points/{point['id']}").json() == point
    for format in ("json", "csv"):
        response = client.get(f"/api/v1/analysis/{run['id']}/export?format={format}")
        assert response.status_code == 200 and run["id"] in response.text
        assert "TEAM_SYNTHETIC_UNVERIFIED" in response.text
    assert not process_one_analysis(client.app.state.factory)


def test_recover_real_process_uses_immutable_source(client):
    record, _ = scenario(client)
    response = post(client, "/analysis/recover/deadline-sweeps", {
        "scenario_id": record["id"], "deadlines_hours": ["0", "12", "48"],
        "max_solver_seconds": 8,
    }, key="recover-analysis")
    assert response.status_code == 202, response.text
    id = response.json()["id"]
    assert process_one_analysis(client.app.state.factory)
    run = client.get(f"/api/v1/analysis/{id}").json()
    assert run["status"] == "COMPLETED", run
    assert run["scenario_hash"] == record["snapshot_hash"]
    assert run["result"]["points"]
    for point in run["result"]["points"]:
        if point["plan"]:
            assert point["independent_validation"] == "PASS"


def test_tampered_input_cannot_publish(client):
    login(client)
    run = post(client, "/analysis/protect/frontiers", protect_body()).json()
    with client.app.state.factory.begin() as db:
        scope(db, TENANT_A)
        row = db.get(AnalysisRun, run["id"])
        row.request = row.request | {"offload_cap": "0.9"}
    assert process_one_analysis(client.app.state.factory)
    failed = client.get(f"/api/v1/analysis/{run['id']}").json()
    assert failed["status"] == "FAILED" and failed["error_code"] == "IMMUTABLE_INPUT_MISMATCH"
    assert failed["result"] is None
