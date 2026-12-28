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

    def test_reusing_fields_updates_the_same_issue_twice(self):
        fields = {"issuekey": "FOO-1", "summary": "New"}
        response = requests.Response()
        response.status_code = 204
        with patch.object(self.jira.session, "request", return_value=response) as request:
            self.jira.issue_create_or_update(fields)
            self.jira.issue_create_or_update(fields)

        self.assertEqual(fields, {"issuekey": "FOO-1", "summary": "New"})
        self.assertEqual(request.call_count, 2)
        for call in request.call_args_list:
            self.assertEqual(call.kwargs["method"], "PUT")
            self.assertEqual(urlsplit(call.kwargs["url"]).path, "/rest/api/2/issue/FOO-1")
            self.assertEqual(json.loads(call.kwargs["data"]), {"fields": {"summary": "New"}})

    def test_keyed_update_never_creates_an_inaccessible_issue(self):
        for status in (403, 404):
            with self.subTest(status=status):
                response = requests.Response()
                response.status_code = status
                response._content = b'{"errorMessages":["Issue is not accessible"]}'
                with patch.object(self.jira.session, "request", return_value=response) as request:
                    with self.assertRaises(requests.HTTPError) as error:
                        self.jira.issue_create_or_update({"issuekey": "FOO-1", "summary": "New"})

                self.assertIs(error.exception.response, response)
                request.assert_called_once()
                self.assertEqual(request.call_args.kwargs["method"], "PUT")

    def test_create_without_an_issue_key(self):
        for fields in ({"summary": "New"}, {"summary": "New", "issuekey": ""}, {"summary": "New", "issuekey": None}):
            with self.subTest(fields=fields):
                original = fields.copy()
                response = requests.Response()
                response.status_code = 201
                response._content = b'{"key":"FOO-2"}'
                with patch.object(self.jira.session, "request", return_value=response) as request:
                    self.assertEqual(self.jira.issue_create_or_update(fields), {"key": "FOO-2"})

                self.assertEqual(fields, original)
                request.assert_called_once()
                self.assertEqual(request.call_args.kwargs["method"], "POST")
                self.assertEqual(json.loads(request.call_args.kwargs["data"]), {"fields": {"summary": "New"}})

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
