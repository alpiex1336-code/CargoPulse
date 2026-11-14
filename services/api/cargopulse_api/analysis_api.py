"""Authenticated synthetic analysis commands, tenant-scoped evidence and exports."""

import io
import json
from uuid import UUID, uuid4

from cargopulse_contracts import (
    AnalysisExportRecord,
    AnalysisPage,
    AnalysisRecord,
    AnalysisSummary,
    Profile,
    ProtectAnalysisRequest,
    ProtectPoint,
    ProtectScenario,
    RecoverAnalysisRequest,
    RecoverDeadlinePoint,
    RuleSet,
    ScenarioSnapshot,
    canonical_hash,
)
from fastapi import Depends, Header, Query, Request
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import load_only

from . import domain as d
from .analysis_tables import AnalysisRun
from .controlled_csv import SpreadsheetCSVWriter
from .db import aware, scope, utcnow
from .security import AppError, audit, require
from .tables import PolicyRow, ScenarioRow, SnapshotRow


def protect_policy_hash(scenario):
    return canonical_hash({
        "version": scenario.policy_version, "tariff": scenario.tariff_version,
        "volumetric_kg_per_m3": str(scenario.volumetric_kg_per_m3),
        "scope": scenario.scope, "split_rule": scenario.split_rule,
    })


def record(row):
    data = {
        key: getattr(row, key) for key in AnalysisRecord.model_fields
        if key not in {"evidence_tier", "has_external_write_permission"}
    }
    for key in ("created_at", "finished_at"):
        if data[key] is not None:
            data[key] = aware(data[key])
    return AnalysisRecord.model_validate(data)


