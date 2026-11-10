# CargoPulse verification report

## Final executed application checks

On 2026-11-10, Python 3.12.16 ran the complete integrated suite against isolated
PostgreSQL 18.6 databases, actual Redis and the live standalone web boundary:
**180 passed, zero failures/skips/xfails, 77.35s**. One upstream Starlette/httpx
TestClient deprecation warning remains; it is not hidden or counted as a failure.
Raw output: `docs/evidence/pytest-final.txt`; JUnit: `pytest-final.xml`.

- backend: 52 tests.
- contracts: 11 tests.
- observability: 17 tests.
- optimizer: 34 tests.
- release_math_final: 9 tests.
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

An additional blanket Ruff security diagnostic including tests exited 1 with
528 S101 assertion findings in tests and verification/drill tools. It is not
reported as passing. The configured CI security command, which excludes S101 and
the test tree, passed; standard lint and TypeScript checking also passed in the
final support-file check. See `docs/evidence/static-checks-final.json` for commands
and the diagnostic counts. No application finding was waived by changing CI.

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
The independent second-person clean-volume installation passed within the local
scope described below; the earlier lead-run fallback remains historical evidence.
`RELEASE_REPORT.md` retains the formal BLOCKED public-release verdict.

## Additional final independent review

The independent clean-volume install/runbook check at e40c676 passed with actual
8-ULD HTTP optimization, decision/exports, non-owner PostgreSQL SQL checks, eight
known cross-tenant read denials plus a decision denial, Redis outage and full-stack
stop/start persistence. This is second-person local evidence, not new-host/cold-
download or production acceptance. See docs/evidence/10-independent-install.md.

The final third-layer numerical review added nine small deterministic tests and
found no new reproducible defect in the four emitted Recover metrics. It verified
zero denominators, exact frozen/service obligations, multi-leg semantics, pruning,
objective-versus-delay separation, metadata integrity and snapshot causality. It
did not repeat the 585-run benchmark or certify physical cold-chain continuity.

A separate test-utility guard now rejects destructive database-reset URLs unless
they exactly identify the documented isolated loopback fixture. Query overrides,
substring-only names, owner-role URLs and embedded passwords are rejected before
a connection is made. This changes test tooling, not the deployed application.
The combined 180-test result above includes these 18 additional tests.

The task-owned local VM was quiesced, moved from temporary storage to persistent
ignored `.local/lima`, actually restarted, and then checked: all 15 table row counts/
digests and all 8 private object hashes were identical, with readiness 200. This is
VM-restart evidence, not a physical-host reboot or production availability/RPO/RTO
claim. The fixed local-runtime helper was actually executed; see persistent-runtime.json.
