# coding=utf-8
"""An archive download that fails must raise instead of writing the error body to the file."""

import io
import json

import pytest
from requests import HTTPError, Response

from atlassian import Bitbucket


@pytest.fixture
def bitbucket():
    return Bitbucket("https://bitbucket.example.com", username="username", password="password")


def _answer(monkeypatch, client, status_code, content):
    urls = []

    def fake_request(**kwargs):
        urls.append(kwargs["url"])
        response = Response()
        response.status_code = status_code
        response._content = content
        response.headers["Content-Type"] = "application/json;charset=UTF-8"
        return response

    monkeypatch.setattr(client._session, "request", fake_request)
    return urls


@pytest.mark.parametrize("status_code", [401, 404])
def test_archive_error_is_raised_and_not_written(monkeypatch, bitbucket, status_code):
    message = "Commit 'missing' does not exist in repository 'my-repo'."
    _answer(monkeypatch, bitbucket, status_code, json.dumps({"errors": [{"message": message}]}).encode())
    dest_fd = io.BytesIO()

    with pytest.raises(HTTPError, match=message) as error:
        bitbucket.download_repo_archive("PRJ", "my-repo", dest_fd, at="missing")

    assert error.value.response.status_code == status_code
    assert dest_fd.getvalue() == b""


def test_archive_is_written(monkeypatch, bitbucket):
    urls = _answer(monkeypatch, bitbucket, 200, b"PK archive")
    dest_fd = io.BytesIO()

    bitbucket.download_repo_archive("PRJ", "my-repo", dest_fd, at="main")

    assert urls == ["https://bitbucket.example.com/rest/api/1.0/projects/PRJ/repos/my-repo/archive?at=main"]
    assert dest_fd.getvalue() == b"PK archive"
