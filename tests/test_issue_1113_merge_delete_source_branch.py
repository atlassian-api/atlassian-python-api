import json
import logging
from unittest.mock import MagicMock, patch
from urllib.parse import urlsplit

from requests import HTTPError

from atlassian.bitbucket import Bitbucket

MERGED = {
    "id": 7,
    "state": "MERGED",
    "fromRef": {
        "id": "refs/heads/feature/x",
        "latestCommit": "abc123",
        "repository": {"slug": "fork-repo", "project": {"key": "~ALICE"}},
    },
}


def _response(status_code, payload=None):
    response = MagicMock(status_code=status_code, json=MagicMock(return_value=payload), headers={})
    response.text = json.dumps(payload) if payload is not None else ""
    return response


def _calls(request):
    return [(c.kwargs["method"], urlsplit(c.kwargs["url"]).path, c.kwargs["data"]) for c in request.call_args_list]


def test_server_merge_deletes_source_branch_at_merged_commit():
    bitbucket = Bitbucket("https://bitbucket.example.com")
    with patch.object(bitbucket._session, "request", side_effect=[_response(200, MERGED), _response(204)]) as request:
        result = bitbucket.merge_pull_request("PRJ", "repo", 7, "msg", close_source_branch=True, pr_version=3)
    assert result == MERGED
    (merge, delete) = _calls(request)
    assert merge[:2] == ("POST", "/rest/api/1.0/projects/PRJ/repos/repo/pull-requests/7/merge")
    assert delete[:2] == ("DELETE", "/rest/branch-utils/1.0/users/~ALICE/repos/fork-repo/branches")
    assert json.loads(delete[2]) == {"name": "refs/heads/feature/x", "endPoint": "abc123"}


def test_server_merge_keeps_branch_by_default():
    bitbucket = Bitbucket("https://bitbucket.example.com")
    with patch.object(bitbucket._session, "request", return_value=_response(200, MERGED)) as request:
        bitbucket.merge_pull_request("PRJ", "repo", 7, "msg", pr_version=3)
    assert len(request.call_args_list) == 1


def test_server_merge_succeeds_when_branch_cannot_be_deleted(caplog):
    bitbucket = Bitbucket("https://bitbucket.example.com")
    with (
        patch.object(bitbucket, "post", return_value=MERGED),
        patch.object(bitbucket, "delete", side_effect=HTTPError("branch moved")),
        caplog.at_level(logging.WARNING),
    ):
        assert bitbucket.merge_pull_request("PRJ", "repo", 7, "msg", close_source_branch=True, pr_version=3) == MERGED
    assert "source branch refs/heads/feature/x was kept" in caplog.text


def test_cloud_merge_closes_branch_in_merge_request_only():
    bitbucket = Bitbucket("https://api.bitbucket.org", cloud=True)
    with (
        patch.object(bitbucket, "post", return_value={"state": "MERGED"}) as post,
        patch.object(bitbucket, "delete") as delete,
    ):
        bitbucket.merge_pull_request("ws", "repo", 7, "msg", close_source_branch=True)
    assert post.call_args.kwargs["data"]["close_source_branch"] is True
    delete.assert_not_called()
