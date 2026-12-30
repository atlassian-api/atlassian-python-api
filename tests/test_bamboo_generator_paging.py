from unittest.mock import Mock, patch

import pytest
from requests import HTTPError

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


def test_projects_follows_pages_in_advanced_mode():
    bamboo = Bamboo(url="https://bamboo.example.com", username="test", password="test", advanced_mode=True)
    server = fake_server(total=30, page_cap=25)

    def get(*args, **kwargs):
        return Mock(json=Mock(return_value=server(*args, **kwargs)))

    with patch.object(bamboo, "get", side_effect=get):
        assert len(list(bamboo.projects(max_results=None))) == 30


def test_projects_raises_http_error_in_advanced_mode():
    bamboo = Bamboo(url="https://bamboo.example.com", username="test", password="test", advanced_mode=True)
    response = Mock(raise_for_status=Mock(side_effect=HTTPError("500")))

    with patch.object(bamboo, "get", return_value=response), pytest.raises(HTTPError):
        list(bamboo.projects())


def test_projects_raises_on_non_json_response(bamboo):
    with patch.object(bamboo, "get", return_value="<html>"), pytest.raises(TypeError):
        list(bamboo.projects())


def test_projects_yields_nothing_when_there_are_no_results(bamboo):
    with patch.object(bamboo, "get", side_effect=fake_server(total=0, page_cap=25)):
        assert list(bamboo.projects()) == []


def test_search_branches_honours_nonzero_start(bamboo):
    def get(path, params=None, **kwargs):
        start = params["start-index"]
        page = [{"name": str(i)} for i in range(start, min(start + 2, 12))]
        return {"size": 12, "max-result": 25, "searchResults": page}

    with patch.object(bamboo, "get", side_effect=get) as mock_get:
        names = [branch["name"] for branch in bamboo.search_branches("TST", start=10)]

    assert names == ["10", "11"]
    assert mock_get.call_count == 1


def test_get_projects_advances_by_returned_page_size(bamboo):
    # The server caps a page below the requested limit: advancing by the
    # limit would skip the projects between the pages.
    import re

    calls = []

    def get(path, **kwargs):
        match = re.search(r"start-index=(\d+)&max-result=(\d+)", path)
        start, limit = int(match.group(1)), int(match.group(2))
        calls.append(start)
        size = min(limit, 10)
        page = [{"key": str(i)} for i in range(start, min(start + size, 25))]
        return {"projects": {"size": 25, "start-index": start, "max-result": size, "project": page}}

    with patch.object(bamboo, "get", side_effect=get):
        keys = [project["key"] for project in bamboo.get_projects(limit=25)]

    assert keys == [str(i) for i in range(25)]
    assert calls == [0, 10, 20]


def test_get_projects_stops_on_empty_page(bamboo):
    def get(path, **kwargs):
        return {"projects": {"size": 25, "start-index": 0, "max-result": 0, "project": []}}

    with patch.object(bamboo, "get", side_effect=get) as mock_get:
        assert list(bamboo.get_projects()) == []

    assert mock_get.call_count == 1
