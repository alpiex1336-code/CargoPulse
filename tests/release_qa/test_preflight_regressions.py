"""Independent review regressions for the unmerged CP-C03 deployment gate.

No database, Redis server or network request is used. Driver parameter conversion
is inspected locally to establish the effective authority and TLS semantics.
"""

import copy
import json
import socket

import pytest
from redis.connection import parse_url
from sqlalchemy.dialects.postgresql.psycopg import PGDialect_psycopg
from sqlalchemy.engine import make_url

from infra import production_preflight as preflight

from .test_production_preflight import ADMIN, CANARIES, rendered_fixture, rules, valid_env


def test_driver_query_cannot_make_runtime_and_owner_the_same_role():
    runtime = valid_env()["DATABASE_URL"] + "&user=cargopulse_owner"
    effective = PGDialect_psycopg().create_connect_args(make_url(runtime))[1]
    assert effective["user"] == "cargopulse_owner"
    findings = preflight.check_environment(
        valid_env(DATABASE_URL=runtime, DATABASE_ADMIN_URL=ADMIN), maintenance=True
    )
    assert findings, "The gate must reject a driver-level authority override"


@pytest.mark.parametrize(
    "key", ["host", "hostaddr", "port", "user", "password", "dbname", "service", "options"]
)
def test_database_query_options_cannot_override_reviewed_authority(key):
    url = valid_env()["DATABASE_URL"] + f"&{key}=other"
    assert preflight.check_environment(valid_env(DATABASE_URL=url))


def test_owner_query_cannot_select_another_database():
    admin = ADMIN + "&dbname=other_database"
    effective = PGDialect_psycopg().create_connect_args(make_url(admin))[1]
    assert effective["dbname"] == "other_database"
    assert preflight.check_environment(valid_env(DATABASE_ADMIN_URL=admin), maintenance=True)


def test_encoded_identical_role_does_not_become_a_distinct_owner():
    admin = ADMIN.replace("cargopulse_owner", "cargopulse%5Fapp")
    effective = PGDialect_psycopg().create_connect_args(make_url(admin))[1]
    assert effective["user"] == "cargopulse_app"
    findings = preflight.check_environment(valid_env(DATABASE_ADMIN_URL=admin), maintenance=True)
    assert ("P-ADMIN-SCOPE", "DATABASE_ADMIN_URL") in rules(findings)


def test_database_identity_normalizes_default_port_and_percent_encoded_name():
    admin = ADMIN.replace(":5432", "").replace("/cargopulse?", "/cargo%70ulse?")
    assert preflight.check_environment(valid_env(DATABASE_ADMIN_URL=admin), maintenance=True) == []


@pytest.mark.parametrize(
    "option", ["ssl_check_hostname=false", "ssl_check_hostname=0", "ssl_check_hostname=no"]
)
def test_redis_hostname_verification_cannot_be_disabled(option):
    url = valid_env()["REDIS_URL"] + "?" + option
    assert parse_url(url)["ssl_check_hostname"] is False
    findings = preflight.check_environment(valid_env(REDIS_URL=url))
    assert ("P-REDIS-TLS", "REDIS_URL") in rules(findings)


def test_redis_explicit_hostname_verification_is_accepted():
    url = valid_env()["REDIS_URL"] + "?ssl_check_hostname=true&ssl_cert_reqs=required"
    assert parse_url(url)["ssl_check_hostname"] is True
    assert preflight.check_environment(valid_env(REDIS_URL=url)) == []


def test_unreviewed_redis_tls_overrides_are_rejected():
    url = valid_env()["REDIS_URL"] + "?ssl_exclude_verify_flags=32"
    assert ("P-REDIS-TLS", "REDIS_URL") in rules(
        preflight.check_environment(valid_env(REDIS_URL=url))
    )


def test_percent_encoded_redis_loopback_is_not_a_managed_endpoint():
    url = valid_env()["REDIS_URL"].replace(
        "cache.private.preflight-fixture.net", "%6c%6f%63%61%6c%68%6f%73%74"
    )
    assert parse_url(url)["host"] == "localhost"
    assert ("P-REDIS-HOST", "REDIS_URL") in rules(
        preflight.check_environment(valid_env(REDIS_URL=url))
    )


