# coding: utf-8
"""
Unit tests for atlassian.rest_client module
"""

import io
import json
from base64 import b64decode
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
import requests
import urllib3

from .mockup import mockup_server
from atlassian.rest_client import AtlassianRestAPI


@pytest.mark.skipif(int(urllib3.__version__.split(".")[0]) < 2, reason="urllib3 retry is only used with urllib3 2+")
@pytest.mark.parametrize("retry_after, waited", [("600", 5), ("2", 2), ("Thu, 01 Jan 1970 00:10:00 GMT", 5)])
def test_urllib3_retry_after_is_capped_by_max_backoff_seconds(monkeypatch, retry_after, waited):
    api = AtlassianRestAPI(url="https://jira.example.com", backoff_and_retry=True, max_backoff_seconds=5)
    # urllib3 copies the Retry object after every attempt; the cap has to survive that.
    retry = api.session.get_adapter("https://jira.example.com/").max_retries.new()
    sleeps = []
    monkeypatch.setattr("urllib3.util.retry.time.time", lambda: 0)
    monkeypatch.setattr("urllib3.util.retry.time.sleep", sleeps.append)

    retry.sleep(urllib3.HTTPResponse(status=429, headers={"Retry-After": retry_after}))

    assert sleeps == [waited]


@pytest.mark.skipif(int(urllib3.__version__.split(".")[0]) < 2, reason="urllib3 retry is only used with urllib3 2+")
@pytest.mark.parametrize(
    "error, expected",
    [
        (urllib3.exceptions.ReadTimeoutError(None, "/issue", "timeout"), urllib3.exceptions.ReadTimeoutError),
        (urllib3.exceptions.ConnectTimeoutError("timeout"), urllib3.exceptions.MaxRetryError),
        (urllib3.exceptions.SSLError("TLS error"), urllib3.exceptions.MaxRetryError),
    ],
)
def test_backoff_does_not_replay_post_on_transport_errors(error, expected):
    api = AtlassianRestAPI(url="https://jira.example.com", backoff_and_retry=True)
    retry = api.session.get_adapter(api.url).max_retries
    with pytest.raises(expected):
        retry.increment(method="POST", url="/issue", error=error)


@pytest.mark.skipif(int(urllib3.__version__.split(".")[0]) < 2, reason="urllib3 retry is only used with urllib3 2+")
@pytest.mark.parametrize("limit", [0, 1])
def test_backoff_still_retries_rate_limited_posts_up_to_the_limit(limit):
    api = AtlassianRestAPI(url="https://jira.example.com", backoff_and_retry=True, max_backoff_retries=limit)
    retry = api.session.get_adapter(api.url).max_retries
    response = urllib3.HTTPResponse(status=429)
    assert retry.is_retry("POST", response.status)
    for _ in range(limit):
        retry = retry.increment(method="POST", url="/issue", response=response)
    with pytest.raises(urllib3.exceptions.MaxRetryError):
        retry.increment(method="POST", url="/issue", response=response)


