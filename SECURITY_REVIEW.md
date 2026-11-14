# Security review and release blockers

**Public L1: BLOCKED. This is a bounded engineering review, not external security
certification or a complete ASVS assessment.**

## Implemented and exercised

OIDC code/PKCE/state/browser binding/nonce and real RSA verification are tested with
recorded provider transport, including issuer/audience/expiry, key rotation,
authorized-party and privileged MFA-context rejection. Server-side random sessions
are hashed, expire/revoke, rotate on reauthentication and check the current enabled
identity/local roles on every request. Production cookies, Origin/session-CSRF,
nonce CSP and server console/proxy guards have executable regression coverage.

API object checks and PostgreSQL FORCE RLS were tested with an actual non-owner,
non-BYPASSRLS role. Known cross-tenant import/scenario/job/plan/policy/export IDs,
forged headers, role denials, stale ETags, payload/hash changes, duplicate commands,
lease reclamation/fencing and exhausted retries are covered. Private source
existence/digests and independently reviewed policy provenance are checked before
work/approval. Independent physical and metric corruption tests fail closed.

Uploads are bounded strict JSON or controlled CSV; formula-leading cells are
neutralised. The web proxy rejects oversized chunked bodies and unfinished body
deadlines. Source objects are private and content-addressed. Safe logging and real
OTLP/HTTP protobuf tests verify trace continuation through a separate worker
process without raw source descriptions, tokens, full AWBs or tenant identifiers
in allowlisted telemetry attributes.

The repository pattern scanner and Ruff's selected security rules were actually
run. `pip-audit` and npm audit found no known dependency advisories in their checked
package scope at the recorded time. Those results do not cover OS packages or all
vendored native libraries; Trivy reported separate findings.

## Image findings are unresolved release gates

Trivy 0.76.2 scanned the actual local API, web, PostgreSQL and Redis images. Initial
reports were preserved. Runtime fixes updated Python to 3.12.16, Node to 24.22.2,
Debian to 13, applied available OS updates, removed unused package managers from
the web runtime, ran PostgreSQL as its database user without unused gosu, and moved
Redis to 8.2.11. Image-specific CycloneDX SBOMs and raw reports are included.

The final machine-readable summary is `docs/evidence/security-summary.json`.
The Debian-based API/web images retain HIGH OS findings. The PostgreSQL image
also retains **CRITICAL CVE-2026-6653 in libxml2**, for which the recorded vendor
report supplies no fixed version. These findings are **not waived**. Private
network placement and absence of a public SQL endpoint do not clear this gate.
Rebuild/rescan against upstream fixes or obtain a documented independent risk
assessment and authorised release decision under the unchanged release policy.
CI deliberately fails on any HIGH/CRITICAL image result.

## Remaining verification and ownership

`docs/security/ASVS-5.0.0-assessment.csv` inventories all 345 OWASP ASVS 5.0.0
controls. BOUNDED_LOCAL_EVIDENCE refers only to the linked checks; NOT_ASSESSED,
DELEGATED_UNVERIFIED and EXTERNAL_NOT_VERIFIED are open work, not passing controls.
The accompanying threat model documents trusted administrators and residual risks.

No real IdP, production TLS/WAF/egress, secret manager/workload identity, private
cloud bucket policy, encrypted managed backups, retention/deletion process,
hosted incident delivery or legal review was supplied or accepted. The local
backup is private plaintext, not evidence of encrypted cloud backup compliance.
The TLS-edge production image is an explicit reviewed-digest prerequisite and was
not deployed. No public release, external penetration test or L2 sign-off occurred.

Independent QA delivered reproducible baseline findings and tests; the lead fixed
and reran them. A later reviewer turn was blocked by platform moderation, and the
clean-install agent initially hit an account limit. Neither failed attempt is
counted as completed review work.

After the reported usage reset, the independent installation operator completed a
fresh-volume review at e40c676 and stopped the isolated stack. Its actual commands
and results are retained in `docs/evidence/10-independent-install.md/json`.
Local second-person installation is verified within that scope; public deployment
and the other security/operations gates remain blocked.
