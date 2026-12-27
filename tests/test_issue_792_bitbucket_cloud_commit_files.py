from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs

import pytest
from requests import HTTPError, Request, Response

from atlassian.bitbucket.cloud import Cloud
from atlassian.bitbucket.cloud.repositories import Repository
from atlassian.rest_client import AtlassianRestAPI

SRC_URL = "https://api.bitbucket.org/2.0/repositories/workspace/repository/src"
LOCATION = "https://api.bitbucket.org/2.0/repositories/workspace/repository/commit/abc123"


@pytest.fixture
def repository():
    return Repository(
        {
            "type": "repository",
            "links": {"self": {"href": "https://api.bitbucket.org/2.0/repositories/workspace/repository"}},
        }
    )


def _send(session_owner):
    """Patch the HTTP layer and return the mock that receives the prepared request."""
    response = MagicMock(status_code=201, headers={"Location": LOCATION})
    return patch.object(session_owner._session, "request", return_value=response)


def _multipart_body(call):
    """Build the multipart body the way requests would send it."""
    kwargs = call.kwargs
    prepared = Request(
        kwargs["method"], kwargs["url"], data=kwargs["data"], files=kwargs["files"], headers=kwargs["headers"]
    ).prepare()
    return prepared.headers["Content-Type"], prepared.body


def test_issue_792_form_post_through_rest_client_is_form_encoded():
    cloud = Cloud(url="https://api.bitbucket.org/", username="u", password="p", cloud=True)
    with _send(cloud) as request:
        cloud.post(
            "repositories/workspace/repository/src",
            headers=AtlassianRestAPI.form_token_headers,
            data={"newfile.txt": "Contents of the new file.", "message": "ABC-123 doing stuff"},
        )
    assert parse_qs(request.call_args.kwargs["data"]) == {
        "newfile.txt": ["Contents of the new file."],
        "message": ["ABC-123 doing stuff"],
    }


def test_commit_files_sends_multipart_and_returns_commit_hash(repository):
    with _send(repository) as request:
        result = repository.commit_files(
            {"docs/new file.txt": "line1\nline2", "message": b"\x89PNG"},
            message="ABC-123 doing stuff",
            branch="feature",
            author="Jane Doe <jane@example.com>",
            parent="def456",
        )
    assert result == "abc123"
    call = request.call_args
    assert call.kwargs["method"] == "POST"
    assert call.kwargs["url"] == SRC_URL
    content_type, body = _multipart_body(call)
    assert content_type.startswith("multipart/form-data")
    assert b'name="/docs/new file.txt"' in body and b"line1\nline2" in body
    # A file called "message" keeps its leading slash, so it is not read as the commit message.
    assert b'name="/message"' in body and b"\x89PNG" in body
    for field, value in (
        ("message", b"ABC-123 doing stuff"),
        ("branch", b"feature"),
        ("author", b"Jane Doe <jane@example.com>"),
        ("parents", b"def456"),
    ):
        assert b'name="' + field.encode() + b'"\r\n\r\n' + value in body


def test_commit_files_delete_only_is_form_encoded(repository):
    with _send(repository) as request:
        repository.commit_files(delete=["a.txt", "b/c.txt"], message="cleanup")
    kwargs = request.call_args.kwargs
    assert kwargs["files"] is None
    assert kwargs["headers"]["Content-Type"].startswith("application/x-www-form-urlencoded")
    assert parse_qs(kwargs["data"]) == {"files": ["a.txt", "b/c.txt"], "message": ["cleanup"]}


@pytest.mark.parametrize("changes", [{"files": {"a.txt": "new"}}, {"delete": ["a.txt"]}])
@pytest.mark.parametrize("status", [403, 404, 409])
def test_commit_files_reports_rejected_commits(repository, changes, status):
    response = Response()
    response.status_code = status
    response._content = b'{"error":{"message":"Commit rejected"}}'
    with patch.object(repository.session, "request", return_value=response):
        with pytest.raises(HTTPError, match="Commit rejected") as exc:
            repository.commit_files(**changes)

    assert exc.value.response is response


def test_commit_files_returns_none_without_location(repository):
    with patch.object(repository._session, "request", return_value=MagicMock(status_code=201, headers={})):
        assert repository.commit_files({"a.txt": "x"}) is None


def test_commit_files_validates_arguments(repository):
    with patch.object(repository._session, "request") as request:
        with pytest.raises(ValueError):
            repository.commit_files()
        with pytest.raises(TypeError):
            repository.commit_files(delete="a.txt")
    request.assert_not_called()
