# coding=utf-8
"""update_page compares the page with the new content first, also when get returns a Response."""

import unittest
from unittest.mock import MagicMock

from atlassian.confluence.server import Server


def _response(payload):
    response = MagicMock(spec=["json"])
    response.json.return_value = payload
    return response


class TestUpdatePageAdvancedMode(unittest.TestCase):
    def setUp(self):
        self.confluence = Server("https://confluence.example.com", advanced_mode=True)
        self.confluence.get = MagicMock(side_effect=self._get)
        self.confluence.put = MagicMock(return_value=_response({}))

    @staticmethod
    def _get(path, params=None, **kwargs):
        """The page, its body and its history come from different requests, each with its own payload."""
        if path == "content/123/history":
            return _response({"lastUpdated": {"number": 3}})
        if path == "content/123" and params == {"expand": "body.storage"}:
            return _response({"body": {"storage": {"value": "<p>old</p>"}}})
        if path == "content/123":
            return _response({"title": "Status"})
        raise AssertionError(f"Unexpected request: {path} {params}")

    def test_new_body(self):
        self.confluence.update_page("123", "Status", "<p>new</p>")

        self.confluence.put.assert_called_once()
        data = self.confluence.put.call_args.kwargs["data"]
        self.assertEqual(data["body"]["storage"]["value"], "<p>new</p>")
        self.assertEqual(data["version"]["number"], 4)

    def test_new_title_only(self):
        self.confluence.update_page("123", "New title", "<p>old</p>")

        self.confluence.put.assert_called_once()
        self.assertEqual(self.confluence.put.call_args.args, ("content/123",))
        data = self.confluence.put.call_args.kwargs["data"]
        self.assertEqual(data["title"], "New title")
        self.assertEqual(data["body"]["storage"]["value"], "<p>old</p>")
        self.assertEqual(data["version"]["number"], 4)

    def test_same_title_and_body(self):
        self.confluence.update_page("123", "Status", "<p>old</p>")

        self.confluence.put.assert_not_called()
