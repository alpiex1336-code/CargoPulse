"""Adversarial host settings must not escape the local S3 region probes."""

import os
import socket

import pytest
from botocore.httpsession import URLLib3Session
from botocore.utils import ContainerMetadataFetcher, InstanceMetadataFetcher

from .test_production_preflight import s3_client_region


@pytest.mark.parametrize(
    "inherited",
    [
        {"AWS_ACCESS_KEY_ID": "inherited-partial-key"},
        {"AWS_DEFAULT_PROFILE": "missing-inherited-profile"},
        {"AWS_PROFILE": "missing-inherited-profile"},
        {"AWS_CONTAINER_CREDENTIALS_FULL_URI": "http://127.0.0.1:19091/credentials"},
        {"AWS_CONTAINER_CREDENTIALS_RELATIVE_URI": "/inherited-credentials"},
        {
            "AWS_ROLE_ARN": "arn:aws:iam::123456789012:role/synthetic-test",
            "AWS_WEB_IDENTITY_TOKEN_FILE": "/nonexistent-inherited-web-identity-token",
        },
        {
            "AWS_ENDPOINT_URL": "https://inherited.invalid",
            "AWS_ENDPOINT_URL_S3": "https://inherited-s3.invalid",
            "AWS_ENDPOINT_URL_STS": "https://inherited-sts.invalid",
        },
    ],
    ids=[
        "partial-credentials",
        "default-profile",
        "profile",
        "ecs-full",
        "ecs-relative",
        "web-identity",
        "endpoints",
    ],
)
@pytest.mark.parametrize(
    ("workload", "expected_region"),
    [
        ({"AWS_REGION": "ap-east-1"}, "us-east-1"),
        ({"AWS_REGION": "ap-east-1", "AWS_DEFAULT_REGION": "ap-east-1"}, "ap-east-1"),
    ],
    ids=["sdk-fallback", "forwarded-region"],
)
def test_inherited_aws_settings_cannot_affect_local_region_probe(
    monkeypatch, tmp_path, inherited, workload, expected_region
):
    from cargopulse_api import storage

    for key, value in inherited.items():
        monkeypatch.setenv(key, value)
    calls = []

    def reject_external_lookup(*args, **kwargs):
        calls.append("external lookup")
        raise AssertionError("The region probe attempted external credential or network access")

    # These spies fail before any provider can contact metadata, DNS or an endpoint.
    monkeypatch.setattr(ContainerMetadataFetcher, "retrieve_full_uri", reject_external_lookup)
    monkeypatch.setattr(ContainerMetadataFetcher, "retrieve_uri", reject_external_lookup)
    monkeypatch.setattr(
        InstanceMetadataFetcher, "retrieve_iam_role_credentials", reject_external_lookup
    )
    monkeypatch.setattr(URLLib3Session, "send", reject_external_lookup)
    monkeypatch.setattr(socket, "getaddrinfo", reject_external_lookup)
    monkeypatch.setattr(socket.socket, "connect", reject_external_lookup)
    observed = []
    real_objects = storage.PrivateObjects

    def inspect_objects(settings):
        objects = real_objects(settings)
        observed.append(objects.s3.meta.endpoint_url)
        return objects

    # Inspect the real client's resolved endpoint without replacing SDK resolution.
    monkeypatch.setattr(storage, "PrivateObjects", inspect_objects)
    assert s3_client_region(monkeypatch, tmp_path, workload) == expected_region
    expected_endpoint = (
        "https://s3.amazonaws.com"
        if expected_region == "us-east-1"
        else f"https://s3.{expected_region}.amazonaws.com"
    )
    assert observed == [expected_endpoint]
    assert all(os.environ.get(key) != value for key, value in inherited.items())
    assert calls == []


@pytest.mark.parametrize("operation", ["dns", "connect", "connect-ex", "create-connection"])
def test_region_probe_keeps_a_fail_on_network_guard(monkeypatch, tmp_path, operation):
    s3_client_region(monkeypatch, tmp_path, {"AWS_DEFAULT_REGION": "ap-east-1"})
    with pytest.raises(AssertionError, match="Region resolution must not access the network"):
        if operation == "dns":
            socket.getaddrinfo("must-not-resolve.invalid", 443)
        elif operation == "create-connection":
            socket.create_connection(("127.0.0.1", 19091))
        else:
            with socket.socket() as connection:
                if operation == "connect":
                    connection.connect(("127.0.0.1", 19091))
                else:
                    connection.connect_ex(("127.0.0.1", 19091))
