# Run CargoPulse locally

This is a real synthetic recovery application, not a live airline connection.
Protect and all external operational writes are disabled. See `RELEASE_REPORT.md`
for the exact verification/release status; local success is not L1 publication.

## Docker path

Requirements: Docker Engine/Compose, at least 4 GB available memory, and loopback
port 3000. No airline or SaaS account is needed for explicit development identities.

```sh
python3 scripts/configure_local.py
docker compose up --build -d
docker compose logs --tail=100 migrate api worker web
```

Open http://localhost:3000 . The one-shot migration service provisions a separate
non-owner app database role and labelled development identities. The API/worker
use this role with per-transaction tenant context. Only the web port is published,
bound to loopback. JSON/CSV uploads and solver jobs persist in named volumes.

The local object adapter stores immutable private files with mode 0600 on a private
volume. Production uses the S3-compatible adapter with SSE and scoped workload
credentials; the local file adapter is not evidence of an S3 deployment test.

Login as `steward`, load the synthetic fixture or import a valid JSON/controlled
CSV, validate and commit it. Login as `controller` or `manager`, create the scenario,
inspect excluded arcs, run the solver, compare baselines and review the proposed
assignments. Confirm current snapshot/plan hashes and a reason to record an in-app
decision. Download JSON/CSV/PDF evidence and inspect the audit as auditor/manager.
Policy drafts require a different manager reviewer; the development profile has
`manager` and `manager-reviewer` for that test. Production has no built-in accounts.

```sh
docker compose stop
docker compose start
```

Stopping preserves volumes. Do not run `down --volumes` on any data you need.

## Native development path

Use Python 3.12.16, Node 24.22.2, uv and npm. Install the Python interpreter first;
uv 0.12.19 may need `--python /path/to/python3.12` for this patch. Install exactly the locks:

```sh
uv sync --frozen
npm ci
export PYTHONPATH=packages/contracts/python:services/api:services/worker:.
```

Provision an isolated PostgreSQL database and Redis, then set `APP_ENV=development`,
`ENABLE_DEVELOPMENT_AUTH=true`, `APP_BASE_URL=http://localhost:3000`, `DATABASE_URL`,
`REDIS_URL`, `OBJECT_STORE_ROOT` and `API_INTERNAL_URL=http://127.0.0.1:8000`.
Set `CARGOPULSE_ENV=development` for the web development identity selector. Run
migrations as the schema owner, provision grants/identities, then run API/worker
with a non-owner, non-BYPASSRLS database role as described in the deployment runbook.

```sh
make migrate
make api
make worker
npm run dev
```

Use separate terminals for the long-running processes. `AUTO_CREATE_SCHEMA` is a
unit-test convenience, not a release migration path. Never enable development auth
or expose the local trust-authenticated PostgreSQL cluster on a public interface.

## Verification commands

```sh
uv run pytest
uv run ruff check services packages scripts tests
npm run typecheck
npm run build
make contracts
npm run e2e
```

Integration tests require the documented PostgreSQL/Redis environment; skipped tests
do not constitute passing integration evidence. E2E requires a real running API,
worker and web server. Browser screenshots are supplementary to API/database proof.

## Complete local test environment

Use a separate loopback PostgreSQL test server on port 55432 with the development
schema owner `cargopulse` and trust authentication confined to that isolated test
server. Redis tests use loopback port 56379. Never point these destructive fixture
suites at an application or production database.

```sh
export PYTHONPATH=packages/contracts/python:services/api:services/worker:.
uv run python scripts/provision_test_databases.py
export BACKEND_TEST_DATABASE_URL=postgresql+psycopg://cargopulse_app@127.0.0.1:55432/cargopulse_backend_test
export OBSERVABILITY_TEST_DATABASE_URL=postgresql+psycopg://cargopulse_app@127.0.0.1:55432/cargopulse_observability_backend_test
export CARGOPULSE_QA_WEB_URL=http://localhost:3000
uv run pytest
export CARGOPULSE_E2E_URL=http://localhost:3000
npx playwright install chromium
npm run e2e
```

The release QA fixture also uses its own `cargopulse_releaseqa_test`; the provision
script creates/migrates all three isolated databases. Observability tests explicitly
reset only their dedicated schema and decode real loopback OTLP protobuf requests.

With an isolated development Compose stack, the following drills stop/restart
services and therefore temporarily interrupt its local UI:

```sh
uv run python scripts/verify_runtime.py --base-url http://localhost:3000
uv run python scripts/restore_drill.py
```

The restore creates a new database and preserves the source database. It retains
private backups in `.local/backups`; never commit or publish backup contents.
See `RESTORE_DRILL.md` for measured scope and production recovery prerequisites.
