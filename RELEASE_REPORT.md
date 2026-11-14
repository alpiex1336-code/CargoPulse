# CargoPulse release gate

**Public L1 release: BLOCKED. Recover is implemented, persistently running locally
and verified within the scopes below. No public deployment, remote Git push or
airline connection/write was performed. Protect is disabled.**

All original planning documents and reference PDF pages were read before coding.
Canonical contracts and 11 contract tests were frozen before exact shared Git
worktree delegation. Architecture and source evidence are in `docs/SOURCE_AUDIT.md`,
`docs/CONTRACTS.md`, ADRs and milestone evidence 01-12.

## Actual software evidence

- Next.js operator workspace, FastAPI, PostgreSQL, durable leased queue/outbox,
  private immutable source artifacts, HiGHS, independent physical/metric verifier,
  reviewed policy registry, in-app decisions, audit and JSON/CSV/PDF exports.
- Full Python suite: **180 passed**, no skipped/expected failures, 77.35s; one
  upstream test-client deprecation warning. Actual PostgreSQL/Redis, recorded-RSA
  OIDC, separate-process OTLP and live web boundary tests are included.
- Real final-container Chrome flow: **5 passed**, 48.3s at localhost:3000. Includes
  140 ULD intake/solve/review/decision/export, keyboard navigation, four viewport
  widths, automated axe checks and public evaluation notices. See TEST_REPORT.md.
- Current native benchmark: **585/585 plans independently validated**. Five sizes,
  30 mixed seeds and separate three-seed negative controls. These are synthetic
  warm-library measurements, not hosted/cold/concurrent performance or an SLA.
- Actual Redis-outage/API/worker restart drill and separate-database backup restore
  passed. Immutable history/object hashes were verified, restored sessions cleared,
  pending work reconciled and stale approvals blocked. See RESTORE_DRILL.md.
- Locked dependency builds, actual local containers, generated contracts/types,
  selected static/security checks, package audits, image SBOMs and raw image scans.
  Workflow syntax passed actionlint; no hosted CI execution is claimed.

Independent QA reproductions were fixed, including policy provenance, source loss,
lease exhaustion, azp, metric forgery and future evidence. Lead regressions also
cover session rotation, disabling existing development sessions, unmigrated
readiness and keyboard skip focus. Historical failures are explicitly retained.

## Formal gate status

Product and safety/math checks have bounded local synthetic evidence. They do not
establish aviation certification or real airline operation. In-app approval never
books cargo or changes an external system. No PDF headline is copied as measured
application output; all shown metrics retain their actual denominator and lineage.

Security and operations gates remain open. Actual scans retain HIGH findings in
Debian API/web/PostgreSQL images and a CRITICAL libxml2 finding in PostgreSQL
(CVE-2026-6653, no recorded vendor fixed version). Findings are **not waived** and
CI deliberately fails on HIGH/CRITICAL image results. Redis was updated to 8.2.11;
its recorded scan has no HIGH/CRITICAL findings. See SECURITY_REVIEW.md and the
image-bound machine reports/SBOMs. A package-audit pass does not clear image findings.

The independent second-person installation/runbook check passed at exact source
`e40c67671aff8889234c4af1dee490eb2da75999`, using new volumes and port 3112.
It verified hardened PostgreSQL initialization, migration0004, the non-owner role,
a complete 8-ULD flow, eight cross-tenant read denials plus decision denial, Redis
outage, full stop/start persistence and all three exports. Its isolated stack was
stopped afterward. See `docs/evidence/10-independent-install.md/json`.
The earlier lead-run fallback at 9a92fc1 remains separately labelled.

A third-layer independent numerical review at e40c676 found no new defect in the
four emitted metric calculations, with nine additional deterministic tests. This
bounded review is not certification. The broader operational metric catalog is
not fully emitted by the current proposal-only slice; see ADR-006 and
`docs/evidence/12-final-math-review.md`.

## External conditions required before publication

1. Resolve/independently assess image findings under the release policy and complete
   the relevant ASVS/security review; the 345-control inventory is not compliance.
2. User-approved hosting, region, cost, registry and domain; external availability,
   TLS, WAF and egress-policy verification using intended infrastructure.
3. Real enterprise OIDC/MFA acceptance and approved local identity grants; no default
   development identities/sessions may be enabled or carried into production.
4. Encrypted managed PostgreSQL/backups, private cloud storage, secrets manager/
   workload identity, intended-environment load and cloud restore exercises.
5. Delivered hosted monitoring/alerts, named on-call/release/rollback ownership,
   appropriate privacy/terms/retention/licence/legal review and signed release decision.
6. A real hosted CI run and intended-environment deployment acceptance. The local
   second-person runbook check passed; it is not hosted acceptance or CI green.

`compose.production.yaml` and `docs/PRODUCTION_DEPLOYMENT.md` prepare a concrete
production path with development auth/writes disabled and external credentials/
approved image digests required. Only its configuration parser was exercised with
reserved placeholders. No production services or paid accounts were created.

The authoritative red-line criteria in `ops/02_RELEASE_GATES.md` are unchanged.
L2 additionally needs partner/data/rule permissions and domain sign-off; L3 needs
separate explicit write-back authorization. Neither is approved or implemented.

## Agent model honesty

Requested second/third-layer model settings were used for delegated engineering/
review work where the tooling allowed it. The active lead model cannot be switched
by a chat instruction/tool, and no claim is made that it was changed or verified
as gpt-6.1-sol/max. Repository commits/worktrees and actual test outputs, rather
than a model-name claim, bind the delivered work.

Final support/evidence follow-up after source e40c676 added nine independent math
regressions, nine destructive-test-target guard cases, the workspace-local runtime
restart helper and clarified installation isolation. The deployed application/
contract/compute source bytes remain those reviewed at e40c676; later commits do
not imply a public release. Current startup/storage details are in docs/RUNNING.md.
