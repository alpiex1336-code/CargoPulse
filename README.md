# CargoPulse

**English** | [繁體中文](README.zh-Hant.md)

CargoPulse is an air-cargo decision-support application for exploring disruption
recovery and pre-cutoff load planning with synthetic data. It combines a bilingual
Next.js / React workspace, a FastAPI service, PostgreSQL, a durable background
worker, HiGHS optimisation and separately implemented validation.

**Synthetic / not connected.** Recommendations and recorded decisions stay inside
CargoPulse. No airline connector or external operational write is enabled. The
Protect sandbox is available; operational Protect execution remains disabled.
Public L1 release remains **blocked pending acceptance**; local operation and source
publication do not establish airline approval or production readiness.

## See a recovery decision

![CargoPulse Recover plan comparison and decision review on synthetic data](apps/web/evidence/recover-plan-1440.png)

Reproduce the walkthrough locally: open **Recover**, choose a reference disruption, select **Start demo scenario**, and run the solver. Compare the suggested recovery plan with a reference policy, then open the decision sheet to see what an operator would review before recording a decision. The app checks proposed assignments separately from the optimiser.

[Run the demo locally](#run-locally) · [Read the verification evidence and its limits](#verification-and-release-status)

## What is in this version

- **Recover** (`/operations`): generate a seeded Hong Kong hub disruption or import
  source data, validate and commit a snapshot, create a scenario, inspect candidate
  exclusions and urgency, solve and compare reference policies, then review and
  record a human decision. Persistent jobs, JSON/CSV/PDF exports and an audit trail
  support the workflow.
- **Protect** (`/protect`): compare an optimised load selection with priority fill
  for the same synthetic flight and bookings. This stateless sandbox models total
  payload mass and volume. It does not model hold positions, balance, dangerous-goods
  segregation or load-control approval, and stores no operational plan.
- **Proof** (`/proof`): run seeded synthetic comparisons for Recover and Protect.
  Recover revalidates each policy's plan and attempts a separate exhaustive check
  on instances of up to 10 containers, reporting search limits explicitly. Protect
  offers reference-rule calibration and paired flight batches. These are bounded
  model experiments, not proof of airline performance or universal optimality.
- **Updated workspace**: English / Traditional Chinese switching, route and cargo
  visualisations, animated solver and decision views, a presentation tour,
  day/night themes, optional sounds and reduced-effects controls.
- **Governance**: tenant and role checks, immutable source/decision/audit records,
  policy review by a different manager, and private object storage.

Recover counts ULD/container assignments; Protect uses booked shipments/AWBs.
Their denominators and experimental assumptions are different and must not be
combined into one performance claim.

## Run locally

Install Docker Engine with Compose and Python 3, and allow at least 4 GB for the
stack. From the repository root:

```sh
python3 scripts/configure_local.py
docker compose up --build -d
```

Open [CargoPulse on localhost](http://localhost:3000). Setup generates ignored
local database/Redis secrets. Compose exposes only the web port on loopback;
the API, PostgreSQL, Redis and worker stay on its private network.

For an alternate port, use the same setting on every Compose command:

```sh
CARGOPULSE_PORT=3101 docker compose up --build -d
```

Then open [localhost:3101](http://localhost:3101). A second checkout also needs a
separate Compose project name; follow the [isolation instructions](docs/RUNNING.md#isolate-a-second-checkout).
Do not use `down --volumes` if you need to retain local data.

### Try the workspace

1. Sign in with a labelled development identity such as `manager`. Other profiles
   are `steward`, `controller`, `manager-reviewer`, `auditor` and `controller-b`
   (a separate tenant). Production configuration has no development sign-in.
2. In **Recover**, choose a random or reference disruption and select **Start demo
   scenario**. Inspect the scenario, run the solver, compare plans and review the
   decision sheet. Manual JSON/CSV intake is also available.
3. Open **Protect** to change the seed, booked shipments and overbooking level,
   and compare the two load selections.
4. Open **Proof** for synthetic algorithm experiments. Use **Present** for the
   guided demonstration and the language control to switch the application UI.

Application language preferences and this repository's README language links are
separate. GitHub opens the selected Markdown file through the links above; it does
not automatically select a README based on browser language.

## Verification and release status

This version changes the frontend, contracts, API, optimiser and validation code.
The 2026-11-12 test totals (263 Python cases and 14 Chrome cases) and the
2026-11-13 image scans describe **earlier recorded candidates**, not a fresh pass
for this updated source tree. See the dated [test report](TEST_REPORT.md),
[security review](SECURITY_REVIEW.md) and [release report](RELEASE_REPORT.md) for
those records and their limits. Statements in those reports about disabled Protect
refer to the earlier release scope; the synthetic sandbox described above now exists.

The updated source was started locally on 2026-11-15: the operations page rendered
and API readiness reported PostgreSQL, Redis, private storage, optimiser and
validator available. That check did not exercise the full recovery workflow,
Protect or Proof, and did not rerun the full suite or rebuild/rescan container images.

The selected runtimes are Python 3.12.16 and Node 24.22.2. Dependencies are pinned in
`uv.lock`, hash-checked `requirements.lock` and `package-lock.json`. To verify a
prepared development environment:

```sh
uv sync --frozen
npm ci
make contracts
uv run python scripts/check_repository.py
uv run ruff check services packages scripts tests infra
npm run typecheck
uv run pytest
npm run e2e
```

Integration tests need isolated test databases, Redis and a live application;
follow [running and verification](docs/RUNNING.md). Some tests reset their dedicated
databases. A skipped integration test is not a pass. The [GitHub Actions workflow](.github/workflows/verify.yml)
defines build, integration, dependency and HIGH/CRITICAL image gates; its presence
does not establish a successful run for this revision.

Production acceptance still requires intended-hosting/TLS checks, enterprise
OIDC/MFA, private storage and backup verification, monitoring, security/legal review
and an accountable release decision. See the [release gates](ops/02_RELEASE_GATES.md).

## Project layout and documentation

Source: [alpiex1336-code/CargoPulse](https://github.com/alpiex1336-code/CargoPulse),
branch `main`. Local credentials, environments, database volumes and backups are
excluded from source control.

- `apps/web`: operator workspace, visualisations and same-origin API proxy.
- `services/api`: authentication, ingestion, persistent workflow and analysis APIs.
- `services/worker`: Recover and Protect solvers, background jobs and validation.
- `packages/contracts`: Pydantic contracts, OpenAPI and generated TypeScript.
- `tests`: backend, contracts, optimisation, validation, browser and release checks.
- `infra`: container builds and deployment configuration.
- `specs`, `ops`, `agents`, `references`: planning requirements, operations guidance
  and original reference material; requirements are not completion evidence.

Further reading: [run locally](docs/RUNNING.md), [API/contracts](docs/CONTRACTS.md),
[deployment](docs/PRODUCTION_DEPLOYMENT.md), [recovery drill](RESTORE_DRILL.md),
[dependencies](docs/DEPENDENCIES.md), [original planning README](docs/PLANNING_PACKAGE_README.md).
The older [中文使用說明](中文使用說明.md) is a planning-package guide, not the current
Chinese README. Maintain this file and [README.zh-Hant.md](README.zh-Hant.md)
together when changing features, startup instructions or verification claims.
