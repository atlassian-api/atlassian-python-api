# coding=utf-8
"""A support zip that can't be downloaded must raise instead of returning the error body as the file."""

import json

import pytest
from requests import HTTPError, Response

from atlassian import Jira


def _jira(monkeypatch, status_code, content):
    jira = Jira("https://jira.example.com", username="username", password="password")
    urls = []

    def fake_request(**kwargs):
        urls.append(kwargs["url"])
        response = Response()
        response.status_code = status_code
        response._content = content
        response.headers["Content-Type"] = "application/json;charset=UTF-8"
        return response

    monkeypatch.setattr(jira._session, "request", fake_request)
    return jira, urls


@pytest.mark.parametrize("status_code", [401, 404, 500])
def test_support_zip_error_is_raised(monkeypatch, status_code):
    content = json.dumps({"message": "No such file"}).encode()
    jira, _ = _jira(monkeypatch, status_code, content)

    with pytest.raises(HTTPError, match="No such file") as error:
        jira.download_support_zip("node1.zip")

    assert error.value.response.status_code == status_code


def test_support_zip_returns_the_file(monkeypatch):
    jira, urls = _jira(monkeypatch, 200, b"file content")

    assert jira.download_support_zip("node1.zip") == b"file content"
    assert urls == ["https://jira.example.com/rest/troubleshooting/latest/support-zip/download/node1.zip"]
