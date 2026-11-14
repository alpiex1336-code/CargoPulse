# Synthetic analysis v2 contracts and visual source

Status: accepted for implementation; external release is not approved.

Baseline: main `5a8b523e644cc85a4eb15a639860676bc283acb3`.
Local PostgreSQL/Redis baseline: 492 Python tests passed, no skips. TypeScript
and production build passed after installing the locked dependencies locally.
An initial out-of-root dependency symlink failed Turbopack resolution; source
changes were not needed to repair the environment.

The owner explicitly selected `cargopulse-2.zip` as the fixed UI. Its Jade Lounge
source tokens supersede the espresso wording in the supplied guidance. Source
and fonts are selectively imported, without its Git metadata, installed packages,
build outputs, credentials or backend. Existing authentication/session boundaries
remain authoritative. The referenced approved PNG was not supplied.

## Contracts

Canonical additive Python contracts are in `cargopulse_contracts/analysis.py`.
Existing ScenarioSnapshot/SolutionPlan versions remain unchanged. Generated
OpenAPI/TypeScript expose real API routes, not a second handwritten DTO system.

Protect uses distinct whole AWBs, actual plus packaging mass and fixed tare,
independent volume, explicit guarantees/frozen loads, and a configurable versioned
volumetric tariff. Position/ULD counts are unmodelled (null). This does not certify
packing, weight/balance, contours or DG segregation. Empty rate is undefined.
Strict cap arithmetic is ceil(cap * booked_count) - 1, never a rounded percent.
Lexicographic objectives are count, service, chargeable weight, then churn.

Recover freezes all-affected and initially-eligible cohorts at the analysis
decision time. Deadline filtering applies to actual candidate first departures
or last arrivals. Full coverage is exact integer equality with a nonempty cohort.
Earliest proof requires the preceding actual event to exclude full coverage in
the same scope. Pruning/timeout cannot establish a global optimum. A fixed-plan
cumulative curve is separate from independently optimised deadline points.

## Persistence and execution

Migration 0006 adds `analysis_runs`: immutable request/snapshot hashes, tenant RLS,
SQL durable queue, bounded retries, fenced leases, cancellation, immutable terminal
evidence and existing audit/idempotency/CSRF controls. Existing solve_jobs and plan
decision/review/export contracts remain intact. Redis is not required for durable
analysis discovery. Protect analysis remains development-only, including reads.
No cross-request cache is introduced; persisted results are identified by the
complete immutable request hash and never silently reused across scenarios.

Cancellation revokes the publish lease immediately; a bounded in-flight solver
can finish its current subproblem but cannot publish a cancelled result. Recovery
source/policy/scenario and current-time independent validity are rechecked before
publication. JSON/CSV include original input and every selected assignment.

Rollback: deploy the earlier application while retaining the additive table and
all immutable evidence. Do not downgrade security migrations or remove evidence.
