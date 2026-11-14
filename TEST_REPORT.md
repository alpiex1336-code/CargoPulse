# CargoPulse verification report

## Final executed application checks

On 2026-11-10, Python 3.12.16 ran the complete integrated suite against isolated
PostgreSQL 18.6 databases, actual Redis and the live standalone web boundary:
**162 passed, zero failures/skips/xfails, 75.78s**. One upstream Starlette/httpx
TestClient deprecation warning remains; it is not hidden or counted as a failure.
Raw output: `docs/evidence/pytest-final.txt`; JUnit: `pytest-final.xml`.

- backend: 43 tests.
- contracts: 11 tests.
- observability: 17 tests.
- optimizer: 34 tests.
- release_math_qa: 16 tests.
- release_qa: 21 tests.
- validation: 20 tests.

The five real Chrome/Playwright tests against the final container stack on
http://localhost:3000 passed in **48.3s**. They used real HTTP/database/worker state,
not mocked APIs. The 140-ULD journey validates and commits a source, creates a
scenario, inspects exclusions/urgency with actual keyboard tab navigation, solves
and compares, reads independent PASS, downloads a PDF and records an exact-hash
human decision, then reads audit. Other cases verify anonymous guards/Chinese login,
four supported widths, skip/focus/text-filter behavior and public evaluation
notices without exposing protected data. See `docs/evidence/browser-final.txt`.

Axe WCAG 2 A/AA and 2.1 AA checks found zero violations on the tested login,
operations, urgency, plan, audit and public-notice states. This is automated smoke
coverage, not a complete accessibility or assistive-technology assessment. Native
macOS select popups cannot be controlled by Playwright keyboard events; keyboard
focus/text/custom-tab keys are exercised directly and native selection uses the
supported selectOption API. The limitation was verified against the Playwright
maintainer's issue #28860 and documented rather than called a passing native-key test.

Screenshots in `apps/web/evidence` show actual core screens at widths 768, 1280,
1440 and 1920. The actual downloaded PDF was rendered page-by-page and visually
inspected: both pages retain synthetic/no-write labels, metric provenance and
readable hashes without clipping or splitting a metric block. PDF tagging/screen-
reader accessibility has not been established.

## Safety, authority and persistence

Independent QA baseline failures are preserved, including uploaded policy
publication, lost artifacts, exhausted lease state, inconsistent token azp, forged
computed metrics and future snapshot evidence. They are historical failures, not
expected-failure tests; corrected invariants pass in the final suite. A later lead
reproduction found development sessions surviving adapter disable/environment
changes; both failing cases were retained and corrected. Readiness rejects a
reachable but unmigrated database. Keyboard skip focus was also corrected.

PostgreSQL tests use a real non-owner/non-BYPASSRLS role, scoped transactions,
immutable history triggers, actual races/fencing and per-tenant admission/fairness.
SQLite tests are explicitly not PostgreSQL/RLS/concurrency evidence. OIDC tests use
real RSA signatures and recorded provider transport; no enterprise IdP acceptance
is claimed. Separate processes and a real OTLP/HTTP protobuf receiver verify trace
continuity, nullable legacy trace context, metrics and log redaction.

Actual local container outage/restart and backup/restore evidence is in
`docs/evidence/runtime-durability.json`, `RESTORE_DRILL.md` and their machine-readable
reports. Managed PITR, cloud storage recovery and production RPO/RTO remain unproven.

## Science and build evidence

The current benchmark contains **585 actual complete plans**, all independently
validated: 450 mixed plans (30 seeds at five sizes, three policies) plus 135 negative
controls. Raw data, summaries, full compressed JSON plans and fingerprints are
retained. See `docs/evidence/11-benchmarks.md`. Sparse old 90-run archives remain a
separate historical cohort; their original timings are not current-runtime claims.

Canonical OpenAPI/JSON schemas and generated TS were regenerated without contract
drift. Ruff standard and selected security rules, TypeScript checking, native Next
production build, actual Docker builds and bounded tracked-secret/conflict checks
passed. Actionlint 1.7.12 checked the workflow syntax/expressions with shellcheck
integration disabled; this is not a hosted CI run. The production Compose template
passed `config --quiet` with reserved placeholders; no production service started.

Initial route moves left stale generated Next types; a real production build
regenerated them and the subsequent typecheck passed. Native select keyboard probe
failures were a documented automation limitation. Earlier client-CSRF, least-
privilege lock and standalone launch defects are recorded in milestone evidence;
the final executable flows above pass after their fixes.

## Release limits

Image vulnerability scans remain a failing release gate, including the PostgreSQL
libxml2 critical finding and Debian HIGH findings. No ASVS compliance or blanket
security clearance is asserted. No public availability, real IdP, hosted alerts,
legal/retention review, hosting/cost approval or hosted CI green is established.
Independent clean-install status is recorded separately; a lead-run fallback is
not second-person sign-off. `RELEASE_REPORT.md` retains the formal BLOCKED verdict.
