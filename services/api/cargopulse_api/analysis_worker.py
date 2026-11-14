"""SQL-polled analysis jobs with process budgets and fenced immutable publication."""

import multiprocessing
from datetime import timedelta
from time import monotonic
from uuid import uuid4

from cargopulse_contracts import (
    ProtectAnalysisRequest,
    ProtectAnalysisResult,
    RecoverAnalysisRequest,
    RecoverAnalysisResult,
    ScenarioSnapshot,
    canonical_hash,
)
from sqlalchemy import or_, select

from . import domain as d
from .analysis_api import protect_policy_hash
from .analysis_tables import AnalysisRun
from .db import aware, lock_tenant, scope, utcnow
from .security import AppError, audit
from .tables import ScenarioRow, Tenant


def _compute(connection, kind, payload, snapshot, at):
    """Spawned child receives only immutable JSON, never DB connections or credentials."""
    try:
        def progress(value):
            connection.send(("progress", max(5, min(90, int(value)))))
        if kind == "PROTECT":
            from cargopulse_protect.analysis import run_protect_analysis
            result = run_protect_analysis(ProtectAnalysisRequest.model_validate(payload), progress)
        else:
            from cargopulse_optimizer.deadlines import run_recover_analysis
            result = run_recover_analysis(
                ScenarioSnapshot.model_validate(snapshot),
                RecoverAnalysisRequest.model_validate(payload),
                decision_time=at, progress=progress,
            )
        connection.send(("result", result.model_dump(mode="json")))
    except Exception:
        # Raw exception messages may include private source records. Keep the
        # persisted/public failure bounded; the parent still records audit evidence.
        connection.send(("error", "ANALYSIS_COMPUTATION_FAILED"))
    finally:
        connection.close()


def claim_analysis(factory, owner):
    with factory() as inventory:
        tenants = list(inventory.scalars(select(Tenant.id).order_by(Tenant.id)))
    cursor = getattr(factory, "_analysis_tenant_cursor", None)
    if cursor in tenants:
        index = tenants.index(cursor) + 1
        tenants = tenants[index:] + tenants[:index]
    for tenant in tenants:
        with factory.begin() as db:
            scope(db, tenant)
            lock_tenant(db, tenant)
            row = db.scalar(select(AnalysisRun).where(
                AnalysisRun.tenant_id == tenant,
                or_(AnalysisRun.status == "QUEUED", (AnalysisRun.status == "RUNNING") &
                    (AnalysisRun.lease_until < utcnow())),
            ).order_by(AnalysisRun.created_at).with_for_update(skip_locked=True).limit(1))
            if row is None:
                continue
            if row.attempt >= 3:
                row.status, row.error_code, row.finished_at = "FAILED", "LEASE_RETRY_EXHAUSTED", utcnow()
                row.lease_owner, row.lease_until = None, None
                audit(db, tenant, "service:worker", "analysis.failed", row.id, "FAILED",
                      str(uuid4()), row.error_code)
                continue
            lease = f"{owner[:55]}:{uuid4()}"
            row.status, row.progress, row.attempt = "RUNNING", 5, row.attempt + 1
            row.lease_owner, row.lease_until = lease, utcnow() + timedelta(seconds=120)
            factory._analysis_tenant_cursor = tenant
            audit(db, tenant, "service:worker", "analysis.started", row.id, "SUCCESS",
                  str(uuid4()), f"attempt={row.attempt}")
            return tenant, row.id, lease
    return None


def _leased(db, tenant, id, lease):
    row = d.get(db, AnalysisRun, id, tenant, True)
    if (row.status != "RUNNING" or row.lease_owner != lease or
            row.lease_until is None or aware(row.lease_until) <= utcnow()):
        return None
    return row


def _recover_current(db, row, request):
    scenario = d.get(db, ScenarioRow, request.scenario_id, row.tenant_id)
    if (not scenario.current or scenario.snapshot_hash != row.scenario_hash or
            scenario.policy_hash != row.policy_hash):
        raise AppError(409, "ANALYSIS_SOURCE_STALE", "Current scenario changed during analysis")
    d.verify_source_artifact(db, scenario.snapshot_id, row.tenant_id)
    snapshot = ScenarioSnapshot.model_validate(row.input_snapshot)
    if canonical_hash(snapshot) != row.scenario_hash or canonical_hash(snapshot.policy) != row.policy_hash:
        raise AppError(409, "IMMUTABLE_INPUT_MISMATCH", "Analysis snapshot hashes do not match")
    d.require_published_policy(db, row.tenant_id, snapshot.policy)
    return snapshot


