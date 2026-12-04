# coding=utf-8
"""ConfluenceCloud (v2) update_page sends every field required by PUT /pages/{id}."""

import unittest
from unittest.mock import patch

from atlassian import ConfluenceV2

CURRENT_PAGE = {
    "id": "123",
    "status": "draft",
    "title": "Current Title",
    "version": {"number": 7},
    "body": {"storage": {"value": "<p>Current body</p>", "representation": "storage"}},
}


class TestConfluenceV2UpdatePage(unittest.TestCase):
    def setUp(self):
        self.confluence = ConfluenceV2(url="https://example.atlassian.net", username="user", password="token")

    def test_body_only_fills_status_title_and_version_from_current_page(self):
        with (
            patch.object(self.confluence, "get", return_value=CURRENT_PAGE) as mock_get,
            patch.object(self.confluence, "put", return_value={"id": "123"}) as mock_put,
        ):
            self.confluence.update_page("123", body="<p>New body</p>")

        mock_get.assert_called_once_with("api/v2/pages/123", params={})
        mock_put.assert_called_once_with(
            "api/v2/pages/123",
            data={
                "id": "123",
                "status": "draft",
                "title": "Current Title",
                "version": {"number": 8, "message": "Updated via Python API"},
                "body": {"storage": {"value": "<p>New body</p>", "representation": "storage"}},
            },
        )

    def test_all_fields_with_version_does_not_fetch_page(self):
        with (
            patch.object(self.confluence, "get") as mock_get,
            patch.object(self.confluence, "put", return_value={"id": "123"}) as mock_put,
        ):
            self.confluence.update_page("123", title="T", body="<p>B</p>", status="current", version=3)

        mock_get.assert_not_called()
        mock_put.assert_called_once_with(
            "api/v2/pages/123",
            data={
                "id": "123",
                "status": "current",
                "title": "T",
                "version": {"number": 4, "message": "Updated via Python API"},
                "body": {"storage": {"value": "<p>B</p>", "representation": "storage"}},
            },
        )

    def test_title_only_keeps_current_body(self):
        with (
            patch.object(self.confluence, "get", return_value=CURRENT_PAGE) as mock_get,
            patch.object(self.confluence, "put", return_value={"id": "123"}) as mock_put,
        ):
            self.confluence.update_page("123", title="Renamed")

        mock_get.assert_called_once_with("api/v2/pages/123", params={"body-format": "storage"})
        mock_put.assert_called_once_with(
            "api/v2/pages/123",
            data={
                "id": "123",
                "status": "draft",
                "title": "Renamed",
                "version": {"number": 8, "message": "Updated via Python API"},
                "body": {"storage": {"value": "<p>Current body</p>", "representation": "storage"}},
            },
        )

    def test_wiki_update_without_body_keeps_current_storage_body(self):
        with (
            patch.object(self.confluence, "get", return_value=CURRENT_PAGE) as mock_get,
            patch.object(self.confluence, "put", return_value={"id": "123"}) as mock_put,
        ):
            self.confluence.update_page("123", title="Renamed", body_format="wiki", representation="wiki")

        mock_get.assert_called_once_with("api/v2/pages/123", params={"body-format": "storage"})
        self.assertEqual(
            mock_put.call_args.kwargs["data"]["body"],
            {"storage": {"value": "<p>Current body</p>", "representation": "storage"}},
        )

    def test_explicit_status_is_passed_through(self):
        with (
            patch.object(self.confluence, "get", return_value=CURRENT_PAGE),
            patch.object(self.confluence, "put", return_value={"id": "123"}) as mock_put,
        ):
            self.confluence.update_page("123", body="<p>New body</p>", status="current")

        data = mock_put.call_args.kwargs["data"]
        self.assertEqual(data["status"], "current")
        self.assertEqual(data["title"], "Current Title")

    def test_missing_status_on_current_page_defaults_to_current(self):
        page = {"id": "123", "title": "Current Title", "version": {"number": 2}}
        with (
            patch.object(self.confluence, "get", return_value=page),
            patch.object(self.confluence, "put", return_value={"id": "123"}) as mock_put,
        ):
            self.confluence.update_page("123", body="<p>New body</p>")

        self.assertEqual(mock_put.call_args.kwargs["data"]["status"], "current")


if __name__ == "__main__":
    unittest.main()
