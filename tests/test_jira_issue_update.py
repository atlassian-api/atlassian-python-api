# coding=utf-8
import json

from unittest import TestCase
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import requests

from atlassian import Jira


class TestJiraIssueUpdate(TestCase):
    def setUp(self):
        self.jira = Jira("https://jira.example.com")

    def _send(self, *args, **kwargs):
        response = requests.Response()
        response.status_code = 204
        response._content = b""
        with patch.object(self.jira.session, "request", return_value=response) as request:
            self.jira.issue_update(*args, **kwargs)
        request.assert_called_once()
        sent = request.call_args.kwargs
        url = urlsplit(sent["url"])
        self.assertEqual(sent["method"], "PUT")
        self.assertEqual(url.path, "/rest/api/2/issue/FOO-1")
        return parse_qs(url.query), json.loads(sent["data"])

    def test_notify_users_is_a_query_parameter(self):
        for notify_users, expected in ((True, "true"), (False, "false")):
            with self.subTest(notify_users=notify_users):
                query, body = self._send("FOO-1", {"summary": "New"}, notify_users=notify_users)
                self.assertEqual(query, {"notifyUsers": [expected]})
                self.assertEqual(body, {"fields": {"summary": "New"}})

    def test_users_are_notified_by_default(self):
        query, _ = self._send("FOO-1", {"summary": "New"})
        self.assertEqual(query, {"notifyUsers": ["true"]})

    def test_body_keeps_every_section(self):
        _, body = self._send(
            "FOO-1",
            {"summary": "New"},
            update={"labels": [{"add": "blue"}]},
            history_metadata={"type": "myplugin:type"},
            properties=[{"key": "k", "value": "v"}],
        )
        self.assertEqual(
            body,
            {
                "fields": {"summary": "New"},
                "update": {"labels": [{"add": "blue"}]},
                "historyMetadata": {"type": "myplugin:type"},
                "properties": [{"key": "k", "value": "v"}],
            },
        )
