from unittest.mock import patch

import pytest

from atlassian.confluence.cloud import Cloud
from atlassian.confluence.server import Server


@pytest.fixture(params=[Cloud, Server])
def confluence(request):
    return request.param(url="https://test.atlassian.net/wiki", username="test", password="test")


@pytest.mark.parametrize("links", [{"next": "/rest/api/content/1/child/page?start=25"}, {}])
def test_child_count_includes_children_beyond_the_first_page(confluence, links):
    first_page = {"results": [{"id": str(i)} for i in range(25)], "size": 25, "limit": 25, "_links": links}
    content = {"children": {"page": first_page}}
    second_page = {"results": [{"id": "25"}, {"id": "26"}], "_links": {}}
    listing = [{"results": first_page["results"], "_links": {"next": links.get("next", "/next")}}, second_page]

    with patch.object(confluence, "get", side_effect=[content, *listing]):
        assert confluence.get_page_child_count("1") == 27


def test_child_count_uses_size_when_children_fit_in_one_page(confluence):
    collection = {"results": [{"id": "2"}], "size": 1, "limit": 25, "_links": {}}

    with patch.object(confluence, "get", return_value={"children": {"page": collection}}) as get:
        assert confluence.get_page_child_count("1") == 1

    get.assert_called_once()
