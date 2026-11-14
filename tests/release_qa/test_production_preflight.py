"""Team D CP-C03: fail-closed production deployment preflight (infra/production_preflight.py).

All values are synthetic fixtures under a non-resolving fixture domain. Nothing here
contacts a network endpoint; docker is used only to render the compose template.
"""

import copy
import json
import shutil
from pathlib import Path

import pytest

from infra import production_preflight as preflight

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "compose.production.yaml"
CANARIES = ("CANARY-db-7f3a", "CANARY-admin-91c2", "CANARY-redis-55e0", "CANARY-oidc-0b7d")
HEX = "0123456789abcdef" * 4


def valid_env(**overrides):
    values = {
        "API_IMAGE": f"registry.preflight-fixture.net/cargopulse/api:0.1.0@sha256:{HEX}",
        "WEB_IMAGE": f"registry.preflight-fixture.net/cargopulse/web@sha256:{HEX[::-1]}",
        "EDGE_IMAGE": f"caddy:2-alpine@sha256:{'c' * 64}",
        "CARGOPULSE_DOMAIN": "recover.preflight-fixture.net",
        "APP_BASE_URL": "https://recover.preflight-fixture.net",
        "OIDC_REDIRECT_URI": "https://recover.preflight-fixture.net/api/v1/auth/callback",
        "OIDC_ISSUER": "https://login.preflight-fixture.net/tenant-a/v2.0",
        "OIDC_CLIENT_ID": "cargopulse-recover",
        "OIDC_CLIENT_SECRET": CANARIES[3],
        "OIDC_REQUIRED_ACR": "urn:preflight-fixture:mfa",
        "OIDC_TENANT_ID": "10000000-0000-4000-8000-000000000001",
        "DATABASE_URL": (
            f"postgresql+psycopg://cargopulse_app:{CANARIES[0]}@db.private.preflight-fixture.net"
            ":5432/cargopulse?sslmode=verify-full&sslrootcert=/run/ca/db.pem"
        ),
        "REDIS_URL": f"rediss://:{CANARIES[2]}@cache.private.preflight-fixture.net:6380/0",
        "OBJECT_STORE_BUCKET": "cargopulse-recover-private",
        "AWS_REGION": "ap-east-1",
        "OTEL_EXPORTER_OTLP_ENDPOINT": "https://otel.preflight-fixture.net",
        "MAX_PENDING_JOBS_PER_TENANT": "8",
        "ENABLE_DEVELOPMENT_AUTH": "false",
        "ENABLE_PROTECT": "false",
    }
    values.update(overrides)
    return {k: v for k, v in values.items() if v is not None}


ADMIN = (
    f"postgresql+psycopg://cargopulse_owner:{CANARIES[1]}@db.private.preflight-fixture.net"
    ":5432/cargopulse?sslmode=verify-full"
)


def rules(findings):
    return {(f.rule, f.subject) for f in findings}


def test_complete_fixture_passes_environment_rules():
    assert preflight.check_environment(valid_env()) == []
    assert preflight.check_environment(valid_env(DATABASE_ADMIN_URL=ADMIN), maintenance=True) == []


def test_repository_env_template_is_rejected_not_deployable():
    values = preflight.parse_env_file(ROOT / "infra/production.env.example")
    found = rules(preflight.check_environment(values))
    assert ("P-PLACEHOLDER", "APP_BASE_URL") in found
    assert ("P-PLACEHOLDER", "OIDC_ISSUER") in found
    for key in ("API_IMAGE", "DATABASE_URL", "REDIS_URL", "OIDC_TENANT_ID"):
        assert ("P-REQUIRED", key) in found
    # The template intentionally carries an empty admin URL line; empty is not injected.
    assert not any(rule == "P-ADMIN-SCOPE" for rule, _ in found)


