# coding=utf-8
"""Extra keyword arguments of Confluence content helpers are sent as query parameters (issue #1670)."""

import unittest
from unittest.mock import patch

from atlassian.confluence.cloud import Cloud
from atlassian.confluence.server import Server


class _ContentQueryParamsMixin:
    content_path = None

    def make_client(self):
        raise NotImplementedError

    def setUp(self):
        self.confluence = self.make_client()

    def test_get_content_sends_expand_as_query_param(self):
        with patch.object(self.confluence, "get", return_value={"id": "1"}) as mock_get:
            result = self.confluence.get_content("1", expand="space")
        self.assertEqual(result, {"id": "1"})
        mock_get.assert_called_once_with(self.content_path + "content/1", params={"expand": "space"})

    def test_explicit_params_are_merged_and_none_skipped(self):
        with patch.object(self.confluence, "get") as mock_get:
            self.confluence.get_content_children("1", params={"limit": 5}, expand="page", start=None)
        mock_get.assert_called_once_with(self.content_path + "content/1/child", params={"limit": 5, "expand": "page"})

    def test_request_kwargs_are_forwarded(self):
        with patch.object(self.confluence, "get") as mock_get:
            self.confluence.get_descendant_pages("1", advanced_mode=True, limit=10)
        mock_get.assert_called_once_with(
            self.content_path + "content/1/descendant/page", advanced_mode=True, params={"limit": 10}
        )

    def test_without_query_kwargs_params_are_not_added(self):
        with patch.object(self.confluence, "get") as mock_get:
            self.confluence.get_content("1", status=None)
        mock_get.assert_called_once_with(self.content_path + "content/1")


class TestServerContentQueryParams(_ContentQueryParamsMixin, unittest.TestCase):
    content_path = ""

    def make_client(self):
        return Server("https://confluence.example.com", username="user", password="pass")

    def test_get_content_url_has_no_none_value(self):
        with patch.object(self.confluence, "request") as mock_request:
            self.confluence.get_content("1", expand="space", status=None)
        self.assertEqual(mock_request.call_args.kwargs["params"], {"expand": "space"})


class TestCloudContentQueryParams(_ContentQueryParamsMixin, unittest.TestCase):
    content_path = "rest/api/"

    def make_client(self):
        return Cloud("https://example.atlassian.net", token="token")

    def test_get_child_pages_sends_query_params(self):
        with patch.object(self.confluence, "get") as mock_get:
            self.confluence.get_child_pages("1", expand="version", limit=25)
        mock_get.assert_called_once_with("rest/api/content/1/child/page", params={"expand": "version", "limit": 25})


if __name__ == "__main__":
    unittest.main()
