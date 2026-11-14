# A integration review — PRs 1–5, 2026-11-14

PR #2 was superseded by #3; #3 was already merged when this review began. A fetched
and inspected the actual #3 workflow job 132362359173/run 43566818086: 319 Python
and 14 browser tests passed, with no skipped Python cases. All workflow steps,
including containers/migrations, type/contracts, audits/SBOM and image gates,
reported success. The merged tree equals the reviewed head tree
(ec5f5beb71b60adcd45182b6b640f538ad7fcfe4). Independent read-only source/probe review
found no blocking regression. Existing BOM-bearing CSV idempotency records can
return 409 on same-key retries after the raw-byte hash change; B already documented
this rollout limitation. It was not silently relaxed.

PR #1 was closed by the main-history rewrite and is superseded by PR #4, whose
initial implementation is identical. A does not merge both copies or resurrect
old history. The original 35 independent regression cases produced 33 failures
and 2 passes. The findings were driver-level DB authority overrides, encoded role
comparison, Redis hostname verification and secret-bearing URL parser failures.
Additional host probes found noncanonical numeric local-address bypasses.

The corrected candidate rejects unreviewed/repeated DB options, compares decoded
roles and normalized DB targets, enforces Redis certificate/hostname verification,
rejects local/mapped/ambiguous hosts, returns fixed safe parse/read errors, and binds
rendered DB credentials to validated inputs. It also rejects local Compose builds.
The production runbook now requires the full preflight before maintenance/start,
the same input environment, and removal of owner credentials after maintenance.

Local focused verification: **123 passed, 0 failed, 0 skipped**, including actual
Compose rendering using installed tools; no Docker daemon, DB, cloud or network
operation was started. The separate reviewer's final 52 regression cases passed.
The initial expanded test's octal-address expectation was platform dependent;
that assertion was corrected to verify the canonical-host policy without assuming
one libc interpretation. The policy itself was not weakened. Full candidate hosted
regression remains required before merging; this local evidence does not replace it.

PR #5 is stacked on #4 and forwards AWS_DEFAULT_REGION from AWS_REGION. It will be
reviewed and integrated separately after #4. Its real-SDK region tests require
isolation from inherited credentials/profiles/metadata endpoints; that correction
and its actual results are recorded in a later scoped increment.

Raw local failure/pass output has filesystem paths redacted. No real credentials
or customer input was used. Published contributor ancestry is preserved; this
review does not claim existing identity/agent metadata was removed. New owner
commits use the approved public noreply identity. L1/L2/commercial acceptance remains
blocked on actual permissions, environment and qualified owner/customer evidence.
