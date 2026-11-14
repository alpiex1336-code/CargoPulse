# Production deployment preflight (CP-C03, Team D)

`infra/production_preflight.py` is a fail-closed, static gate that runs **before**
`docker compose -f compose.production.yaml up` or the maintenance migration. It
complements, and does not replace, the runtime checks in
`services/api/cargopulse_api/config.py` (owned by B) and intended-environment acceptance.

## Usage

Inject values from the target secret manager. Do not commit or print a populated
env file, and do not print `docker compose config` output.

```sh
# Runtime services (api/worker/web/edge). DATABASE_ADMIN_URL must NOT be present.
python infra/production_preflight.py --from-environment

# One-shot maintenance migration. DATABASE_ADMIN_URL is required and must be a distinct owner role.
python infra/production_preflight.py --from-environment --maintenance

# Alternative input: a KEY=VALUE file exported by the secret manager to tmpfs.
python infra/production_preflight.py --env-file /run/secrets/cargopulse.env
```

Exit `0` = `PASS`, `1` = `FAIL`, `2` = usage error. The script uses only the
standard library, so it needs no `uv sync` on the deploy host. It needs the `docker`
CLI with the compose plugin to render the template. `--no-compose-render` reports
`PASS_ENV_ONLY` and `compose_structure_checked: false`. That result is not a full pass.

The JSON report contains rule IDs, variable/service names, fixed messages and
the compose file SHA-256. It never contains a supplied value. Docker's stderr is
discarded because compose can echo interpolated values.

## Rule catalog

Environment (`P-*`):

| Rule | Requirement |
|---|---|
| P-REQUIRED | All 13 values interpolated by `compose.production.yaml` are present |
| P-PLACEHOLDER | No `REPLACE_WITH`/`CHANGE_ME`/`TODO`/`placeholder`/`<>{}` markers (URL passwords are excluded) |
| P-FLAG | `ENABLE_DEVELOPMENT_AUTH`, `ENABLE_EXTERNAL_WRITE`, `ENABLE_LIVE_CONNECTORS`, `ENABLE_PROTECT`, `AUTO_CREATE_SCHEMA` false/unset; `APP_ENV` production/unset |
| P-DOMAIN / P-HOST-PUBLIC | Public names are FQDNs, not IPs, not RFC 2606/6761 special-use names (`example.*`, `.test`, `.invalid`, `.localhost`, `.local`, `localhost`) |
| P-ORIGIN | `APP_BASE_URL` / `OIDC_REDIRECT_URI`, when supplied, equal `https://$CARGOPULSE_DOMAIN[/api/v1/auth/callback]` |
| P-TLS-HTTPS / P-URL-SHAPE | Issuer, OTLP collector and object endpoint use HTTPS, with no credentials, query or fragment |
| P-DB-SCHEME / P-DB-TLS / P-DB-HOST / P-DB-ROLE | `postgresql+psycopg`, `sslmode=verify-full`, one canonical IP or DNS host, explicit role |
| P-DB-OPTIONS / P-DB-TARGET | Reviewed singleton libpq options only; explicit database; no query-based authority/service override |
| P-REDIS-TLS / P-REDIS-HOST | `rediss://`, certificate and hostname verification required; reviewed TLS options; decoded non-loopback host |
| P-ADMIN-SCOPE | Owner URL only with `--maintenance`; distinct decoded role; same normalized host/port/database |
| P-IMAGE-DIGEST / P-IMAGE-SOURCE | `name[:tag]@sha256:<64 hex>`; no `cargopulse-local-*` or localhost registry; API ≠ web |
| P-TENANT / P-LIMIT | Tenant is a UUID; pending-job limit 1..128 |
| P-REGION | `AWS_REGION` is a region code; a supplied `AWS_DEFAULT_REGION` must equal it (compose derives it) |

Rendered compose (`C-*`): the exact service set; every service drops ALL
capabilities, sets `no-new-privileges` and has a read-only root filesystem; only
`edge` may add `NET_BIND_SERVICE` and publish ports, and only 80/443 (tcp, 443/udp);
no privileged/host namespaces or runtime socket mounts; images equal the validated
digests; development auth false; runtime flags false; `migrate` stays in the
`maintenance` profile; the owner credential never appears outside `migrate`;
api/worker/migrate carry `AWS_REGION` **and** `AWS_DEFAULT_REGION` equal to the approved
region (`C-REGION`). The pinned boto3/botocore 1.43.127 read only `AWS_DEFAULT_REGION`,
so `AWS_REGION` alone makes the S3 client fall back to `us-east-1` without any error.

The rendered runtime and migration database URLs must equal their validated inputs;
local builds are forbidden even if an immutable image field is also present.
DB options currently supported are `sslmode`, `sslrootcert`, `sslcert`, `sslkey`,
`sslpassword`, `sslcrl`, `sslcrldir`, `connect_timeout`, `application_name`,
`channel_binding` and `target_session_attrs`. Other driver options need review.
Abbreviated/octal/hex IPv4, mapped local addresses, host lists, malformed URLs and
invalid ports fail with fixed messages. A missing template reports `C-READ` and a
null hash instead of emitting a traceback or private path. See the A review
regressions in `tests/release_qa/test_preflight_regressions.py`.

## What PASS does not mean

There is no DNS resolution, TLS handshake or certificate check, no IdP discovery
or MFA proof, and no registry signature or provenance check. IAM, bucket policy,
network/egress policy and service availability are not exercised. Those remain
CP-C02/CP-C03/CP-C13 intended-environment acceptance items. A PASS is not a
release decision.
