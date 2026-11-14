# 2026-11-14 — W1 (competition guide) AWS S3 region forwarding (Team D, CP-C03)

Source task: *CargoPulse competition resource integration guide* (2026-11-14), work
order W1, suggested first task: "review forwarding of the pinned SDK's region variable
to API, worker and migration workloads, with no SDK upgrade or storage algorithm rewrite".
The guide ZIP's SHA-256 is `3943e05c…fe179`. `verify_bundle.py` passed on the folder and the ZIP; the
self-test passed 11/11 on Linux. On Windows, one self-test errored because symlink
creation requires a privilege the session lacked (WinError 1314); that is an
environment limit, not a bundle defect.

Scope: **local, synthetic, configuration-only.** No AWS account, credentials, bucket,
network request or spending was involved.

## Observed root cause

`services/api/cargopulse_api/storage.py` (B-owned, unchanged) creates its client with
`boto3.Session(botocore_session=...).client("s3", endpoint_url=None, config=...)`.
It passes no `region_name`. `compose.production.yaml` forwarded only `AWS_REGION`.
With the locked `boto3 1.43.127` / `botocore 1.43.127` (Python 3.12.16 container,
`AWS_CONFIG_FILE`/credentials files absent, IMDS disabled):

| Environment | `client.meta.region_name` |
|---|---|
| `AWS_REGION=ap-east-1` only | **`us-east-1`** (silent fallback) |
| `AWS_DEFAULT_REGION=ap-east-1` | `ap-east-1` |
| both set | `ap-east-1` |

The guide recorded "no configured region" for the `AWS_REGION`-only case. The S3 client
actually falls back to `us-east-1`, so a production stack would send object traffic to
the wrong region without failing configuration.

## Change

- `compose.production.yaml`: `AWS_DEFAULT_REGION: ${AWS_REGION:?…}` in the shared
  runtime environment, inherited by api, worker and migrate. One source value, so the
  two variables cannot disagree. This matches the guide's overlay; no SDK change.
- `infra/production_preflight.py`: `P-REGION` (region-code shape; a supplied
  `AWS_DEFAULT_REGION` must equal `AWS_REGION`) and `C-REGION` (rendered api/worker/
  migrate carry both variables equal to the approved region).
- `infra/production.env.example`: comment explaining the derivation.
- Tests: `PrivateObjects` (the real B storage class, unmodified) is constructed under
  the environment rendered by `docker compose config` for each SDK workload, and the
  client resolves the approved region. The pre-change template is shown to resolve
  `us-east-1`, and the preflight rejects it for all three workloads.

## Results (actual)

Base `origin/main` `8637875` (after the 06:24 UTC history rewrite) + re-applied
preflight commit `91a75b2` + this change. Same tools container and isolated test
DB/Redis as `2026-11-14-cp-c03-production-preflight.md`.

| Command | Result |
|---|---|
| `pytest tests/release_qa/test_production_preflight.py` | 69 passed, 0 skipped |
| `pytest tests/backend/test_storage_xml.py` (B storage, unchanged) | 24 passed |
| `uv run pytest` (full Python suite) | 385 passed, 3 skipped (live web URL unset), 0 failed |
| `ruff check services packages scripts tests infra`; `--select S` on preflight | exit 0; exit 0 |
| `python scripts/check_repository.py` | exit 0 |

The first full run had 1 failure (`tests/release_math_qa/test_benchmark_archive.py`,
source-hash mismatch). Cause: 69 `.py` files in this Windows checkout had CRLF working-tree
line endings despite `.gitattributes` `*.py text eol=lf`. The index and committed content
were LF. After rewriting those files from the index (no content change), the generator
hash matched the archive (`8c507328…`) and the full suite passed. Not a code defect;
hosted Linux CI checks out LF.

## Not done (needs owner inputs or cloud access)

Real S3 HeadBucket/PutObject/GetObject, encryption metadata, denied-permission/
wrong-region/expired-credential cases, the IAM policy, bucket controls and KMS. These need an
approved AWS account, region, bucket, workload identity and budget (guide W0/W1
acceptance). Recorded or local tests do not satisfy the S3 gate.
