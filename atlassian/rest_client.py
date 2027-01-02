# coding=utf-8

import logging
import math
import random
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.cookiejar import CookieJar
from json import dumps
from typing import (
    Dict,
    List,
    Optional,
    Tuple,
    Union,
    overload,
)
from urllib.parse import urlencode
import sys
import requests
import urllib3
from requests.adapters import HTTPAdapter

if sys.version_info >= (3, 8):
    from typing import Literal  # Python 3.8+
else:
    from typing_extensions import Literal  # Python <=3.7

from atlassian.typehints import T_resp_json

# Jira, Confluence and Bitbucket application links sign OAuth 1.0a requests with RSA-SHA1.
from oauthlib.oauth1 import SIGNATURE_RSA

from requests import HTTPError, Response, Session
from requests.auth import AuthBase
from requests_oauthlib import OAuth1, OAuth2
from typing_extensions import Self
from urllib3.util import Retry

from atlassian.request_utils import get_default_logger

T_resp = Union[Response, T_resp_json]
T_resp_get = Union[Response, T_resp_json, str, bytes]


log = get_default_logger(__name__)


def _curl_quote(value: str) -> str:
    """Quote a value for a POSIX shell cURL command."""
    return "'" + value.replace("'", "'\"'\"'") + "'"


def _is_form_urlencoded(headers: Optional[dict]) -> bool:
    """Return whether ``headers`` declare an ``application/x-www-form-urlencoded`` body."""
    for key, value in (headers or {}).items():
        if key.lower() == "content-type" and isinstance(value, str):
            return value.split(";", 1)[0].strip().lower() == "application/x-www-form-urlencoded"
    return False


def _merge_extra_kwargs_into_params(kwargs: Optional[dict], params: Optional[dict]) -> Optional[dict]:
    """Fold extra keyword arguments into query parameters.

    The HTTP verb helpers have fixed signatures, but many resource wrappers
    forward ``**kwargs`` straight into them.  Any additional keyword (e.g.
    ``expand=..., status=...``) is therefore treated as a query parameter,
    matching the ergonomics users relied on in earlier releases.
    """
    if not kwargs:
        return params
    merged = dict(params) if params else {}
    merged.update(kwargs)
    return merged


class _ExplicitTokenAuth(AuthBase):
    """Prevent Requests from replacing an explicit token with ``.netrc`` auth."""

    def __call__(self, request):
        return request


class _CappedRetry(Retry):
    """urllib3 ``Retry`` that applies ``backoff_max`` to ``Retry-After`` delays too."""

    def get_retry_after(self, response):
        delay = super().get_retry_after(response)
        return None if delay is None else min(delay, self.backoff_max)


