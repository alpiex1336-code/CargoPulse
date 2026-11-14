# Integration baseline and reservations — 2026-11-14

A is handling the owner's requested review/repair/merge of PRs #1–5. #1/#2 are
superseded submissions; #3 is already merged; #4/#5 are implementation increments,
not completion of Team D's entire platform/operations/security lane.

The source starter ZIP was pinned to 08733f6. Published main history was later
rewritten independently of this review: 24abd81 has the same source tree as that
old baseline, followed by the SQLite fixture fix and PR #3. A accepts the current
8637875 source baseline after source/contract/hosted evidence review. Contributors
must fetch current main and start subsequent bounded branches from its actual SHA.
Do not merge the obsolete history wholesale or force-push main. The old ZIP remains
a historical source snapshot, not the latest main. Existing canonical schemas and
migration 0005 remain unchanged by this increment.

A specifically reserves the Team D preflight and its regression files for the
maintainer corrections found during independent review, and the shared production
runbook for wiring the full gate. D's existing isolation and evidence are preserved.
B's already-merged decimal validation exception change is accepted as a canonical
boundary repair with unchanged OpenAPI; its focused probe review passed. D recorded
no objection to B's CI readiness repair; no test/security gate was removed.

PR #4 must pass on the corrected exact head before merge. Retarget/update stacked
PR #5 only after #4; its final merged content must preserve the reviewed fixes and
its own exact-head full verification. Leave unrelated incoming teammate PRs and
untracked handoff/competition guidance untouched. Use feature-branch fast-forward
updates and normal reviewed merges; no force push or published-history rewrite.

The runbook reservation resolves D's A-1 handoff. Hosting/region/budget, deployment
architecture, edge image approval, registry/provenance policy, recovery/service
owners/targets and qualified assessment/customer permissions remain actual open
owner decisions. No provider/cloud account or spending approval is invented here.
