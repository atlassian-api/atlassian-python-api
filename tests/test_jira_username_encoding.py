# coding: utf-8
"""Usernames must reach the server intact when they contain URL metacharacters."""

from urllib.parse import parse_qs, urlsplit

import pytest
from requests import Response

from atlassian import Jira

USERNAMES = ["jdoe+admin@example.com", "r&d", "build#1", "50%off", "John Smith"]


def _query_sent(jira, monkeypatch, call):
    urls = []

    def fake_request(**kwargs):
        urls.append(kwargs["url"])
        response = Response()
        response.status_code = 200
        response._content = b"{}"
        return response

    monkeypatch.setattr(jira._session, "request", fake_request)
    call()
    # A fragment would mean part of the query never leaves the client.
    assert urlsplit(urls[0]).fragment == ""
    return parse_qs(urlsplit(urls[0]).query)


@pytest.fixture
def jira():
    return Jira("http://localhost", username="username", password="password", cloud=False)


@pytest.mark.parametrize("username", USERNAMES)
def test_user_update_encodes_username(jira, monkeypatch, username):
    query = _query_sent(jira, monkeypatch, lambda: jira.user_update(username, {"displayName": "x"}))
    assert query == {"username": [username]}


@pytest.mark.parametrize("username", USERNAMES)
def test_user_set_property_encodes_username(jira, monkeypatch, username):
    query = _query_sent(
        jira, monkeypatch, lambda: jira.user_set_property(username, key_property="k", value_property={"v": 1})
    )
    assert query == {"username": [username]}


@pytest.mark.parametrize("username", USERNAMES)
def test_assignable_users_for_issue_encodes_username(jira, monkeypatch, username):
    query = _query_sent(jira, monkeypatch, lambda: jira.get_assignable_users_for_issue("ABC-1", username=username))
    assert query == {"issueKey": ["ABC-1"], "startAt": ["0"], "maxResults": ["50"], "username": [username]}


def test_user_set_property_by_account_id(monkeypatch):
    jira = Jira("http://localhost", username="username", password="password", cloud=True)
    query = _query_sent(
        jira,
        monkeypatch,
        lambda: jira.user_set_property(account_id="5b10:a2", key_property="k", value_property={"v": 1}),
    )
    assert query == {"accountId": ["5b10:a2"]}