class AtlassianRestAPI(object):
    default_headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    experimental_headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-ExperimentalApi": "opt-in",
    }
    # https://developer.atlassian.com/server/confluence/enable-xsrf-protection-for-your-app/#scripting
    form_token_headers = {
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "X-Atlassian-Token": "no-check",
    }
    # https://developer.atlassian.com/server/confluence/enable-xsrf-protection-for-your-app/#scripting
    no_check_headers = {"X-Atlassian-Token": "no-check"}
    # https://developer.atlassian.com/server/confluence/enable-xsrf-protection-for-your-app/#scripting
    safe_mode_headers = {
        "X-Atlassian-Token": "no-check",
        "Content-Type": "application/vnd.atl.plugins.safe.mode.flag+json",
    }
    # https://developer.atlassian.com/server/confluence/enable-xsrf-protection-for-your-app/#scripting
    experimental_headers_general = {
        "X-Atlassian-Token": "no-check",
        "X-ExperimentalApi": "opt-in",
    }
    response = None

    def __init__(
        self,
        url: str,
        username: Optional[str] = None,
        password: Optional[str] = None,
        timeout: int = 75,
        api_root: str = "rest/api",
        api_version: Union[str, int] = "latest",
        verify_ssl: bool = True,
        session: Optional[requests.Session] = None,
        oauth: Optional[dict] = None,
        oauth2: Optional[dict] = None,
        cookies: Optional[CookieJar] = None,
        advanced_mode: Optional[bool] = None,
        kerberos: object = None,
        cloud: bool = False,
        proxies: Optional[Dict[str, str]] = None,
        token: Optional[str] = None,
        cert: Union[str, Tuple[str, str], None] = None,
        backoff_and_retry: bool = False,
        retry_status_codes: Optional[List[int]] = None,
        max_backoff_seconds: int = 1800,
        max_backoff_retries: int = 1000,
        backoff_factor=1.0,
        backoff_jitter=1.0,
        retry_with_header=True,
        header=None,
    ):
        """
        init function for the AtlassianRestAPI object.

        :param url: The url to be used in the request.
        :param username: Username. Defaults to None.
        :param password: Password. Defaults to None.
        :param timeout: Request timeout. Defaults to 75.
        :param api_root: Root for the api requests. Defaults to "rest/api".
        :param api_version: Version of the API to use. Defaults to "latest".
        :param verify_ssl: Turn on / off SSL verification. Defaults to True.
        :param session: Pass an existing Python requests session object. Defaults to None.
        :param oauth: OAuth 1.0a dictionary with "access_token", "access_token_secret", "consumer_key"
            and "key_cert" (the private key). Requests are signed with RSA-SHA1, as Atlassian
            application links require; set "signature_method" to override. Defaults to None.
        :param oauth2: oauth2. Defaults to None.
        :param cookies: Cookies to send with the request. Defaults to None.
        :param advanced_mode: Return results in advanced mode. Defaults to None.
        :param kerberos: Kerberos. Defaults to None.
        :param cloud: Specify if using Atlassian Cloud. Defaults to False.
        :param proxies: Specify proxies to use. Defaults to None.
        :param token: Atlassian / Jira auth token. Defaults to None.
        :param cert: Client-side certificate to use. Defaults to None.
        :param backoff_and_retry: Enable exponential backoff and retry.
                This will retry the request if there is a predefined failure. Primarily
                designed for Atlassian Cloud where API limits are commonly hit if doing
                operations on many issues, and the limits require a cooling off period.
                The wait period before the next request increases exponentially with each
                failed retry. Defaults to False.
        :param retry_status_codes: Errors to match, passed as a list of HTTP
                response codes. Defaults to [413, 429, 503].
        :param max_backoff_seconds: Max backoff seconds. When backing off, requests won't
                wait any longer than this. Defaults to 1800.
        :param max_backoff_retries: Maximum number of retries to try before
                continuing. Defaults to 1000.
        :param backoff_factor: Factor by which to multiply the backoff time (for exponential backoff).
                Defaults to 1.0.
        :param backoff_jitter: Random variation to add to the backoff time to avoid synchronized retries.
                Defaults to 1.0.
        :param retry_with_header: Enable retry logic based on the `Retry-After` header.
                If set to True, the request will automatically retry if the response
                contains a `Retry-After` header with a delay and has a status code of 429.
                The retry delay will be extracted
                from the `Retry-After` header and the request will be paused for the specified
                duration before retrying. Defaults to True.
                If the `Retry-After` header is not present, retries will not occur.
                However, if the `Retry-After` header is missing and `backoff_and_retry` is enabled,
                the retry logic will still be triggered based on the status code 429,
                provided that 429 is included in the `retry_status_codes` list.
        """
        self.url = url
        self.username = username
        self.password = password
        self.timeout = int(timeout)
        if session:
            # don't override verify if session is passed
            self.verify_ssl = session.verify
        else:
            # otherwise use the passed value or default to True
            self.verify_ssl = verify_ssl
        self.api_root = api_root
        self.api_version = api_version
        self.cookies = cookies
        self.advanced_mode = advanced_mode
        self.cloud = cloud
        self.proxies = proxies
        self.cert = cert
        self.backoff_and_retry = backoff_and_retry
        self.max_backoff_retries = max_backoff_retries
        self.retry_status_codes = retry_status_codes if retry_status_codes is not None else [413, 429, 503]
        self.max_backoff_seconds = max_backoff_seconds
        self.use_urllib3_retry = int(urllib3.__version__.split(".")[0]) >= 2
        self.backoff_factor = backoff_factor
        self.backoff_jitter = backoff_jitter
        self.retry_with_header = retry_with_header
        if session is None:
            self._session = requests.Session()
        else:
            self._session = session

        if self.proxies is not None:
            self._session.proxies = self.proxies

        if self.backoff_and_retry and self.use_urllib3_retry:
            # With total=None, unset error counters allow unlimited retries.
            # A read timeout can occur after a write has already succeeded.
            retries = _CappedRetry(
                total=None,
                connect=0,
                read=False,
                other=0,
                status=self.max_backoff_retries,
                allowed_methods=None,
                status_forcelist=self.retry_status_codes,
                backoff_factor=self.backoff_factor,
                backoff_jitter=self.backoff_jitter,
                backoff_max=self.max_backoff_seconds,
                respect_retry_after_header=self.retry_with_header,
            )
            self._session.mount(self.url, HTTPAdapter(max_retries=retries))
        if username and password:
            self._create_basic_session(username, password)
        elif token is not None:
            self._create_token_session(token)
        elif oauth is not None:
            self._create_oauth_session(oauth)
        elif oauth2 is not None:
            self._create_oauth2_session(oauth2)
        elif kerberos is not None:
            self._create_kerberos_session(kerberos)
        elif cookies is not None:
            self._session.cookies.update(cookies)
        elif header is not None:
            self._create_header_session(header)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object):
        self.close()

    def _create_basic_session(self, username: str, password: str) -> None:
        self._session.auth = (username, password)

    def _create_token_session(self, token: str) -> None:
        self._update_header("Authorization", f"Bearer {token.strip()}")
        # Requests consults ``.netrc`` when no auth handler is set, even when
        # an Authorization header is present. A no-op handler preserves the
        # explicit Bearer token without disabling proxy and CA environment
        # settings through ``Session.trust_env``.
        self._session.auth = _ExplicitTokenAuth()

    def _create_header_session(self, header: dict) -> None:
        self._session.headers.update(header)

    def _create_kerberos_session(self, _):
        from requests_kerberos import OPTIONAL, HTTPKerberosAuth

        self._session.auth = HTTPKerberosAuth(mutual_authentication=OPTIONAL)

    def _create_oauth_session(self, oauth_dict: dict) -> None:
        oauth = OAuth1(
            oauth_dict["consumer_key"],
            rsa_key=oauth_dict["key_cert"],
            signature_method=oauth_dict.get("signature_method", SIGNATURE_RSA),
            resource_owner_key=oauth_dict["access_token"],
            resource_owner_secret=oauth_dict["access_token_secret"],
        )
        self._session.auth = oauth

    def _create_oauth2_session(self, oauth_dict: dict) -> None:
        """
        Use OAuth 2.0 Authentication
        :param oauth_dict: Dictionary containing access information. Must at
            least contain "client_id" and "token". "token" is a dictionary and
            must at least contain "access_token" and "token_type".
        :return:
        """
        if "client" not in oauth_dict:
            oauth_dict["client"] = None
        oauth = OAuth2(oauth_dict["client_id"], oauth_dict["client"], oauth_dict["token"])
        self._session.auth = oauth

    def _update_header(self, key: str, value: str):
        """
        Update header for exist session
        :param key:
        :param value:
        :return:
        """
        self._session.headers.update({key: value})

    @staticmethod
    def _response_handler(response: Response) -> T_resp_json:
        try:
            return response.json()
        except ValueError:
            log.debug("Received response with no content")
            return None
        except Exception as e:
            log.error(e)
            return None

    def _calculate_backoff_value(self, retry_count):
        """
        Calculate the backoff delay for a given retry attempt.

        This method computes an exponential backoff delay based on the retry count and
        a configurable backoff factor. It optionally adds a random jitter to introduce
        variability in the delay, which can help prevent synchronized retries in
        distributed systems. The calculated backoff delay is clamped between 0 and a
        maximum allowable delay (`self.max_backoff_seconds`) to avoid excessively long
        wait times.

        :param retry_count: int, REQUIRED: The current retry attempt number (1-based).
            Determines the exponential backoff delay.
        :return: float: The calculated backoff delay in seconds, adjusted for jitter
            and clamped to the maximum allowable value.
        """
        backoff_value = self.backoff_factor * (2 ** (retry_count - 1))
        if self.backoff_jitter != 0.0:
            backoff_value += random.uniform(0, self.backoff_jitter)  # nosec B311
        return float(max(0, min(self.max_backoff_seconds, backoff_value)))

    def _parse_retry_after_header(self, header_value: Optional[str]) -> Optional[float]:
        """
        Parse the Retry-After header and return a safe delay (seconds).
        The Retry-After header may contain either an integer (delta-seconds)
        or an HTTP-date. Values are clamped to ``self.max_backoff_seconds`` to
        avoid ``time.sleep`` overflow on some platforms.
        """
        if not header_value:
            return None

        delay_seconds: Optional[float]
        try:
            delay_seconds = float(header_value)
        except (TypeError, ValueError):
            try:
                retry_after_dt = parsedate_to_datetime(header_value)
            except (TypeError, ValueError):
                log.warning("Unable to parse Retry-After header value '%s'", header_value)
                return None

            if retry_after_dt.tzinfo is None:
                retry_after_dt = retry_after_dt.replace(tzinfo=timezone.utc)
            delay_seconds = float(math.ceil((retry_after_dt - datetime.now(timezone.utc)).total_seconds()))

        if delay_seconds is None:
            return None

        if not math.isfinite(delay_seconds):
            log.debug("Retry-After value is not finite; clamping to max_backoff_seconds")
            delay_seconds = float(self.max_backoff_seconds)

        delay_seconds = max(0.0, delay_seconds)
        if delay_seconds > self.max_backoff_seconds:
            log.debug(
                "Retry-After value %.2f exceeds max_backoff_seconds (%s); clamping",
                delay_seconds,
                self.max_backoff_seconds,
            )
            delay_seconds = float(self.max_backoff_seconds)

        return delay_seconds

    def _retry_handler(self):
        """
        Creates and returns a retry handler function for managing HTTP request retries.

        The returned handler function determines whether a request should be retried
        based on the response and retry settings.

        :return: Callable[[Response], bool]: A function that takes an HTTP response object as input and
        returns `True` if the request should be retried, or `False` otherwise.
        """
        retries = 0
        retry_with_header_count = 0
        max_retry_with_header_attempts = 1  # Only retry once for Retry-After header

        def _handle(response):
            nonlocal retries, retry_with_header_count

            if self.retry_with_header and response.status_code == 429:
                if retry_with_header_count >= max_retry_with_header_attempts:
                    log.debug("Max retry attempts for Retry-After header reached, not retrying")
                    return False
                delay = self._parse_retry_after_header(response.headers.get("Retry-After"))
                if delay is not None:
                    retry_with_header_count += 1
                    log.debug(
                        "Retrying after %s seconds (attempt %d/%d)",
                        delay,
                        retry_with_header_count,
                        max_retry_with_header_attempts,
                    )
                    time.sleep(delay)
                    return True

            if not self.backoff_and_retry or self.use_urllib3_retry:
                return False

            if retries < self.max_backoff_retries and response.status_code in self.retry_status_codes:
                retries += 1
                backoff_value = self._calculate_backoff_value(retries)
                time.sleep(backoff_value)
                return True

            return False

        return _handle

    def log_curl_debug(
        self,
        method: str,
        url: str,
        data: Union[dict, str, bool, None] = None,
        headers: Optional[dict] = None,
        level: int = logging.DEBUG,
    ) -> None:
        """

        :param method:
        :param url:
        :param data:
        :param headers:
        :param level:
        :return:
        """
        headers = headers or self.default_headers
        if isinstance(data, (dict, list, tuple)) and _is_form_urlencoded(headers):
            data = urlencode(data, doseq=True)
        payload = None if data is None else (data if isinstance(data, str) else dumps(data))
        message = "curl --show-error -X {method} -H {headers} {data} {url}".format(
            method=method,
            headers=" -H ".join(_curl_quote(f"{key}: {value}") for key, value in headers.items()),
            data="" if payload is None else f"--data {_curl_quote(payload)}",
            url=_curl_quote(url),
        )
        log.log(level=level, msg=message)

    def resource_url(
        self, resource: str, api_root: Optional[str] = None, api_version: Union[str, int, None] = None
    ) -> str:
        """Build a relative REST resource URL from the configured API settings.

        Args:
            resource: Endpoint path below the API root and version.
            api_root: Optional API root overriding the client default.
            api_version: Optional API version overriding the client default.

        Returns:
            Normalized relative REST resource URL.
        """
        if api_root is None:
            api_root = self.api_root
        if api_version is None:
            api_version = self.api_version
        return "/".join(str(s).strip("/") for s in [api_root, api_version, resource] if s is not None)

    @staticmethod
    def url_joiner(url: Optional[str], path: str, trailing: Optional[bool] = None) -> str:
        """Join URL components without duplicate slashes.

        Args:
            url: Base URL or relative path.
            path: Path to append.
            trailing: Whether to add a trailing slash.

        Returns:
            Normalized joined URL.
        """
        url_link = "/".join(str(s).strip("/") for s in [url, path] if s is not None)
        if trailing:
            url_link += "/"
        return url_link

    def close(self) -> None:
        """Close the underlying HTTP session and release its connections."""
        return self._session.close()

    def request(
        self,
        method: str = "GET",
        path: str = "/",
        data: Union[dict, str, bool, None] = None,
        json: Union[dict, str, None] = None,
        flags: Optional[list] = None,
        params: Optional[dict] = None,
        headers: Optional[dict] = None,
        files: Optional[dict] = None,
        trailing: Optional[bool] = None,
        absolute: bool = False,
        advanced_mode: bool = False,
        allow_redirects: bool = True,
    ) -> Response:
        """

        :param method:
        :param path:
        :param data:
        :param json:
        :param flags:
        :param params:
        :param headers:
        :param files:
        :param trailing: bool - OPTIONAL: Add trailing slash to url
        :param absolute: bool, OPTIONAL: Do not prefix url, url is absolute
        :param advanced_mode: bool, OPTIONAL: Return the raw response
        :return:
        """
        url = self.url_joiner(None if absolute else self.url, path, trailing)
        params_already_in_url = True if "?" in url else False
        if params:
            # Like ``requests``, leave out unset parameters instead of sending ``key=None``.
            params = {key: value for key, value in params.items() if value is not None}
        query_parts = []
        if params:
            query_parts.append(urlencode(params, safe=",", doseq=True))
        if flags:
            query_parts.extend(flags)
        if query_parts:
            if url.endswith(("?", "&")):
                separator = ""
            elif params_already_in_url:
                separator = "&"
            else:
                separator = "?"
            url += separator + "&".join(query_parts)
        headers = headers or self.default_headers
        json_dump = None
        if files is None:
            if isinstance(data, (dict, list, tuple)) and _is_form_urlencoded(headers):
                # A form Content-Type promises ``key=value&...``; JSON here would
                # be rejected or misread by form endpoints.
                data = urlencode(data, doseq=True)
            # Only JSON-encode structured payloads; a plain string body is sent as-is.
            data = None if data is None else (data if isinstance(data, str) else dumps(data))
            json_dump = None if json is None else dumps(json)

        if files and any(key.lower() == "content-type" for key in headers):
            # ``requests`` builds the multipart/form-data body and its
            # Content-Type (with boundary) itself. Passing the JSON default
            # here makes servers reject the upload with 415.
            headers = {key: value for key, value in headers.items() if key.lower() != "content-type"}

        # ``requests`` reads file-like multipart values when preparing a
        # request. Reset them before every attempt so a retry cannot upload an
        # already-consumed, zero-byte file.
        file_positions = []
        if files:
            for upload in files.values():
                stream = upload[1] if isinstance(upload, (tuple, list)) and len(upload) > 1 else upload
                if hasattr(stream, "seek") and hasattr(stream, "tell"):
                    try:
                        file_positions.append((stream, stream.tell()))
                    except (OSError, ValueError):
                        pass

        retry_handler = self._retry_handler()
        while True:
            for stream, position in file_positions:
                stream.seek(position)
            self.log_curl_debug(
                method=method,
                url=url,
                headers=headers,
                data=data if data is not None else json_dump,
            )
            # ``requests`` does not accept booleans as request bodies. The
            # public client has historically accepted them, so preserve that
            # convenience while sending a valid textual representation.
            request_data = str(data).lower() if isinstance(data, bool) else data
            response = self._session.request(
                method=method,
                url=url,
                headers=headers,
                data=request_data,
                json=json,
                timeout=self.timeout,
                verify=self.verify_ssl,
                files=files,
                proxies=self.proxies,
                cert=self.cert,
                allow_redirects=allow_redirects,
            )
            continue_retries = retry_handler(response)
            if continue_retries:
                continue
            break

        response.encoding = "utf-8"

        log.debug("HTTP: %s %s -> %s %s", method, path, response.status_code, response.reason)
        log.debug("HTTP: Response text -> %s", response.text)

        if self.advanced_mode or advanced_mode:
            return response

        self.raise_for_status(response)
        return response

    # both True
    @overload
    def get(
        self,
        path: str,
        data: Union[dict, str, None] = ...,
        flags: Optional[list] = ...,
        params: Optional[dict] = ...,
        headers: Optional[dict] = ...,
        *,
        not_json_response: Literal[True],
        trailing: Optional[bool] = ...,
        absolute: bool = ...,
        advanced_mode: Literal[True],
    ) -> bytes:
        ...  # fmt: skip

    # not_json_response True
    @overload
    def get(
        self,
        path: str,
        data: Union[dict, str, None] = ...,
        flags: Optional[list] = ...,
        params: Optional[dict] = ...,
        headers: Optional[dict] = ...,
        *,
        not_json_response: Literal[True],
        trailing: Optional[bool] = ...,
        absolute: bool = ...,
        advanced_mode: bool = ...,
    ) -> bytes:
        ...  # fmt: skip

    # advanced mode True
    @overload
    def get(
        self,
        path: str,
        data: Union[dict, str, None] = ...,
        flags: Optional[list] = ...,
        params: Optional[dict] = ...,
        headers: Optional[dict] = ...,
        not_json_response: Optional[Literal[False]] = ...,
        trailing: Optional[bool] = ...,
        absolute: bool = ...,
        *,
        advanced_mode: Literal[True],
    ) -> Response:
        ...  # fmt: skip

    # both False
    @overload
    def get(
        self,
        path: str,
        data: Union[dict, str, None] = ...,
        flags: Optional[list] = ...,
        params: Optional[dict] = ...,
        headers: Optional[dict] = ...,
        not_json_response: Optional[Literal[False]] = ...,
        trailing: Optional[bool] = ...,
        absolute: bool = ...,
        advanced_mode: Literal[False] = ...,
    ) -> T_resp_json:
        ...  # fmt: skip

    # basic overall case
    @overload
    def get(
        self,
        path: str,
        data: Union[dict, str, None] = ...,
        flags: Optional[list] = ...,
        params: Optional[dict] = ...,
        headers: Optional[dict] = ...,
        not_json_response: Optional[bool] = ...,
        trailing: Optional[bool] = ...,
        absolute: bool = ...,
        advanced_mode: bool = ...,
    ) -> T_resp_get:
        ...  # fmt: skip

    def get(
        self,
        path: str,
        data: Union[dict, str, None] = None,
        flags: Optional[list] = None,
        params: Optional[dict] = None,
        headers: Optional[dict] = None,
        not_json_response: Optional[bool] = None,
        trailing: Optional[bool] = None,
        absolute: bool = False,
        advanced_mode: bool = False,
        **kwargs,
    ) -> T_resp_get:
        """
        Get request based on the python-requests module. You can override headers, and also, get not json response
        :param path:
        :param data:
        :param flags:
        :param params:
        :param headers:
        :param not_json_response: OPTIONAL: For get content from raw request's packet
        :param trailing: OPTIONAL: for wrap slash symbol in the end of string
        :param absolute: bool, OPTIONAL: Do not prefix url, url is absolute
        :param advanced_mode: bool, OPTIONAL: Return the raw response
        :return:
        """
        params = _merge_extra_kwargs_into_params(kwargs, params)

        response = self.request(
            "GET",
            path=path,
            flags=flags,
            params=params,
            data=data,
            headers=headers,
            trailing=trailing,
            absolute=absolute,
            advanced_mode=advanced_mode,
        )
        if self.advanced_mode or advanced_mode:
            return response
        if not_json_response:
            return response.content
        else:
            if not response.text:
                return None
            try:
                return response.json()
            except Exception as e:
                log.error(e)
                return response.text

    def _get_response_content(
        self,
        *args,
        fields,
        **kwargs,
    ):
        """
        :param fields: list of tuples in the form (field_name, default value (optional)).
            Used for chaining dictionary value accession.
            E.g. [("field1", "default1"), ("field2", "default2"), ("field3", )]
        """
        response = self.get(*args, **kwargs)
        if "advanced_mode" in kwargs:
            advanced_mode = kwargs["advanced_mode"]
        else:
            advanced_mode = self.advanced_mode

        if not advanced_mode:  # dict
            for field in fields:
                response = response.get(*field)
        else:  # requests.Response
            first_field = fields[0]
            response = response.json().get(*first_field)
            for field in fields[1:]:
                response = response.get(*field)

        return response

    # advanced false
    @overload
    def post(
        self,
        path: str,
        data: Union[dict, str],
        *,
        json: Union[dict, str, None] = ...,
        headers: Optional[dict] = ...,
        files: Optional[dict] = ...,
        params: Optional[dict] = ...,
        trailing: Optional[bool] = ...,
        absolute: bool = ...,
        advanced_mode: Literal[False] = ...,
    ) -> T_resp_json:
        ...  # fmt: skip

    @overload
    def post(
        self,
        path: str,
        data: Union[dict, str, None] = ...,
        json: Union[dict, str, None] = ...,
        headers: Optional[dict] = ...,
        files: Optional[dict] = ...,
        params: Optional[dict] = ...,
        trailing: Optional[bool] = ...,
        absolute: bool = ...,
        *,
        advanced_mode: Literal[False] = ...,
    ) -> T_resp_json:
        ...  # fmt: skip

    @overload
    def post(
        self,
        path: str,
        data: Union[dict, str, None] = ...,
        json: Union[dict, str, None] = ...,
        headers: Optional[dict] = ...,
        files: Optional[dict] = ...,
        params: Optional[dict] = ...,
        trailing: Optional[bool] = ...,
        absolute: bool = ...,
        advanced_mode: Literal[False] = ...,
    ) -> T_resp_json:
        ...  # fmt: skip

    # advanced True
    @overload
    def post(
        self,
        path: str,
        data: Union[dict, str, None] = ...,
        json: Union[dict, str, None] = ...,
        headers: Optional[dict] = ...,
        files: Optional[dict] = ...,
        params: Optional[dict] = ...,
        trailing: Optional[bool] = ...,
        absolute: bool = ...,
        *,
        advanced_mode: Literal[True],
    ) -> Response:
        ...  # fmt: skip

    # basic overall case
    @overload
    def post(
        self,
        path: str,
        data: Union[dict, str, None] = ...,
        json: Union[dict, str, None] = ...,
        headers: Optional[dict] = ...,
        files: Optional[dict] = ...,
        params: Optional[dict] = ...,
        trailing: Optional[bool] = ...,
        absolute: bool = ...,
        advanced_mode: bool = ...,
    ) -> Union[Response, dict, None]:
        ...  # fmt: skip

    def post(
        self,
        path: str,
        data: Union[dict, str, None] = None,
        json: Union[dict, str, None] = None,
        headers: Optional[dict] = None,
        files: Optional[dict] = None,
        params: Optional[dict] = None,
        trailing: Optional[bool] = None,
        absolute: bool = False,
        advanced_mode: bool = False,
        **kwargs,
    ) -> Union[Response, dict, None]:
        """
        :param path:
        :param data:
        :param json:
        :param headers:
        :param files:
        :param params:
        :param trailing:
        :param absolute:
        :param advanced_mode: bool, OPTIONAL: Return the raw response
        :return: if advanced_mode is not set - returns dictionary. If it is set - returns raw response.
        """
        params = _merge_extra_kwargs_into_params(kwargs, params)

        response = self.request(
            "POST",
            path=path,
            data=data,
            json=json,
            headers=headers,
            files=files,
            params=params,
            trailing=trailing,
            absolute=absolute,
            advanced_mode=advanced_mode,
        )
        if self.advanced_mode or advanced_mode:
            return response
        return self._response_handler(response)

    # advanced False
    @overload
    def put(
        self,
        path: str,
        data: Union[dict, str, bool, None] = ...,
        headers: Optional[dict] = ...,
        files: Optional[dict] = ...,
        trailing: Optional[bool] = ...,
        params: Optional[dict] = ...,
        absolute: bool = ...,
        *,
        advanced_mode: Literal[False],
    ) -> T_resp_json:
        ...  # fmt: skip

    @overload
    def put(
        self,
        path: str,
        data: Union[dict, str, bool, None] = ...,
        headers: Optional[dict] = ...,
        files: Optional[dict] = ...,
        trailing: Optional[bool] = ...,
        params: Optional[dict] = ...,
        absolute: bool = ...,
        advanced_mode: Literal[False] = ...,
    ) -> T_resp_json:
        ...  # fmt: skip

    # advanced True
    @overload
    def put(
        self,
        path: str,
        data: Union[dict, str, bool, None] = ...,
        headers: Optional[dict] = ...,
        files: Optional[dict] = ...,
        trailing: Optional[bool] = ...,
        params: Optional[dict] = ...,
        absolute: bool = ...,
        *,
        advanced_mode: Literal[True],
    ) -> Response:
        ...  # fmt: skip

    # basic overall case
    @overload
    def put(
        self,
        path: str,
        data: Union[dict, str, bool, None] = ...,
        headers: Optional[dict] = ...,
        files: Optional[dict] = ...,
        trailing: Optional[bool] = ...,
        params: Optional[dict] = ...,
        absolute: bool = ...,
        advanced_mode: bool = ...,
    ) -> Union[Response, dict, None]:
        ...  # fmt: skip

    def put(
        self,
        path: str,
        data: Union[dict, str, bool, None] = None,
        headers: Optional[dict] = None,
        files: Optional[dict] = None,
        trailing: Optional[bool] = None,
        params: Optional[dict] = None,
        absolute: bool = False,
        advanced_mode: bool = False,
        **kwargs,
    ) -> Union[Response, dict, None]:
        """
        :param path: Path of request
        :param data:
        :param headers: adjusted headers, usually it's default
        :param files:
        :param trailing:
        :param params:
        :param absolute:
        :param advanced_mode: bool, OPTIONAL: Return the raw response
        :return: if advanced_mode is not set - returns dictionary. If it is set - returns raw response.
        """
        params = _merge_extra_kwargs_into_params(kwargs, params)

        response = self.request(
            "PUT",
            path=path,
            data=data,
            headers=headers,
            files=files,
            params=params,
            trailing=trailing,
            absolute=absolute,
            advanced_mode=advanced_mode,
        )
        if self.advanced_mode or advanced_mode:
            return response
        return self._response_handler(response)

    """
        Partial modification of resource by PATCH Method
        LINK: https://developer.mozilla.org/en-US/docs/Web/HTTP/Methods/PATCH
    """

    def patch(
        self,
        path: str,
        data: Union[dict, str, None] = None,
        headers: Optional[dict] = None,
        files: Optional[dict] = None,
        trailing: Optional[bool] = None,
        params: Optional[dict] = None,
        absolute: bool = False,
        advanced_mode: bool = False,
        **kwargs,
    ) -> T_resp:
        """
        :param path: Path of request
        :param data:
        :param headers: adjusted headers, usually it's default
        :param files:
        :param trailing:
        :param params:
        :param absolute:
        :param advanced_mode: bool, OPTIONAL: Return the raw response
        :return: if advanced_mode is not set - returns dictionary. If it is set - returns raw response.
        """
        params = _merge_extra_kwargs_into_params(kwargs, params)

        response = self.request(
            "PATCH",
            path=path,
            data=data,
            headers=headers,
            files=files,
            params=params,
            trailing=trailing,
            absolute=absolute,
            advanced_mode=advanced_mode,
        )
        if self.advanced_mode or advanced_mode:
            return response
        return self._response_handler(response)

    # advanced False
    @overload
    def delete(
        self,
        path: str,
        data: Union[dict, str, None] = ...,
        headers: Optional[dict] = ...,
        params: Optional[dict] = ...,
        trailing: Optional[bool] = ...,
        absolute: bool = ...,
        *,
        advanced_mode: Literal[False],
    ) -> T_resp_json:
        ...  # fmt: skip

    @overload
    def delete(
        self,
        path: str,
        data: Union[dict, str, None] = ...,
        headers: Optional[dict] = ...,
        params: Optional[dict] = ...,
        trailing: Optional[bool] = ...,
        absolute: bool = ...,
        advanced_mode: Literal[False] = ...,
    ) -> T_resp_json:
        ...  # fmt: skip

    # advanced True
    @overload
    def delete(
        self,
        path: str,
        data: Union[dict, str, None] = ...,
        headers: Optional[dict] = ...,
        params: Optional[dict] = ...,
        trailing: Optional[bool] = ...,
        absolute: bool = ...,
        *,
        advanced_mode: Literal[True],
    ) -> Response:
        ...  # fmt: skip

    # basic overall case
    @overload
    def delete(
        self,
        path: str,
        data: Union[dict, str, None] = ...,
        headers: Optional[dict] = ...,
        params: Optional[dict] = ...,
        trailing: Optional[bool] = ...,
        absolute: bool = ...,
        advanced_mode: bool = ...,
    ) -> T_resp:
        ...  # fmt: skip

    def delete(
        self,
        path: str,
        data: Union[dict, str, None] = None,
        headers: Optional[dict] = None,
        params: Optional[dict] = None,
        trailing: Optional[bool] = None,
        absolute: bool = False,
        advanced_mode: bool = False,
        **kwargs,
    ) -> T_resp:
        """
        Deletes resources at given paths.
        :param path:
        :param data:
        :param headers:
        :param params:
        :param trailing:
        :param absolute:
        :param advanced_mode: bool, OPTIONAL: Return the raw response
        :rtype: dict
        :return: Empty dictionary to have consistent interface.
        Some of Atlassian REST resources don't return any content.
        If advanced_mode is set - returns raw response.
        """
        params = _merge_extra_kwargs_into_params(kwargs, params)

        response = self.request(
            "DELETE",
            path=path,
            data=data,
            headers=headers,
            params=params,
            trailing=trailing,
            absolute=absolute,
            advanced_mode=advanced_mode,
        )
        if self.advanced_mode or advanced_mode:
            return response
        return self._response_handler(response)

    def raise_for_status(self, response: Response) -> None:
        """
        Checks the response for errors and throws an exception if return code >= 400
        Since different tools (Atlassian, Jira, ...) have different formats of returned json,
        this method is intended to be overwritten by a tool specific implementation.
        :param response:
        :return:
        """
        if response.status_code == 401 and response.headers.get("Content-Type") != "application/json;charset=UTF-8":
            raise HTTPError("Unauthorized (401)", response=response)

        if 400 <= response.status_code < 600:
            try:
                j = response.json()
                if self.url == "https://api.atlassian.com":
                    error_msg = "\n".join([f"{k}: {v}" for k, v in list(j.items())])
                else:
                    error_msg_list = j.get("errorMessages", list())
                    errors = j.get("errors", dict())
                    if isinstance(errors, dict) and "message" not in errors:
                        error_msg_list.extend(list(errors.values()))
                    elif isinstance(errors, dict) and "message" in errors:
                        error_msg_list.append(errors.get("message", ""))
                    elif isinstance(errors, list):
                        error_msg_list.extend([v.get("message", "") if isinstance(v, dict) else v for v in errors])
                    if not error_msg_list:
                        # Bamboo and Crowd, among others, describe the failure in a
                        # top-level field rather than "errorMessages" / "errors".
                        message = j.get("message") or j.get("errorMessage")
                        if message:
                            error_msg_list = [str(message)]
                    error_msg = "\n".join(error_msg_list) if error_msg_list else "Unknown error"
            except Exception as e:
                log.error(e)
                response.raise_for_status()
            else:
                raise HTTPError(error_msg, response=response)
        else:
            response.raise_for_status()

    @property
    def session(self) -> Session:
        """Providing access to the restricted field"""
        return self._session
