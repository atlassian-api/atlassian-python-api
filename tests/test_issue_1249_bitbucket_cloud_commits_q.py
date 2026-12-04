import warnings
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

import pytest

from atlassian.bitbucket.cloud.repositories.commits import Commits

URL = "https://api.bitbucket.org/2.0/repositories/workspace/repository/commits"


def _run(**kwargs):
    commits = Commits(URL, data={"links": {"commit": {"href": URL[:-1]}}})
    response = MagicMock(status_code=200, json=MagicMock(return_value={"values": []}))
    with patch.object(commits._session, "request", return_value=response) as request:
        list(commits.each(**kwargs))
    return parse_qs(urlsplit(request.call_args.kwargs["url"]).query)


def test_q_warns_and_is_still_sent():
    with pytest.warns(DeprecationWarning, match="ignores q on the commits endpoint"):
        query = _run(q='hash="7d947c8"')
    assert query == {"q": ['hash="7d947c8"']}


def test_supported_filters_do_not_warn():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        query = _run(include=["foo", "bar"], exclude="master", path="src/")
    assert query == {"include": ["foo", "bar"], "exclude": ["master"], "path": ["src/"]}
