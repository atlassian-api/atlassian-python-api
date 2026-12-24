from unittest.mock import patch

import pytest

from atlassian import Bamboo


@pytest.fixture
def bamboo():
    return Bamboo(url="https://bamboo.example.com", username="test", password="test")


def fake_server(total, page_cap):
    def get(path, data=None, flags=None, params=None, headers=None, **kwargs):
        start = params["start-index"]
        size = min(params["max-results"] or page_cap, page_cap)
        page = [{"key": str(i)} for i in range(start, min(start + size, total))]
        return {"projects": {"size": total, "start-index": start, "max-result": size, "project": page}}

    return get


@pytest.mark.parametrize("max_results, expected", [(None, 60), (40, 40), (100, 60), (10, 10)])
def test_projects_follows_pages_up_to_max_results(bamboo, max_results, expected):
    with patch.object(bamboo, "get", side_effect=fake_server(total=60, page_cap=25)):
        keys = [project["key"] for project in bamboo.projects(max_results=max_results)]

    assert keys == [str(i) for i in range(expected)]


def test_projects_makes_one_request_when_the_first_page_is_enough(bamboo):
    with patch.object(bamboo, "get", side_effect=fake_server(total=60, page_cap=25)) as get:
        list(bamboo.projects())

    assert get.call_count == 1