@pytest.mark.parametrize(
    ("key", "value", "rule"),
    [
        ("API_IMAGE", "registry.preflight-fixture.net/cargopulse/api:0.1.0", "P-IMAGE-DIGEST"),
        ("API_IMAGE", f"cargopulse-local-api@sha256:{HEX}", "P-IMAGE-SOURCE"),
        ("WEB_IMAGE", f"localhost:5000/cargopulse/web@sha256:{HEX}", "P-IMAGE-SOURCE"),
        ("EDGE_IMAGE", f"caddy@sha256:{HEX[:63]}", "P-IMAGE-DIGEST"),
        ("CARGOPULSE_DOMAIN", "staging.example.com", "P-DOMAIN"),
        ("CARGOPULSE_DOMAIN", "cargopulse.test", "P-DOMAIN"),
        ("CARGOPULSE_DOMAIN", "localhost", "P-DOMAIN"),
        ("CARGOPULSE_DOMAIN", "203.0.113.10", "P-DOMAIN"),
        ("OIDC_ISSUER", "http://login.preflight-fixture.net/tenant-a", "P-TLS-HTTPS"),
        ("OIDC_ISSUER", "https://REPLACE_WITH_APPROVED_ISSUER", "P-PLACEHOLDER"),
        ("OTEL_EXPORTER_OTLP_ENDPOINT", "https://user:pw@otel.preflight-fixture.net", "P-URL-SHAPE"),
        ("OBJECT_STORE_ENDPOINT", "https://s3.localhost", "P-HOST-PUBLIC"),
        ("OIDC_TENANT_ID", "tenant-a", "P-TENANT"),
        ("MAX_PENDING_JOBS_PER_TENANT", "500", "P-LIMIT"),
        ("ENABLE_DEVELOPMENT_AUTH", "true", "P-FLAG"),
        ("ENABLE_LIVE_CONNECTORS", "TRUE", "P-FLAG"),
        ("ENABLE_EXTERNAL_WRITE", "1", "P-FLAG"),
        ("AUTO_CREATE_SCHEMA", "true", "P-FLAG"),
        ("APP_ENV", "development", "P-FLAG"),
        ("APP_BASE_URL", "https://other.preflight-fixture.net", "P-ORIGIN"),
        ("OIDC_REDIRECT_URI", "https://recover.preflight-fixture.net/callback", "P-ORIGIN"),
        (
            "DATABASE_URL",
            "postgresql+psycopg://cargopulse_app:x@db.private.preflight-fixture.net/cp?sslmode=require",
            "P-DB-TLS",
        ),
        ("DATABASE_URL", "postgresql://cargopulse_app@db.private.preflight-fixture.net/cp", "P-DB-SCHEME"),
        (
            "DATABASE_URL",
            "postgresql+psycopg://cargopulse_app@127.0.0.1:5432/cp?sslmode=verify-full",
            "P-DB-HOST",
        ),
        ("DATABASE_URL", "postgresql+psycopg://db.private.preflight-fixture.net/cp?sslmode=verify-full", "P-DB-ROLE"),
        ("REDIS_URL", "redis://:x@cache.private.preflight-fixture.net:6379/0", "P-REDIS-TLS"),
        ("REDIS_URL", "rediss://:x@cache.private.preflight-fixture.net/0?ssl_cert_reqs=none", "P-REDIS-TLS"),
        ("REDIS_URL", "rediss://:x@localhost:6380/0", "P-REDIS-HOST"),
        ("OBJECT_STORE_BUCKET", "", "P-REQUIRED"),
        ("AWS_REGION", "Asia Pacific (Hong Kong)", "P-REGION"),
        ("AWS_DEFAULT_REGION", "us-east-1", "P-REGION"),
    ],
)
def test_each_unsafe_value_fails_closed(key, value, rule):
    assert (rule, key) in rules(preflight.check_environment(valid_env(**{key: value})))


def test_identical_api_and_web_images_are_rejected():
    env = valid_env(WEB_IMAGE=valid_env()["API_IMAGE"])
    assert ("P-IMAGE-SOURCE", "WEB_IMAGE") in rules(preflight.check_environment(env))


def test_owner_credential_is_scoped_to_the_maintenance_run():
    runtime_only = rules(preflight.check_environment(valid_env(DATABASE_ADMIN_URL=ADMIN)))
    assert ("P-ADMIN-SCOPE", "DATABASE_ADMIN_URL") in runtime_only
    missing = rules(preflight.check_environment(valid_env(), maintenance=True))
    assert ("P-ADMIN-SCOPE", "DATABASE_ADMIN_URL") in missing
    same_role = ADMIN.replace("cargopulse_owner", "cargopulse_app")
    same = preflight.check_environment(valid_env(DATABASE_ADMIN_URL=same_role), maintenance=True)
    assert ("P-ADMIN-SCOPE", "DATABASE_ADMIN_URL") in rules(same)
    other_db = ADMIN.replace("/cargopulse?", "/other?")
    other = preflight.check_environment(valid_env(DATABASE_ADMIN_URL=other_db), maintenance=True)
    assert ("P-ADMIN-SCOPE", "DATABASE_ADMIN_URL") in rules(other)
    plaintext = ADMIN.replace("verify-full", "disable")
    weak = preflight.check_environment(valid_env(DATABASE_ADMIN_URL=plaintext), maintenance=True)
    assert ("P-DB-TLS", "DATABASE_ADMIN_URL") in rules(weak)


