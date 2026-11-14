# 2026-11-14 — CP-C03 production preflight and edge isolation (Team D)

Scope: **local, synthetic, isolated**. No cloud, registry, DNS, IdP or provider
was contacted. No production or staging deployment exists. Branch
`codex/team-d-platform-01`, base `08733f67d49394879f4438644c7ecd29a773f617`
(`origin/main` was fetched on 2026-11-14 and equals base; the ancestor check exited 0).

## Change

- `infra/production_preflight.py` (new): static fail-closed gate for production
  inputs and the rendered `compose.production.yaml`. See `docs/team-notes/D/production-preflight.md`.
- `compose.production.yaml`: `edge`, the only internet-facing service, previously had
  no `cap_drop`, `no-new-privileges` or read-only root filesystem. It now has the
  same isolation as api/worker/web, plus only `NET_BIND_SERVICE`.
- `tests/release_qa/test_production_preflight.py` (new): 60 cases.

Not changed: B-owned `config.py`, A-owned `docs/PRODUCTION_DEPLOYMENT.md`, locks
and contracts. No contract, OpenAPI, generated TS or migration impact.

## Environment

- Host: Windows 11, Docker Desktop (server 29.5.3, Compose v5.1.4), linux/amd64.
- Tests ran in `python:3.12.16-slim-trixie@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b`
  (the API Dockerfile base) with `uv 0.12.19`, `uv sync --frozen`, and Debian
  `docker-cli 26.1.5` / `docker-compose 2.26.1` used only for `compose config`.
  uv 0.12.19 offers no Windows CPython 3.12.16 build, and the host MSYS2 Python is
  unsupported by uv; this is why tests ran in that container.
- Isolated test PostgreSQL (`cargopulse-local-postgres` image, built from the
  identical `infra/Dockerfile.postgres`) on 127.0.0.1:55432 and Redis
  `redis:8.2.11-alpine@sha256:fe9daae35cd4fd6ec22416aa4fe0cf6b3e36741e06ff45b9986253fe2a81c041` on 127.0.0.1:56379,
  in the tools container's network namespace; provisioned with `scripts/provision_test_databases.py`.
- Lane stack: `CARGOPULSE_PORT=3214 docker compose -p cargopulse-team-d up --build --wait -d`
  (the owner's `cargopulse-local`/3000 stack was untouched and still returned 200).

## Commands and results (actual)

| Step | Command | Result |
|---|---|---|
| Baseline contract gate | `uv run pytest tests/contracts` | 11 passed |
| Baseline lane, no test DB | `pytest tests/observability tests/release_qa` | 29 passed, 7 skipped, 2 errors (`127.0.0.1:55432` connection refused: environment) |
| Baseline lane, test DB | `pytest tests/contracts tests/observability tests/release_qa` | 46 passed, 3 skipped (web URL unset) |
| New tests | `pytest tests/release_qa/test_production_preflight.py` | 60 passed, 0 skipped (docker render cases exercised) |
| Lane after change | `pytest tests/contracts tests/observability tests/release_qa` | 106 passed, 3 skipped |
| Live web boundaries | `CARGOPULSE_QA_WEB_URL=http://localhost:3214 pytest tests/release_qa/test_live_web_boundaries.py` | 3 passed |
| Lint | `ruff check services packages scripts tests infra`; `ruff check infra/production_preflight.py --select S --ignore S101` | exit 0; exit 0 |
| Repository check | `python scripts/check_repository.py` | exit 0 |

Not run: the full `uv run pytest`, `npm ci`, `npm run typecheck/build/e2e`, image
scans or SBOM regeneration. No web, API or lock files changed. A runs the global
regression at merge.

## Edge isolation smoke (local only)

`caddy@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0`
(`caddy:2-alpine`, linux/amd64, pulled 2026-11-14 for this check only; **not** a
reviewed `EDGE_IMAGE` selection). It ran with the repository `infra/Caddyfile`,
`CARGOPULSE_DOMAIN=localhost`, `--read-only --tmpfs /tmp --cap-drop ALL
--cap-add NET_BIND_SERVICE --security-opt no-new-privileges:true`, on the
`cargopulse-team-d` network, published to 127.0.0.1:18443 only.

- `GET https://localhost:18443/login` → `200`, with `Strict-Transport-Security:
  max-age=31536000; includeSubDomains`, no `Server` header, and the web CSP and `X-Frame-Options: DENY` passed through.
- `docker inspect`: `CapDrop=[ALL] CapAdd=[CAP_NET_BIND_SERVICE] ReadonlyRootfs=true
  SecurityOpt=[no-new-privileges:true]`; `touch /etc/probe` → `Read-only file system`.
- One expected error: the local-CA root install into the container trust store
  failed (`tee` on the read-only rootfs). This only affects `localhost` internal-CA
  mode. Public ACME issuance on a real domain was **not** exercised.
- Container and its two volumes were removed after the check.

## Limitations

Static checks only (see the note's "What PASS does not mean"). The production
template has still never been started against real infrastructure. Image digests
used in tests are synthetic. The CI execution of these tests on GitHub-hosted
`ubuntu-24.04` has not been observed (no repository access yet; see CP-C02).
