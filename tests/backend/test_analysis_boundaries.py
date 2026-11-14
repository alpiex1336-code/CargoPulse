"""Development-only sandbox, independent rejection and bounded compute admission."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

from cargopulse_api.main import principal
from cargopulse_contracts import Principal
from fastapi.testclient import TestClient

from .conftest import login


def test_protect_does_not_execute_in_production(client, monkeypatch):
    import cargopulse_protect

    def forbidden(*args, **kwargs):
        raise AssertionError("Production must not run the synthetic planner")

    monkeypatch.setattr(cargopulse_protect, "plan_with_optimizer", forbidden)
    client.app.dependency_overrides[principal] = lambda: Principal(
        subject="test-manager", tenant_id="10000000-0000-4000-8000-000000000001",
        roles=["manager"], auth_mode="oidc"
    )
    object.__setattr__(client.app.state.settings, "environment", "production")
    assert client.get("/api/v1/protect/sandbox").status_code == 404


def test_independent_sandbox_failure_is_not_a_displayable_plan(client, monkeypatch):
    import cargopulse_protect

    login(client)
    real = cargopulse_protect.plan_with_optimizer
    monkeypatch.setattr(cargopulse_protect, "plan_with_optimizer", lambda flight: (
        {"FORGED-SHIPMENT"}, {"status": "OPTIMAL", "solve_ms": 1}
    ))
    failed = client.get("/api/v1/protect/sandbox")
    assert failed.status_code == 503
    assert failed.json()["code"] == "SANDBOX_PLAN_UNAVAILABLE"
    monkeypatch.setattr(cargopulse_protect, "plan_with_optimizer", real)
    recovered = client.get("/api/v1/protect/sandbox")
    assert recovered.status_code == 200
    assert recovered.json()["model_version"] == "synthetic-awb-selection-v1"


def test_concurrent_analysis_fails_fast_and_recovers(client, monkeypatch):
    import cargopulse_protect

    login(client)
    token = client.cookies.get("cp_session")
    entered, release = Event(), Event()
    real = cargopulse_protect.plan_with_optimizer

    def held(flight):
        entered.set()
        assert release.wait(10), "Test did not release the bounded calculation"
        return real(flight)

    monkeypatch.setattr(cargopulse_protect, "plan_with_optimizer", held)

    # Child clients share the started ASGI app without re-entering its lifespan.
    def request():
        actor = TestClient(client.app)
        try:
            return actor.get("/api/v1/protect/sandbox", headers={"Cookie": "cp_session=" + token})
        finally:
            actor.close()

    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(request)
        try:
            assert entered.wait(10)
            busy = client.get("/api/v1/protect/sandbox")
            assert busy.status_code == 429
            assert busy.json()["code"] == "ANALYSIS_BUSY"
        finally:
            release.set()
        assert pending.result(timeout=10).status_code == 200
