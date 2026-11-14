# Backup and restore evidence

**Local drill: PASS. Production RPO/RTO and cloud recovery: NOT VERIFIED.**

On 2026-11-10 the lead stopped the isolated synthetic web/API/worker stack,
captured a PostgreSQL custom-format backup and a private object-volume archive,
then restored them into the NEW database
`cargopulse_restore_drill_20261110_141224`. The application database was preserved.

All 15 restored table counts and canonical row digests matched before
reconciliation. 8 private source files matched their SHA-256 object keys and
all 8 referenced imports had restored objects. One actually queued job was
cancelled; unpublished hints were reconciled, sessions/OIDC flows cleared, all
scenarios made non-current and proposed plans stale. Historical decision, snapshot,
policy, import and audit rows retained their digests.

Measured local backup time: 1.599s. Restore plus initial row/object verification:
1.194s. The timed backup/restore/reconciliation section totalled 3.746s, excluding
the subsequent application restart/readiness wait. These are local measurements,
not production RTO or online/PITR RPO evidence.

A subsequent actual ASGI TestClient application used the isolated restored
PostgreSQL with the non-owner app role and extracted restored private objects,
not the original object directory. Anonymous access returned 401; fresh explicit
development login read 8 historical scenarios, and all 7 stored plans were
non-approvable with `STALE_PLAN`, with no missing-artifact or hash blocker. This
probe added a new login/session/audit event only to the isolated restored database,
after the original-history comparison.

Machine evidence: `docs/evidence/restore-drill.json` and
`docs/evidence/restored-api-probe.json`. Reproducible local tool:

```sh
uv run python scripts/restore_drill.py
```

Run only against an isolated development Compose project. It temporarily stops
services, creates a uniquely named restore database and retains private backups in
ignored `.local/backups`. Backups are mode 0600 in a private local directory; this
does not establish encrypted managed backup storage. The restored drill database
is retained for inspection and never promoted automatically.

Production recovery must use encrypted full backups plus managed PITR, verify the
intended region/storage permissions, restore into isolated infrastructure, validate
source objects and immutable history, revoke sessions, reconcile work/outbox and
require refreshed sources before approvals. A named operator must record the
restore event, readiness, actual data-loss window and measured recovery time, then
obtain release approval before routing traffic. Targets remain RPO <=15 minutes
and RTO <=4 hours until demonstrated in that environment.

The final drill used the hardened PostgreSQL image after its collation update.
The earlier drill/probe are preserved separately with `-initial` filenames. The
ASGI probe verifies application/database/object behavior and is not an external
network or hosted-HTTP availability test. Independent fresh-install HTTP/browser
proof is recorded in the separate installation and browser reports.
