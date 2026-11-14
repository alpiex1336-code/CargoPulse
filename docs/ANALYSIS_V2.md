# Protect and Recover analysis v2

This feature branch adds real synthetic Protect lexicographic minimum-offload,
strict-cap maximum-chargeable and sampled nondominated frontier solutions, plus
Recover deadline-count sweeps and actual-event earliest-complete search. Existing
Recover review, decisions, exports, source gates and session controls remain.

The owner-selected UI ZIP supplies the Jade Lounge theme, local licensed fonts
and aviation map. It overrides the espresso wording in guidance.md. Visual-source
hashes are retained in docs/evidence/analysis-v2/visual-source-lock.json. No Git,
credentials, installed dependencies or backend from the ZIP were imported.

## Meaning and scope

Protect uses distinct complete AWBs; ceil(cap * cohort size) - 1 is the maximum
allowed offload count under a strict ceiling. Empty rates are undefined. Actual
plus packaging mass and fixed tare constrain payload separately from chargeable
kg. Positions, ULD counts, packing, balance and DG segregation are not modelled.
Protect analysis and the preserved /protect/sandbox remain development-only.

Recover freezes both all-affected and initially-eligible cohorts. First proposed
departure and last proposed arrival are separate milestones. Every stored point
contains real assignments and independent validation. Earliest proof includes the
preceding actual event; pruning or unproven count bounds prevent global claims.
Display hours round upward to six decimals; deadline_at is authoritative. A fixed
plan cumulative curve is separate from independently solved deadline points.
Proposals are never reported as actual delivery or airline approval.

## Persistence and operation

Run the existing Compose migration/start workflow. Migration 0006 adds tenant-RLS
analysis_runs with immutable inputs and terminal evidence. Existing schema/data
are retained. The SQL-polled worker fences publication with unique leases, retries,
cancellation and current source/policy validation. Solver budgets are shared across
the sweep (maximum 60s); the child process has an additional fixed 15s allowance
for startup/preparation/serialization before hard termination. No cache silently
reuses a different request. Cancellation prevents publication immediately; native
solve termination may wait for the parent polling interval.

Use Protect to select a seeded profile and inspect stored frontier points. Use
Recover's profile importer through validate, commit and create-scenario, then the
deadline explorer. Chart selection links exact point IDs, KPIs, assignments,
routes and constraints; toolbar zoom/pan/reset and keyboard selection are provided.
Analysis history is tenant-scoped. JSON/CSV exports include original input,
policy/scenario hashes, solver evidence and assignments for recomputation.

## Verification boundary

Baseline: main 5a8b523, 492 Python tests passed; locked local frontend build passed.
A consolidated local run produced 592 passes and one timeout-warning regression.
That defect was corrected: the subsequent 40 focused engine/API/metric tests pass.
HiGHS warnings for bounded termination retain validated incumbents without claiming
optimality; model mutation failures still fail closed. Two actual PostgreSQL RLS,
immutability/concurrency tests and seven metric-mutation tests also passed.
Node 24.22.2 typecheck/build and standard/security Ruff checks passed.

Actual browser interaction reached Protect solver results, stored-point selection,
linked metrics, keyboard/zoom/reset, stale-input notice and JSON download. Seed109,
60 AWBs: 0/60 offloaded, 38360.54 chargeable kg, independently PASS and OPTIMAL;
objectives align, so that case has one nondominated point. Recover reached real
profile import/commit/scenario, solver and exact point/count selection. Two newly
added browser flows found contrast and locator issues; fixes are included, with
complete reruns delegated to hosted CI at the owner's request. Full responsive,
bilingual, touch and visual acceptance are not claimed from partial flows.

The local Docker API image built, but the web image encountered VM disk exhaustion.
Only this run's failed intermediate container was removed. Existing applications,
volumes and backups were preserved. Native isolated API/worker/PostgreSQL/Redis and
Node24.22.2 production standalone supplied the local integration evidence.
Container/image scans and the final complete regression remain hosted CI gates.
The feature branch is pushed without waiting for GitHub, as explicitly requested.
Main is unchanged until the owner authorizes integration. Public L1 remains BLOCKED.

The CI workflow retains all existing gates and adds bounded 50/140/400/800/1200
synthetic measurements. scripts/benchmark_analysis.py records cold/warm timings,
RSS, validation, pruning and failures; illustrative timings are not airline SLAs.
Historical evidence is preserved. See guidance.md and ADR0017 for the requirements
and contracts; no cloud, SSO, airline connectivity or external writes were enabled.