def _validate_publication(db, row, result):
    if (result.scenario_hash != row.scenario_hash or result.policy_hash != row.policy_hash or
            canonical_hash(row.request) != row.request_hash):
        raise AppError(409, "ANALYSIS_HASH_MISMATCH", "Analysis evidence hashes do not match")
    if row.kind == "PROTECT":
        from cargopulse_validation.protect_analysis import validate_protect_point
        request = ProtectAnalysisRequest.model_validate(row.request)
        if (canonical_hash(request.scenario) != row.scenario_hash or
                protect_policy_hash(request.scenario) != row.policy_hash):
            raise AppError(409, "IMMUTABLE_INPUT_MISMATCH", "Protect scenario changed")
        for point in result.points + ([result.baseline] if result.baseline else []):
            if validate_protect_point(request.scenario, point, request.offload_cap):
                raise AppError(409, "ANALYSIS_VALIDATION_FAILED", "Protect point was quarantined")
    else:
        from cargopulse_validation import validate_solution_independently
        from cargopulse_validation.deadline_analysis import validate_deadline_analysis
        request = RecoverAnalysisRequest.model_validate(row.request)
        snapshot = _recover_current(db, row, request)
        if validate_deadline_analysis(snapshot, request, result, utcnow()):
            raise AppError(409, "ANALYSIS_VALIDATION_FAILED", "Recover counts/plan were quarantined")
        if result.baseline_plan is not None:
            check = validate_solution_independently(snapshot, result.baseline_plan, decision_time=utcnow())
            if check.status != "PASS":
                raise AppError(409, "ANALYSIS_VALIDATION_FAILED", "Baseline was quarantined")


def process_one_analysis(factory, owner=None):
    owner = owner or "analysis-worker"
    claimed = claim_analysis(factory, owner)
    if claimed is None:
        return False
    tenant, id, lease = claimed
    process = parent = child = None
    try:
        with factory() as db:
            scope(db, tenant)
            row = _leased(db, tenant, id, lease)
            if row is None:
                return True
            payload, snapshot, kind = row.request, row.input_snapshot, row.kind
            request = (ProtectAnalysisRequest if kind == "PROTECT" else RecoverAnalysisRequest).model_validate(payload)
            if canonical_hash(request) != row.request_hash:
                raise AppError(409, "IMMUTABLE_INPUT_MISMATCH", "Analysis request hash changed")
            if kind == "RECOVER":
                _recover_current(db, row, request)
            elif not factory.kw.get("info", {}).get("development_seed_allowed", False):
                raise AppError(404, "PROTECT_DEVELOPMENT_ONLY", "Protect worker is development-only")
        context = multiprocessing.get_context("spawn")
        parent, child = context.Pipe(duplex=False)
        process = context.Process(target=_compute, args=(child, kind, payload, snapshot, utcnow()))
        process.start()
        child.close()
        # Includes a fixed, explicit allowance for process startup, candidate
        # enumeration and JSON serialization. The solver has its own smaller budget.
        deadline, last_check, raw = monotonic() + request.max_solver_seconds + 15, 0.0, None
        progress = 5
        while monotonic() < deadline:
            if monotonic() - last_check >= 0.5:
                with factory.begin() as db:
                    scope(db, tenant)
                    row = _leased(db, tenant, id, lease)
                    if row is None:
                        return True
                    row.progress = max(row.progress, progress)
                last_check = monotonic()
            if parent.poll(0.1):
                tag, value = parent.recv()
                if tag == "result":
                    raw = value
                    break
                if tag == "error":
                    raise AppError(503, value, "Analysis process failed")
                progress = max(progress, value)
            elif not process.is_alive():
                raise AppError(503, "ANALYSIS_PROCESS_EXITED", "Analysis stopped without evidence")
        if raw is None:
            raise AppError(503, "ANALYSIS_WALL_BUDGET", "Analysis exceeded its hard process budget")
        result = (ProtectAnalysisResult if kind == "PROTECT" else RecoverAnalysisResult).model_validate(raw)
        with factory.begin() as db:
            scope(db, tenant)
            lock_tenant(db, tenant)
            row = _leased(db, tenant, id, lease)
            if row is None:
                return True
            _validate_publication(db, row, result)
            row.result = result.model_dump(mode="json")
            row.status, row.progress, row.finished_at = "COMPLETED", 100, utcnow()
            row.lease_owner, row.lease_until = None, None
            audit(db, tenant, "service:worker", "analysis.completed", id, "SUCCESS",
                  str(uuid4()), f"result={result.status};hash={canonical_hash(result)}")
    except Exception as exc:
        code = exc.code if isinstance(exc, AppError) else "ANALYSIS_FAILED"
        with factory.begin() as db:
            scope(db, tenant)
            lock_tenant(db, tenant)
            row = _leased(db, tenant, id, lease)
            if row is not None:
                row.status, row.error_code, row.finished_at = "FAILED", code, utcnow()
                row.lease_owner, row.lease_until = None, None
                audit(db, tenant, "service:worker", "analysis.failed", id, "FAILED", str(uuid4()), code)
    finally:
        if process is not None:
            if process.is_alive():
                process.terminate()
            process.join(timeout=2)
            if process.is_alive():
                process.kill()
                process.join(timeout=2)
            process.close()
        for connection in (parent, child):
            if connection is not None:
                connection.close()
    return True
