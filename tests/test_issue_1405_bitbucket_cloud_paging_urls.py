from unittest.mock import MagicMock, patch

from atlassian.bitbucket.cloud.base import BitbucketCloudBase
from atlassian.bitbucket.cloud.repositories.pullRequests import PullRequests

URL = "https://api.bitbucket.org/2.0/repositories/ws/repo/pullrequests"


def _response(payload):
    response = MagicMock(status_code=200)
    response.json.return_value = payload
    return response


def _pull_request(pr_id):
    return {"type": "pullrequest", "id": pr_id, "links": {"self": {"href": f"{URL}/{pr_id}"}}}


def test_pullrequests_each_follows_next_links_without_adding_a_trailing_slash():
    pull_requests = PullRequests(URL)
    responses = [
        _response({"values": [{"id": 1}], "next": f"{URL}/?state=OPEN&page=2"}),
        _response(_pull_request(1)),
        _response({"values": [{"id": 2}], "next": f"{URL}/?state=OPEN&page=3"}),
        _response(_pull_request(2)),
        _response({"values": [{"id": 3}]}),
        _response(_pull_request(3)),
    ]
    with patch.object(pull_requests._session, "request", side_effect=responses) as request:
        ids = [pull_request.id for pull_request in pull_requests.each(state="OPEN")]

    urls = [call.kwargs["url"] for call in request.call_args_list]
    assert ids == [1, 2, 3]
    assert urls[0] == f"{URL}/?state=OPEN"
    # Pages 2 and 3: the "next" URL exactly as Bitbucket returned it, no "/" after the query
    # and the first page's parameters are not appended again.
    assert urls[2] == f"{URL}/?state=OPEN&page=2"
    assert urls[4] == f"{URL}/?state=OPEN&page=3"


def test_get_paged_uses_next_url_verbatim_for_every_endpoint():
    client = BitbucketCloudBase(URL)
    responses = [
        _response({"values": ["a"], "next": f"{URL}/?pagelen=1&page=2"}),
        _response({"values": ["b"]}),
    ]
    with patch.object(client._session, "request", side_effect=responses) as request:
        values = list(client._get_paged(None, trailing=True, params={"pagelen": 1}))

    assert values == ["a", "b"]
    assert [call.kwargs["url"] for call in request.call_args_list] == [
        f"{URL}/?pagelen=1",
        f"{URL}/?pagelen=1&page=2",
    ]


def test_paging_workaround_increments_page_without_trailing_slash_in_query():
    client = BitbucketCloudBase(URL)
    responses = [_response({"values": ["a"]}), _response({"values": ["b"]}), _response({"values": []})]
    with patch.object(client._session, "request", side_effect=responses) as request:
        values = list(client._get_paged(None, trailing=True, paging_workaround=True))

    assert values == ["a", "b"]
    assert [call.kwargs["url"] for call in request.call_args_list] == [
        f"{URL}/?page=1",
        f"{URL}/?page=2",
        f"{URL}/?page=3",
    ]