def test_marker_characters_inside_secrets_are_not_placeholders():
    url = valid_env()["DATABASE_URL"].replace(CANARIES[0], "p<w>{d}TODO")
    assert preflight.check_environment(valid_env(DATABASE_URL=url)) == []


def write_env(path, values):
    path.write_text("".join(f"{k}={v}\n" for k, v in values.items()))
    return path


def test_report_never_contains_supplied_secret_values(tmp_path, capsys):
    good = write_env(tmp_path / "good.env", valid_env())
    assert preflight.main(["--env-file", str(good), "--no-compose-render"]) == 0
    bad = write_env(
        tmp_path / "bad.env",
        valid_env(DATABASE_URL=valid_env()["DATABASE_URL"].replace("verify-full", "disable"),
                  DATABASE_ADMIN_URL=ADMIN, ENABLE_PROTECT="true"),
    )
    assert preflight.main(["--env-file", str(bad), "--no-compose-render"]) == 1
    missing_compose = tmp_path / "missing.yaml"
    missing_compose.write_text("services: {broken")
    preflight.main(["--env-file", str(good), "--compose-file", str(missing_compose)])
    output = capsys.readouterr().out
    for secret in (*CANARIES, "db.private.preflight-fixture.net", "recover.preflight-fixture.net"):
        assert secret not in output
    reports = [json.loads(chunk) for chunk in output.replace("}\n{", "}\x00{").split("\x00")]
    assert [r["status"] for r in reports] == ["PASS_ENV_ONLY", "FAIL", "FAIL"]
    assert reports[2]["compose_structure_checked"] is False
    assert {f["rule"] for f in reports[1]["findings"]} >= {"P-DB-TLS", "P-FLAG", "P-ADMIN-SCOPE"}


def test_malformed_env_file_does_not_echo_the_line(tmp_path):
    path = tmp_path / "bad.env"
    path.write_text(f"VALID=1\nnot a key {CANARIES[0]}\n")
    with pytest.raises(SystemExit) as raised:
        preflight.parse_env_file(path)
    assert CANARIES[0] not in str(raised.value)


def rendered_fixture():
    """Shape of `docker compose config --format json` for the hardened template."""
    env = valid_env()
    runtime_env = {"APP_ENV": "production", "ENABLE_DEVELOPMENT_AUTH": "false",
                   "AUTO_CREATE_SCHEMA": "false", "ENABLE_EXTERNAL_WRITE": "false",
                   "ENABLE_LIVE_CONNECTORS": "false", "ENABLE_PROTECT": "false",
                   "DATABASE_URL": env["DATABASE_URL"], "AWS_REGION": env["AWS_REGION"],
                   "AWS_DEFAULT_REGION": env["AWS_REGION"]}
    hardened = {"cap_drop": ["ALL"], "security_opt": ["no-new-privileges:true"],
                "read_only": True}
    services = {name: {**copy.deepcopy(hardened), "image": env["API_IMAGE"],
                       "environment": dict(runtime_env)} for name in ("api", "worker", "migrate")}
    services["migrate"]["profiles"] = ["maintenance"]
    services["migrate"]["environment"]["DATABASE_URL"] = ""
    services["web"] = {**copy.deepcopy(hardened), "image": env["WEB_IMAGE"],
                       "environment": {"APP_ENV": "production", "ENABLE_DEVELOPMENT_AUTH": "false"}}
    services["edge"] = {**copy.deepcopy(hardened), "image": env["EDGE_IMAGE"],
                        "cap_add": ["NET_BIND_SERVICE"],
                        "ports": [{"target": 80, "published": "80", "protocol": "tcp"},
                                  {"target": 443, "published": "443", "protocol": "tcp"},
                                  {"target": 443, "published": "443", "protocol": "udp"}]}
    return {"services": services}, env


def test_compose_rules_accept_the_hardened_shape():
    rendered, env = rendered_fixture()
    assert preflight.check_compose(rendered, env) == []


