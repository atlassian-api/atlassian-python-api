#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import unittest
from unittest.mock import ANY, Mock, call, patch

from requests import HTTPError, Response

from atlassian import ConfluenceV2


class TestConfluenceV2(unittest.TestCase):
    """
    Unit tests for ConfluenceV2 methods
    """

    def setUp(self):
        self.confluence_v2 = ConfluenceV2(url="https://example.atlassian.net", username="username", password="password")

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_get_page_by_id(self, mock_get):
        # Setup the mock
        mock_response = {"id": "123", "title": "Test Page"}
        mock_get.return_value = mock_response

        # Call the method
        response = self.confluence_v2.get_page_by_id("123")

        # Assertions
        mock_get.assert_called_once_with("api/v2/pages/123", params={})
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_get_page_by_id_with_body_format(self, mock_get):
        # Setup the mock
        mock_response = {"id": "123", "title": "Test Page"}
        mock_get.return_value = mock_response

        # Call the method with body_format
        response = self.confluence_v2.get_page_by_id("123", body_format="storage")

        # Assertions
        mock_get.assert_called_once_with("api/v2/pages/123", params={"body-format": "storage"})
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_get_page_by_id_without_body(self, mock_get):
        # Setup the mock
        mock_response = {"id": "123", "title": "Test Page"}
        mock_get.return_value = mock_response

        # Call the method with get_body=False
        response = self.confluence_v2.get_page_by_id("123", get_body=False)

        # Assertions
        mock_get.assert_called_once_with("api/v2/pages/123", params={})
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_get_page_by_id_without_body_ignores_body_format(self, mock_get):
        mock_get.return_value = {"id": "123", "title": "Test Page"}

        self.confluence_v2.get_page_by_id("123", body_format="storage", get_body=False)

        mock_get.assert_called_once_with("api/v2/pages/123", params={})

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_get_page_versions(self, mock_get):
        mock_response = {"results": [{"number": 2}]}
        mock_get.return_value = mock_response

        response = self.confluence_v2.get_page_versions(
            "123", body_format="storage", limit=10, sort="desc", cursor="next-cursor"
        )

        mock_get.assert_called_once_with(
            "api/v2/pages/123/versions",
            params={"limit": 10, "body-format": "storage", "sort": "desc", "cursor": "next-cursor"},
        )
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_get_page_version(self, mock_get):
        mock_response = {"number": 2}
        mock_get.return_value = mock_response

        response = self.confluence_v2.get_page_version("123", 2)

        mock_get.assert_called_once_with("api/v2/pages/123/versions/2", params={})
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.delete")
    def test_remove_page_history_uses_cloud_v1_content_endpoint(self, mock_delete):
        self.confluence_v2.remove_page_history("123", 2)

        mock_delete.assert_called_once_with("rest/api/content/123/version/2")

    def test_remove_page_history_propagates_errors_in_advanced_mode(self):
        client = ConfluenceV2(url="https://example.atlassian.net", advanced_mode=True)
        response = Response()
        response.status_code = 403
        response._content = b'{"errorMessages": ["Cannot remove page history"]}'
        with patch.object(client.session, "request", return_value=response):
            with self.assertRaises(HTTPError) as error:
                client.remove_page_history("123", 2)
        self.assertIs(error.exception.response, response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.remove_page_history")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.get_all_page_versions")
    def test_remove_page_history_keep_version_prunes_sorted_versions(self, mock_get_versions, mock_remove):
        mock_get_versions.return_value = [{"number": 7}, {"number": 1}, {"number": 9}, {"number": 3}]

        self.confluence_v2.remove_page_history_keep_version("123", keep_last_versions=2)

        mock_get_versions.assert_called_once_with("123")
        self.assertEqual(mock_remove.call_args_list, [call("123", 1), call("123", 3)])

    @patch("atlassian.confluence.cloud.ConfluenceCloud.remove_page_history")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.get_all_page_versions")
    def test_remove_page_history_keep_version_retains_short_history(self, mock_get_versions, mock_remove):
        mock_get_versions.return_value = [{"number": 1}, {"number": 2}]

        self.confluence_v2.remove_page_history_keep_version("123", keep_last_versions=2)

        mock_remove.assert_not_called()

    def test_remove_page_history_keep_version_requires_positive_retention(self):
        with patch.object(self.confluence_v2, "get_all_page_versions") as mock_get_versions:
            for value in (0, -1, 1.5, "2", True):
                with self.subTest(value=value):
                    with self.assertRaisesRegex(ValueError, "positive integer"):
                        self.confluence_v2.remove_page_history_keep_version("123", value)
        mock_get_versions.assert_not_called()

    @patch("atlassian.confluence.cloud.ConfluenceCloud.remove_page_history")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.get_all_page_versions")
    def test_remove_page_history_keep_version_skips_missing_versions(self, mock_get_versions, mock_remove):
        mock_get_versions.return_value = [{"number": 1}, {"number": 2}, {"number": 3}, {"number": 4}]
        response = Response()
        response.status_code = 404
        mock_remove.side_effect = [HTTPError(response=response), None]

        self.confluence_v2.remove_page_history_keep_version("123", keep_last_versions=2)

        self.assertEqual(mock_remove.call_args_list, [call("123", 1), call("123", 2)])

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_get_page_by_id_with_expand(self, mock_get):
        # Setup the mock
        mock_response = {"id": "123", "title": "Test Page"}
        mock_get.return_value = mock_response

        # Call the method with expand
        response = self.confluence_v2.get_page_by_id("123", expand=["version", "history"])

        # Assertions
        mock_get.assert_called_once_with("api/v2/pages/123", params={"expand": "version,history"})
        self.assertEqual(response, mock_response)

    def test_get_page_by_id_invalid_body_format(self):
        # Test invalid body_format
        with self.assertRaises(ValueError):
            self.confluence_v2.get_page_by_id("123", body_format="invalid")

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    def test_get_pages(self, mock_get_paged):
        # Setup the mock
        mock_pages = [{"id": "123", "title": "Test Page 1"}, {"id": "456", "title": "Test Page 2"}]
        mock_get_paged.return_value = mock_pages

        # Call the method
        response = self.confluence_v2.get_pages()

        # Assertions
        mock_get_paged.assert_called_once_with("api/v2/pages", params={"limit": 25, "status": "current"})
        self.assertEqual(response, mock_pages)

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    def test_get_pages_with_get_body_true(self, mock_get_paged):
        mock_pages = [{"id": "123", "title": "Test Page 1"}]
        mock_get_paged.return_value = mock_pages

        response = self.confluence_v2.get_pages(get_body=True)

        mock_get_paged.assert_called_once_with(
            "api/v2/pages", params={"limit": 25, "status": "current", "body-format": "storage"}
        )
        self.assertEqual(response, mock_pages)

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    def test_get_pages_with_filters(self, mock_get_paged):
        # Setup the mock
        mock_pages = [{"id": "123", "title": "Test Page"}]
        mock_get_paged.return_value = mock_pages

        # Call the method with filters
        response = self.confluence_v2.get_pages(
            space_id="SPACE123",
            title="Test",
            status="current",
            body_format="storage",
            expand=["version"],
            limit=10,
            sort="title",
        )

        # Assertions
        expected_params = {
            "limit": 10,
            "space-id": "SPACE123",
            "title": "Test",
            "status": "current",
            "body-format": "storage",
            "expand": "version",
            "sort": "title",
        }
        mock_get_paged.assert_called_once_with("api/v2/pages", params=expected_params)
        self.assertEqual(response, mock_pages)

    def test_get_pages_invalid_status(self):
        # Test invalid status
        with self.assertRaises(ValueError):
            self.confluence_v2.get_pages(status="invalid")

    def test_get_pages_invalid_sort(self):
        # Test invalid sort
        with self.assertRaises(ValueError):
            self.confluence_v2.get_pages(sort="invalid")

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    def test_get_child_pages(self, mock_get_paged):
        # Setup the mock
        mock_pages = [{"id": "123", "title": "Child Page 1"}, {"id": "456", "title": "Child Page 2"}]
        mock_get_paged.return_value = mock_pages

        # Call the method
        response = self.confluence_v2.get_child_pages("PARENT123")

        # Assertions
        mock_get_paged.assert_called_once_with(
            "api/v2/pages/PARENT123/direct-children",
            params={"limit": 25, "status": "current"},
        )
        self.assertEqual(response, mock_pages)

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    def test_get_child_pages_with_filters(self, mock_get_paged):
        # Setup the mock
        mock_pages = [{"id": "123", "title": "Child Page"}]
        mock_get_paged.return_value = mock_pages

        # Call the method with filters
        response = self.confluence_v2.get_child_pages(
            parent_id="PARENT123",
            status="current",
            body_format="storage",
            get_body=True,
            expand=["version"],
            limit=10,
            sort="child-position",
        )

        # Assertions
        expected_params = {
            "limit": 10,
            "status": "current",
            "body-format": "storage",
            "expand": "version",
            "sort": "child-position",
        }
        mock_get_paged.assert_called_once_with("api/v2/pages/PARENT123/direct-children", params=expected_params)
        self.assertEqual(response, mock_pages)

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.get_space_by_key")
    def test_get_page_id(self, mock_get_space_by_key, mock_get_paged):
        mock_get_space_by_key.return_value = {"id": "SPACE123", "key": "TEST"}
        mock_get_paged.return_value = iter([{"id": 123, "title": "Test Page"}])

        response = self.confluence_v2.get_page_id("TEST", "Test Page")

        mock_get_space_by_key.assert_called_once_with("TEST")
        self.assertEqual(mock_get_paged.call_args[0][0], "api/v2/pages")
        self.assertEqual(response, "123")

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.get_space_by_key")
    def test_get_page_id_for_blogpost(self, mock_get_space_by_key, mock_get_paged):
        mock_get_space_by_key.return_value = {"id": "SPACE123", "key": "TEST"}
        mock_get_paged.return_value = iter([{"id": 456, "title": "Release notes"}])

        response = self.confluence_v2.get_page_id("TEST", "Release notes", type="blogpost")

        mock_get_space_by_key.assert_called_once_with("TEST")
        mock_get_paged.assert_called_once_with(
            "api/v2/blogposts",
            params={"space-id": "SPACE123", "title": "Release notes", "status": "current", "limit": 1},
        )
        self.assertEqual(response, "456")

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.get_space_by_key")
    def test_get_page_id_for_blogpost_not_found(self, mock_get_space_by_key, mock_get_paged):
        mock_get_space_by_key.return_value = {"id": "SPACE123", "key": "TEST"}
        mock_get_paged.return_value = iter([])

        self.assertIsNone(self.confluence_v2.get_page_id("TEST", "Missing", type="blogpost"))

    def test_get_child_pages_invalid_status(self):
        # Test invalid status
        with self.assertRaises(ValueError):
            self.confluence_v2.get_child_pages("PARENT123", status="draft")  # draft is invalid for child pages

    def test_get_child_pages_invalid_sort(self):
        # Test invalid sort
        with self.assertRaises(ValueError):
            self.confluence_v2.get_child_pages("PARENT123", sort="invalid")

    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    def test_create_page(self, mock_post):
        # Setup the mock
        mock_response = {"id": "123", "title": "New Page", "status": "current"}
        mock_post.return_value = mock_response

        # Call the method
        response = self.confluence_v2.create_page(
            space_id="SPACE123", title="New Page", body="<p>This is the content</p>", body_format="storage"
        )

        # Assertions
        expected_data = {
            "spaceId": "SPACE123",
            "status": "current",
            "title": "New Page",
            "body": {"storage": {"value": "<p>This is the content</p>", "representation": "storage"}},
        }
        mock_post.assert_called_once_with("api/v2/pages", data=expected_data)
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    def test_create_page_with_parent(self, mock_post):
        # Setup the mock
        mock_response = {"id": "123", "title": "New Child Page"}
        mock_post.return_value = mock_response

        # Call the method with parent_id
        response = self.confluence_v2.create_page(
            space_id="SPACE123",
            title="New Child Page",
            body="<p>This is a child page</p>",
            parent_id="PARENT123",
            body_format="storage",
        )

        # Assertions
        expected_data = {
            "spaceId": "SPACE123",
            "status": "current",
            "title": "New Child Page",
            "body": {"storage": {"value": "<p>This is a child page</p>", "representation": "storage"}},
            "parentId": "PARENT123",
        }
        mock_post.assert_called_once_with("api/v2/pages", data=expected_data)
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    def test_create_database(self, mock_post):
        mock_response = {"id": "DATABASE123", "title": "Release tracker"}
        mock_post.return_value = mock_response

        response = self.confluence_v2.create_database(
            space_id="SPACE123", title="Release tracker", parent_id="PARENT123", private=True
        )

        mock_post.assert_called_once_with(
            "api/v2/databases",
            data={"spaceId": "SPACE123", "title": "Release tracker", "parentId": "PARENT123"},
            params={"private": True},
        )
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_get_database(self, mock_get):
        mock_response = {"id": "DATABASE123", "title": "Release tracker"}
        mock_get.return_value = mock_response

        response = self.confluence_v2.get_database("DATABASE123", include_collaborators=True, include_operations=False)

        mock_get.assert_called_once_with(
            "api/v2/databases/DATABASE123",
            params={"include-collaborators": True, "include-operations": False},
        )
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.delete")
    def test_delete_database(self, mock_delete):
        mock_response = {"id": "DATABASE123", "status": "trashed"}
        mock_delete.return_value = mock_response

        response = self.confluence_v2.delete_database("DATABASE123")

        mock_delete.assert_called_once_with("api/v2/databases/DATABASE123")
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    def test_create_folder(self, mock_post):
        mock_response = {"id": "FOLDER123", "title": "Release assets"}
        mock_post.return_value = mock_response

        response = self.confluence_v2.create_folder(space_id="SPACE123", title="Release assets", parent_id="PARENT123")

        mock_post.assert_called_once_with(
            "api/v2/folders",
            data={"spaceId": "SPACE123", "title": "Release assets", "parentId": "PARENT123"},
        )
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_get_folder(self, mock_get):
        mock_response = {"id": "FOLDER123", "title": "Release assets"}
        mock_get.return_value = mock_response

        response = self.confluence_v2.get_folder("FOLDER123", include_direct_children=True, include_properties=False)

        mock_get.assert_called_once_with(
            "api/v2/folders/FOLDER123",
            params={"include-direct-children": True, "include-properties": False},
        )
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.delete")
    def test_delete_folder(self, mock_delete):
        mock_response = {"id": "FOLDER123", "status": "trashed"}
        mock_delete.return_value = mock_response

        response = self.confluence_v2.delete_folder("FOLDER123")

        mock_delete.assert_called_once_with("api/v2/folders/FOLDER123")
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    def test_create_page_with_wiki_format(self, mock_post):
        # Setup the mock
        mock_response = {"id": "123", "title": "Wiki Page"}
        mock_post.return_value = mock_response

        # Call the method with wiki format
        response = self.confluence_v2.create_page(
            space_id="SPACE123", title="Wiki Page", body="h1. Wiki Heading", body_format="wiki", representation="wiki"
        )

        # Assertions
        expected_data = {
            "spaceId": "SPACE123",
            "status": "current",
            "title": "Wiki Page",
            "body": {"wiki": {"value": "h1. Wiki Heading", "representation": "wiki"}},
        }
        mock_post.assert_called_once_with("api/v2/pages", data=expected_data)
        self.assertEqual(response, mock_response)

    def test_create_page_invalid_body_format(self):
        # Test invalid body_format
        with self.assertRaises(ValueError):
            self.confluence_v2.create_page(
                space_id="SPACE123", title="Test Page", body="Test content", body_format="invalid"
            )

    def test_create_page_invalid_status(self):
        # Test invalid status
        with self.assertRaises(ValueError):
            self.confluence_v2.create_page(
                space_id="SPACE123", title="Test Page", body="Test content", status="invalid"
            )

    def test_create_page_wiki_without_representation(self):
        # Test wiki format without representation
        with self.assertRaises(ValueError):
            self.confluence_v2.create_page(
                space_id="SPACE123",
                title="Test Page",
                body="h1. Wiki Content",
                body_format="wiki",
                # Missing representation="wiki"
            )

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get_page_by_id")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.put")
    def test_update_page(self, mock_put, mock_get_page):
        # Setup the mocks
        mock_page = {"id": "123", "title": "Existing Page", "version": {"number": 1}}
        mock_get_page.return_value = mock_page

        mock_response = {"id": "123", "title": "Updated Page", "version": {"number": 2}}
        mock_put.return_value = mock_response

        # Call the method
        response = self.confluence_v2.update_page(page_id="123", title="Updated Page", body="<p>Updated content</p>")

        # Assertions
        mock_get_page.assert_called_once_with("123", get_body=False)
        expected_data = {
            "id": "123",
            "status": "current",
            "title": "Updated Page",
            "version": {"number": 2, "message": "Updated via Python API"},
            "body": {"storage": {"value": "<p>Updated content</p>", "representation": "storage"}},
        }
        mock_put.assert_called_once_with("api/v2/pages/123", data=expected_data)
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get_page_by_id")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.put")
    def test_update_page_with_explicit_version(self, mock_put, mock_get_page):
        # Setup the mock
        mock_get_page.return_value = {
            "id": "123",
            "status": "current",
            "title": "Existing Page",
            "version": {"number": 9},
            "body": {"storage": {"value": "<p>Existing</p>", "representation": "storage"}},
        }
        mock_response = {"id": "123", "title": "Updated Page", "version": {"number": 5}}
        mock_put.return_value = mock_response

        # Call the method with explicit version
        response = self.confluence_v2.update_page(
            page_id="123", title="Updated Page", version=4  # Explicitly set version
        )

        # Assertions: the explicit version wins over the fetched one
        expected_data = {
            "id": "123",
            "status": "current",
            "title": "Updated Page",
            "version": {"number": 5, "message": "Updated via Python API"},
            "body": {"storage": {"value": "<p>Existing</p>", "representation": "storage"}},
        }
        mock_put.assert_called_once_with("api/v2/pages/123", data=expected_data)
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.put")
    def test_update_page_status(self, mock_put):
        # Setup the mock
        mock_response = {"id": "123", "status": "archived"}
        mock_put.return_value = mock_response

        # Call the method to update status
        response = self.confluence_v2.update_page(
            page_id="123", title="Page", body="<p>Content</p>", status="archived", version=1
        )

        # Assertions
        expected_data = {
            "id": "123",
            "status": "archived",
            "title": "Page",
            "version": {"number": 2, "message": "Updated via Python API"},
            "body": {"storage": {"value": "<p>Content</p>", "representation": "storage"}},
        }
        mock_put.assert_called_once_with("api/v2/pages/123", data=expected_data)
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.put")
    def test_update_page_with_parent_id(self, mock_put):
        mock_response = {"id": "123", "title": "Moved Page", "parentId": "456"}
        mock_put.return_value = mock_response

        response = self.confluence_v2.update_page(
            page_id="123", title="Moved Page", body="<p>Content</p>", status="current", version=3, parent_id="456"
        )

        expected_data = {
            "id": "123",
            "status": "current",
            "title": "Moved Page",
            "version": {"number": 4, "message": "Updated via Python API"},
            "body": {"storage": {"value": "<p>Content</p>", "representation": "storage"}},
            "parentId": "456",
        }
        mock_put.assert_called_once_with("api/v2/pages/123", data=expected_data)
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.put")
    def test_update_page_body_representation_follows_body_format(self, mock_put):
        mock_put.return_value = {"id": "123"}

        self.confluence_v2.update_page(
            page_id="123",
            title="Page",
            body='{"type": "doc"}',
            body_format="atlas_doc_format",
            status="current",
            version=1,
        )

        expected_data = {
            "id": "123",
            "status": "current",
            "title": "Page",
            "version": {"number": 2, "message": "Updated via Python API"},
            "body": {"atlas_doc_format": {"value": '{"type": "doc"}', "representation": "atlas_doc_format"}},
        }
        mock_put.assert_called_once_with("api/v2/pages/123", data=expected_data)

    def test_update_page_invalid_body_format(self):
        # Test invalid body_format
        with self.assertRaises(ValueError):
            self.confluence_v2.update_page(page_id="123", body="Test content", body_format="invalid")

    def test_update_page_invalid_status(self):
        # Test invalid status
        with self.assertRaises(ValueError):
            self.confluence_v2.update_page(page_id="123", status="invalid")

    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.put")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_update_or_create_updates_direct_child(self, mock_get, mock_put, mock_post):
        mock_get.side_effect = [
            {"id": "10", "spaceId": "1"},
            {"results": [{"id": "20", "title": "Report", "parentId": "10"}]},
            {"id": "20", "status": "current", "title": "Report", "version": {"number": 3}},
        ]

        response = self.confluence_v2.update_or_create(10, "Report", "<p>New</p>")

        self.assertEqual(
            mock_get.call_args_list[:2],
            [
                call("api/v2/pages/10", params={}),
                call(
                    "api/v2/pages",
                    trailing=None,
                    params={"limit": 25, "space-id": "1", "title": "Report", "status": "current"},
                    data=None,
                    flags=None,
                    absolute=False,
                ),
            ],
        )
        mock_put.assert_called_once_with(
            "api/v2/pages/20",
            data={
                "id": "20",
                "status": "current",
                "title": "Report",
                "version": {"number": 4, "message": "Updated via Python API"},
                "body": {"storage": {"value": "<p>New</p>", "representation": "storage"}},
            },
        )
        mock_post.assert_not_called()
        self.assertEqual(response, mock_put.return_value)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.put")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_update_or_create_does_not_touch_page_under_other_parent(self, mock_get, mock_put, mock_post):
        mock_get.side_effect = [
            {"id": "10", "spaceId": "1"},
            {"results": [{"id": "20", "title": "Report", "parentId": "99"}]},
        ]

        response = self.confluence_v2.update_or_create("10", "Report", "<p>New</p>")

        mock_put.assert_not_called()
        mock_post.assert_called_once_with(
            "api/v2/pages",
            data={
                "spaceId": "1",
                "status": "current",
                "title": "Report",
                "body": {"storage": {"value": "<p>New</p>", "representation": "storage"}},
                "parentId": "10",
            },
        )
        self.assertEqual(response, mock_post.return_value)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.create_page")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.update_page")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.get_pages")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.get_space_by_key")
    def test_update_or_create_with_space_key(self, mock_get_space, mock_get_pages, mock_update, mock_create):
        mock_get_space.return_value = {"id": "1", "key": "TEAM"}
        wiki = {"body_format": "wiki", "representation": "wiki"}

        mock_get_pages.return_value = [{"id": "20", "title": "Report", "parentId": "99"}]
        response = self.confluence_v2.update_or_create(title="Report", body="h1. New", space="TEAM", **wiki)
        mock_update.assert_called_once_with("20", title="Report", body="h1. New", **wiki)
        mock_create.assert_not_called()
        self.assertEqual(response, mock_update.return_value)

        mock_get_pages.return_value = []
        response = self.confluence_v2.update_or_create(title="Report", body="h1. New", space="TEAM", **wiki)
        mock_update.assert_called_once()
        mock_create.assert_called_once_with(space_id="1", title="Report", body="h1. New", parent_id=None, **wiki)
        self.assertEqual(response, mock_create.return_value)

        mock_get_space.assert_called_with("TEAM")
        mock_get_pages.assert_called_with(space_id="1", title="Report")

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_update_or_create_requires_title_body_and_location(self, mock_get):
        with self.assertRaisesRegex(ValueError, "title and body are required"):
            self.confluence_v2.update_or_create("10", body="<p>New</p>")
        with self.assertRaisesRegex(ValueError, "title and body are required"):
            self.confluence_v2.update_or_create("10", "Report")
        with self.assertRaisesRegex(ValueError, "space is required"):
            self.confluence_v2.update_or_create(title="Report", body="<p>New</p>")
        mock_get.assert_not_called()

    @patch("atlassian.confluence.cloud.ConfluenceCloud.delete")
    def test_delete_page(self, mock_delete):
        # Setup the mock
        mock_delete.return_value = None

        # Call the method
        result = self.confluence_v2.delete_page("123")

        # Assertions
        mock_delete.assert_called_once_with("api/v2/pages/123")
        self.assertTrue(result)

    def test_delete_page_purges_trashed_page(self):
        with patch.object(self.confluence_v2, "delete") as delete:
            self.assertTrue(self.confluence_v2.delete_page("123", purge=True))
        delete.assert_called_once_with("api/v2/pages/123", params={"purge": "true"})

    def test_delete_page_purges_trashed_page_with_v1_api(self):
        client = ConfluenceV2(url="https://example.atlassian.net", api_version=1)
        with patch.object(client, "delete") as delete:
            self.assertTrue(client.delete_page("123", purge=True))
        delete.assert_called_once_with("rest/api/content/123", params={"status": "trashed"})

    def test_delete_page_rejects_non_boolean_purge(self):
        with patch.object(self.confluence_v2, "delete") as delete:
            with self.assertRaisesRegex(TypeError, "purge must be a boolean"):
                self.confluence_v2.delete_page("123", purge="false")
        delete.assert_not_called()

    def test_delete_page_propagates_purge_errors_in_advanced_mode(self):
        client = ConfluenceV2(url="https://example.atlassian.net", advanced_mode=True)
        for status_code in (403, 404):
            with self.subTest(status_code=status_code):
                response = Response()
                response.status_code = status_code
                response._content = b'{"errorMessages": ["Cannot purge page"]}'
                with patch.object(client.session, "request", return_value=response):
                    with self.assertRaises(HTTPError) as error:
                        client.delete_page("123", purge=True)
                self.assertIs(error.exception.response, response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_search(self, mock_get):
        # Setup the mock
        mock_response = {
            "results": [
                {"content": {"id": "123", "title": "Test Page"}},
                {"content": {"id": "456", "title": "Another Test Page"}},
            ],
            "_links": {"next": None},
        }
        mock_get.return_value = mock_response

        # Call the method with just query
        response = self.confluence_v2.search("test query")

        # Assertions: CQL search only exists on v1, and a text query becomes a CQL clause
        mock_get.assert_called_once_with("rest/api/search", params={"limit": 25, "cql": 'text ~ "test query"'})
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_search_with_cql(self, mock_get):
        # Setup the mock
        mock_response = {"results": [{"content": {"id": "123"}}]}
        mock_get.return_value = mock_response

        # Call the method with CQL
        response = self.confluence_v2.search(
            query="", cql="type = 'page' AND space.id = '123'", limit=10, excerpt=False
        )

        # Assertions
        mock_get.assert_called_once_with(
            "rest/api/search", params={"limit": 10, "cql": "type = 'page' AND space.id = '123'", "excerpt": "none"}
        )
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_cql(self, mock_get):
        mock_response = {"results": [{"content": {"id": "123"}}], "_links": {}}
        mock_get.return_value = mock_response

        response = self.confluence_v2.cql('space = "TEAM" and type = page')

        mock_get.assert_called_once_with(
            "rest/api/search", params={"cql": 'space = "TEAM" and type = page', "limit": 25}
        )
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_cql_with_expand_and_cursor(self, mock_get):
        mock_get.return_value = {"results": []}

        self.confluence_v2.cql("type = page", limit=10, expand="content.body.storage", cursor="abc")

        mock_get.assert_called_once_with(
            "rest/api/search",
            params={"cql": "type = page", "limit": 10, "expand": "content.body.storage", "cursor": "abc"},
        )

    def test_search_no_query_or_cql(self):
        # Test missing both query and cql
        with self.assertRaises(ValueError):
            self.confluence_v2.search(query="", cql=None)

    def test_search_invalid_body_format(self):
        # Test invalid body_format
        with self.assertRaises(ValueError):
            self.confluence_v2.search("test", body_format="invalid")

    @patch("atlassian.confluence.cloud.ConfluenceCloud.iter_cql")
    def test_search_content(self, mock_iter_cql):
        # Setup the mock
        mock_results = [{"content": {"id": "123"}}, {"content": {"id": "456"}}]
        mock_iter_cql.return_value = iter(mock_results)

        # Call the method
        response = self.confluence_v2.search_content(
            query="test", type="page", space_id="SPACE123", status="current", limit=10
        )

        # Assertions
        mock_iter_cql.assert_called_once_with(
            cql='text ~ "test" AND type = "page" AND space.id = "SPACE123" AND status = "current"', limit=10
        )
        self.assertEqual(response, mock_results)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.iter_cql")
    def test_search_content_minimal(self, mock_iter_cql):
        # Setup the mock
        mock_results = [{"content": {"id": "123"}}]
        mock_iter_cql.return_value = iter(mock_results)

        # Call the method with minimal parameters
        response = self.confluence_v2.search_content("test")

        # Assertions
        mock_iter_cql.assert_called_once_with(cql='text ~ "test" AND status = "current"', limit=25)
        self.assertEqual(response, mock_results)

    def test_search_content_invalid_type(self):
        # Test invalid content type
        with self.assertRaises(ValueError):
            self.confluence_v2.search_content("test", type="invalid")

    def test_search_content_invalid_status(self):
        # Test invalid status
        with self.assertRaises(ValueError):
            self.confluence_v2.search_content("test", status="invalid")

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    def test_get_spaces(self, mock_get_paged):
        # Setup the mock
        mock_spaces = [
            {"id": "123", "key": "TEST", "name": "Test Space"},
            {"id": "456", "key": "DEV", "name": "Development Space"},
        ]
        mock_get_paged.return_value = mock_spaces

        # Call the method
        response = self.confluence_v2.get_spaces()

        # Assertions
        mock_get_paged.assert_called_once_with("api/v2/spaces", params={"limit": 25})
        self.assertEqual(response, mock_spaces)

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    def test_get_spaces_with_filters(self, mock_get_paged):
        # Setup the mock
        mock_spaces = [{"id": "123", "key": "TEST", "name": "Test Space"}]
        mock_get_paged.return_value = mock_spaces

        # Call the method with filters
        response = self.confluence_v2.get_spaces(
            ids=["123", "456"],
            keys=["TEST", "DEV"],
            type="global",
            status="current",
            labels=["important", "documentation"],
            sort="name",
            limit=10,
        )

        # Assertions
        expected_params = {
            "limit": 10,
            "ids": ["123", "456"],
            "keys": ["TEST", "DEV"],
            "type": "global",
            "status": "current",
            "labels": ["important", "documentation"],
            "sort": "name",
        }
        mock_get_paged.assert_called_once_with("api/v2/spaces", params=expected_params)
        self.assertEqual(response, mock_spaces)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_get_space(self, mock_get):
        # Setup the mock
        mock_space = {"id": "123", "key": "TEST", "name": "Test Space"}
        mock_get.return_value = mock_space

        # Call the method
        response = self.confluence_v2.get_space("123")

        # Assertions
        mock_get.assert_called_once_with("api/v2/spaces/123")
        self.assertEqual(response, mock_space)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get_spaces")
    def test_get_space_by_key(self, mock_get_spaces):
        # Setup the mock
        mock_spaces = [{"id": "123", "key": "TEST", "name": "Test Space"}]
        mock_get_spaces.return_value = mock_spaces

        # Call the method
        response = self.confluence_v2.get_space_by_key("TEST")

        # Assertions
        mock_get_spaces.assert_called_once_with(keys=["TEST"], limit=1)
        self.assertEqual(response, mock_spaces[0])

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get_spaces")
    def test_get_space_by_key_not_found(self, mock_get_spaces):
        # Setup the mock to return empty list (no spaces found)
        mock_get_spaces.return_value = []

        # Test the method raises ValueError for non-existent key
        with self.assertRaises(ValueError):
            self.confluence_v2.get_space_by_key("NONEXISTENT")

    def test_get_spaces_invalid_type(self):
        # Test invalid space type
        with self.assertRaises(ValueError):
            self.confluence_v2.get_spaces(type="invalid")

    def test_get_spaces_invalid_status(self):
        # Test invalid space status
        with self.assertRaises(ValueError):
            self.confluence_v2.get_spaces(status="invalid")

    def test_get_spaces_invalid_sort(self):
        # Test invalid sort parameter
        with self.assertRaises(ValueError):
            self.confluence_v2.get_spaces(sort="invalid")

    @patch("atlassian.confluence.cloud.ConfluenceCloud.iter_cql")
    def test_get_space_content(self, mock_iter_cql):
        # Setup the mock
        mock_results = [{"content": {"id": "123", "title": "Page 1"}}]
        mock_iter_cql.return_value = iter(mock_results)

        # Call the method
        response = self.confluence_v2.get_space_content("SPACE123")

        # Assertions
        mock_iter_cql.assert_called_once_with(cql='space.id = "SPACE123"', limit=25)
        self.assertEqual(response, mock_results)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.iter_cql")
    def test_get_space_content_with_filters(self, mock_iter_cql):
        # Setup the mock
        mock_results = [{"content": {"id": "123", "title": "Root Page"}}]
        mock_iter_cql.return_value = iter(mock_results)

        # Call the method with filters
        response = self.confluence_v2.get_space_content(space_id="SPACE123", depth="root", sort="created", limit=10)

        # Assertions
        mock_iter_cql.assert_called_once_with(
            cql='space.id = "SPACE123" AND ancestor = root order by created asc', limit=10
        )
        self.assertEqual(response, mock_results)

    def test_get_space_content_invalid_sort(self):
        # Test invalid sort parameter
        with self.assertRaises(ValueError):
            self.confluence_v2.get_space_content("SPACE123", sort="invalid")

    # Tests for Page Property Methods (Phase 3)

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    def test_get_page_properties(self, mock_get_paged):
        # Setup the mock
        mock_properties = [
            {"id": "123", "key": "prop1", "value": {"num": 42}},
            {"id": "456", "key": "prop2", "value": "test value"},
        ]
        mock_get_paged.return_value = mock_properties

        # Call the method
        response = self.confluence_v2.get_page_properties("PAGE123")

        # Assertions
        mock_get_paged.assert_called_once_with("api/v2/pages/PAGE123/properties", params={"limit": 25})
        self.assertEqual(response, mock_properties)

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    def test_get_page_properties_with_cursor(self, mock_get_paged):
        # Setup the mock
        mock_properties = [{"id": "123", "key": "prop1", "value": {"num": 42}}]
        mock_get_paged.return_value = mock_properties

        # Call the method with cursor
        response = self.confluence_v2.get_page_properties(page_id="PAGE123", cursor="next-page-cursor", limit=10)

        # Assertions
        mock_get_paged.assert_called_once_with(
            "api/v2/pages/PAGE123/properties", params={"limit": 10, "cursor": "next-page-cursor"}
        )
        self.assertEqual(response, mock_properties)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_get_page_property_by_key(self, mock_get):
        # Setup the mock
        mock_property = {"id": "123", "key": "prop1", "value": {"num": 42}}
        mock_get.return_value = {"results": [mock_property]}

        response = self.confluence_v2.get_page_property_by_key("PAGE123", "prop1")

        mock_get.assert_called_once_with("api/v2/pages/PAGE123/properties", params={"key": "prop1"})
        self.assertEqual(response, mock_property)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    def test_create_page_property(self, mock_post):
        # Setup the mock
        mock_response = {"id": "123", "key": "test.prop", "value": {"data": "test"}}
        mock_post.return_value = mock_response

        # Call the method
        response = self.confluence_v2.create_page_property(
            page_id="PAGE123", property_key="test.prop", property_value={"data": "test"}
        )

        # Assertions
        expected_data = {"key": "test.prop", "value": {"data": "test"}}
        mock_post.assert_called_once_with("api/v2/pages/PAGE123/properties", data=expected_data)
        self.assertEqual(response, mock_response)

    def test_create_page_property_invalid_key(self):
        # Test with invalid property key (containing invalid characters)
        with self.assertRaises(ValueError):
            self.confluence_v2.create_page_property(
                page_id="PAGE123", property_key="invalid-key!", property_value="test"
            )

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get_page_property_by_key")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.put")
    def test_update_page_property(self, mock_put, mock_get_property):
        # Setup the mocks
        mock_current = {"id": "123", "key": "prop1", "version": {"number": 1}}
        mock_get_property.return_value = mock_current

        mock_response = {"id": "123", "key": "prop1", "value": "updated", "version": {"number": 2}}
        mock_put.return_value = mock_response

        # Call the method
        response = self.confluence_v2.update_page_property(
            page_id="PAGE123", property_key="prop1", property_value="updated"
        )

        # Assertions
        expected_data = {
            "key": "prop1",
            "value": "updated",
            "version": {"number": 2, "message": "Updated via Python API"},
        }
        mock_put.assert_called_once_with("api/v2/pages/PAGE123/properties/123", data=expected_data)
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.put")
    def test_update_page_property_with_explicit_version(self, mock_put, mock_get):
        mock_get.return_value = {"results": [{"id": "123", "key": "prop1", "version": {"number": 7}}]}
        # Setup the mock
        mock_response = {"id": "123", "key": "prop1", "value": "updated", "version": {"number": 5}}
        mock_put.return_value = mock_response

        # Call the method with explicit version
        response = self.confluence_v2.update_page_property(
            page_id="PAGE123", property_key="prop1", property_value="updated", version=4  # Explicitly set version
        )

        # Assertions
        expected_data = {
            "key": "prop1",
            "value": "updated",
            "version": {"number": 5, "message": "Updated via Python API"},
        }
        mock_put.assert_called_once_with("api/v2/pages/PAGE123/properties/123", data=expected_data)
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.delete")
    def test_delete_page_property_distinguishes_numeric_key_from_id(self, mock_delete, mock_get):
        mock_get.return_value = {"results": [{"id": "87", "key": "42"}]}

        self.assertTrue(self.confluence_v2.delete_page_property("123", "42"))

        mock_get.assert_called_once_with("api/v2/pages/123/properties", params={"key": "42"})
        mock_delete.assert_called_once_with("api/v2/pages/123/properties/87")

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.delete")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.put")
    def test_unmatched_property_keys_never_write(self, mock_put, mock_delete, mock_get):
        for results in ([], [{"id": "42", "key": "other"}]):
            mock_get.return_value = {"results": results}
            with self.assertRaises(ValueError):
                self.confluence_v2.delete_page_property("123", "42")
            with self.assertRaises(ValueError):
                self.confluence_v2.update_custom_content_property("123", "42", "new", 2)
        mock_put.assert_not_called()
        mock_delete.assert_not_called()

    def test_advanced_property_delete_reports_rejected_write(self):
        client = ConfluenceV2("https://example.atlassian.net", advanced_mode=True)
        lookup = Response()
        lookup.status_code = 200
        lookup._content = b'{"results":[{"id":"87","key":"42"}]}'
        denied = Response()
        denied.status_code = 403
        denied._content = b'{"message":"Forbidden"}'
        with patch.object(client.session, "request", side_effect=[lookup, denied]) as request:
            with self.assertRaises(HTTPError) as error:
                client.delete_page_property("123", "42")
        self.assertIs(error.exception.response, denied)
        self.assertEqual(
            request.call_args.kwargs["url"], "https://example.atlassian.net/wiki/api/v2/pages/123/properties/87"
        )

    def test_v1_page_property_still_uses_key_without_lookup(self):
        client = ConfluenceV2("https://example.atlassian.net", api_version=1)
        with patch.object(client, "get") as get, patch.object(client, "delete") as delete:
            client.delete_page_property("123", "report")
        get.assert_not_called()
        delete.assert_called_once_with("rest/api/content/123/property/report")

    # Tests for Label Methods (Phase 3)

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    def test_get_page_labels(self, mock_get_paged):
        # Setup the mock
        mock_labels = [{"id": "123", "name": "label1"}, {"id": "456", "name": "label2"}]
        mock_get_paged.return_value = mock_labels

        # Call the method
        response = self.confluence_v2.get_page_labels("PAGE123")

        # Assertions
        mock_get_paged.assert_called_once_with("api/v2/pages/PAGE123/labels", params={"limit": 25})
        self.assertEqual(response, mock_labels)

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    def test_get_page_labels_with_filters(self, mock_get_paged):
        # Setup the mock
        mock_labels = [{"id": "123", "name": "team-label"}]
        mock_get_paged.return_value = mock_labels

        # Call the method with filters
        response = self.confluence_v2.get_page_labels(
            page_id="PAGE123", prefix="team-", cursor="next-page-cursor", limit=10
        )

        # Assertions
        mock_get_paged.assert_called_once_with(
            "api/v2/pages/PAGE123/labels", params={"limit": 10, "prefix": "team-", "cursor": "next-page-cursor"}
        )
        self.assertEqual(response, mock_labels)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    def test_add_page_label(self, mock_post):
        # Setup the mock
        mock_response = {"id": "123", "name": "test-label"}
        mock_post.return_value = mock_response

        # Call the method
        response = self.confluence_v2.add_page_label("PAGE123", "test-label")

        # Assertions: v2 has no write endpoint for labels, so v1 is used
        expected_data = [{"prefix": "global", "name": "test-label"}]
        mock_post.assert_called_once_with("rest/api/content/PAGE123/label", data=expected_data)
        self.assertEqual(response, mock_response)

    def test_add_page_label_empty(self):
        # Test with empty label
        with self.assertRaises(ValueError):
            self.confluence_v2.add_page_label("PAGE123", "")

    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    def test_add_page_labels(self, mock_post):
        # Setup the mock
        mock_response = [{"id": "123", "name": "label1"}, {"id": "456", "name": "label2"}]
        mock_post.return_value = mock_response

        # Call the method
        response = self.confluence_v2.add_page_labels("PAGE123", ["label1", "label2"])

        # Assertions: v2 has no write endpoint for labels, so v1 is used
        expected_data = [{"prefix": "global", "name": "label1"}, {"prefix": "global", "name": "label2"}]
        mock_post.assert_called_once_with("rest/api/content/PAGE123/label", data=expected_data)
        self.assertEqual(response, mock_response)

    def test_add_page_labels_empty(self):
        # Test with empty labels list
        with self.assertRaises(ValueError):
            self.confluence_v2.add_page_labels("PAGE123", [])

    @patch("atlassian.confluence.cloud.ConfluenceCloud.delete")
    def test_delete_page_label(self, mock_delete):
        # Setup the mock
        mock_delete.return_value = None

        # Call the method
        result = self.confluence_v2.delete_page_label("PAGE123", "test-label")

        # Assertions
        mock_delete.assert_called_once_with("rest/api/content/PAGE123/label", params={"name": "test-label"})
        self.assertTrue(result)

    def test_delete_page_label_empty(self):
        # Test with empty label
        with self.assertRaises(ValueError):
            self.confluence_v2.delete_page_label("PAGE123", "")

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    def test_get_space_labels(self, mock_get_paged):
        # Setup the mock
        mock_labels = [{"id": "123", "name": "label1"}, {"id": "456", "name": "label2"}]
        mock_get_paged.return_value = mock_labels

        # Call the method
        response = self.confluence_v2.get_space_labels("SPACE123")

        # Assertions
        mock_get_paged.assert_called_once_with("api/v2/spaces/SPACE123/labels", params={"limit": 25})
        self.assertEqual(response, mock_labels)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    def test_add_space_label(self, mock_post):
        # Setup the mock
        mock_response = {"id": "123", "name": "test-label"}
        mock_post.return_value = mock_response

        # Call the method
        response = self.confluence_v2.add_space_label("SPACE123", "test-label")

        # Assertions
        expected_data = {"name": "test-label"}
        mock_post.assert_called_once_with("api/v2/spaces/SPACE123/labels", data=expected_data)
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    def test_add_space_labels(self, mock_post):
        # Setup the mock
        mock_response = [{"id": "123", "name": "label1"}, {"id": "456", "name": "label2"}]
        mock_post.return_value = mock_response

        # Call the method
        response = self.confluence_v2.add_space_labels("SPACE123", ["label1", "label2"])

        # Assertions
        expected_data = [{"name": "label1"}, {"name": "label2"}]
        mock_post.assert_called_once_with("api/v2/spaces/SPACE123/labels", data=expected_data)
        self.assertEqual(response, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.delete")
    def test_delete_space_label(self, mock_delete):
        """Test deleting a space label"""
        space_id = "12345"
        label = "test-label"

        mock_delete.return_value = None

        result = self.confluence_v2.delete_space_label(space_id, label)
        mock_delete.assert_called_with("api/v2/spaces/12345/labels/test-label")
        self.assertTrue(result)

    # Tests for GraphQL Gateway methods

    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    def test_graphql_uses_tenanted_gateway(self, mock_post):
        mock_post.return_value = {"data": {"me": {"user": {"accountId": "account-1"}}}}

        result = self.confluence_v2.graphql("query CurrentUser { me { user { accountId } } }")

        self.assertEqual(result["data"]["me"]["user"]["accountId"], "account-1")
        mock_post.assert_called_once_with(
            "https://example.atlassian.net/gateway/api/graphql",
            json={"query": "query CurrentUser { me { user { accountId } } }", "variables": {}},
            absolute=True,
        )

    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    def test_search_graphql_uses_confluence_cloud_location(self, mock_post):
        mock_post.return_value = {
            "data": {"search": {"search": {"edges": [{"node": {"id": "1", "title": "Result"}}], "totalCount": 1}}}
        }

        result = self.confluence_v2.search_graphql("deployment guide", cloud_id="cloud-123")

        self.assertEqual(result["data"]["search"]["search"]["totalCount"], 1)
        request = mock_post.call_args.kwargs["json"]
        self.assertEqual(request["variables"]["query"], "deployment guide")
        self.assertEqual(request["variables"]["filters"]["locations"], ["ari:cloud:confluence::site/cloud-123"])

    def test_search_graphql_rejects_invalid_arguments(self):
        with self.assertRaisesRegex(ValueError, "must not be empty"):
            self.confluence_v2.search_graphql("", cloud_id="cloud-123")
        with self.assertRaisesRegex(ValueError, "between 1 and 100"):
            self.confluence_v2.search_graphql("query", cloud_id="cloud-123", first=101)

    # Tests for generic V2 content-property methods

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    def test_get_content_properties_uses_resource_specific_endpoint(self, mock_get_paged):
        mock_get_paged.return_value = [{"id": "property-1", "key": "report"}]

        result = self.confluence_v2.get_v2_content_properties("whiteboard", "123", cursor="next", limit=50)

        self.assertEqual(result, [{"id": "property-1", "key": "report"}])
        mock_get_paged.assert_called_once_with(
            "api/v2/whiteboards/123/properties", params={"limit": 50, "cursor": "next"}
        )

    @patch("atlassian.confluence.cloud.ConfluenceCloud.delete")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.put")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    def test_content_property_lifecycle(self, mock_post, mock_get, mock_put, mock_delete):
        data = {"key": "report", "value": {"enabled": True}}
        self.confluence_v2.create_v2_content_property("page", "123", data)
        self.confluence_v2.get_v2_content_property("page", "123", "property-1")
        self.confluence_v2.update_v2_content_property("page", "123", "property-1", data)
        self.confluence_v2.delete_v2_content_property("page", "123", "property-1")

        url = "api/v2/pages/123/properties/property-1"
        mock_post.assert_called_once_with("api/v2/pages/123/properties", data=data)
        mock_get.assert_called_once_with(url)
        mock_put.assert_called_once_with(url, data=data)
        mock_delete.assert_called_once_with(url)

    def test_content_properties_reject_unknown_content_type(self):
        with self.assertRaisesRegex(ValueError, "content_type"):
            self.confluence_v2.get_v2_content_properties("unknown", "123")

    # Tests for V2 data-classification methods

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_content_classification_level_uses_resource_specific_endpoint(self, mock_get):
        mock_get.return_value = {"id": "level-1"}

        result = self.confluence_v2.get_content_classification_level("whiteboard", "123", status="draft")

        self.assertEqual({"id": "level-1"}, result)
        mock_get.assert_called_once_with("api/v2/whiteboards/123/classification-level", params={"status": "draft"})

    @patch("atlassian.confluence.cloud.ConfluenceCloud.delete")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.put")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    def test_content_classification_level_lifecycle(self, mock_post, mock_put, mock_delete):
        self.confluence_v2.update_content_classification_level("page", "123", "level-1")
        self.confluence_v2.reset_content_classification_level("page", "123", status="draft")
        self.confluence_v2.delete_space_default_classification_level("456")

        mock_put.assert_called_once_with(
            "api/v2/pages/123/classification-level", data={"id": "level-1", "status": "current"}
        )
        mock_post.assert_called_once_with("api/v2/pages/123/classification-level/reset", data={"status": "draft"})
        mock_delete.assert_called_once_with("api/v2/spaces/456/classification-level/default")

    def test_content_classification_level_rejects_invalid_values(self):
        with self.assertRaisesRegex(ValueError, "content_type"):
            self.confluence_v2.get_content_classification_level("folder", "123")
        with self.assertRaisesRegex(ValueError, "status must be"):
            self.confluence_v2.update_content_classification_level("page", "123", "level-1", status="archived")

    # Tests for Whiteboard methods

    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    def test_create_whiteboard(self, mock_post):
        """Test creating a whiteboard"""
        space_id = "123456"
        title = "Test Whiteboard"
        template_key = "timeline"
        locale = "en-US"
        parent_id = "789012"

        expected_data = {
            "spaceId": space_id,
            "title": title,
            "templateKey": template_key,
            "locale": locale,
            "parentId": parent_id,
        }

        mock_post.return_value = {"id": "987654", "title": title}

        result = self.confluence_v2.create_whiteboard(
            space_id=space_id, title=title, parent_id=parent_id, template_key=template_key, locale=locale
        )

        mock_post.assert_called_with("api/v2/whiteboards", data=expected_data)

        self.assertEqual(result["id"], "987654")
        self.assertEqual(result["title"], title)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    def test_create_private_whiteboard(self, mock_post):
        """The documented ``private`` option is sent as a query parameter."""
        mock_post.return_value = {"id": "987654"}

        self.confluence_v2.create_whiteboard(space_id="123456", private=True)

        mock_post.assert_called_once_with("api/v2/whiteboards", data={"spaceId": "123456"}, params={"private": True})

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_get_whiteboard_by_id(self, mock_get):
        """Test retrieving a whiteboard by ID"""
        whiteboard_id = "123456"
        mock_response = {"id": whiteboard_id, "title": "Test Whiteboard"}
        mock_get.return_value = mock_response

        result = self.confluence_v2.get_whiteboard_by_id(whiteboard_id)

        mock_get.assert_called_with("api/v2/whiteboards/123456")

        self.assertEqual(result, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_get_whiteboard_with_expansions(self, mock_get):
        """Whiteboard expansions use the hyphenated V2 query parameters."""
        mock_get.return_value = {"id": "123456"}

        result = self.confluence_v2.get_whiteboard(
            "123456", include_collaborators=True, include_direct_children=False, include_properties=True
        )

        mock_get.assert_called_once_with(
            "api/v2/whiteboards/123456",
            params={
                "include-collaborators": True,
                "include-direct-children": False,
                "include-properties": True,
            },
        )
        self.assertEqual(result["id"], "123456")

    @patch("atlassian.confluence.cloud.ConfluenceCloud.delete")
    def test_delete_whiteboard(self, mock_delete):
        """Test deleting a whiteboard"""
        whiteboard_id = "123456"
        mock_delete.return_value = {"status": "success"}

        result = self.confluence_v2.delete_whiteboard(whiteboard_id)

        mock_delete.assert_called_with("api/v2/whiteboards/123456")

        self.assertEqual(result["status"], "success")

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    def test_get_whiteboard_children(self, mock_get_paged):
        """Test retrieving whiteboard children"""
        whiteboard_id = "123456"
        cursor = "next-page"
        limit = 25

        mock_get_paged.return_value = [{"id": "child1", "title": "Child 1"}, {"id": "child2", "title": "Child 2"}]

        result = self.confluence_v2.get_whiteboard_children(whiteboard_id=whiteboard_id, cursor=cursor, limit=limit)

        mock_get_paged.assert_called_with(
            "api/v2/whiteboards/123456/direct-children", params={"cursor": cursor, "limit": limit}
        )

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["id"], "child1")
        self.assertEqual(result[1]["id"], "child2")

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_get_whiteboard_ancestors(self, mock_get):
        """Test retrieving whiteboard ancestors"""
        whiteboard_id = "123456"
        mock_response = {"results": [{"id": "parent1", "type": "whiteboard"}, {"id": "parent2", "type": "space"}]}
        mock_get.return_value = mock_response

        result = self.confluence_v2.get_whiteboard_ancestors(whiteboard_id)

        mock_get.assert_called_with("api/v2/whiteboards/123456/ancestors")

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["id"], "parent1")
        self.assertEqual(result[1]["id"], "parent2")

    # Tests for Custom Content methods

    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    def test_create_custom_content(self, mock_post):
        """Test creating custom content"""
        space_id = "123456"
        content_type = "my.custom.type"
        title = "Test Custom Content"
        body = "<p>Test body</p>"
        page_id = "789012"

        expected_data = {
            "type": content_type,
            "title": title,
            "body": {"storage": {"representation": "storage", "value": body}},
            "status": "current",
            "spaceId": space_id,
            "pageId": page_id,
        }

        mock_post.return_value = {"id": "987654", "title": title}

        result = self.confluence_v2.create_custom_content(
            type=content_type, title=title, body=body, space_id=space_id, page_id=page_id
        )

        mock_post.assert_called_with("api/v2/custom-content", data=expected_data)

        self.assertEqual(result["id"], "987654")
        self.assertEqual(result["title"], title)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_get_custom_content_by_id(self, mock_get):
        """Test retrieving custom content by ID"""
        custom_content_id = "123456"
        body_format = "storage"
        mock_response = {"id": custom_content_id, "title": "Test Custom Content"}
        mock_get.return_value = mock_response

        result = self.confluence_v2.get_custom_content_by_id(
            custom_content_id=custom_content_id, body_format=body_format
        )

        mock_get.assert_called_with("api/v2/custom-content/123456", params={"body-format": body_format})

        self.assertEqual(result, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    def test_get_custom_content(self, mock_get_paged):
        """Test retrieving custom content with filters"""
        content_type = "my.custom.type"
        space_id = "123456"
        page_id = "789012"
        status = "current"
        sort = "-created-date"
        limit = 25

        expected_params = {
            "type": content_type,
            "space-id": space_id,
            "page-id": page_id,
            "status": status,
            "sort": sort,
            "limit": limit,
        }

        mock_get_paged.return_value = [
            {"id": "content1", "title": "Content 1"},
            {"id": "content2", "title": "Content 2"},
        ]

        result = self.confluence_v2.get_custom_content(
            type=content_type, space_id=space_id, page_id=page_id, status=status, sort=sort, limit=limit
        )

        mock_get_paged.assert_called_with("api/v2/custom-content", params=expected_params)

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["id"], "content1")
        self.assertEqual(result[1]["id"], "content2")

    @patch("atlassian.confluence.cloud.ConfluenceCloud.put")
    def test_update_custom_content(self, mock_put):
        """Test updating custom content"""
        custom_content_id = "123456"
        content_type = "my.custom.type"
        title = "Updated Title"
        body = "<p>Updated body</p>"
        space_id = "789012"
        version_number = 2
        version_message = "Update via test"

        expected_data = {
            "id": custom_content_id,
            "type": content_type,
            "title": title,
            "body": {"storage": {"representation": "storage", "value": body}},
            "status": "current",
            "version": {"number": version_number, "message": version_message},
            "spaceId": space_id,
        }

        mock_put.return_value = {"id": custom_content_id, "title": title, "version": {"number": version_number}}

        result = self.confluence_v2.update_custom_content(
            custom_content_id=custom_content_id,
            type=content_type,
            title=title,
            body=body,
            status="current",
            version_number=version_number,
            space_id=space_id,
            version_message=version_message,
        )

        mock_put.assert_called_with(f"api/v2/custom-content/{custom_content_id}", data=expected_data)

        self.assertEqual(result["id"], custom_content_id)
        self.assertEqual(result["title"], title)
        self.assertEqual(result["version"]["number"], version_number)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.delete")
    def test_delete_custom_content(self, mock_delete):
        """Test deleting custom content"""
        custom_content_id = "123456"
        mock_delete.return_value = {"status": "success"}

        result = self.confluence_v2.delete_custom_content(custom_content_id)

        mock_delete.assert_called_with(f"api/v2/custom-content/{custom_content_id}")

        self.assertEqual(result["status"], "success")

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    def test_get_custom_content_children(self, mock_get_paged):
        """Test retrieving custom content children"""
        custom_content_id = "123456"
        cursor = "next-page"
        limit = 25

        mock_get_paged.return_value = [{"id": "child1", "title": "Child 1"}, {"id": "child2", "title": "Child 2"}]

        result = self.confluence_v2.get_custom_content_children(
            custom_content_id=custom_content_id, cursor=cursor, limit=limit
        )

        mock_get_paged.assert_called_with(
            f"api/v2/custom-content/{custom_content_id}/children", params={"cursor": cursor, "limit": limit}
        )

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["id"], "child1")
        self.assertEqual(result[1]["id"], "child2")

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_get_custom_content_ancestors(self, mock_get):
        """Test retrieving custom content ancestors"""
        custom_content_id = "123456"
        mock_response = {"results": [{"id": "parent1", "type": "page"}, {"id": "parent2", "type": "space"}]}
        mock_get.return_value = mock_response

        result = self.confluence_v2.get_custom_content_ancestors(custom_content_id)

        mock_get.assert_called_with(f"api/v2/custom-content/{custom_content_id}/ancestors")

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["id"], "parent1")
        self.assertEqual(result[1]["id"], "parent2")

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    def test_get_custom_content_labels(self, mock_get_paged):
        """Test retrieving custom content labels"""
        custom_content_id = "123456"
        prefix = "global"
        sort = "name"
        limit = 25

        mock_get_paged.return_value = [
            {"id": "label1", "name": "test", "prefix": "global"},
            {"id": "label2", "name": "documentation"},
        ]

        result = self.confluence_v2.get_custom_content_labels(
            custom_content_id=custom_content_id, prefix=prefix, sort=sort, limit=limit
        )

        mock_get_paged.assert_called_with(
            f"api/v2/custom-content/{custom_content_id}/labels", params={"prefix": prefix, "sort": sort, "limit": limit}
        )

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["name"], "test")
        self.assertEqual(result[1]["name"], "documentation")

    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    def test_add_custom_content_label(self, mock_post):
        """Test adding a label to custom content"""
        custom_content_id = "123456"
        label = "test-label"
        prefix = "global"

        expected_data = {"name": label, "prefix": prefix}

        mock_post.return_value = {"id": "label1", "name": label, "prefix": prefix}

        result = self.confluence_v2.add_custom_content_label(
            custom_content_id=custom_content_id, label=label, prefix=prefix
        )

        mock_post.assert_called_with(f"api/v2/custom-content/{custom_content_id}/labels", data=expected_data)

        self.assertEqual(result["name"], label)
        self.assertEqual(result["prefix"], prefix)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.delete")
    def test_delete_custom_content_label(self, mock_delete):
        """Test deleting a label from custom content"""
        custom_content_id = "123456"
        label = "test-label"
        prefix = "global"

        self.confluence_v2.delete_custom_content_label(custom_content_id=custom_content_id, label=label, prefix=prefix)

        mock_delete.assert_called_with(
            f"api/v2/custom-content/{custom_content_id}/labels", params={"name": label, "prefix": prefix}
        )

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    def test_get_custom_content_properties(self, mock_get_paged):
        """Test retrieving custom content properties"""
        custom_content_id = "123456"
        sort = "key"
        limit = 25

        mock_get_paged.return_value = [
            {"id": "prop1", "key": "test-prop", "value": {"test": "value"}},
            {"id": "prop2", "key": "another-prop", "value": 123},
        ]

        result = self.confluence_v2.get_custom_content_properties(
            custom_content_id=custom_content_id, sort=sort, limit=limit
        )

        mock_get_paged.assert_called_with(
            f"api/v2/custom-content/{custom_content_id}/properties", params={"sort": sort, "limit": limit}
        )

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["key"], "test-prop")
        self.assertEqual(result[1]["key"], "another-prop")

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_get_custom_content_property_by_key(self, mock_get):
        """Test retrieving a specific custom content property"""
        custom_content_id = "123456"
        property_key = "test-prop"

        mock_response = {"id": "prop1", "key": property_key, "value": {"test": "value"}, "version": {"number": 1}}
        mock_get.return_value = {"results": [mock_response]}

        result = self.confluence_v2.get_custom_content_property_by_key(
            custom_content_id=custom_content_id, property_key=property_key
        )

        mock_get.assert_called_once_with(
            f"api/v2/custom-content/{custom_content_id}/properties", params={"key": property_key}
        )

        self.assertEqual(result, mock_response)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.post")
    def test_create_custom_content_property(self, mock_post):
        """Test creating a custom content property"""
        custom_content_id = "123456"
        property_key = "test-prop"
        property_value = {"test": "value"}

        expected_data = {"key": property_key, "value": property_value}

        mock_post.return_value = {"id": "prop1", "key": property_key, "value": property_value}

        result = self.confluence_v2.create_custom_content_property(
            custom_content_id=custom_content_id, key=property_key, value=property_value
        )

        mock_post.assert_called_with(f"api/v2/custom-content/{custom_content_id}/properties", data=expected_data)

        self.assertEqual(result["key"], property_key)
        self.assertEqual(result["value"], property_value)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.put")
    def test_update_custom_content_property(self, mock_put, mock_get):
        """Test updating a custom content property"""
        custom_content_id = "123456"
        property_key = "test-prop"
        property_value = {"test": "updated"}
        version_number = 2
        version_message = "Update via test"
        mock_get.return_value = {"results": [{"id": "987", "key": property_key}]}

        expected_data = {
            "key": property_key,
            "value": property_value,
            "version": {"number": version_number, "message": version_message},
        }

        mock_put.return_value = {
            "id": "987",
            "key": property_key,
            "value": property_value,
            "version": {"number": version_number},
        }

        result = self.confluence_v2.update_custom_content_property(
            custom_content_id=custom_content_id,
            key=property_key,
            value=property_value,
            version_number=version_number,
            version_message=version_message,
        )

        mock_put.assert_called_once_with(
            f"api/v2/custom-content/{custom_content_id}/properties/987", data=expected_data
        )

        self.assertEqual(result["key"], property_key)
        self.assertEqual(result["value"], property_value)
        self.assertEqual(result["version"]["number"], version_number)

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    @patch("atlassian.confluence.cloud.ConfluenceCloud.delete")
    def test_delete_custom_content_property(self, mock_delete, mock_get):
        mock_get.return_value = {"results": [{"id": "87", "key": "42"}]}

        self.assertTrue(self.confluence_v2.delete_custom_content_property("123", "42"))

        mock_delete.assert_called_once_with("api/v2/custom-content/123/properties/87")

    @patch("atlassian.confluence.cloud.ConfluenceCloud.delete")
    def test_delete_comment(self, mock_delete):
        """Test deleting a comment"""
        comment_id = "12345"

        mock_delete.return_value = None

        result = self.confluence_v2.delete_comment(comment_id)
        mock_delete.assert_called_with("api/v2/footer-comments/12345")
        self.assertTrue(result)

    @patch("atlassian.confluence.cloud.ConfluenceCloud._get_paged")
    def test_get_tasks_follows_all_pages_and_passes_filters(self, mock_get_paged):
        mock_get_paged.return_value = [{"id": "1"}, {"id": "2"}]

        result = self.confluence_v2.get_tasks(
            status="incomplete",
            page_ids=[10, 11],
            assigned_to=["account-1"],
            due_at_from=1_700_000_000_000,
            limit=50,
        )

        self.assertEqual(result, [{"id": "1"}, {"id": "2"}])
        mock_get_paged.assert_called_once_with(
            "api/v2/tasks",
            params={
                "status": "incomplete",
                "page-id": [10, 11],
                "assigned-to": ["account-1"],
                "due-at-from": 1_700_000_000_000,
                "limit": 50,
            },
        )

    @patch("atlassian.confluence.cloud.ConfluenceCloud.get")
    def test_get_task(self, mock_get):
        mock_get.return_value = {"id": "10", "status": "incomplete"}

        result = self.confluence_v2.get_task(10, body_format="storage")

        self.assertEqual(result["id"], "10")
        mock_get.assert_called_once_with("api/v2/tasks/10", params={"body-format": "storage"})

    @patch("atlassian.confluence.cloud.ConfluenceCloud.put")
    def test_update_task_updates_status_only(self, mock_put):
        mock_put.return_value = {"id": "10", "status": "complete"}

        result = self.confluence_v2.update_task(10, "complete")

        self.assertEqual(result["status"], "complete")
        mock_put.assert_called_once_with("api/v2/tasks/10", data={"status": "complete"}, params=None)

    def test_task_validation(self):
        with self.assertRaises(ValueError):
            self.confluence_v2.get_tasks(limit=251)
        with self.assertRaises(ValueError):
            self.confluence_v2.update_task(10, "open")


if __name__ == "__main__":
    unittest.main()
