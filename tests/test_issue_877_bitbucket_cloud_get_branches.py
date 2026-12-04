from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

import pytest

from atlassian.bitbucket import Bitbucket


def _response(payload):
    return MagicMock(status_code=200, json=MagicMock(return_value=payload))


def _query(url):
    return {key: values[0] for key, values in parse_qs(urlsplit(url).query).items()}


def test_cloud_get_branches_follows_cloud_paging():
    bitbucket = Bitbucket("https://api.bitbucket.org", cloud=True)
    pages = [
        _response(
            {
                "values": [{"name": "main"}],
                "next": "https://api.bitbucket.org/2.0/repositories/ws/repo/refs/branches?page=2",
            }
        ),
        _response({"values": [{"name": "feature/a"}]}),
    ]
    with patch.object(bitbucket._session, "request", side_effect=pages) as request:
        branches = [branch["name"] for branch in bitbucket.get_branches("ws", "repo", limit=500)]
    assert branches == ["main", "feature/a"]
    first_url = request.call_args_list[0].kwargs["url"]
    assert urlsplit(first_url).path == "/2.0/repositories/ws/repo/refs/branches"
    assert _query(first_url) == {"sort": "-target.date", "pagelen": "100"}


def test_cloud_get_branches_maps_filter_and_order():
    bitbucket = Bitbucket("https://api.bitbucket.org", cloud=True)
    with patch.object(bitbucket._session, "request", return_value=_response({"values": []})) as request:
        list(bitbucket.get_branches("ws", "repo", filter='fix "x"', order_by="ALPHABETICAL"))
    assert _query(request.call_args.kwargs["url"]) == {"q": 'name ~ "fix \\"x\\""', "sort": "name"}


def test_cloud_get_branches_rejects_base():
    bitbucket = Bitbucket("https://api.bitbucket.org", cloud=True)
    with patch.object(bitbucket._session, "request") as request, pytest.raises(ValueError):
        list(bitbucket.get_branches("ws", "repo", base="main"))
    request.assert_not_called()


def test_server_get_branches_is_unchanged():
    bitbucket = Bitbucket("https://bitbucket.example.com")
    with patch.object(bitbucket._session, "request", return_value=_response({"values": []})) as request:
        list(bitbucket.get_branches("PRJ", "repo", filter="feature", limit=25))
    url = request.call_args.kwargs["url"]
    assert urlsplit(url).path == "/rest/api/1.0/projects/PRJ/repos/repo/branches"
    assert _query(url) == {
        "limit": "25",
        "filterText": "feature",
        "orderBy": "MODIFICATION",
        "details": "True",
        "boostMatches": "False",
    }
