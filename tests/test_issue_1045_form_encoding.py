# coding=utf-8
"""Request bodies honour an ``application/x-www-form-urlencoded`` Content-Type (issue #1045)."""

import logging
import unittest
from unittest.mock import patch
from urllib.parse import parse_qsl

import requests

from atlassian.rest_client import AtlassianRestAPI

FORM_HEADERS = {"Content-Type": "application/x-www-form-urlencoded"}


class TestFormEncodedPayload(unittest.TestCase):
    def setUp(self):
        self.api = AtlassianRestAPI(url="https://bitbucket.example.test")
        self.prepared = []

        def fake_request(method, url, headers=None, data=None, json=None, files=None, **_kwargs):
            prepared = self.api._session.prepare_request(
                requests.Request(method, url, headers=headers, data=data, json=json, files=files)
            )
            self.prepared.append(prepared)
            response = requests.Response()
            response.status_code = 200
            response._content = b"{}"
            return response

        patcher = patch.object(self.api._session, "request", side_effect=fake_request)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_dict_payload_is_form_encoded(self):
        data = {
            "/file.txt": "File content.",
            "author": "Me <me@example.test>",
            "message": "m",
            "branch": "b",
        }
        self.api.request("POST", "src", data=data, headers=FORM_HEADERS)

        body = self.prepared[0].body
        self.assertFalse(body.lstrip().startswith("{"))
        self.assertEqual(dict(parse_qsl(body)), data)

    def test_content_type_match_ignores_key_case_and_parameters(self):
        headers = {"content-type": "Application/X-WWW-Form-Urlencoded; charset=UTF-8", "X-Atlassian-Token": "no-check"}
        self.api.request("POST", "form", data={"key": "PRJ", "confirmed": "true"}, headers=headers)

        self.assertEqual(parse_qsl(self.prepared[0].body), [("key", "PRJ"), ("confirmed", "true")])

    def test_form_token_headers_encode_sequences_as_repeated_fields(self):
        self.api.request(
            "POST",
            "form",
            data=[("issueId", "1"), ("tag", ["a", "b"])],
            headers=self.api.form_token_headers,
        )

        self.assertEqual(parse_qsl(self.prepared[0].body), [("issueId", "1"), ("tag", "a"), ("tag", "b")])

    def test_dict_payload_defaults_to_json(self):
        self.api.request("POST", "resource", data={"name": "value"})

        self.assertEqual(self.prepared[0].body, '{"name": "value"}')
        self.assertEqual(self.prepared[0].headers["Content-Type"], "application/json")

    def test_string_payload_with_form_headers_is_sent_unchanged(self):
        self.api.request("POST", "form", data="confirmed=true&key=PRJ", headers=FORM_HEADERS)

        self.assertEqual(self.prepared[0].body, "confirmed=true&key=PRJ")

    def test_curl_debug_logs_form_encoded_body(self):
        with self.assertLogs("atlassian.rest_client", level=logging.DEBUG) as logs:
            self.api.request("POST", "form", data={"a": "b c", "d": "e"}, headers=FORM_HEADERS)

        curl = next(line for line in logs.output if "curl" in line)
        self.assertIn("--data 'a=b+c&d=e'", curl)


if __name__ == "__main__":
    unittest.main()
