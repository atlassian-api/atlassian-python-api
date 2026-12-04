import pytest
from requests import Request

from atlassian import Jira

OAUTH = {
    "access_token": "access-token",
    "access_token_secret": "access-token-secret",
    "consumer_key": "consumer-key",
    "key_cert": "private-key",
}


def test_oauth1_signs_with_rsa_sha1_by_default():
    jira = Jira("http://localhost:8080", oauth=OAUTH)
    assert jira._session.auth.client.signature_method == "RSA-SHA1"


def test_oauth1_signature_method_can_be_overridden():
    jira = Jira("http://localhost:8080", oauth=dict(OAUTH, signature_method="RSA-SHA256"))
    assert jira._session.auth.client.signature_method == "RSA-SHA256"


def test_oauth1_request_carries_rsa_sha1_signature():
    pytest.importorskip("jwt")
    serialization = pytest.importorskip("cryptography.hazmat.primitives.serialization")
    rsa = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.rsa")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    jira = Jira("http://localhost:8080", oauth=dict(OAUTH, key_cert=key.decode()))
    prepared = jira._session.prepare_request(Request("GET", "http://localhost:8080/rest/api/2/issue/ABC-1"))
    authorization = prepared.headers["Authorization"]
    if isinstance(authorization, bytes):
        authorization = authorization.decode()
    assert authorization.startswith("OAuth ")
    assert 'oauth_signature_method="RSA-SHA1"' in authorization
    assert 'oauth_consumer_key="consumer-key"' in authorization
    assert 'oauth_token="access-token"' in authorization
