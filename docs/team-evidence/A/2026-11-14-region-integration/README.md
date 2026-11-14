# A region integration review — PR #5

This increment preserves Team D's AWS_DEFAULT_REGION forwarding from AWS_REGION
in api, worker and migrate. The real locked SDK and PrivateObjects demonstrate
local fallback to us-east-1 when only AWS_REGION is present, and the configured
region when AWS_DEFAULT_REGION is derived. Region shape validation is not proof
that an account/region exists or has been approved. No SDK/storage algorithm or
canonical schema/migration was changed.

A's separately reviewed PR #4 corrections are included from its merged source
(c12f11f, same tree as 90f9b09). Its full hosted run 43576448560/job132391615045
passed 431 Python and 14 browser cases with all build/contract/audit/image steps.
The old #1/#2 remain superseded; no obsolete history is merged wholesale.

The new region-test helper previously inherited partial credentials, profiles,
container credential endpoints and web identity. A separate reviewer safely
reproduced 12 failed/2 passed isolation cases with fetchers/socket access blocked;
no real credential/network request was allowed. The targeted correction clears
inherited AWS_* variables, injects fixed synthetic credentials, isolates config
files and installs fail-on-DNS/socket guards. Fourteen inherited-state combinations
and four direct guard probes retain real PrivateObjects/SDK region/endpoint
selection without external credentials. The separate focused run passed 31 cases.

The integrated local candidate passed **174 cases, no failures or skips**, including
actual Compose render, SDK propagation, independent preflight regressions and 24
storage XML cases. Full Ruff and staged repository/whitespace checks also apply.
The exact final PR head must pass the complete hosted regression before merge;
this evidence is written before that run, not presented as its result.

No AWS account/bucket, TLS handshake, IAM denial, encryption metadata, expired
credentials, public deployment or commercial acceptance was exercised. Original
L1/L2/L3 red-lines and remaining owner/data/domain/cloud/security decisions stay
open. Public release is blocked. See TEST_REPORT.md and RELEASE_REPORT.md for
historical versus newly hosted evidence and its limits.
