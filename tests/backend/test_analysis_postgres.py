"""Actual non-owner RLS, immutable evidence and concurrent SQL analysis claims."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from cargopulse_api.analysis_tables import AnalysisRun
from cargopulse_api.analysis_worker import claim_analysis, process_one_analysis
from cargopulse_api.db import TENANT_A, TENANT_B, scope
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from .conftest import login, post
from .test_analysis_jobs import protect_body
from .test_postgres import pg as pg

pytestmark = pytest.mark.integration


def test_analysis_nonowner_rls_and_input_immutability(pg):
    client, owner = pg
    login(client)
    id = post(client, "/analysis/protect/frontiers", protect_body()).json()["id"]
    factory = client.app.state.factory
    with factory.begin() as db:
        scope(db, TENANT_B)
        assert db.scalar(select(AnalysisRun).where(AnalysisRun.id == id)) is None
    for sql in (
        "UPDATE analysis_runs SET request_hash=repeat('0',64) WHERE id=:id",
        "UPDATE analysis_runs SET input_snapshot='{}'::jsonb WHERE id=:id",
        "DELETE FROM analysis_runs WHERE id=:id",
    ):
        with pytest.raises(DBAPIError), factory.begin() as db:
            scope(db, TENANT_A)
            db.execute(text(sql), {"id": id})
    assert process_one_analysis(factory, "pg-worker")
    result = client.get(f"/api/v1/analysis/{id}").json()
    assert result["status"] == "COMPLETED", result
    with pytest.raises(DBAPIError), factory.begin() as db:
        scope(db, TENANT_A)
        db.execute(text("UPDATE analysis_runs SET result='{}'::jsonb WHERE id=:id"), {"id": id})
    # The protected table is additive; no existing immutable plan/snapshot rows
    # are migrated, relaxed or repurposed to represent this synthetic analysis.
    with owner.connect() as db:
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == "0006"
        assert db.scalar(text("SELECT relforcerowsecurity FROM pg_class WHERE relname='analysis_runs'"))


def test_analysis_concurrent_claim_and_cancellation_fence(pg):
    client, _ = pg
    login(client)
    id = post(client, "/analysis/protect/frontiers", protect_body()).json()["id"]
    factory = client.app.state.factory
    with ThreadPoolExecutor(max_workers=2) as pool:
        claims = list(pool.map(lambda owner: claim_analysis(factory, owner), ("a", "b")))
    assert sum(claim is not None for claim in claims) == 1
    assert post(client, f"/analysis/{id}/cancel", key="cancel").json()["status"] == "CANCELLED"
    with pytest.raises(DBAPIError), factory.begin() as db:
        scope(db, TENANT_A)
        db.execute(text("UPDATE analysis_runs SET status='COMPLETED' WHERE id=:id"), {"id": id})
