"""Fail-closed preflight for production/staging deployment inputs (CP-C03, Team D).

Checks the injected deployment values and the rendered ``compose.production.yaml``
before anything is started. It never prints, logs or writes a supplied value: the
report contains only rule IDs, variable/service names and fixed messages.

This is a static gate. A PASS does not test DNS, TLS handshakes, certificates, IdP
metadata, IAM, network policy, registry signatures or service availability; those
remain intended-environment acceptance checks (see docs/PRODUCTION_DEPLOYMENT.md).

Usage (values come from the target secret manager, never from a committed file):

    python infra/production_preflight.py --from-environment [--maintenance]
    python infra/production_preflight.py --env-file /run/secrets/cargopulse.env

Exit codes: 0 PASS, 1 FAIL, 2 usage/tooling error (also fail-closed).
"""

from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_COMPOSE = ROOT / "compose.production.yaml"

REQUIRED = (
    "API_IMAGE",
    "WEB_IMAGE",
    "EDGE_IMAGE",
    "CARGOPULSE_DOMAIN",
    "OIDC_ISSUER",
    "OIDC_CLIENT_ID",
    "OIDC_REQUIRED_ACR",
    "OIDC_TENANT_ID",
    "DATABASE_URL",
    "REDIS_URL",
    "OBJECT_STORE_BUCKET",
    "AWS_REGION",
    "OTEL_EXPORTER_OTLP_ENDPOINT",
)
# Every key the preflight reads; anything else is ignored and never echoed.
KNOWN = REQUIRED + (
    "APP_ENV",
    "APP_BASE_URL",
    "OIDC_REDIRECT_URI",
    "OIDC_CLIENT_SECRET",
    "OBJECT_STORE_ENDPOINT",
    "MAX_PENDING_JOBS_PER_TENANT",
    "AWS_DEFAULT_REGION",
    "DATABASE_ADMIN_URL",
    "ENABLE_DEVELOPMENT_AUTH",
    "ENABLE_EXTERNAL_WRITE",
    "ENABLE_LIVE_CONNECTORS",
    "ENABLE_PROTECT",
    "AUTO_CREATE_SCHEMA",
)
MUST_BE_FALSE = (
    "ENABLE_DEVELOPMENT_AUTH",
    "ENABLE_EXTERNAL_WRITE",
    "ENABLE_LIVE_CONNECTORS",
    "ENABLE_PROTECT",
    "AUTO_CREATE_SCHEMA",
)
# RFC 2606 / RFC 6761 special-use names and common template markers.
RESERVED_SUFFIXES = (".example", ".invalid", ".test", ".localhost", ".local")
RESERVED_NAMES = ("localhost", "example.com", "example.net", "example.org")
PLACEHOLDER = re.compile(r"replace[_-]?with|change[_-]?me|todo|placeholder|[<>{}]", re.I)
DIGEST_REF = re.compile(
    r"^(?P<repo>[a-z0-9]+(?:[._-][a-z0-9]+)*(?::[0-9]{1,5})?(?:/[a-z0-9]+(?:[._-][a-z0-9]+)*)*)"
    r"(?::[A-Za-z0-9_][A-Za-z0-9_.-]{0,127})?@sha256:[0-9a-f]{64}$"
)
AWS_REGION_NAME = re.compile(r"^[a-z]{2,4}(-[a-z]+){1,3}-[0-9]{1,2}$")
HOSTNAME = re.compile(r"^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
DNS_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
NUMERIC_IPV4 = re.compile(r"(?:0x[0-9a-f]+|[0-9]+)(?:\.(?:0x[0-9a-f]+|[0-9]+)){0,3}")
# Other libpq options can override the authority or use a service definition.
# Extend this deployment contract explicitly rather than accepting driver kwargs.
DB_QUERY_OPTIONS = frozenset(
    {
        "sslmode",
        "sslrootcert",
        "sslcert",
        "sslkey",
        "sslpassword",
        "sslcrl",
        "sslcrldir",
        "connect_timeout",
        "application_name",
        "channel_binding",
        "target_session_attrs",
    }
)
REDIS_TLS_OPTIONS = frozenset(
    {
        "ssl_cert_reqs",
        "ssl_check_hostname",
        "ssl_ca_certs",
        "ssl_ca_data",
        "ssl_ca_path",
        "ssl_certfile",
        "ssl_keyfile",
        "ssl_password",
    }
)


@dataclass(frozen=True)
class Finding:
    rule: str
    subject: str
    message: str


def _reserved(host: str) -> bool:
    host = host.lower().rstrip(".")
    return (
        host in RESERVED_NAMES
        or host.endswith(RESERVED_SUFFIXES)
        or any(host.endswith("." + name) for name in RESERVED_NAMES)
    )


def _without_password(value: str) -> str:
    """Secrets may legitimately contain marker characters; inspect the URL shape only."""
    if "://" not in value:
        return value
    try:
        parts = urlsplit(value)
    except ValueError:
        # URL validation below emits a fixed finding; parser exceptions can
        # contain the complete userinfo and must never escape to stderr.
        return ""
    if parts.password is None:
        return value
    return parts._replace(netloc=parts.netloc.rsplit("@", 1)[-1]).geturl()


def _split_url(subject: str, value: str, out: list[Finding]):
    try:
        if any(ord(character) < 32 or ord(character) == 127 for character in value):
            raise ValueError
        parts = urlsplit(value)
        if parts.port == 0:  # Access also validates syntax and the upper bound.
            raise ValueError
        if parts.fragment:
            raise ValueError
        return parts
    except ValueError:
        out.append(Finding("P-URL-SHAPE", subject, "must be a well-formed URL"))
        return None


def _loopback_or_unspecified(host: str) -> bool:
    try:
        address = ipaddress.ip_address(host.strip("[]").rstrip("."))
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return address.is_loopback or address.is_unspecified or address.is_link_local


def _public_host(subject: str, host: str | None, out: list[Finding], rule: str) -> None:
    """Public names (domain, issuer, collector) must be real DNS names, not IPs."""
    if not host or not HOSTNAME.match(host.lower()):
        out.append(Finding(rule, subject, "host must be a fully qualified DNS name"))
    elif _reserved(host):
        out.append(Finding(rule, subject, "host uses a reserved/special-use name"))


def _private_host(subject: str, host: str | None, out: list[Finding], rule: str) -> None:
    """Managed services may use private names/IPs, never loopback or reserved names."""
    if not host:
        out.append(Finding(rule, subject, "host is missing"))
        return
    host = host.lower().rstrip(".")
    if _loopback_or_unspecified(host) or _reserved(host):
        out.append(Finding(rule, subject, "host is loopback, unspecified or reserved"))
        return
    try:
        ipaddress.ip_address(host)
    except ValueError:
        # libc accepts abbreviated/octal/hex IPv4 forms that ipaddress rejects.
        # A deployment endpoint must be one canonical IP or DNS name, not a list.
        if (
            NUMERIC_IPV4.fullmatch(host)
            or len(host) > 253
            or not all(DNS_LABEL.fullmatch(label) for label in host.split("."))
        ):
            out.append(Finding(rule, subject, "must use one canonical IP or DNS hostname"))


def _https_url(subject: str, value: str, out: list[Finding]) -> None:
    parts = _split_url(subject, value, out)
    if parts is None:
        return
    if parts.scheme != "https":
        out.append(Finding("P-TLS-HTTPS", subject, "must use https"))
    if parts.username is not None or parts.password is not None or parts.query:
        out.append(Finding("P-URL-SHAPE", subject, "must not contain credentials/query/fragment"))
    _public_host(subject, parts.hostname, out, "P-HOST-PUBLIC")


def _database_url(
    subject: str, value: str, out: list[Finding]
) -> tuple[str, tuple[str, int, str]] | None:
    parts = _split_url(subject, value, out)
    if parts is None:
        return None
    if parts.scheme != "postgresql+psycopg":
        out.append(Finding("P-DB-SCHEME", subject, "must use postgresql+psycopg"))
        return None
    _private_host(subject, parts.hostname, out, "P-DB-HOST")
    query = parse_qs(parts.query, keep_blank_values=True)
    if any(key not in DB_QUERY_OPTIONS or len(values) != 1 for key, values in query.items()):
        out.append(Finding("P-DB-OPTIONS", subject, "contains unsupported or repeated options"))
    if query.get("sslmode") != ["verify-full"]:
        out.append(Finding("P-DB-TLS", subject, "must set sslmode=verify-full"))
    try:
        role = unquote(parts.username or "", errors="strict")
        database = unquote(parts.path.removeprefix("/"), errors="strict")
    except UnicodeError:
        out.append(Finding("P-URL-SHAPE", subject, "must use valid URL encoding"))
        return None
    if not role:
        out.append(Finding("P-DB-ROLE", subject, "must name an explicit database role"))
    if not database:
        out.append(Finding("P-DB-TARGET", subject, "must name an explicit database"))
    host = (parts.hostname or "").lower().rstrip(".")
    try:
        host = str(ipaddress.ip_address(host))
    except ValueError:
        pass
    return (role, (host, parts.port or 5432, database))


def check_environment(values: dict[str, str], maintenance: bool = False) -> list[Finding]:
    """Validate supplied deployment values. Never include a value in a finding."""
    out: list[Finding] = []
    get = {k: (values.get(k) or "").strip() for k in KNOWN}
    for key in REQUIRED:
        if not get[key]:
            out.append(Finding("P-REQUIRED", key, "required value is missing"))
    for key in KNOWN:
        if (
            get[key]
            and key != "OIDC_CLIENT_SECRET"
            and PLACEHOLDER.search(_without_password(get[key]))
        ):
            out.append(Finding("P-PLACEHOLDER", key, "contains a template placeholder marker"))
    for key in MUST_BE_FALSE:
        if get[key] and get[key].lower() != "false":
            out.append(Finding("P-FLAG", key, "must be false or unset in production"))
    if get["APP_ENV"] and get["APP_ENV"] != "production":
        out.append(Finding("P-FLAG", "APP_ENV", "must be production or unset"))

    domain = get["CARGOPULSE_DOMAIN"].lower()
    if domain:
        _public_host("CARGOPULSE_DOMAIN", domain, out, "P-DOMAIN")
        expected = {
            "APP_BASE_URL": f"https://{domain}",
            "OIDC_REDIRECT_URI": f"https://{domain}/api/v1/auth/callback",
        }
        for key, wanted in expected.items():
            if get[key] and get[key].rstrip("/") != wanted:
                out.append(Finding("P-ORIGIN", key, "must match https://CARGOPULSE_DOMAIN"))

    for key in ("OIDC_ISSUER", "OTEL_EXPORTER_OTLP_ENDPOINT"):
        if get[key]:
            _https_url(key, get[key], out)
    if get["OBJECT_STORE_ENDPOINT"]:
        _https_url("OBJECT_STORE_ENDPOINT", get["OBJECT_STORE_ENDPOINT"], out)
    if get["OIDC_TENANT_ID"]:
        try:
            UUID(get["OIDC_TENANT_ID"])
        except ValueError:
            out.append(Finding("P-TENANT", "OIDC_TENANT_ID", "must be a provisioned UUID"))
    if get["MAX_PENDING_JOBS_PER_TENANT"] and not (
        re.fullmatch(r"[0-9]{1,3}", get["MAX_PENDING_JOBS_PER_TENANT"])
        and 1 <= int(get["MAX_PENDING_JOBS_PER_TENANT"]) <= 128
    ):
        out.append(Finding("P-LIMIT", "MAX_PENDING_JOBS_PER_TENANT", "must be 1..128"))
    # The pinned SDK resolves the client region from AWS_DEFAULT_REGION only; compose derives
    # it from AWS_REGION. A second, different value would silently split the configuration.
    if get["AWS_REGION"] and not AWS_REGION_NAME.match(get["AWS_REGION"]):
        out.append(Finding("P-REGION", "AWS_REGION", "must be an AWS region code"))
    if get["AWS_DEFAULT_REGION"] and get["AWS_DEFAULT_REGION"] != get["AWS_REGION"]:
        out.append(Finding("P-REGION", "AWS_DEFAULT_REGION", "must equal AWS_REGION or be unset"))

    if get["REDIS_URL"]:
        parts = _split_url("REDIS_URL", get["REDIS_URL"], out)
        if parts is not None:
            query = parse_qs(parts.query, keep_blank_values=True)
            if parts.scheme != "rediss":
                out.append(Finding("P-REDIS-TLS", "REDIS_URL", "must use rediss:// (TLS)"))
            if query.get("ssl_cert_reqs", ["required"]) != ["required"]:
                out.append(Finding("P-REDIS-TLS", "REDIS_URL", "must not relax certificate checks"))
            hostname_check = query.get("ssl_check_hostname", ["true"])
            if len(hostname_check) != 1 or hostname_check[0].lower() != "true":
                out.append(Finding("P-REDIS-TLS", "REDIS_URL", "must verify certificate hostnames"))
            if any(key.startswith("ssl_") and key not in REDIS_TLS_OPTIONS for key in query):
                out.append(Finding("P-REDIS-TLS", "REDIS_URL", "contains unreviewed TLS options"))
            try:
                host = unquote(parts.hostname or "", errors="strict")
            except UnicodeError:
                out.append(Finding("P-URL-SHAPE", "REDIS_URL", "must use valid URL encoding"))
            else:
                _private_host("REDIS_URL", host, out, "P-REDIS-HOST")

    runtime = (
        _database_url("DATABASE_URL", get["DATABASE_URL"], out) if get["DATABASE_URL"] else None
    )
    admin_value = get["DATABASE_ADMIN_URL"]
    if maintenance:
        if not admin_value:
            out.append(
                Finding("P-ADMIN-SCOPE", "DATABASE_ADMIN_URL", "required for maintenance runs")
            )
        else:
            admin = _database_url("DATABASE_ADMIN_URL", admin_value, out)
            if admin_value == get["DATABASE_URL"] or (runtime and admin and runtime[0] == admin[0]):
                out.append(
                    Finding("P-ADMIN-SCOPE", "DATABASE_ADMIN_URL", "must use a distinct owner role")
                )
            elif runtime and admin and runtime[1] != admin[1]:
                out.append(
                    Finding("P-ADMIN-SCOPE", "DATABASE_ADMIN_URL", "must target the same database")
                )
    elif admin_value:
        out.append(
            Finding("P-ADMIN-SCOPE", "DATABASE_ADMIN_URL", "inject only for the maintenance run")
        )

    images = {}
    for key in ("API_IMAGE", "WEB_IMAGE", "EDGE_IMAGE"):
        ref = get[key]
        if not ref:
            continue
        match = DIGEST_REF.match(ref)
        if not match:
            out.append(Finding("P-IMAGE-DIGEST", key, "must be an immutable name@sha256:<64 hex>"))
            continue
        repo = match["repo"]
        registry = repo.split("/", 1)[0]
        if repo.rsplit("/", 1)[-1].startswith("cargopulse-local-") or registry.split(":")[0] in (
            "localhost",
            "127.0.0.1",
        ):
            out.append(Finding("P-IMAGE-SOURCE", key, "must reference a published registry image"))
        images[key] = ref
    if images.get("API_IMAGE") and images.get("API_IMAGE") == images.get("WEB_IMAGE"):
        out.append(Finding("P-IMAGE-SOURCE", "WEB_IMAGE", "must differ from API_IMAGE"))
    return out


def render_compose(compose_file: Path, values: dict[str, str]) -> dict:
    """Render the production template in memory only; output holds secrets."""
    docker = shutil.which("docker")
    if not docker:
        raise RuntimeError("docker CLI is required to render the production compose file")
    env = {k: v for k, v in os.environ.items() if k not in KNOWN and not k.startswith("COMPOSE_")}
    env.update({k: v for k, v in values.items() if k in KNOWN})
    with tempfile.TemporaryDirectory() as scratch:
        empty = Path(scratch) / "empty.env"  # Suppress implicit .env loading.
        empty.write_text("")
        result = subprocess.run(  # noqa: S603 - fixed argv; values only via environment.
            [
                docker,
                "compose",
                "--env-file",
                str(empty),
                "-f",
                str(compose_file),
                "--project-directory",
                str(compose_file.parent),
                "--profile",
                "maintenance",
                "config",
                "--format",
                "json",
            ],
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
            check=False,
        )
    if result.returncode != 0:
        # stderr can echo interpolated values; report only that rendering failed.
        raise RuntimeError("docker compose could not render the production template")
    return json.loads(result.stdout)


def check_compose(rendered: dict, values: dict[str, str]) -> list[Finding]:
    """Structural invariants of the rendered production template."""
    out: list[Finding] = []
    services = rendered.get("services", {})
    expected = {"api", "worker", "web", "edge", "migrate"}
    if set(services) != expected:
        out.append(Finding("C-SERVICES", "compose", "service set differs from reviewed template"))
    image_for = {
        "api": "API_IMAGE",
        "worker": "API_IMAGE",
        "migrate": "API_IMAGE",
        "web": "WEB_IMAGE",
        "edge": "EDGE_IMAGE",
    }
    admin = (values.get("DATABASE_ADMIN_URL") or "").strip()
    for name, svc in services.items():
        env = svc.get("environment") or {}
        if svc.get("build") is not None or svc.get("pull_policy") == "build":
            out.append(
                Finding("C-IMAGE", name, "must use the published image without local builds")
            )
        if svc.get("privileged") or svc.get("network_mode") == "host" or svc.get("pid") == "host":
            out.append(Finding("C-ISOLATION", name, "privileged/host namespaces are forbidden"))
        if any("docker.sock" in str(v.get("source", "")) for v in svc.get("volumes") or []):
            out.append(Finding("C-ISOLATION", name, "container runtime socket mount is forbidden"))
        if "ALL" not in (svc.get("cap_drop") or []):
            out.append(Finding("C-CAPS", name, "must drop all Linux capabilities"))
        allowed_add = {"NET_BIND_SERVICE"} if name == "edge" else set()
        if set(svc.get("cap_add") or []) - allowed_add:
            out.append(Finding("C-CAPS", name, "adds a capability outside the reviewed set"))
        if "no-new-privileges:true" not in (svc.get("security_opt") or []):
            out.append(Finding("C-NNP", name, "must set no-new-privileges"))
        if svc.get("read_only") is not True:
            out.append(Finding("C-READONLY", name, "root filesystem must be read-only"))
        if svc.get("ports") and name != "edge":
            out.append(Finding("C-PORTS", name, "only the edge may publish ports"))
        if name in image_for and svc.get("image") != (values.get(image_for[name]) or "").strip():
            out.append(Finding("C-IMAGE", name, f"image must equal {image_for[name]}"))
        if name != "edge" and env.get("ENABLE_DEVELOPMENT_AUTH") != "false":
            out.append(Finding("C-DEVAUTH", name, "development authentication must be false"))
        if name in {"api", "worker", "migrate"}:
            expected_db = admin if name == "migrate" else (values.get("DATABASE_URL") or "").strip()
            if (env.get("DATABASE_URL") or "") != expected_db:
                out.append(
                    Finding("C-DB-SCOPE", name, "database URL differs from validated inputs")
                )
            if env.get("APP_ENV") != "production":
                out.append(Finding("C-ENV", name, "APP_ENV must be production"))
            for flag in MUST_BE_FALSE:
                if env.get(flag) != "false":
                    out.append(Finding("C-FLAG", name, f"{flag} must be false"))
            region = (values.get("AWS_REGION") or "").strip()
            if env.get("AWS_REGION") != region or env.get("AWS_DEFAULT_REGION") != region:
                out.append(
                    Finding(
                        "C-REGION",
                        name,
                        "AWS_REGION and AWS_DEFAULT_REGION must both "
                        "equal the approved region (the SDK reads AWS_DEFAULT_REGION)",
                    )
                )
        if admin and name != "migrate" and admin in {str(v) for v in env.values()}:
            out.append(Finding("C-ADMIN-SCOPE", name, "owner credential leaked outside migrate"))
    edge_ports = {
        (p.get("target"), str(p.get("published")), p.get("protocol"))
        for p in (services.get("edge", {}).get("ports") or [])
    }
    if edge_ports - {(80, "80", "tcp"), (443, "443", "tcp"), (443, "443", "udp")}:
        out.append(Finding("C-PORTS", "edge", "publishes ports outside 80/443"))
    if services.get("migrate", {}).get("profiles") != ["maintenance"]:
        out.append(Finding("C-ADMIN-SCOPE", "migrate", "must stay in the maintenance profile"))
    return out


def run(values: dict[str, str], compose_file: Path, maintenance: bool, render: bool) -> dict:
    findings = check_environment(values, maintenance)
    compose_checked = False
    if render:
        try:
            findings += check_compose(render_compose(compose_file, values), values)
            compose_checked = True
        except (RuntimeError, OSError, subprocess.TimeoutExpired, ValueError, TypeError):
            findings.append(
                Finding("C-RENDER", "compose", "production template could not be checked")
            )
    try:
        compose_sha = hashlib.sha256(compose_file.read_bytes()).hexdigest()
    except OSError:
        compose_sha = None
        findings.append(Finding("C-READ", "compose", "production template could not be read"))
    return {
        "status": "PASS" if not findings and (compose_checked or not render) else "FAIL",
        "scope": "static deployment-input and compose-structure preflight; no network checks",
        "maintenance": maintenance,
        "compose_structure_checked": compose_checked,
        "compose_sha256": compose_sha,
        "findings": [asdict(f) for f in findings],
    }


def parse_env_file(path: Path) -> dict[str, str]:
    """Minimal KEY=VALUE reader (no interpolation, no export, no echo)."""
    values = {}
    for number, line in enumerate(path.read_text().splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if not sep or not re.fullmatch(r"[A-Z][A-Z0-9_]*", key.strip()):
            raise SystemExit(f"Malformed env line {number}; value not shown")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        values[key.strip()] = value
    return values


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--env-file", type=Path, help="KEY=VALUE file from the secret manager")
    source.add_argument("--from-environment", action="store_true", help="read process env")
    parser.add_argument("--compose-file", type=Path, default=DEFAULT_COMPOSE)
    parser.add_argument(
        "--maintenance",
        action="store_true",
        help="validate the one-shot migration inputs (requires DATABASE_ADMIN_URL)",
    )
    parser.add_argument(
        "--no-compose-render",
        action="store_true",
        help="skip docker rendering; the report then states it was not checked",
    )
    args = parser.parse_args(argv)
    values = parse_env_file(args.env_file) if args.env_file else dict(os.environ)
    report = run(
        {k: v for k, v in values.items() if k in KNOWN},
        args.compose_file,
        args.maintenance,
        not args.no_compose_render,
    )
    if args.no_compose_render:
        report["status"] = "FAIL" if report["findings"] else "PASS_ENV_ONLY"
    print(json.dumps(report, indent=2))
    return 0 if report["status"] in {"PASS", "PASS_ENV_ONLY"} else 1


if __name__ == "__main__":
    sys.exit(main())
