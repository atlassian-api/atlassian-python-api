import json
from unittest.mock import MagicMock, patch
from urllib.parse import urlsplit

from atlassian.bitbucket import Bitbucket
from atlassian.bitbucket.cloud.repositories import Repository
from atlassian.bitbucket.cloud.repositories.refs import Branch

REPO_URL = "https://api.bitbucket.org/2.0/repositories/ws/repo"
BRANCH = {"type": "branch", "name": "feature/x", "target": {"hash": "abc123"}, "links": {"self": {"href": "x"}}}


def _response(payload):
    return MagicMock(status_code=201, json=MagicMock(return_value=payload))


def test_legacy_cloud_create_branch_posts_to_refs_branches():
    bitbucket = Bitbucket("https://api.bitbucket.org", cloud=True)
    with patch.object(bitbucket._session, "request", return_value=_response(BRANCH)) as request:
        assert bitbucket.create_branch("ws", "repo", "feature/x", "abc123", message="ignored") == BRANCH
    kwargs = request.call_args.kwargs
    assert kwargs["method"] == "POST"
    assert urlsplit(kwargs["url"]).path == "/2.0/repositories/ws/repo/refs/branches"
    assert json.loads(kwargs["data"]) == {"name": "feature/x", "target": {"hash": "abc123"}}


def test_server_create_branch_is_unchanged():
    bitbucket = Bitbucket("https://bitbucket.example.com")
    with patch.object(bitbucket, "post") as post:
        bitbucket.create_branch("PRJ", "repo", "feature/x", "refs/heads/master", "msg")
    post.assert_called_once_with(
        "rest/api/1.0/projects/PRJ/repos/repo/branches",
        data={"name": "feature/x", "startPoint": "refs/heads/master", "message": "msg"},
    )


def test_repository_branches_create_returns_branch():
    repository = Repository({"type": "repository", "links": {"self": {"href": REPO_URL}}})
    with patch.object(repository.branches._session, "request", return_value=_response(BRANCH)) as request:
        branch = repository.branches.create("feature/x", "abc123")
    assert request.call_args.kwargs["url"] == f"{REPO_URL}/refs/branches"
    assert json.loads(request.call_args.kwargs["data"]) == {"name": "feature/x", "target": {"hash": "abc123"}}
    assert isinstance(branch, Branch) and branch.name == "feature/x" and branch.hash == "abc123"
