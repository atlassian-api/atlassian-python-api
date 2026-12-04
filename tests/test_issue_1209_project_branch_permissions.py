import json
from unittest.mock import MagicMock, patch
from urllib.parse import urlsplit

from atlassian.bitbucket import Bitbucket

PROJECT_URL = "/rest/branch-permissions/2.0/projects/PRJ/restrictions"
RESTRICTION = {"id": 5, "type": "no-deletes", "matcher": {"displayId": "master"}}


def _response(payload, status_code=200):
    return MagicMock(status_code=status_code, json=MagicMock(return_value=payload))


def _paths(request):
    return [urlsplit(call.kwargs["url"]).path for call in request.call_args_list]


def test_set_project_branch_permission_posts_to_project():
    bitbucket = Bitbucket("https://bitbucket.example.com")
    with patch.object(bitbucket._session, "request", return_value=_response(RESTRICTION)) as request:
        bitbucket.set_branches_permissions(
            "PRJ", matcher_type="branch", matcher_value="master", permission_type="no-deletes"
        )
    assert _paths(request) == [PROJECT_URL]
    assert json.loads(request.call_args.kwargs["data"])["type"] == "no-deletes"


def test_all_project_branch_permissions_follows_pages_without_permission_id():
    bitbucket = Bitbucket("https://bitbucket.example.com")
    pages = [
        _response({"values": [RESTRICTION], "isLastPage": False, "nextPageStart": 1}),
        _response({"values": [dict(RESTRICTION, id=6)], "isLastPage": True}),
    ]
    with patch.object(bitbucket._session, "request", side_effect=pages) as request:
        ids = [restriction["id"] for restriction in bitbucket.all_branches_permissions("PRJ")]
    assert ids == [5, 6]
    assert _paths(request) == [PROJECT_URL, PROJECT_URL]


def test_get_branch_permission_returns_the_restriction():
    bitbucket = Bitbucket("https://bitbucket.example.com")
    with patch.object(bitbucket._session, "request", return_value=_response(RESTRICTION)) as request:
        assert bitbucket.get_branch_permission("PRJ", 5) == RESTRICTION
    assert _paths(request) == [f"{PROJECT_URL}/5"]


def test_repository_branch_permissions_list_page():
    bitbucket = Bitbucket("https://bitbucket.example.com")
    with patch.object(bitbucket._session, "request", return_value=_response({"values": []})) as request:
        bitbucket.get_branches_permissions("PRJ", repository_slug="repo")
    assert _paths(request) == ["/rest/branch-permissions/2.0/projects/PRJ/repos/repo/restrictions"]
