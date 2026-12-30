# coding=utf-8
"""update_page compares the page with the new content first, also when get returns a Response."""

import unittest
from unittest.mock import MagicMock

from atlassian.confluence.server import Server


class TestUpdatePageAdvancedMode(unittest.TestCase):
    def setUp(self):
        self.confluence = Server("https://confluence.example.com", advanced_mode=True)
        response = MagicMock(spec=["json"])
        response.json.return_value = {
            "title": "Status",
            "body": {"storage": {"value": "<p>old</p>"}},
            "lastUpdated": {"number": 3},
        }
        self.confluence.get = MagicMock(return_value=response)
        self.confluence.put = MagicMock(return_value=response)

    def test_update_page_sends_new_content(self):
        self.confluence.update_page("123", "Status", "<p>new</p>")

        data = self.confluence.put.call_args.kwargs["data"]
        self.assertEqual(data["body"]["storage"]["value"], "<p>new</p>")
        self.assertEqual(data["version"]["number"], 4)

    def test_update_page_skips_identical_content(self):
        self.confluence.update_page("123", "Status", "<p>old</p>")

        self.confluence.put.assert_not_called()

    def test_title_is_compared(self):
        self.assertFalse(self.confluence.is_page_content_is_already_updated("123", "<p>old</p>", "New title"))
