# CargoPulse release gate

**Public L1 release: BLOCKED. Local implementation is running and verified within
the scopes below. No public deployment, remote Git push or airline connection was
performed. Protect is disabled.**

The application has real persistent imports/snapshots, durable workers, HiGHS,
independent physical and metric verification, role/tenant guards, in-app decisions,
policy publication, audit and exports. Architecture/contract freeze preceded
worktree delegation. Original planning documents and PDFs were read before coding.

## Evidence currently obtained

- Full Python suite on Python 3.12.16: 157 passed, one upstream deprecation warning,
  97.53s. Two subsequent session-rotation regressions passed in a 33-test auth/API
  run; the final combined run is still required.
- Real Docker browser flow: 3 passed in 46.7s, including 140 ULD input, worker solve,
  independent PASS, exact-hash in-app decision, audit and PDF download. Automated
  axe checks covered tested core screens; screenshots cover four viewport widths.
- Actual restart/Redis-outage durability drill: PASS, 26.912s. See
  `docs/evidence/runtime-durability.json`.
- Actual separate-database backup restore: PASS, 4.524s local total; one queued job
  reconciled, sessions invalidated, history/object hashes retained. See
  `docs/evidence/restore-drill.json`. No production RPO/RTO claim follows.
- Current 30-seed, five-size synthetic benchmark is running. Earlier 90 plans were
  independently revalidated; their original timings belong to older code.
- Initial image scan findings triggered runtime updates. Residual image findings
  are not waived and remain release blockers. Final image scans are pending.

## Open release conditions

Resolve/independently triage image findings, complete a clean-checkout operator
run and final regression/artifact capture, then satisfy the external conditions:

1. User-approved hosting, region, cost and domain; public availability/TLS/WAF.
2. A real OIDC/MFA tenant and provisioned local grants; real provider acceptance.
3. Managed encrypted PostgreSQL/backups, private cloud object storage and secrets
   manager/workload identity; cloud recovery and intended-environment load tests.
4. Hosted telemetry, delivered alerts, named on-call and release/rollback owners.
5. Appropriate privacy/terms/retention/legal review and independent security review.
6. A real hosted CI run and signed release review; a workflow file is not CI green.

See `ops/02_RELEASE_GATES.md` for the unchanged authoritative criteria. L2 also
requires explicit partner/data/rule permissions, domain validation and read-only
pilot approval. L3 operational writes require a separate authorization process.