def install_analysis_routes(app, config, route, database, principal, read_principal):
    def protect_enabled():
        if config.environment != "development":
            raise AppError(404, "NOT_FOUND", "Protect analysis is development-only")

    def owned(db, id, p, lock=False):
        row = d.get(db, AnalysisRun, id, str(p.tenant_id), lock)
        if row.kind == "PROTECT":
            protect_enabled()
        return row

    def enqueue(db, p, body):
        tenant = str(p.tenant_id)
        scope(db, tenant)
        pending = db.scalar(select(func.count()).select_from(AnalysisRun).where(
            AnalysisRun.tenant_id == tenant, AnalysisRun.status.in_(["QUEUED", "RUNNING"]),
        ))
        if pending >= min(config.max_pending_jobs, 4):
            raise AppError(429, "ANALYSIS_QUEUE_FULL", "Wait for or cancel a pending analysis")
        snapshot = None
        if isinstance(body, ProtectAnalysisRequest):
            scenario_hash = canonical_hash(body.scenario)
            policy_hash = protect_policy_hash(body.scenario)
        else:
            scenario = d.get(db, ScenarioRow, body.scenario_id, tenant)
            if not scenario.current:
                raise AppError(409, "STALE_SCENARIO", "Select the current immutable scenario")
            d.verify_source_artifact(db, scenario.snapshot_id, tenant)
            snapshot = d.get(db, SnapshotRow, scenario.snapshot_id, tenant).payload
            from cargopulse_contracts import ScenarioSnapshot
            parsed = ScenarioSnapshot.model_validate(snapshot)
            d.require_published_policy(db, tenant, parsed.policy)
            scenario_hash, policy_hash = canonical_hash(parsed), canonical_hash(parsed.policy)
        row = AnalysisRun(
            id=str(uuid4()), tenant_id=tenant, kind=body.kind, status="QUEUED", progress=0,
            request_hash=canonical_hash(body), scenario_hash=scenario_hash, policy_hash=policy_hash,
            requested_by=p.subject, request=body.model_dump(mode="json"),
            input_snapshot=snapshot, result=None, attempt=0, created_at=utcnow(),
        )
        db.add(row)
        db.flush()
        return record(row)

    @route("POST", "/analysis/protect/frontiers", AnalysisRecord, 202)
    def create_protect(body: ProtectAnalysisRequest, request: Request,
                       key: str = Header(alias="Idempotency-Key"),
                       db=Depends(database, scope="function"), p=Depends(principal)):
        require(p, "controller", "load_analyst", "manager")
        protect_enabled()
        return d.idempotent(db, request, p, key, "analysis.protect.create", body.model_dump(mode="json"), 202,
                            lambda: enqueue(db, p, body))

    @route("POST", "/analysis/recover/deadline-sweeps", AnalysisRecord, 202)
    def create_recover(body: RecoverAnalysisRequest, request: Request,
                       key: str = Header(alias="Idempotency-Key"),
                       db=Depends(database, scope="function"), p=Depends(principal)):
        require(p, "controller", "manager")
        return d.idempotent(db, request, p, key, "analysis.recover.create", body.model_dump(mode="json"), 202,
                            lambda: enqueue(db, p, body))

    @route("GET", "/analysis/protect/fixture", ProtectScenario)
    def protect_fixture(profile: Profile = "BALANCED_FEASIBLE", seed: int = Query(109, ge=0, le=1_000_000),
                        count: int = Query(50, ge=0, le=1200),
                        capacity_factor: str = Query("1", pattern=r"^(0|[12]?\d)(\.\d{1,3})?$"),
                        p=Depends(read_principal)):
        require(p, "controller", "load_analyst", "manager")
        protect_enabled()
        from decimal import Decimal

        from cargopulse_protect.analysis import make_protect_scenario
        return make_protect_scenario(profile, seed, count, Decimal(capacity_factor))

    @route("GET", "/analysis", AnalysisPage)
    def list_runs(limit: int = Query(20, ge=1, le=50), db=Depends(database, scope="function"),
                  p=Depends(read_principal)):
        scope(db, str(p.tenant_id))
        query = select(AnalysisRun).where(AnalysisRun.tenant_id == str(p.tenant_id))
        if config.environment != "development":
            query = query.where(AnalysisRun.kind != "PROTECT")
        fields = AnalysisSummary.model_fields
        query = query.options(load_only(*(getattr(AnalysisRun, key) for key in fields)))
        summaries = []
        for row in db.scalars(query.order_by(AnalysisRun.created_at.desc()).limit(limit)):
            data = {key: getattr(row, key) for key in fields}
            data["created_at"] = aware(data["created_at"])
            data["finished_at"] = aware(data["finished_at"]) if data["finished_at"] else None
            summaries.append(AnalysisSummary.model_validate(data))
        return AnalysisPage(items=summaries)

    @route("GET", "/fixtures/recover-analysis", ScenarioSnapshot)
    def recover_fixture(profile: Profile = "BALANCED_FEASIBLE", seed: int = Query(109, ge=0, le=1_000_000),
                        count: int = Query(50, ge=1, le=1200),
                        db=Depends(database, scope="function"), p=Depends(read_principal)):
        from packages.domain_fixtures.analysis_profiles import make_recover_profile

        # As with the original fixture route, a generator never publishes policy.
        # Bind the illustrative network to the tenant's already reviewed rules.
        scope(db, str(p.tenant_id))
        row = db.scalar(select(PolicyRow).where(
            PolicyRow.tenant_id == str(p.tenant_id), PolicyRow.state == "PUBLISHED",
        ).order_by(PolicyRow.created_at.desc()).limit(1))
        if row is None:
            raise AppError(409, "POLICY_NOT_PUBLISHED", "Publish reviewed rules before creating fixtures")
        rules = RuleSet.model_validate(row.payload)
        d.require_published_policy(db, str(p.tenant_id), rules)
        source = make_recover_profile(profile, seed, count)
        return source.model_copy(update={"tenant_id": p.tenant_id, "policy": rules})

    @route("GET", "/analysis/{id}", AnalysisRecord)
    def get_run(id: UUID, db=Depends(database, scope="function"), p=Depends(read_principal)):
        return record(owned(db, id, p))

    @route("POST", "/analysis/{id}/cancel", AnalysisRecord)
    def cancel_run(id: UUID, request: Request, key: str = Header(alias="Idempotency-Key"),
                   db=Depends(database, scope="function"), p=Depends(principal)):
        require(p, "controller", "load_analyst", "manager")
        def cancel():
            row = owned(db, id, p, True)
            if row.requested_by != p.subject and "manager" not in p.roles:
                raise AppError(403, "FORBIDDEN", "Only the requester or a manager can cancel")
            if row.status in {"QUEUED", "RUNNING"}:
                row.status, row.finished_at = "CANCELLED", utcnow()
                row.lease_owner, row.lease_until = None, None
            return record(row)
        return d.idempotent(db, request, p, key, "analysis.cancel", {"id": str(id)}, 200, cancel)

    @route("GET", "/analysis/{id}/points/{point_id}", ProtectPoint | RecoverDeadlinePoint)
    def get_point(id: UUID, point_id: str, db=Depends(database, scope="function"), p=Depends(read_principal)):
        row = owned(db, id, p)
        for point in (row.result or {}).get("points", []):
            if point["id"] == point_id:
                return point
        raise AppError(404, "NOT_FOUND", "No independently stored point with that identifier")

    @route("GET", "/analysis/{id}/export", AnalysisExportRecord)
    def export_run(id: UUID, request: Request, format: str = Query("json", pattern="^(json|csv)$"),
                   db=Depends(database, scope="function"), p=Depends(read_principal)):
        row = owned(db, id, p)
        if row.status != "COMPLETED":
            raise AppError(409, "ANALYSIS_NOT_COMPLETE", "Completed immutable evidence is required")
        data = AnalysisExportRecord(
            **record(row).model_dump(), input_snapshot=row.input_snapshot,
        ).model_dump(mode="json")
        audit(db, str(p.tenant_id), p.subject, "analysis.export", row.id, "SUCCESS",
              request.state.correlation_id, format)
        if format == "json":
            content, media = json.dumps(data, indent=2), "application/json"
        else:
            buffer = io.StringIO()
            writer = SpreadsheetCSVWriter(buffer)
            writer.writerow(["analysis_id", "point_id", "scenario_hash", "policy_hash", "request_hash",
                             "kind", "evidence_tier", "independent_validation", "point_json", "request_json", "input_snapshot_json"])
            for point in data["result"]["points"]:
                writer.writerow([data["id"], point["id"], data["scenario_hash"], data["policy_hash"],
                                 data["request_hash"], data["kind"], data["evidence_tier"],
                                 point["independent_validation"], json.dumps(point), json.dumps(data["request"]),
                                 json.dumps(data["input_snapshot"])])
            content, media = buffer.getvalue(), "text/csv"
        return Response(content, media_type=media, headers={
            "Content-Disposition": f'attachment; filename="analysis-{id}.{format}"',
        })