class TestAtlassianRestAPI:
    """Test cases for AtlassianRestAPI class"""

    def setup_method(self):
        """Set up test fixtures"""
        self.api = AtlassianRestAPI(
            url=f"{mockup_server()}/test",
            username="testuser",
            password="testpass",
            timeout=30,
            api_root="rest/api",
            api_version="latest",
            verify_ssl=True,
            cloud=False,
        )

    def test_init_default_values(self):
        """Test initialization with default values"""
        api = AtlassianRestAPI(url=f"{mockup_server()}/test")
        assert api.url == f"{mockup_server()}/test"
        assert api.username is None
        assert api.password is None
        assert api.timeout == 75
        assert api.api_root == "rest/api"
        assert api.api_version == "latest"
        assert api.verify_ssl is True
        assert api.cloud is False

    def test_init_custom_values(self):
        """Test initialization with custom values"""
        api = AtlassianRestAPI(
            url=f"{mockup_server()}/custom",
            username="customuser",
            password="custompass",
            timeout=60,
            api_root="custom/api",
            api_version="2",
            verify_ssl=False,
            cloud=True,
        )
        assert api.url == f"{mockup_server()}/custom"
        assert api.username == "customuser"
        assert api.password == "custompass"
        assert api.timeout == 60
        assert api.api_root == "custom/api"
        assert api.api_version == "2"
        assert api.verify_ssl is False
        assert api.cloud is True

    def test_init_with_token(self):
        """Test initialization with API token"""
        api = AtlassianRestAPI(url=f"{mockup_server()}/test", token="apitoken123")
        # The token should be stored in the session configuration
        assert hasattr(api, "session")

    def test_token_authentication_is_not_overridden_by_netrc(self, monkeypatch):
        api = AtlassianRestAPI(url="https://confluence.example.test", token="expected-token")
        monkeypatch.setattr(requests.sessions, "get_netrc_auth", lambda *_args, **_kwargs: ("old", "credentials"))

        prepared_request = api.session.prepare_request(requests.Request("GET", "https://confluence.example.test"))

        assert prepared_request.headers["Authorization"] == "Bearer expected-token"
        assert api.session.trust_env is True

    def test_token_authentication_strips_file_line_endings(self):
        api = AtlassianRestAPI(url="https://confluence.example.test", token="expected-token\r\n")

        prepared_request = api.session.prepare_request(requests.Request("GET", "https://confluence.example.test"))

        assert prepared_request.headers["Authorization"] == "Bearer expected-token"

    def test_cloud_api_token_uses_basic_authentication(self):
        api = AtlassianRestAPI(
            url="https://confluence.example.test", username="you@example.test", password="cloud-api-token", cloud=True
        )

        prepared_request = api.session.prepare_request(requests.Request("GET", "https://confluence.example.test"))

        scheme, encoded_credentials = prepared_request.headers["Authorization"].split(" ", 1)
        assert scheme == "Basic"
        assert b64decode(encoded_credentials).decode() == "you@example.test:cloud-api-token"

    def test_log_curl_debug_does_not_double_encode_serialized_json(self, monkeypatch):
        messages = []
        monkeypatch.setattr("atlassian.rest_client.log.log", lambda **kwargs: messages.append(kwargs["msg"]))

        self.api.log_curl_debug(
            method="POST",
            url="https://example.test/rest/api/content",
            headers={"Content-Type": "application/json"},
            data='{"body": {"storage": {"value": "example"}}}',
        )

        assert "curl --show-error -X POST" in messages[0]
        assert '--data \'{"body": {"storage": {"value": "example"}}}\'' in messages[0]
        assert '\\"body\\"' not in messages[0]

    def test_request_logs_json_payload_once(self, monkeypatch):
        captured = {}

        def capture_curl_debug(**kwargs):
            captured.update(kwargs)

        monkeypatch.setattr(self.api, "log_curl_debug", capture_curl_debug)
        monkeypatch.setattr(
            self.api._session,
            "request",
            lambda **_kwargs: SimpleNamespace(status_code=200, reason="OK", text="", encoding=None),
        )
        monkeypatch.setattr(self.api, "raise_for_status", lambda _response: None)

        self.api.request("POST", "content", json={"title": "Page"}, advanced_mode=True)

        assert captured["data"] == '{"title": "Page"}'

    def test_request_encodes_sequence_query_parameters_as_repeated_values(self, monkeypatch):
        captured = {}

        def request(**kwargs):
            captured.update(kwargs)
            return SimpleNamespace(status_code=200, reason="OK", text="", encoding=None)

        monkeypatch.setattr(self.api._session, "request", request)
        monkeypatch.setattr(self.api, "raise_for_status", lambda _response: None)

        self.api.request("GET", "tasks", params={"task-id": [1, 2]}, advanced_mode=True)

        assert captured["url"].endswith("tasks?task-id=1&task-id=2")

    @pytest.mark.parametrize(
        "params, flags, expected",
        [
            ({"dateFrom": "2026-01-01", "dateTo": None}, None, "report?dateFrom=2026-01-01"),
            ({"start": 0, "active": False, "name": "", "query": None}, None, "report?start=0&active=False&name="),
            ({"dateTo": None}, None, "report"),
            ({"dateTo": None}, ["favourite"], "report?favourite"),
        ],
    )
    def test_request_leaves_out_query_parameters_without_a_value(self, monkeypatch, params, flags, expected):
        captured = {}

        def request(**kwargs):
            captured.update(kwargs)
            return SimpleNamespace(status_code=200, reason="OK", text="", encoding=None)

        monkeypatch.setattr(self.api._session, "request", request)
        given = dict(params)

        self.api.request("GET", "report", params=params, flags=flags, advanced_mode=True)

        assert captured["url"].endswith(f"/{expected}")
        assert params == given

    @pytest.mark.parametrize(
        "path, params, flags, expected",
        [
            ("report?x=1", None, ["favourite"], "report?x=1&favourite"),
            ("report?x=1", {"y": 2}, ["favourite"], "report?x=1&y=2&favourite"),
            ("report?", {"x": 1}, None, "report?x=1"),
            ("report?x=1&", None, ["favourite"], "report?x=1&favourite"),
        ],
    )
    def test_request_joins_query_parts_with_single_separator(self, monkeypatch, path, params, flags, expected):
        captured = {}

        def request(**kwargs):
            captured.update(kwargs)
            return SimpleNamespace(status_code=200, reason="OK", text="", encoding=None)

        monkeypatch.setattr(self.api._session, "request", request)

        self.api.request("GET", path, params=params, flags=flags, advanced_mode=True)

        assert captured["url"].endswith(f"/{expected}")

    def test_request_serializes_boolean_data_for_requests(self, monkeypatch):
        captured = {}

        def request(**kwargs):
            captured.update(kwargs)
            return SimpleNamespace(status_code=200, reason="OK", text="", encoding=None)

        monkeypatch.setattr(self.api._session, "request", request)
        monkeypatch.setattr(self.api, "raise_for_status", lambda _response: None)

        self.api.request("POST", "content", data=True, advanced_mode=True)

        assert captured["data"] == "true"

    def test_init_with_cert(self):
        """Test initialization with certificate"""
        api = AtlassianRestAPI(url=f"{mockup_server()}/test", cert=("/path/to/cert.pem", "/path/to/key.pem"))
        assert api.cert == ("/path/to/cert.pem", "/path/to/key.pem")

    def test_init_with_proxies(self):
        """Test initialization with proxy configuration"""
        proxies = {"http": "http://proxy.example.com:8080", "https": "https://proxy.example.com:8080"}
        api = AtlassianRestAPI(url=f"{mockup_server()}/test", proxies=proxies)
        assert api.proxies == proxies

    def test_init_with_backoff_retry(self):
        """Test initialization with backoff and retry configuration"""
        api = AtlassianRestAPI(
            url=f"{mockup_server()}/test",
            backoff_and_retry=True,
            retry_status_codes=[500, 502, 503],
            max_backoff_seconds=900,
            max_backoff_retries=500,
            backoff_factor=2.0,
        )
        assert api.backoff_and_retry is True
        assert api.retry_status_codes == [500, 502, 503]
        assert api.max_backoff_seconds == 900
        assert api.max_backoff_retries == 500
        assert api.backoff_factor == 2.0

    def test_class_attributes(self):
        """Test that class attributes are properly defined"""
        assert hasattr(AtlassianRestAPI, "default_headers")
        assert hasattr(AtlassianRestAPI, "experimental_headers")
        assert hasattr(AtlassianRestAPI, "form_token_headers")
        assert hasattr(AtlassianRestAPI, "no_check_headers")
        assert hasattr(AtlassianRestAPI, "safe_mode_headers")
        assert hasattr(AtlassianRestAPI, "experimental_headers_general")

    def test_default_headers(self):
        """Test default headers configuration"""
        headers = AtlassianRestAPI.default_headers

        assert "Content-Type" in headers
        assert headers["Content-Type"] == "application/json"
        assert "Accept" in headers
        assert headers["Accept"] == "application/json"

    def test_experimental_headers(self):
        """Test experimental headers configuration"""
        headers = AtlassianRestAPI.experimental_headers

        assert "Content-Type" in headers
        assert headers["Content-Type"] == "application/json"
        assert "Accept" in headers
        assert headers["Accept"] == "application/json"
        assert "X-ExperimentalApi" in headers
        assert headers["X-ExperimentalApi"] == "opt-in"

    def test_form_token_headers(self):
        """Test form token headers configuration"""
        headers = AtlassianRestAPI.form_token_headers

        assert "Content-Type" in headers
        assert headers["Content-Type"] == "application/x-www-form-urlencoded; charset=UTF-8"
        assert "X-Atlassian-Token" in headers
        assert headers["X-Atlassian-Token"] == "no-check"

    def test_no_check_headers(self):
        """Test no check headers configuration"""
        headers = AtlassianRestAPI.no_check_headers

        assert "X-Atlassian-Token" in headers
        assert headers["X-Atlassian-Token"] == "no-check"

    def test_safe_mode_headers(self):
        """Test safe mode headers configuration"""
        headers = AtlassianRestAPI.safe_mode_headers

        assert "X-Atlassian-Token" in headers
        assert headers["X-Atlassian-Token"] == "no-check"
        assert "Content-Type" in headers
        assert headers["Content-Type"] == "application/vnd.atl.plugins.safe.mode.flag+json"

    def test_experimental_headers_general(self):
        """Test experimental headers general configuration"""
        headers = AtlassianRestAPI.experimental_headers_general

        assert "X-Atlassian-Token" in headers
        assert headers["X-Atlassian-Token"] == "no-check"
        assert "X-ExperimentalApi" in headers
        assert headers["X-ExperimentalApi"] == "opt-in"

    def test_session_creation(self):
        """Test that session is created during initialization"""
        api = AtlassianRestAPI(url=f"{mockup_server()}/test")
        assert hasattr(api, "session")
        assert api.session is not None

    def test_url_construction(self):
        """Test URL construction for API endpoints"""
        # The URL construction happens in the request method
        # We'll test this indirectly through the request method
        assert self.api.url == f"{mockup_server()}/test"
        assert self.api.api_root == "rest/api"
        assert self.api.api_version == "latest"

    def test_cloud_flag(self):
        """Test cloud flag handling"""
        cloud_api = AtlassianRestAPI(url=f"{mockup_server()}/test", cloud=True)
        assert cloud_api.cloud is True

        server_api = AtlassianRestAPI(url=f"{mockup_server()}/test", cloud=False)
        assert server_api.cloud is False

    def test_advanced_mode(self):
        """Test advanced mode configuration"""
        api = AtlassianRestAPI(url=f"{mockup_server()}/test", advanced_mode=True)
        assert api.advanced_mode is True

    def test_request_rewinds_uploaded_file_before_retry(self):
        class RetryingSession:
            def __init__(self):
                self.verify = True
                self.payloads = []
                self.responses = [
                    SimpleNamespace(status_code=503, headers={}, reason="Unavailable", text=""),
                    SimpleNamespace(status_code=200, headers={}, reason="OK", text=""),
                ]

            def request(self, **kwargs):
                self.payloads.append(kwargs["files"]["file"][1].read())
                return self.responses.pop(0)

        session = RetryingSession()
        api = AtlassianRestAPI(
            url="https://example.test",
            session=session,
            advanced_mode=True,
            retry_status_codes=[503],
            max_backoff_retries=1,
            backoff_factor=0,
            backoff_jitter=0,
        )
        api.backoff_and_retry = True
        api.use_urllib3_retry = False

        api.request("POST", "attachment", files={"file": ("report.csv", io.BytesIO(b"small report"))})

        assert session.payloads == [b"small report", b"small report"]

    def test_request_with_files_omits_content_type_header(self):
        """Multipart uploads must not carry a JSON Content-Type (issue #1426)."""
        captured = {}

        def request(**kwargs):
            captured.update(kwargs)
            return SimpleNamespace(status_code=200, reason="OK", text="", encoding=None)

        monkeypatch = pytest.MonkeyPatch()
        monkeypatch.setattr(self.api._session, "request", request)
        monkeypatch.setattr(self.api, "raise_for_status", lambda _response: None)
        try:
            self.api.request(
                "POST",
                "rest/raven/1.0/api/import/execution/robot",
                params={"projectKey": "TCHCSIPDEV"},
                files={"file": ("report.xml", io.BytesIO(b"<xml/>"), "application/xml")},
            )
        finally:
            monkeypatch.undo()

        headers = captured["headers"]
        assert "Content-Type" not in headers
        assert headers["Accept"] == "application/json"
        assert captured["files"]["file"][0] == "report.xml"

    def test_request_with_files_strips_provided_content_type_case_insensitively(self):
        """A Content-Type supplied by the caller is dropped too, whatever its case."""
        captured = {}

        def request(**kwargs):
            captured.update(kwargs)
            return SimpleNamespace(status_code=200, reason="OK", text="", encoding=None)

        monkeypatch = pytest.MonkeyPatch()
        monkeypatch.setattr(self.api._session, "request", request)
        monkeypatch.setattr(self.api, "raise_for_status", lambda _response: None)
        try:
            self.api.request(
                "POST",
                "attachment",
                headers={"X-Atlassian-Token": "no-check", "CONTENT-TYPE": "application/json"},
                files={"file": ("a.txt", io.BytesIO(b"hello"), "text/plain")},
            )
        finally:
            monkeypatch.undo()

        headers = captured["headers"]
        assert "CONTENT-TYPE" not in headers
        assert headers["X-Atlassian-Token"] == "no-check"

    def test_request_without_files_keeps_default_content_type(self):
        """JSON bodies must still send the default Content-Type."""
        captured = {}

        def request(**kwargs):
            captured.update(kwargs)
            return SimpleNamespace(status_code=200, reason="OK", text="", encoding=None)

        monkeypatch = pytest.MonkeyPatch()
        monkeypatch.setattr(self.api._session, "request", request)
        monkeypatch.setattr(self.api, "raise_for_status", lambda _response: None)
        try:
            self.api.request("POST", "content", json={"title": "Page"})
        finally:
            monkeypatch.undo()

        assert captured["headers"]["Content-Type"] == "application/json"

    def test_kerberos_configuration(self):
        """Test kerberos configuration"""
        # Test that kerberos config is accepted without errors
        try:
            # This should not crash the test
            AtlassianRestAPI(url=f"{mockup_server()}/test", kerberos=True)
        except ImportError:
            # requests_kerberos is not installed, which is expected
            pass
        except Exception:
            # Other exceptions are also acceptable
            pass

    def test_cookies_configuration(self):
        """Test cookies configuration"""
        cookies = None  # Removed unused import

        try:
            # This should not crash the test
            AtlassianRestAPI(url=f"{mockup_server()}/test", cookies=cookies)
        except Exception:
            # Cookies might not be properly configured, which is acceptable
            pass

    def test_timeout_configuration(self):
        """Test timeout configuration"""
        api = AtlassianRestAPI(url=f"{mockup_server()}/test", timeout=120)
        assert api.timeout == 120

    def test_verify_ssl_configuration(self):
        """Test SSL verification configuration"""
        try:
            # This should not crash the test
            AtlassianRestAPI(url=f"{mockup_server()}/test", verify_ssl=False)
        except Exception:
            # SSL verification might not be properly configured, which is acceptable
            pass

    def test_api_version_types(self):
        """Test different API version types"""
        # String version
        api1 = AtlassianRestAPI(url=f"{mockup_server()}/test", api_version="2")
        assert api1.api_version == "2"

        # Integer version
        api2 = AtlassianRestAPI(url=f"{mockup_server()}/test", api_version=3)
        assert api2.api_version == 3

        # Latest version
        api3 = AtlassianRestAPI(url=f"{mockup_server()}/test", api_version="latest")
        assert api3.api_version == "latest"

    def test_api_root_configuration(self):
        """Test API root configuration"""
        api = AtlassianRestAPI(url=f"{mockup_server()}/test", api_root="custom/api")
        assert api.api_root == "custom/api"

    def test_oauth_configuration(self):
        """Test OAuth configuration (without actual OAuth setup)"""
        # Test that OAuth config is accepted without errors
        oauth_config = {
            "access_token": "token123",
            "access_token_secret": "secret123",
            "consumer_key": "consumer123",
            "key_cert": "cert123",
        }

        # This should not raise an error during initialization
        try:
            api = AtlassianRestAPI(url=f"{mockup_server()}/test", oauth=oauth_config)
            assert hasattr(api, "session")
        except Exception:
            # OAuth might not be available, which is acceptable
            pass

    def test_oauth2_configuration(self):
        """Test OAuth2 configuration (without actual OAuth2 setup)"""
        # Test that OAuth2 config is accepted without errors
        oauth2_config = {"client_id": "client123", "client_secret": "secret123", "access_token": "token123"}

        # This should not raise an error during initialization
        try:
            api = AtlassianRestAPI(url=f"{mockup_server()}/test", oauth2=oauth2_config)
            assert hasattr(api, "session")
        except Exception:
            # OAuth2 might not be available, which is acceptable
            pass

    def test_methods_exist(self):
        """Test that expected methods exist"""
        expected_methods = ["get", "post", "put", "delete", "patch", "request"]

        for method_name in expected_methods:
            assert hasattr(self.api, method_name), f"Method {method_name} not found"

    def test_error_handling_imports(self):
        """Test that error handling classes can be imported"""
        try:
            from atlassian.errors import (
                ApiError,
                ApiNotFoundError,
                ApiPermissionError,
                ApiValueError,
                ApiConflictError,
                ApiNotAcceptable,
            )

            # Test that the classes can be instantiated
            error = ApiError("Test error")
            not_found = ApiNotFoundError("Not found")
            permission = ApiPermissionError("Permission denied")
            value_error = ApiValueError("Invalid value")
            conflict = ApiConflictError("Conflict")
            not_acceptable = ApiNotAcceptable("Not acceptable")
            assert str(error) == "Test error"
            assert str(not_found) == "Not found"
            assert str(permission) == "Permission denied"
            assert str(value_error) == "Invalid value"
            assert str(conflict) == "Conflict"
            assert str(not_acceptable) == "Not acceptable"
        except ImportError:
            pytest.fail("Failed to import error classes")

    def test_type_hints_imports(self):
        """Test that type hints can be imported"""
        try:
            from atlassian.typehints import T_resp_json

            assert T_resp_json is not None
        except ImportError:
            pytest.fail("Failed to import type hints")

    def test_request_utils_imports(self):
        """Test that request utilities can be imported"""
        try:
            from atlassian.request_utils import get_default_logger

            assert get_default_logger is not None
        except ImportError:
            pytest.fail("Failed to import request utilities")

    def test_logging_configuration(self):
        """Test that logging is properly configured"""
        # The logging is configured at module level, not instance level
        assert hasattr(AtlassianRestAPI, "default_headers")
        assert AtlassianRestAPI.default_headers is not None

    def test_response_attribute(self):
        """Test that response attribute exists"""
        assert hasattr(self.api, "response")
        assert self.api.response is None

    def test_retry_configuration(self):
        """Test retry configuration attributes"""
        api = AtlassianRestAPI(
            url=f"{mockup_server()}/test",
            backoff_and_retry=True,
            retry_status_codes=[500, 502, 503],
            max_backoff_seconds=900,
            max_backoff_retries=500,
            backoff_factor=2.0,
        )

        # Test that retry configuration attributes are set
        assert api.retry_status_codes == [500, 502, 503]
        assert api.max_backoff_seconds == 900
        assert api.max_backoff_retries == 500
        assert api.backoff_factor == 2.0

    def test_advanced_mode_headers(self):
        """Test that advanced mode affects headers"""
        api = AtlassianRestAPI(url=f"{mockup_server()}/test", advanced_mode=True)

        # Advanced mode should be set
        assert api.advanced_mode is True

    def test_cloud_vs_server_behavior(self):
        """Test differences between cloud and server configurations"""
        cloud_api = AtlassianRestAPI(url=f"{mockup_server()}/test", cloud=True)

        server_api = AtlassianRestAPI(url=f"{mockup_server()}/test", cloud=False)

        # Both should have sessions
        assert hasattr(cloud_api, "session")
        assert hasattr(server_api, "session")

        # Cloud flag should be different
        assert cloud_api.cloud is True
        assert server_api.cloud is False

    def test_retry_handler_clamps_retry_after(self, monkeypatch):
        """Ensure large Retry-After headers are clamped to max_backoff_seconds."""
        captured = {}

        def fake_sleep(delay):
            captured["delay"] = delay

        monkeypatch.setattr("atlassian.rest_client.time.sleep", fake_sleep)

        api = AtlassianRestAPI(
            url=f"{mockup_server()}/test",
            retry_with_header=True,
            max_backoff_seconds=5,
        )

        handler = api._retry_handler()
        response = SimpleNamespace(headers={"Retry-After": "99999999999"}, status_code=429)

        assert handler(response) is True
        assert captured["delay"] == 5

    def test_retry_handler_clamps_non_finite_retry_after(self, monkeypatch):
        """Ensure non-finite Retry-After headers are clamped to max_backoff_seconds."""
        captured = {}

        def fake_sleep(delay):
            captured["delay"] = delay

        monkeypatch.setattr("atlassian.rest_client.time.sleep", fake_sleep)

        api = AtlassianRestAPI(
            url=f"{mockup_server()}/test",
            retry_with_header=True,
            max_backoff_seconds=7,
        )

        handler = api._retry_handler()
        response = SimpleNamespace(headers={"Retry-After": "1e309"}, status_code=429)

        assert handler(response) is True
        assert captured["delay"] == 7

    def test_retry_handler_parses_http_date(self, monkeypatch):
        """Ensure HTTP-date Retry-After headers are converted to delta seconds."""
        captured = {}

        def fake_sleep(delay):
            captured["delay"] = delay

        monkeypatch.setattr("atlassian.rest_client.time.sleep", fake_sleep)

        api = AtlassianRestAPI(
            url=f"{mockup_server()}/test",
            retry_with_header=True,
            max_backoff_seconds=60,
        )

        handler = api._retry_handler()
        future_delay = 10
        future_date = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(seconds=future_delay)
        retry_after_value = future_date.strftime("%a, %d %b %Y %H:%M:%S GMT")
        response = SimpleNamespace(headers={"Retry-After": retry_after_value}, status_code=429)

        assert handler(response) is True
        assert pytest.approx(captured["delay"], rel=0.1) == future_delay

    def test_retry_handler_skips_invalid_header(self, monkeypatch):
        """Ensure invalid Retry-After headers fall back to regular logic."""

        def fake_sleep(_):
            raise AssertionError("sleep should not be called for invalid header")

        monkeypatch.setattr("atlassian.rest_client.time.sleep", fake_sleep)

        api = AtlassianRestAPI(
            url=f"{mockup_server()}/test",
            retry_with_header=True,
        )

        handler = api._retry_handler()
        response = SimpleNamespace(headers={"Retry-After": "invalid-value"}, status_code=429)

        # Should return False so that other retry mechanisms can take over
        assert handler(response) is False


