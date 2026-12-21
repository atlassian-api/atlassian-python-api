# coding=utf-8
"""get_all_pages_from_space_as_generator must cope with a server-side cap below the requested limit."""

import unittest
from unittest.mock import patch

from atlassian.confluence.server import Server


def _pages(start, count):
    return [{"id": str(i)} for i in range(start, start + count)]


class TestPagesFromSpaceGenerator(unittest.TestCase):
    def setUp(self):
        self.confluence = Server("https://confluence.example.com")

    def _server(self, total, cap):
        calls = []

        def fake_get(url, params=None, **kwargs):
            calls.append(dict(params))
            start = params.get("start", 0)
            size = min(params["limit"], cap, max(total - start, 0))
            return {"results": _pages(start, size), "start": start, "limit": min(params["limit"], cap), "size": size}

        return calls, fake_get

    def test_follows_pages_when_server_caps_limit(self):
        calls, fake_get = self._server(total=250, cap=100)
        with patch.object(self.confluence, "get", side_effect=fake_get):
            pages = list(self.confluence.get_all_pages_from_space_as_generator("DEMO", limit=500))
        self.assertEqual([page["id"] for page in pages], [str(i) for i in range(250)])
        self.assertEqual([call.get("start", 0) for call in calls], [0, 100, 200])

    def test_stops_after_short_page_without_cap(self):
        calls, fake_get = self._server(total=120, cap=1000)
        with patch.object(self.confluence, "get", side_effect=fake_get):
            pages = list(self.confluence.get_all_pages_from_space_as_generator("DEMO", limit=50))
        self.assertEqual(len(pages), 120)
        self.assertEqual([call.get("start", 0) for call in calls], [0, 50, 100])