@pytest.mark.parametrize(
    ("mutate", "expected"),
    [
        (lambda s: s["edge"].pop("cap_drop"), ("C-CAPS", "edge")),
        (lambda s: s["edge"].update(cap_add=["NET_BIND_SERVICE", "SYS_ADMIN"]), ("C-CAPS", "edge")),
        (lambda s: s["edge"].pop("security_opt"), ("C-NNP", "edge")),
        (lambda s: s["edge"].pop("read_only"), ("C-READONLY", "edge")),
        (lambda s: s["web"].update(cap_add=["NET_BIND_SERVICE"]), ("C-CAPS", "web")),
        (lambda s: s["api"].update(ports=[{"target": 8000, "published": "8000"}]), ("C-PORTS", "api")),
        (lambda s: s["edge"]["ports"].append({"target": 22, "published": "22", "protocol": "tcp"}),
         ("C-PORTS", "edge")),
        (lambda s: s["worker"].update(privileged=True), ("C-ISOLATION", "worker")),
        (lambda s: s["api"].update(volumes=[{"source": "/var/run/docker.sock"}]), ("C-ISOLATION", "api")),
        (lambda s: s["web"]["environment"].update(ENABLE_DEVELOPMENT_AUTH="true"), ("C-DEVAUTH", "web")),
        (lambda s: s["api"]["environment"].update(ENABLE_PROTECT="true"), ("C-FLAG", "api")),
        (lambda s: s["worker"]["environment"].update(APP_ENV="development"), ("C-ENV", "worker")),
        (lambda s: s["worker"].update(image="caddy:latest"), ("C-IMAGE", "worker")),
        (lambda s: s["migrate"].pop("profiles"), ("C-ADMIN-SCOPE", "migrate")),
        (lambda s: s["worker"]["environment"].pop("AWS_DEFAULT_REGION"), ("C-REGION", "worker")),
        (lambda s: s["api"]["environment"].update(AWS_DEFAULT_REGION="us-east-1"),
         ("C-REGION", "api")),
        (lambda s: s["migrate"]["environment"].update(AWS_REGION="eu-west-1"),
         ("C-REGION", "migrate")),
        (lambda s: s.update(debug={"image": "busybox"}), ("C-SERVICES", "compose")),
    ],
)
def test_compose_rules_reject_each_regression(mutate, expected):
    rendered, env = rendered_fixture()
    mutate(rendered["services"])
    assert expected in rules(preflight.check_compose(rendered, env))


def test_owner_credential_leak_outside_migrate_is_detected():
    rendered, env = rendered_fixture()
    env["DATABASE_ADMIN_URL"] = ADMIN
    rendered["services"]["worker"]["environment"]["DATABASE_URL"] = ADMIN
    assert ("C-ADMIN-SCOPE", "worker") in rules(preflight.check_compose(rendered, env))


docker = pytest.mark.skipif(
    shutil.which("docker") is None, reason="docker CLI unavailable: compose rendering not exercised"
)


@docker
def test_rendered_repository_template_passes_with_complete_inputs():
    report = preflight.run(valid_env(), TEMPLATE, maintenance=False, render=True)
    assert report["compose_structure_checked"] is True, report["findings"]
    assert report["findings"] == []
    assert report["status"] == "PASS"
    maintenance = preflight.run(valid_env(DATABASE_ADMIN_URL=ADMIN), TEMPLATE, True, True)
    assert maintenance["status"] == "PASS", maintenance["findings"]


@docker
@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        # The pre-CP-C03 edge definition had none of the isolation controls.
        ("    cap_add: [NET_BIND_SERVICE]\n", "", None),
        ("      ENABLE_DEVELOPMENT_AUTH: \"false\"\n      API_INTERNAL_URL",
         "      ENABLE_DEVELOPMENT_AUTH: \"true\"\n      API_INTERNAL_URL", ("C-DEVAUTH", "web")),
        ("    command: [python, -m, cargopulse_api.worker]\n",
         "    command: [python, -m, cargopulse_api.worker]\n    ports: [\"8000:8000\"]\n",
         ("C-PORTS", "worker")),
        ("    profiles: [maintenance]\n", "", ("C-ADMIN-SCOPE", "migrate")),
    ],
)
def test_rendered_template_regressions_fail(tmp_path, old, new, expected):
    text = TEMPLATE.read_text()
    assert old in text
    mutated = tmp_path / "compose.production.yaml"
    mutated.write_text(text.replace(old, new, 1))
    report = preflight.run(valid_env(), mutated, maintenance=False, render=True)
    assert report["compose_structure_checked"] is True
    if expected is None:
        # Dropping only the bind capability is allowed (stricter); the rest must still pass.
        assert report["status"] == "PASS", report["findings"]
    else:
        assert report["status"] == "FAIL"
        assert expected in {(f["rule"], f["subject"]) for f in report["findings"]}


