import json
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
from requests import Response

from atlassian import ConfluenceV2
from atlassian.confluence.cloud import Cloud


def test_cloud_v2_cursor_preserves_wiki_context():
    client = ConfluenceV2("https://example.atlassian.net")
    responses = [
        {
            "results": [{"id": "1"}],
            "_links": {"next": "/wiki/api/v2/spaces?limit=1&cursor=CURSOR"},
        },
        {"results": []},
    ]
    with patch.object(client, "get", side_effect=responses) as get:
        assert list(client._get_paged("api/v2/spaces", params={"limit": 1})) == [{"id": "1"}]

    assert get.call_args_list[1].args[0] == "api/v2/spaces"
    assert get.call_args_list[1].kwargs["params"] == {"limit": "1", "cursor": "CURSOR"}


def test_cloud_v2_cursor_preserves_gateway_context():
    client = ConfluenceV2("https://api.atlassian.com/ex/confluence/CLOUD-ID")
    responses = [
        {
            "results": [{"id": "1"}],
            "_links": {"next": "/wiki/api/v2/spaces?limit=1&cursor=CURSOR"},
        },
        {"results": []},
    ]
    with patch.object(client, "get", side_effect=responses) as get:
        list(client._get_paged("api/v2/spaces", params={"limit": 1}))

    assert get.call_args_list[1].args[0] == "api/v2/spaces"
    assert get.call_args_list[1].kwargs["params"] == {"limit": "1", "cursor": "CURSOR"}


@pytest.mark.parametrize("client_class, method", [(ConfluenceV2, "get_spaces"), (Cloud, "get_all_spaces")])
def test_cloud_v2_cursor_preserves_repeated_filters(client_class, method):
    client = client_class("https://example.atlassian.net")
    first_space = {"id": "1", "key": "ENG"}
    second_space = {"id": "2", "key": "OPS"}
    payloads = [
        {
            "results": [first_space],
            "_links": {"next": "api/v2/spaces?limit=1&keys=ENG&keys=OPS&labels=&cursor=abc%3D%2B"},
        },
        {"results": [second_space]},
    ]
    responses = []
    for payload in payloads:
        response = Response()
        response.status_code = 200
        response._content = json.dumps(payload).encode("utf-8")
        responses.append(response)

    with patch.object(client._session, "request", side_effect=responses) as request:
        assert list(getattr(client, method)(keys=["ENG", "OPS"], labels=[""], limit=1)) == [first_space, second_space]

    first_url, second_url = [urlparse(call.kwargs["url"]) for call in request.call_args_list]
    assert first_url.path == second_url.path == "/wiki/api/v2/spaces"
    filters = {"limit": ["1"], "keys": ["ENG", "OPS"], "labels": [""]}
    assert parse_qs(first_url.query, keep_blank_values=True) == filters
    assert parse_qs(second_url.query, keep_blank_values=True) == {**filters, "cursor": ["abc=+"]}
