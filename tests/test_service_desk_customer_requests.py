from unittest.mock import patch

from atlassian import ServiceDesk

URL = "rest/servicedeskapi/request"


def client(**kwargs):
    return ServiceDesk("https://example.atlassian.net", username="user", password="token", cloud=True, **kwargs)


def page(start, keys, is_last):
    return {"start": start, "isLastPage": is_last, "values": [{"issueKey": key} for key in keys]}


def test_get_my_customer_requests_follows_all_pages():
    service_desk = client()
    pages = [page(0, ["SD-1", "SD-2"], False), page(2, ["SD-3"], True)]

    with patch.object(ServiceDesk, "get", side_effect=pages) as get:
        requests = service_desk.get_my_customer_requests(limit=2)

    assert [request["issueKey"] for request in requests] == ["SD-1", "SD-2", "SD-3"]
    assert [call.kwargs["params"] for call in get.call_args_list] == [
        {"start": 0, "limit": 2},
        {"start": 2, "limit": 2},
    ]
    assert all(call.args[0] == URL for call in get.call_args_list)


def test_get_my_customer_requests_can_fetch_a_single_page():
    service_desk = client()

    with patch.object(ServiceDesk, "get", return_value=page(2, ["SD-3"], False)) as get:
        requests = service_desk.get_my_customer_requests(start=2, limit=1, fetch_all=False)

    assert [request["issueKey"] for request in requests] == ["SD-3"]
    get.assert_called_once_with(URL, headers=service_desk.experimental_headers, params={"start": 2, "limit": 1})


def test_get_my_customer_requests_advanced_mode_returns_the_response():
    service_desk = client(advanced_mode=True)
    response = object()

    with patch.object(ServiceDesk, "get", return_value=response) as get:
        assert service_desk.get_my_customer_requests() is response

    get.assert_called_once()