@docker
def test_pre_change_edge_definition_is_rejected(tmp_path):
    text = TEMPLATE.read_text()
    start = text.index("    # The only internet-facing service")
    end = text.index("    ports: [\"80:80\"")
    original = tmp_path / "compose.production.yaml"
    original.write_text(text[:start] + text[end:])
    report = preflight.run(valid_env(), original, maintenance=False, render=True)
    found = {(f["rule"], f["subject"]) for f in report["findings"]}
    assert {("C-CAPS", "edge"), ("C-NNP", "edge"), ("C-READONLY", "edge")} <= found


@docker
def test_rendering_failure_does_not_echo_inputs(tmp_path):
    env = valid_env()
    env.pop("DATABASE_URL")  # compose's own :? guard fails and would print context.
    report = preflight.run(env, TEMPLATE, maintenance=False, render=True)
    assert report["status"] == "FAIL"
    assert report["compose_structure_checked"] is False
    assert all(secret not in json.dumps(report) for secret in CANARIES)


def test_region_rules_accept_equal_or_derived_values():
    assert preflight.check_environment(valid_env(AWS_DEFAULT_REGION="ap-east-1")) == []
    for region in ("us-gov-west-1", "us-isob-east-1", "eusc-de-east-1", "ap-southeast-5"):
        env = valid_env(AWS_REGION=region)
        assert ("P-REGION", "AWS_REGION") not in rules(preflight.check_environment(env))


def s3_client_region(monkeypatch, tmp_path, workload_env):
    """Region chosen by the API's real PrivateObjects client under a workload environment.

    Fixed synthetic credentials avoid external providers; network access fails closed.
    """
    import os
    import socket

    from cargopulse_api.config import Settings
    from cargopulse_api.storage import PrivateObjects

    def forbid_network(*args, **kwargs):
        raise AssertionError("Region resolution must not access the network")

    monkeypatch.setattr(socket, "getaddrinfo", forbid_network)
    monkeypatch.setattr(socket, "create_connection", forbid_network)
    monkeypatch.setattr(socket.socket, "connect", forbid_network)
    monkeypatch.setattr(socket.socket, "connect_ex", forbid_network)
    # Host profiles, role/web-identity/container credentials, endpoints and SDK
    # settings must not affect this workload-only region resolution experiment.
    for key in tuple(os.environ):
        if key.startswith("AWS_"):
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("AWS_CONFIG_FILE", str(tmp_path / "absent-config"))
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", str(tmp_path / "absent-credentials"))
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "synthetic-region-test-key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "synthetic-region-test-secret")
    for key in ("AWS_REGION", "AWS_DEFAULT_REGION"):
        if workload_env.get(key):
            monkeypatch.setenv(key, workload_env[key])
    settings = Settings(object_bucket="cargopulse-recover-private", object_endpoint="")
    return PrivateObjects(settings).s3.meta.region_name


def test_sdk_ignores_aws_region_alone(monkeypatch, tmp_path):
    # Root cause, observed with the locked boto3/botocore: AWS_REGION alone is not read.
    assert s3_client_region(monkeypatch, tmp_path, {"AWS_REGION": "ap-east-1"}) == "us-east-1"
    assert s3_client_region(monkeypatch, tmp_path, {"AWS_DEFAULT_REGION": "ap-east-1"}) == (
        "ap-east-1"
    )


@docker
def test_rendered_sdk_workloads_resolve_the_approved_region(monkeypatch, tmp_path):
    env = valid_env(DATABASE_ADMIN_URL=ADMIN)
    rendered = preflight.render_compose(TEMPLATE, env)["services"]
    for name in ("api", "worker", "migrate"):
        workload = rendered[name]["environment"]
        assert s3_client_region(monkeypatch, tmp_path, workload) == env["AWS_REGION"], name


@docker
def test_template_without_region_forwarding_is_rejected(monkeypatch, tmp_path):
    text = TEMPLATE.read_text()
    start = text.index("    # The pinned boto3/botocore resolve")
    end = text.index("    OTEL_EXPORTER_OTLP_ENDPOINT")
    previous = tmp_path / "compose.production.yaml"
    previous.write_text(text[:start] + text[end:])
    rendered = preflight.render_compose(previous, valid_env())["services"]
    # The pre-change template silently sends S3 traffic to the SDK default region ...
    assert s3_client_region(monkeypatch, tmp_path, rendered["api"]["environment"]) == "us-east-1"
    # ... and the preflight blocks it for every SDK workload.
    report = preflight.run(valid_env(), previous, maintenance=False, render=True)
    found = {(f["rule"], f["subject"]) for f in report["findings"]}
    assert {("C-REGION", "api"), ("C-REGION", "worker"), ("C-REGION", "migrate")} <= found