@pytest.mark.parametrize("key", ["DATABASE_URL", "REDIS_URL"])
@pytest.mark.parametrize("host", ["127.1", "2130706433", "0x7f000001"])
def test_noncanonical_numeric_loopback_cannot_look_like_a_private_dns_name(key, host):
    # AI_NUMERICHOST explicitly forbids a DNS lookup in this independent probe.
    resolved = socket.getaddrinfo(
        host, 443, socket.AF_INET, socket.SOCK_STREAM, flags=socket.AI_NUMERICHOST
    )
    assert {item[4][0] for item in resolved} == {"127.0.0.1"}
    previous = (
        "db.private.preflight-fixture.net"
        if key == "DATABASE_URL"
        else ("cache.private.preflight-fixture.net")
    )
    url = valid_env()[key].replace(previous, host)
    rule = "P-DB-HOST" if key == "DATABASE_URL" else "P-REDIS-HOST"
    assert (rule, key) in rules(preflight.check_environment(valid_env(**{key: url})))


@pytest.mark.parametrize("key", ["DATABASE_URL", "REDIS_URL"])
@pytest.mark.parametrize(
    "host",
    [
        "[::ffff:127.0.0.1]",
        "[::ffff:169.254.1.2]",
        "127.0.0.1.",
        "0177.0.0.1",  # libc interpretation differs by platform; the policy rejects ambiguity.
        "db.private.preflight-fixture.net,127.0.0.1",
    ],
)
def test_local_or_ambiguous_endpoint_shapes_are_rejected(key, host):
    previous = (
        "db.private.preflight-fixture.net"
        if key == "DATABASE_URL"
        else ("cache.private.preflight-fixture.net")
    )
    url = valid_env()[key].replace(previous, host)
    rule = "P-DB-HOST" if key == "DATABASE_URL" else "P-REDIS-HOST"
    assert (rule, key) in rules(preflight.check_environment(valid_env(**{key: url})))


@pytest.mark.parametrize(
    "suffix", ["&sslmode=verify-full", "&application_name=one&application_name=two"]
)
def test_repeated_database_options_are_rejected(suffix):
    assert preflight.check_environment(valid_env(DATABASE_URL=valid_env()["DATABASE_URL"] + suffix))


@pytest.mark.parametrize(
    "key",
    [
        "DATABASE_URL",
        "DATABASE_ADMIN_URL",
        "REDIS_URL",
        "OIDC_ISSUER",
        "OTEL_EXPORTER_OTLP_ENDPOINT",
        "OBJECT_STORE_ENDPOINT",
    ],
)
@pytest.mark.parametrize("malformation", ["nfkc-password", "invalid-port"])
def test_malformed_url_returns_fixed_json_without_stderr_secret(
    key, malformation, monkeypatch, capsys
):
    secret = CANARIES[0] + "\uff0fsuffix"
    if malformation == "nfkc-password":
        url = f"https://user:{secret}@service.preflight-fixture.net/path"
    else:
        secret = CANARIES[0] + "-port"
        url = f"https://service.preflight-fixture.net:{secret}/path"
    if key.startswith("DATABASE"):
        url = url.replace("https:", "postgresql+psycopg:") + "?sslmode=verify-full"
    elif key == "REDIS_URL":
        url = url.replace("https:", "rediss:")
    for name in preflight.KNOWN:
        monkeypatch.delenv(name, raising=False)
    for name, value in valid_env(**{key: url}).items():
        monkeypatch.setenv(name, value)
    args = ["--from-environment", "--no-compose-render"]
    if key == "DATABASE_ADMIN_URL":
        args.append("--maintenance")
    assert preflight.main(args) == 1
    output = capsys.readouterr()
    assert output.err == ""
    assert secret not in output.out
    report = json.loads(output.out)
    assert report["status"] == "FAIL"
    assert ("P-URL-SHAPE", key) in {(f["rule"], f["subject"]) for f in report["findings"]}


def test_compose_runtime_url_cannot_differ_from_validated_connection():
    rendered, env = rendered_fixture()
    rendered["services"]["api"]["environment"]["DATABASE_URL"] = ADMIN
    assert preflight.check_compose(rendered, env)


def test_compose_migration_must_use_the_validated_owner_url():
    rendered, env = rendered_fixture()
    env["DATABASE_ADMIN_URL"] = ADMIN
    rendered["services"]["migrate"]["environment"]["DATABASE_URL"] = env["DATABASE_URL"]
    assert preflight.check_compose(rendered, env)


def test_pinned_compose_image_cannot_be_rebuilt_from_local_source():
    rendered, env = rendered_fixture()
    altered = copy.deepcopy(rendered)
    altered["services"]["api"]["build"] = {"context": "."}
    assert preflight.check_compose(altered, env)


def test_missing_compose_is_a_controlled_failure_without_a_private_path(tmp_path):
    missing = tmp_path / "private-operator-canary.yaml"
    report = preflight.run(valid_env(), missing, maintenance=False, render=False)
    assert report["status"] == "FAIL"
    assert report["compose_sha256"] is None
    assert str(missing) not in json.dumps(report)
    assert ("C-READ", "compose") in {(f["rule"], f["subject"]) for f in report["findings"]}
