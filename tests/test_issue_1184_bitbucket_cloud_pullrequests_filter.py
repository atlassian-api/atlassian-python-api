from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

import pytest

from atlassian.bitbucket.cloud.repositories.pullRequests import PullRequests

URL = "https://api.bitbucket.org/2.0/repositories/workspace/repository/pullrequests"


def _query(**kwargs):
    pull_requests = PullRequests(URL)
    response = MagicMock(status_code=200, json=MagicMock(return_value={"values": []}))
    with patch.object(pull_requests._session, "request", return_value=response) as request:
        list(pull_requests.each(**kwargs))
    return parse_qs(urlsplit(request.call_args.kwargs["url"]).query)


def test_list_q_is_combined_with_or():
    assert _query(q=['state="OPEN"', 'state="DECLINED"']) == {"q": ['(state="OPEN") OR (state="DECLINED")']}


def test_string_q_is_sent_unchanged():
    assert _query(q='title ~ "fix"') == {"q": ['title ~ "fix"']}


@pytest.mark.parametrize(
    "state, expected",
    [("MERGED", ["MERGED"]), (["OPEN", "MERGED", "DECLINED"], ["OPEN", "MERGED", "DECLINED"])],
)
def test_state_is_repeated(state, expected):
    assert _query(state=state) == {"state": expected}
