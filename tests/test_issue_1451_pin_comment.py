from unittest.mock import MagicMock, patch
from urllib.parse import urlsplit

import pytest
from requests import HTTPError

from atlassian import Jira

COMMENT = {"id": "10500", "body": "Read this first"}


def _response(payload=None, status_code=200):
    response = MagicMock(status_code=status_code, text="{}" if payload is not None else "")
    response.json.return_value = payload
    return response


def _calls(request):
    return [(c.kwargs["method"], urlsplit(c.kwargs["url"]).path, c.kwargs["data"]) for c in request.call_args_list]


def test_add_comment_and_pin_it():
    jira = Jira("https://jira.example.com")
    with patch.object(jira._session, "request", side_effect=[_response(COMMENT, 201), _response(None, 204)]) as req:
        assert jira.issue_add_comment("ABC-1", "Read this first", pin=True) == COMMENT
    assert _calls(req) == [
        ("POST", "/rest/api/2/issue/ABC-1/comment", '{"body": "Read this first"}'),
        ("PUT", "/rest/api/2/issue/ABC-1/comment/10500/pin", "true"),
    ]


def test_add_comment_does_not_pin_by_default():
    jira = Jira("https://jira.example.com")
    with patch.object(jira._session, "request", return_value=_response(COMMENT, 201)) as req:
        jira.issue_add_comment("ABC-1", "Read this first")
    assert len(req.call_args_list) == 1


def test_add_comment_pins_in_advanced_mode():
    jira = Jira("https://jira.example.com", advanced_mode=True)
    with patch.object(jira._session, "request", side_effect=[_response(COMMENT, 201), _response(None, 204)]) as req:
        response = jira.issue_add_comment("ABC-1", "Read this first", pin=True)
    assert response.json() == COMMENT
    assert _calls(req)[1][:2] == ("PUT", "/rest/api/2/issue/ABC-1/comment/10500/pin")


def test_pin_failure_is_raised_after_the_comment_was_created():
    jira = Jira("https://jira.example.com")
    with (
        patch.object(jira, "post", return_value=COMMENT) as post,
        patch.object(jira, "put", side_effect=HTTPError("404")),
        pytest.raises(HTTPError),
    ):
        jira.issue_add_comment("ABC-1", "Read this first", pin=True)
    post.assert_called_once()


def test_unpin_sends_false():
    jira = Jira("https://jira.example.com")
    with patch.object(jira._session, "request", return_value=_response(None, 204)) as req:
        jira.issue_unpin_comment("ABC-1", 10500)
    assert _calls(req) == [("PUT", "/rest/api/2/issue/ABC-1/comment/10500/pin", "false")]