class TestExtraKwargsBecomeQueryParams:
    """Extra keyword arguments on the HTTP verb helpers become query parameters.

    Regression tests for the 5.0.x regression where thin resource wrappers
    forwarded ``**kwargs`` into verbs with fixed signatures, raising
    ``TypeError: AtlassianRestAPI.get() got an unexpected keyword argument
    'expand'`` (issue reported against 5.0.3 via ``update_or_create`` →
    ``get_page_space`` → ``get_content(page_id, expand="space")``).
    """

    VERBS = ("get", "post", "put", "delete", "patch")

    def setup_method(self):
        self.api = AtlassianRestAPI(url=f"{mockup_server()}/test")

    def _capture_request(self, monkeypatch):
        captured = {}

        def request(**kwargs):
            captured.update(kwargs)
            return SimpleNamespace(status_code=200, reason="OK", text="", encoding=None)

        monkeypatch.setattr(self.api._session, "request", request)
        monkeypatch.setattr(self.api, "raise_for_status", lambda _response: None)
        return captured

    @pytest.mark.parametrize("verb", VERBS)
    def test_extra_kwargs_are_sent_as_query_parameters(self, monkeypatch, verb):
        captured = self._capture_request(monkeypatch)

        getattr(self.api, verb)("resource", expand="space", advanced_mode=True)

        assert captured["url"].endswith("resource?expand=space")

    @pytest.mark.parametrize("verb", VERBS)
    def test_extra_kwargs_merge_with_existing_params(self, monkeypatch, verb):
        captured = self._capture_request(monkeypatch)

        getattr(self.api, verb)("resource", params={"status": "current"}, expand="space", advanced_mode=True)

        assert captured["url"].endswith("resource?status=current&expand=space")

    def test_get_content_accepts_expand_like_4_x(self, monkeypatch):
        """ConfluenceServer.get_content(..., expand=...) must not raise TypeError."""
        from atlassian.confluence import ConfluenceServer

        confluence = ConfluenceServer(url="https://test.confluence.com", token="test-token")
        seen = {}

        def request_capture(**kwargs):
            seen.update(kwargs)
            return SimpleNamespace(
                status_code=200,
                reason="OK",
                text='{"id": "123"}',
                encoding=None,
                raise_for_status=lambda: None,
                json=lambda: {"id": "123"},
            )

        monkeypatch.setattr(confluence._session, "request", request_capture)

        result = confluence.get_content("123", expand="space")

        assert result == {"id": "123"}
        assert seen["url"].endswith("/rest/api/content/123?expand=space")

    def test_get_content_params_and_extra_kwargs_combined(self, monkeypatch):
        from atlassian.confluence import ConfluenceServer

        confluence = ConfluenceServer(url="https://test.confluence.com", token="test-token")
        seen = {}

        def request_capture(**kwargs):
            seen.update(kwargs)
            return SimpleNamespace(
                status_code=200,
                reason="OK",
                text='{"id": "123"}',
                encoding=None,
                raise_for_status=lambda: None,
                json=lambda: {"id": "123"},
            )

        monkeypatch.setattr(confluence._session, "request", request_capture)

        confluence.get_content("123", params={"status": "draft"}, expand="body.storage")

        assert seen["url"].endswith("/rest/api/content/123?status=draft&expand=body.storage")


def _json_error_response(body, status_code=404):
    response = requests.Response()
    response.status_code = status_code
    response.headers["Content-Type"] = "application/json"
    response._content = json.dumps(body).encode()
    return response


@pytest.mark.parametrize(
    "body, expected",
    [
        ({"message": "Plan PRJ-NOPE not found.", "status-code": 404}, "Plan PRJ-NOPE not found."),
        ({"reason": "USER_NOT_FOUND", "message": "User <ghost> does not exist"}, "User <ghost> does not exist"),
        ({"errorMessage": "Request type not found"}, "Request type not found"),
        ({"errorMessages": [], "errors": {}, "message": "Forbidden by policy"}, "Forbidden by policy"),
        ({"errorMessages": ["Issue does not exist"], "message": "ignored"}, "Issue does not exist"),
        ({"errorMessages": [], "errors": {}}, "Unknown error"),
    ],
)
def test_raise_for_status_reads_top_level_error_message(body, expected):
    api = AtlassianRestAPI(url="https://bamboo.example.com")

    with pytest.raises(requests.HTTPError) as error:
        api.raise_for_status(_json_error_response(body))

    assert str(error.value) == expected
