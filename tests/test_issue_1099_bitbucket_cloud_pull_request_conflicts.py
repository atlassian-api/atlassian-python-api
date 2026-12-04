from unittest.mock import MagicMock, patch

import pytest

from atlassian.bitbucket.cloud.repositories.pullRequests import PullRequest

PR_URL = "https://api.bitbucket.org/2.0/repositories/workspace/repository/pullrequests/1"
CONFLICTS_URL = "https://api.bitbucket.org/2.0/repositories/workspace/repository/file-conflicts/a1..b2"


@pytest.fixture
def pull_request():
    return PullRequest({"type": "pullrequest", "id": 1, "links": {"self": {"href": PR_URL}}})


def _response(payload):
    return MagicMock(status_code=200, json=MagicMock(return_value=payload))


def test_conflicts_follows_pages(pull_request):
    conflict = {"type": "file_conflict", "path": "a.py", "scenario": "content", "message": "both modified"}
    pages = [
        _response({"values": [conflict], "next": f"{CONFLICTS_URL}?page=2"}),
        _response({"values": [dict(conflict, path="b.py", scenario="delete_modify")]}),
    ]
    with patch.object(pull_request._session, "request", side_effect=pages) as request:
        conflicts = list(pull_request.conflicts())
    assert request.call_args_list[0].kwargs["url"] == f"{PR_URL}/conflicts"
    assert [(c["path"], c["scenario"]) for c in conflicts] == [("a.py", "content"), ("b.py", "delete_modify")]


def test_has_conflict_stops_at_first_conflict(pull_request):
    pages = [_response({"values": [{"path": "a.py"}], "next": f"{CONFLICTS_URL}?page=2"})]
    with patch.object(pull_request._session, "request", side_effect=pages) as request:
        assert pull_request.has_conflict is True
    assert request.call_count == 1


def test_has_conflict_is_false_without_conflicts(pull_request):
    with patch.object(pull_request._session, "request", return_value=_response({"values": []})):
        assert pull_request.has_conflict is False


def test_mergeability_checks(pull_request):
    checks = [
        {
            "type": "git_mergeability_check",
            "status": "FAILED",
            "required": True,
            "blocking": True,
            "reason": "conflicts",
        },
        {"type": "standard_merge_check", "status": "PASSED", "required": True, "blocking": False},
    ]
    with patch.object(
        pull_request._session, "request", return_value=_response({"size": 2, "values": checks})
    ) as request:
        assert pull_request.mergeability_checks() == checks
    assert request.call_args.kwargs["url"] == f"{PR_URL}/mergeability/checks"


def test_mergeability_checks_can_skip_git_check(pull_request):
    with patch.object(pull_request._session, "request", return_value=_response({"values": []})) as request:
        pull_request.mergeability_checks(include_git_check=False)
    assert request.call_args.kwargs["url"] == f"{PR_URL}/mergeability/checks?q=type%21%3D%22git_mergeability_check%22"
