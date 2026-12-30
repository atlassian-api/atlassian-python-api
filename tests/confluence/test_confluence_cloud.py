# coding=utf-8
"""
Test cases for Confluence Cloud API client.
"""

import io
import logging
from unittest.mock import patch

import pytest
from requests import HTTPError, Request, Response

from atlassian.confluence import Confluence, ConfluenceCloud
from atlassian.confluence.cloud import Cloud
from atlassian.confluence.cloud.cloud import ConfluenceCloud as ConfluenceCloudV2
from atlassian.errors import ApiError, ApiNotFoundError, ApiPermissionError, ApiValueError


def _json_response(content, status=200):
    response = Response()
    response.status_code = status
    response._content = content
    return response


def _upload_requests(client, *responses):
    """Prepare multipart bodies while files opened by attach_file are still open."""
    replies = iter(responses)

    def request(method, url, headers, data, files, **kwargs):
        response = next(replies)
        response.request = Request(method, url, headers=headers, data=data, files=files).prepare()
        return response

    return patch.object(client.session, "request", side_effect=request)


@pytest.fixture
def confluence_cloud():
    """Fixture for ConfluenceCloud client."""
    return ConfluenceCloud(url="https://test.atlassian.net", token="test-token", cloud=True)


class TestConfluenceCloud:
    """Test cases for ConfluenceCloud client."""

    def test_init_defaults(self):
        """Test ConfluenceCloud client initialization with default values."""
        confluence = ConfluenceCloud(url="https://test.atlassian.net", token="test-token")
        assert confluence.api_version == "2"
        assert confluence.api_root == "wiki/api/v2"
        assert confluence.cloud is True

    @patch.object(ConfluenceCloudV2, "get_page_by_id")
    @patch.object(ConfluenceCloudV2, "put")
    def test_update_page_does_not_log_and_swallow_api_errors(self, mock_put, mock_get_page, caplog):
        confluence_cloud = ConfluenceCloudV2("https://test.atlassian.net", token="test-token")
        mock_get_page.return_value = {"version": {"number": 3}}
        error = RuntimeError("update failed")
        mock_put.side_effect = error

        with caplog.at_level(logging.ERROR, logger="atlassian.confluence.cloud.cloud"):
            with pytest.raises(RuntimeError, match="update failed"):
                confluence_cloud.update_page("123", title="Updated")

        assert not caplog.records

    def test_init_custom_values(self):
        """Test ConfluenceCloud client initialization with custom values."""
        confluence = ConfluenceCloud(
            url="https://test.atlassian.net", token="test-token", api_version="1", api_root="custom/api/root"
        )
        # The class should respect custom values when provided
        assert confluence.api_version == "1"
        assert confluence.api_root == "custom/api/root"

    def test_legacy_cloud_api_version_is_normalized(self):
        with pytest.warns(DeprecationWarning):
            confluence = ConfluenceCloud(url="https://test.atlassian.net", api_version="cloud")

        assert confluence.api_version == "2"

    @patch.object(ConfluenceCloud, "_get_paged")
    def test_iter_cql_follows_all_result_pages(self, mock_get_paged, confluence_cloud):
        mock_get_paged.return_value = iter([{"id": "1"}, {"id": "2"}])

        assert list(confluence_cloud.iter_cql("type=page", limit=250)) == [{"id": "1"}, {"id": "2"}]
        mock_get_paged.assert_called_once_with("rest/api/content/search", params={"cql": "type=page", "limit": 250})

    @patch.object(ConfluenceCloud, "get")
    def test_cql_passes_the_nested_content_storage_expansion(self, mock_get, confluence_cloud):
        confluence_cloud.cql("type=page", limit=25, expand="content.body.storage")

        mock_get.assert_called_once_with(
            "rest/api/content/search",
            params={"cql": "type=page", "limit": 25, "expand": "content.body.storage"},
        )

    @patch.object(ConfluenceCloud, "iter_cql")
    def test_cql_all_materializes_iter_cql_results(self, mock_iter_cql, confluence_cloud):
        mock_iter_cql.return_value = iter([{"id": "1"}, {"id": "2"}])

        assert confluence_cloud.cql_all("type=page") == [{"id": "1"}, {"id": "2"}]
        mock_iter_cql.assert_called_once_with("type=page")

    @patch.object(ConfluenceCloud, "_get_paged")
    def test_get_all_page_versions_follows_paginated_history(self, mock_get_paged, confluence_cloud):
        mock_get_paged.return_value = iter([{"number": 2}, {"number": 1}])

        assert confluence_cloud.get_all_page_versions("123", expand="storage", limit=50) == [
            {"number": 2},
            {"number": 1},
        ]
        mock_get_paged.assert_called_once_with(
            "rest/api/content/123/version",
            params={"limit": 50, "expand": "storage"},
        )

    @patch.object(ConfluenceCloud, "delete")
    def test_remove_content_history_uses_cloud_v1_content_endpoint(self, mock_delete, confluence_cloud):
        confluence_cloud.remove_content_history("123", 1)

        mock_delete.assert_called_once_with(
            "https://test.atlassian.net/wiki/rest/api/content/123/version/1", absolute=True
        )

    @patch.object(ConfluenceCloud, "put")
    def test_update_template_uses_v1_endpoint_and_object_payload(self, mock_put, confluence_cloud):
        body = {"storage": {"value": "<p>Template</p>", "representation": "storage"}}

        confluence_cloud.create_or_update_template("Template", body, template_id="template-1")

        mock_put.assert_called_once_with(
            "https://test.atlassian.net/wiki/rest/api/template",
            data={"name": "Template", "templateType": "page", "body": body, "templateId": "template-1"},
            absolute=True,
        )

    @patch.object(ConfluenceCloud, "get")
    def test_get_content_template_uses_cloud_v1_endpoint(self, mock_get, confluence_cloud):
        confluence_cloud.get_content_template("template-1")

        mock_get.assert_called_once_with("https://test.atlassian.net/wiki/rest/api/template/template-1", absolute=True)

    @patch.object(Cloud, "session")
    @patch.object(ConfluenceCloud, "get")
    def test_export_page_uses_v2_pdf_export_task_endpoint(self, mock_get, mock_session, confluence_cloud):
        mock_get.side_effect = [
            b'<meta name="ajs-taskId" content="task-123">',
            {"state": "SUCCEEDED", "progress": 100, "result": "https://downloads.example.test/page.pdf"},
        ]
        mock_session.get.return_value.content = b"%PDF-1.7"

        result = confluence_cloud.export_page("456")

        assert result == b"%PDF-1.7"
        assert (
            mock_get.call_args_list[1].args[0]
            == "https://test.atlassian.net/wiki/api/v2/pdfexporttask/progress/task-123"
        )
        assert mock_get.call_args_list[1].kwargs["absolute"] is True
        mock_session.get.assert_called_once()
        assert mock_session.get.call_args.args[0] == "https://downloads.example.test/page.pdf"

    @patch.object(Cloud, "session")
    @patch.object(ConfluenceCloud, "get_pdf_download_url_for_confluence_cloud")
    def test_export_page_rejects_html_response(self, mock_download_url, mock_session, confluence_cloud):
        mock_download_url.return_value = "https://downloads.example.test/page.pdf"
        mock_session.get.return_value.content = b"<!doctype html><html>Sign in</html>"
        mock_session.get.return_value.raise_for_status = lambda: None

        with pytest.raises(ApiError, match="non-PDF content"):
            confluence_cloud.export_page("456")

    # Content Management Tests
    @patch.object(ConfluenceCloud, "get")
    def test_get_content(self, mock_get, confluence_cloud):
        """Test get_content method."""
        mock_get.return_value = {"id": "123", "title": "Test Page", "type": "page"}
        result = confluence_cloud.get_content("123")
        mock_get.assert_called_once_with("rest/api/content/123", **{})
        assert result == {"id": "123", "title": "Test Page", "type": "page"}

    @patch.object(ConfluenceCloud, "get")
    def test_get_content_by_type(self, mock_get, confluence_cloud):
        """Test get_content_by_type method."""
        mock_get.return_value = {"results": [{"id": "123", "title": "Test Page"}]}
        result = confluence_cloud.get_content_by_type("page")
        mock_get.assert_called_once_with("rest/api/content", params={"type": "page", **{}})
        assert result == {"results": [{"id": "123", "title": "Test Page"}]}

    @patch.object(ConfluenceCloud, "get")
    def test_get_all_pages_from_space(self, mock_get, confluence_cloud):
        """Test get_all_pages_from_space method."""
        mock_get.return_value = {"results": [{"id": "123", "title": "Page in Space"}]}
        result = confluence_cloud.get_all_pages_from_space("TEST")
        assert list(result) == [{"id": "123", "title": "Page in Space"}]
        mock_get.assert_called_once_with(
            "rest/api/content",
            params={"spaceKey": "TEST", "type": "page", **{}},
            trailing=None,
            data=None,
            flags=None,
            absolute=False,
        )

    @patch.object(ConfluenceCloud, "get")
    def test_get_all_pages_from_space_content_type_and_none_params(self, mock_get, confluence_cloud):
        """content_type selects the type, and parameters set to None are not sent (#1708)."""
        mock_get.return_value = {"results": [{"id": "123", "title": "Blog Post"}]}
        result = confluence_cloud.get_all_pages_from_space(
            "TEST", start=0, limit=50, status=None, expand="version", content_type="blogpost"
        )
        assert list(result) == [{"id": "123", "title": "Blog Post"}]
        mock_get.assert_called_once_with(
            "rest/api/content",
            params={"spaceKey": "TEST", "type": "blogpost", "start": 0, "limit": 50, "expand": "version"},
            trailing=None,
            data=None,
            flags=None,
            absolute=False,
        )

    @patch.object(ConfluenceCloud, "get")
    def test_get_all_pages_from_space_pagination(self, mock_get, confluence_cloud):
        """Test get_all_pages_from_space paginates correctly."""
        mock_get.side_effect = [
            {
                "results": [{"id": "1", "title": "Page 1"}],
                "_links": {"next": "https://test.atlassian.net/wiki/api/v2/content?cursor=1"},
            },
            {
                "results": [{"id": "2", "title": "Page 2"}],
            },
        ]
        result = list(confluence_cloud.get_all_pages_from_space("TEST"))
        assert result == [{"id": "1", "title": "Page 1"}, {"id": "2", "title": "Page 2"}]
        assert mock_get.call_count == 2

    @patch.object(ConfluenceCloud, "get")
    def test_page_exists_uses_v2_space_and_page_endpoints(self, mock_get, confluence_cloud):
        mock_get.side_effect = [{"results": [{"id": "42", "key": "TEST"}]}, {"results": [{"id": "123"}]}]

        assert confluence_cloud.page_exists("TEST", "Test Page") is True
        assert mock_get.call_args_list[0].args == ("api/v2/spaces",)
        assert mock_get.call_args_list[0].kwargs == {"params": {"keys": ["TEST"], "limit": 1}}
        assert mock_get.call_args_list[1].args == ("api/v2/pages",)
        assert mock_get.call_args_list[1].kwargs == {
            "params": {
                "space-id": "42",
                "title": "Test Page",
                "status": "current",
                "limit": 1,
            }
        }

    @patch.object(ConfluenceCloud, "get")
    def test_page_exists_uses_v2_blogpost_endpoint_for_blogpost_type(self, mock_get, confluence_cloud):
        mock_get.side_effect = [{"results": [{"id": "42", "key": "TEST"}]}, {"results": [{"id": "456"}]}]

        assert confluence_cloud.page_exists("TEST", "Release notes", type="blogpost") is True
        assert mock_get.call_args_list[1].args == ("api/v2/blogposts",)
        assert mock_get.call_args_list[1].kwargs == {
            "params": {
                "space-id": "42",
                "title": "Release notes",
                "status": "current",
                "limit": 1,
            }
        }

    @patch.object(ConfluenceCloud, "get")
    def test_page_exists_does_not_send_page_type_to_v2(self, mock_get, confluence_cloud):
        mock_get.side_effect = [{"results": [{"id": "42", "key": "TEST"}]}, {"results": []}]

        assert confluence_cloud.page_exists("TEST", "Test Page", type="page") is False
        assert mock_get.call_args_list[1].args == ("api/v2/pages",)
        assert "type" not in mock_get.call_args_list[1].kwargs["params"]

    @patch.object(ConfluenceCloud, "get")
    def test_page_exists_returns_false_for_unknown_space(self, mock_get, confluence_cloud):
        mock_get.return_value = {"results": []}

        assert confluence_cloud.page_exists("MISSING", "Test Page") is False
        mock_get.assert_called_once_with("api/v2/spaces", params={"keys": ["MISSING"], "limit": 1})

    @patch.object(ConfluenceCloud, "get")
    def test_get_page_id_uses_v2_space_and_page_endpoints(self, mock_get, confluence_cloud):
        mock_get.side_effect = [{"results": [{"id": "42", "key": "TEST"}]}, {"results": [{"id": "123"}]}]

        assert confluence_cloud.get_page_id("TEST", "Test Page") == "123"
        assert mock_get.call_args_list[0].args == ("api/v2/spaces",)
        assert mock_get.call_args_list[0].kwargs == {"params": {"keys": ["TEST"], "limit": 1}}
        assert mock_get.call_args_list[1].args == ("api/v2/pages",)
        assert mock_get.call_args_list[1].kwargs == {
            "params": {
                "space-id": "42",
                "title": "Test Page",
                "status": "current",
                "limit": 1,
            }
        }

    @patch.object(ConfluenceCloud, "get")
    def test_get_page_id_uses_v2_blogpost_endpoint_for_blogpost_type(self, mock_get, confluence_cloud):
        mock_get.side_effect = [{"results": [{"id": "42", "key": "TEST"}]}, {"results": [{"id": "456"}]}]

        assert confluence_cloud.get_page_id("TEST", "Release notes", type="blogpost") == "456"
        assert mock_get.call_args_list[1].args == ("api/v2/blogposts",)
        assert mock_get.call_args_list[1].kwargs["params"]["title"] == "Release notes"

    @patch.object(ConfluenceCloud, "get")
    def test_get_page_id_returns_none_when_not_found(self, mock_get, confluence_cloud):
        mock_get.side_effect = [{"results": [{"id": "42", "key": "TEST"}]}, {"results": []}]

        assert confluence_cloud.get_page_id("TEST", "Missing") is None

    @patch.object(ConfluenceCloud, "get")
    def test_get_page_id_returns_none_for_unknown_space(self, mock_get, confluence_cloud):
        mock_get.return_value = {"results": []}

        assert confluence_cloud.get_page_id("MISSING", "Test Page") is None
        mock_get.assert_called_once_with("api/v2/spaces", params={"keys": ["MISSING"], "limit": 1})

    @patch.object(ConfluenceCloud, "get")
    def test_get_page_id_through_confluence_factory(self, mock_get):
        mock_get.side_effect = [{"results": [{"id": "42", "key": "TEST"}]}, {"results": [{"id": "123"}]}]
        confluence = Confluence(url="https://test.atlassian.net", username="user", password="api-token")

        assert confluence.get_page_id("TEST", "Test Page") == "123"

    @patch.object(ConfluenceCloud, "get")
    def test_get_page_by_title_uses_v2_endpoints(self, mock_get, confluence_cloud):
        page = {"id": "123", "title": "Test Page"}
        mock_get.side_effect = [{"results": [{"id": "42", "key": "TEST"}]}, {"results": [page]}]

        assert confluence_cloud.get_page_by_title("TEST", "Test Page") == {"results": [page]}
        assert mock_get.call_args_list[0].args == ("api/v2/spaces",)
        assert mock_get.call_args_list[1].args == ("api/v2/pages",)
        assert mock_get.call_args_list[1].kwargs == {
            "params": {"space-id": "42", "title": "Test Page", "status": "current", "limit": 1}
        }

    @patch.object(ConfluenceCloud, "get")
    def test_get_page_by_title_with_body_format(self, mock_get, confluence_cloud):
        mock_get.side_effect = [{"results": [{"id": "42", "key": "TEST"}]}, {"results": [{"id": "123"}]}]

        confluence_cloud.get_page_by_title("TEST", "Test Page", body_format="storage")
        assert mock_get.call_args_list[1].kwargs["params"]["body-format"] == "storage"

    @patch.object(ConfluenceCloud, "get")
    def test_get_page_by_title_returns_empty_results_for_unknown_space(self, mock_get, confluence_cloud):
        mock_get.return_value = {"results": []}

        assert confluence_cloud.get_page_by_title("MISSING", "Test Page") == {"results": []}
        mock_get.assert_called_once_with("api/v2/spaces", params={"keys": ["MISSING"], "limit": 1})

    @patch.object(ConfluenceCloud, "get")
    def test_get_blog_post_by_title_returns_all_matches(self, mock_get, confluence_cloud):
        posts = [{"id": "1"}, {"id": "2"}]
        mock_get.side_effect = [{"results": [{"id": "42", "key": "TEST"}]}, {"results": posts}]

        assert confluence_cloud.get_blog_post_by_title("TEST", "Release notes") == {"results": posts}
        assert mock_get.call_args_list[1].args == ("api/v2/blogposts",)
        assert mock_get.call_args_list[1].kwargs == {
            "params": {"space-id": "42", "title": "Release notes", "status": "current", "limit": 25}
        }

    @patch.object(ConfluenceCloud, "get")
    def test_get_blog_post_by_title_with_body_format(self, mock_get, confluence_cloud):
        mock_get.side_effect = [{"results": [{"id": "42", "key": "TEST"}]}, {"results": [{"id": "1"}]}]

        confluence_cloud.get_blog_post_by_title("TEST", "Release notes", body_format="storage")
        assert mock_get.call_args_list[1].kwargs["params"]["body-format"] == "storage"

    @pytest.mark.parametrize("posts, expected", [([{"id": "1"}], True), ([], False)])
    @patch.object(ConfluenceCloud, "get")
    def test_blog_post_exists_uses_v2_endpoint(self, mock_get, posts, expected, confluence_cloud):
        mock_get.side_effect = [{"results": [{"id": "42", "key": "TEST"}]}, {"results": posts}]

        assert confluence_cloud.blog_post_exists("TEST", "Release notes") is expected
        assert mock_get.call_args_list[1].args == ("api/v2/blogposts",)

    @patch.object(ConfluenceCloud, "get")
    def test_get_page_space(self, mock_get, confluence_cloud):
        mock_get.return_value = {"id": "123", "space": {"id": 42, "key": "TEST"}}

        assert confluence_cloud.get_page_space("123") == "TEST"
        mock_get.assert_called_once_with("rest/api/content/123", params={"expand": "space"})

    @patch.object(ConfluenceCloud, "get")
    def test_get_page_space_returns_none_without_space(self, mock_get, confluence_cloud):
        mock_get.return_value = {"id": "123"}

        assert confluence_cloud.get_page_space("123") is None

    def test_get_page_space_requests_wiki_content_endpoint(self, confluence_cloud):
        response = Response()
        response.status_code = 200
        response._content = b'{"id": "123", "space": {"key": "TEST"}}'

        with patch.object(confluence_cloud._session, "request", return_value=response) as mock_request:
            assert confluence_cloud.get_page_space("123") == "TEST"

        url = mock_request.call_args.kwargs["url"]
        assert url == "https://test.atlassian.net/wiki/rest/api/content/123?expand=space"

    @patch.object(ConfluenceCloud, "get")
    def test_get_page_space_through_confluence_factory(self, mock_get):
        mock_get.return_value = {"id": "123", "space": {"key": "TEST"}}
        confluence = Confluence(url="https://test.atlassian.net", username="user", password="api-token")

        assert confluence.get_page_space("123") == "TEST"

    @patch.object(ConfluenceCloud, "get")
    def test_get_all_blog_posts_from_space(self, mock_get, confluence_cloud):
        """Test get_all_blog_posts_from_space method."""
        mock_get.return_value = {"results": [{"id": "456", "title": "Blog Post"}]}
        result = confluence_cloud.get_all_blog_posts_from_space("TEST")
        assert list(result) == [{"id": "456", "title": "Blog Post"}]
        mock_get.assert_called_once_with(
            "rest/api/content",
            params={"spaceKey": "TEST", "type": "blogpost", **{}},
            trailing=None,
            data=None,
            flags=None,
            absolute=False,
        )

    @patch.object(ConfluenceCloud, "post")
    def test_create_content(self, mock_post, confluence_cloud):
        """Test create_content method."""
        content_data = {"title": "New Page", "type": "page", "spaceId": "TEST"}
        mock_post.return_value = {"id": "456", "title": "New Page", "type": "page"}
        result = confluence_cloud.create_content(content_data)
        mock_post.assert_called_once_with("rest/api/content", data=content_data, **{})
        assert result == {"id": "456", "title": "New Page", "type": "page"}

    @patch.object(ConfluenceCloud, "put")
    def test_update_content(self, mock_put, confluence_cloud):
        """Test update_content method."""
        content_data = {"title": "Updated Page"}
        mock_put.return_value = {"id": "123", "title": "Updated Page"}
        result = confluence_cloud.update_content("123", content_data)
        mock_put.assert_called_once_with("rest/api/content/123", data=content_data, **{})
        assert result == {"id": "123", "title": "Updated Page"}

    @patch.object(ConfluenceCloud, "post")
    def test_create_page(self, mock_post, confluence_cloud):
        mock_post.return_value = {"id": "456", "title": "New Page"}

        result = confluence_cloud.create_page("TEST", "New Page", "<p>Hello</p>", parent_id="123")

        mock_post.assert_called_once_with(
            "rest/api/content",
            data={
                "type": "page",
                "title": "New Page",
                "status": "current",
                "space": {"key": "TEST"},
                "body": {"storage": {"value": "<p>Hello</p>", "representation": "storage"}},
                "metadata": {
                    "properties": {
                        "content-appearance-draft": {"value": "fixed-width"},
                        "content-appearance-published": {"value": "fixed-width"},
                    }
                },
                "ancestors": [{"type": "page", "id": "123"}],
            },
        )
        assert result == {"id": "456", "title": "New Page"}

    @patch.object(ConfluenceCloud, "put")
    @patch.object(ConfluenceCloud, "get")
    def test_update_page_through_confluence_with_cloud_url(self, mock_get, mock_put):
        confluence = Confluence(url="https://test.atlassian.net", username="user", password="token")
        mock_get.return_value = {
            "id": "123",
            "title": "Old Title",
            "version": {"number": 4},
            "body": {"storage": {"value": "<p>Old</p>"}},
        }
        mock_put.return_value = {"id": "123", "version": {"number": 5}}

        result = confluence.update_page("123", "New Title", "<p>New</p>", parent_id="9", version_comment="Sync")

        mock_get.assert_called_once_with("rest/api/content/123", params={"expand": "body.storage,version"})
        mock_put.assert_called_once_with(
            "rest/api/content/123",
            data={
                "id": "123",
                "type": "page",
                "title": "New Title",
                "version": {"number": 5, "minorEdit": False, "message": "Sync"},
                "metadata": {
                    "properties": {
                        "content-appearance-draft": {"value": "fixed-width"},
                        "content-appearance-published": {"value": "fixed-width"},
                    }
                },
                "body": {"storage": {"value": "<p>New</p>", "representation": "storage"}},
                "ancestors": [{"type": "page", "id": "9"}],
            },
            params={"status": "current"},
        )
        assert result == {"id": "123", "version": {"number": 5}}

    @patch.object(ConfluenceCloud, "put")
    @patch.object(ConfluenceCloud, "get")
    def test_update_page_skips_unchanged_content(self, mock_get, mock_put, confluence_cloud):
        page = {"id": "123", "title": "Title", "version": {"number": 4}, "body": {"storage": {"value": "<p>Same</p>"}}}
        mock_get.return_value = page

        assert confluence_cloud.update_page("123", "Title", "<p>Same</p>") == page
        mock_put.assert_not_called()

        confluence_cloud.update_page("123", "Title", "<p>Same</p>", always_update=True)
        assert mock_put.call_args.kwargs["data"]["version"]["number"] == 5

    @patch.object(ConfluenceCloud, "delete")
    def test_remove_page(self, mock_delete, confluence_cloud):
        response = Response()
        response.status_code = 204
        mock_delete.return_value = response

        assert confluence_cloud.remove_page("123") == 204
        mock_delete.assert_called_once_with("rest/api/content/123", params={}, advanced_mode=True)

    @patch.object(ConfluenceCloud, "delete")
    def test_remove_page_passes_status(self, mock_delete, confluence_cloud):
        mock_delete.return_value = Response()
        mock_delete.return_value.status_code = 204

        confluence_cloud.remove_page("123", status="trashed")

        mock_delete.assert_called_once_with("rest/api/content/123", params={"status": "trashed"}, advanced_mode=True)

    @patch.object(ConfluenceCloud, "delete")
    @patch.object(ConfluenceCloud, "get_page_child_by_type")
    def test_remove_page_recursive_removes_children_first(self, mock_get_children, mock_delete, confluence_cloud):
        mock_get_children.side_effect = [iter([{"id": "first"}, {"id": "second"}]), iter(()), iter(())]
        mock_delete.return_value = Response()
        mock_delete.return_value.status_code = 204

        confluence_cloud.remove_page("root", recursive=True)

        assert [call.args[0] for call in mock_delete.call_args_list] == [
            "rest/api/content/first",
            "rest/api/content/second",
            "rest/api/content/root",
        ]

    @patch.object(ConfluenceCloud, "delete")
    def test_remove_page_403_raises_permission_error(self, mock_delete, confluence_cloud):
        response = Response()
        response.status_code = 403
        mock_delete.side_effect = HTTPError(response=response)

        with pytest.raises(ApiPermissionError, match="does not have permission to trash or purge"):
            confluence_cloud.remove_page("123")

    @pytest.mark.parametrize("status, error", [(403, ApiPermissionError), (404, ApiError), (500, HTTPError)])
    def test_remove_page_raises_http_errors(self, confluence_cloud, status, error):
        with patch.object(confluence_cloud.session, "request", return_value=_json_response(b"", status)):
            with pytest.raises(error):
                confluence_cloud.remove_page("123")

    @patch.object(ConfluenceCloud, "delete")
    def test_remove_page_through_confluence_with_cloud_url(self, mock_delete):
        response = Response()
        response.status_code = 204
        mock_delete.return_value = response
        confluence = Confluence(url="https://test.atlassian.net", username="user", password="token")

        assert confluence.remove_page("123") == 204
        mock_delete.assert_called_once_with("rest/api/content/123", params={}, advanced_mode=True)

    @patch.object(ConfluenceCloud, "delete")
    def test_remove_page_from_trash(self, mock_delete, confluence_cloud):
        response = Response()
        response.status_code = 204
        mock_delete.return_value = response

        assert confluence_cloud.remove_page_from_trash("123") == 204
        mock_delete.assert_called_once_with("rest/api/content/123", params={"status": "trashed"}, advanced_mode=True)

    @patch.object(ConfluenceCloud, "delete")
    def test_remove_page_as_draft(self, mock_delete, confluence_cloud):
        response = Response()
        response.status_code = 204
        mock_delete.return_value = response

        assert confluence_cloud.remove_page_as_draft("123") == 204
        mock_delete.assert_called_once_with("rest/api/content/123", params={"status": "draft"}, advanced_mode=True)

    @patch.object(ConfluenceCloud, "delete")
    def test_remove_page_from_trash_through_confluence_with_cloud_url(self, mock_delete):
        response = Response()
        response.status_code = 204
        mock_delete.return_value = response
        confluence = Confluence(url="https://test.atlassian.net", username="user", password="token")

        assert confluence.remove_page_from_trash("123") == 204
        assert confluence.remove_page_as_draft("456") == 204
        assert [(call.args[0], call.kwargs["params"]) for call in mock_delete.call_args_list] == [
            ("rest/api/content/123", {"status": "trashed"}),
            ("rest/api/content/456", {"status": "draft"}),
        ]

    @patch.object(ConfluenceCloud, "delete")
    def test_remove_content(self, mock_delete, confluence_cloud):
        mock_delete.return_value = None

        assert confluence_cloud.remove_content("123") is None
        mock_delete.assert_called_once_with("rest/api/content/123")

    @patch.object(ConfluenceCloud, "delete")
    def test_remove_content_404_raises_api_error(self, mock_delete, confluence_cloud):
        response = Response()
        response.status_code = 404
        mock_delete.side_effect = HTTPError(response=response)

        with pytest.raises(ApiError, match="There is no content with the given id"):
            confluence_cloud.remove_content("123")

    @patch.object(ConfluenceCloud, "delete")
    def test_remove_content_through_confluence_with_cloud_url(self, mock_delete):
        mock_delete.return_value = None
        confluence = Confluence(url="https://test.atlassian.net", username="user", password="token")

        assert confluence.remove_content("123") is None
        mock_delete.assert_called_once_with("rest/api/content/123")

    @patch.object(ConfluenceCloud, "delete")
    def test_delete_content(self, mock_delete, confluence_cloud):
        """Test delete_content method."""
        mock_delete.return_value = {"success": True}
        result = confluence_cloud.delete_content("123")
        mock_delete.assert_called_once_with("rest/api/content/123", **{})
        assert result == {"success": True}

    @patch.object(ConfluenceCloud, "get")
    def test_get_content_children(self, mock_get, confluence_cloud):
        """Test get_content_children method."""
        mock_get.return_value = {"results": [{"id": "789", "title": "Child Page"}]}
        result = confluence_cloud.get_content_children("123")
        mock_get.assert_called_once_with("rest/api/content/123/child", **{})
        assert result == {"results": [{"id": "789", "title": "Child Page"}]}

    @patch.object(ConfluenceCloud, "get")
    def test_get_content_descendants(self, mock_get, confluence_cloud):
        """Test get_content_descendants method."""
        mock_get.return_value = {"results": [{"id": "999", "title": "Descendant Page"}]}
        result = confluence_cloud.get_content_descendants("123")
        mock_get.assert_called_once_with("rest/api/content/123/descendant", **{})
        assert result == {"results": [{"id": "999", "title": "Descendant Page"}]}

    @pytest.mark.parametrize(
        "method, path",
        [
            ("get_content_children", "child"),
            ("get_content_descendants", "descendant"),
        ],
    )
    def test_get_content_children_and_descendants_request_wiki_content_endpoints(self, confluence_cloud, method, path):
        response = Response()
        response.status_code = 200
        response._content = b'{"page": {"results": [{"id": "789"}]}}'

        with patch.object(confluence_cloud._session, "request", return_value=response) as mock_request:
            assert getattr(confluence_cloud, method)("123") == {"page": {"results": [{"id": "789"}]}}

        url = mock_request.call_args.kwargs["url"]
        assert url == f"https://test.atlassian.net/wiki/rest/api/content/123/{path}"

    @patch.object(ConfluenceCloud, "get")
    def test_get_content_ancestors(self, mock_get, confluence_cloud):
        """Test get_content_ancestors method."""
        mock_get.return_value = {"id": "123", "ancestors": [{"id": "111", "title": "Ancestor Page"}]}
        result = confluence_cloud.get_content_ancestors("123")
        mock_get.assert_called_once_with("rest/api/content/123", params={"expand": "ancestors"})
        assert result == [{"id": "111", "title": "Ancestor Page"}]

    @patch.object(ConfluenceCloud, "get")
    def test_get_content_ancestors_keeps_extra_params(self, mock_get, confluence_cloud):
        mock_get.return_value = {"id": "123", "ancestors": []}

        assert confluence_cloud.get_content_ancestors("123", params={"status": "draft"}) == []
        mock_get.assert_called_once_with("rest/api/content/123", params={"status": "draft", "expand": "ancestors"})

    def test_get_content_ancestors_requests_wiki_content_endpoint(self, confluence_cloud):
        response = Response()
        response.status_code = 200
        response._content = b'{"id": "123", "ancestors": [{"id": "111"}, {"id": "112"}]}'

        with patch.object(confluence_cloud._session, "request", return_value=response) as mock_request:
            assert confluence_cloud.get_content_ancestors("123") == [{"id": "111"}, {"id": "112"}]

        url = mock_request.call_args.kwargs["url"]
        assert url == "https://test.atlassian.net/wiki/rest/api/content/123?expand=ancestors"

    # Space Management Tests
    @patch.object(ConfluenceCloud, "get")
    def test_get_spaces(self, mock_get, confluence_cloud):
        """get_spaces calls the v2 plural endpoint /wiki/api/v2/spaces."""
        mock_get.return_value = {"results": [{"id": "TEST", "name": "Test Space"}]}
        result = confluence_cloud.get_spaces()
        mock_get.assert_called_once_with("api/v2/spaces", **{})
        assert result == {"results": [{"id": "TEST", "name": "Test Space"}]}

    @patch.object(ConfluenceCloud, "get")
    def test_get_all_spaces_paginates(self, mock_get, confluence_cloud):
        """get_all_spaces yields every space across paginated v2 responses."""
        mock_get.side_effect = [
            {
                "results": [{"id": "1", "name": "A"}, {"id": "2", "name": "B"}],
                "_links": {"next": "/wiki/api/v2/spaces?cursor=NEXT"},
            },
            {"results": [{"id": "3", "name": "C"}], "_links": {}},
        ]
        result = list(confluence_cloud.get_all_spaces())
        assert result == [
            {"id": "1", "name": "A"},
            {"id": "2", "name": "B"},
            {"id": "3", "name": "C"},
        ]
        # Entry-point URL is the v2 plural path; pagination URL handling is
        # covered by existing _get_paged tests.
        assert mock_get.call_args_list[0].args[0] == "api/v2/spaces"

    @patch.object(ConfluenceCloud, "get_all_spaces")
    def test_get_space_names(self, mock_get_all_spaces, confluence_cloud):
        mock_get_all_spaces.return_value = iter([{"name": "Engineering"}, {"name": "Operations"}])

        assert confluence_cloud.get_space_names() == ["Engineering", "Operations"]

    @patch.object(ConfluenceCloud, "get")
    def test_get_space(self, mock_get, confluence_cloud):
        """get_space calls the v2 plural endpoint."""
        mock_get.return_value = {"id": "TEST", "name": "Test Space"}
        result = confluence_cloud.get_space("TEST")
        mock_get.assert_called_once_with("api/v2/spaces/TEST", **{})
        assert result == {"id": "TEST", "name": "Test Space"}

    @patch.object(ConfluenceCloud, "post")
    def test_create_space(self, mock_post, confluence_cloud):
        """create_space calls the v2 plural endpoint."""
        space_data = {"name": "New Space", "key": "NEW"}
        mock_post.return_value = {"id": "NEW", "name": "New Space", "key": "NEW"}
        result = confluence_cloud.create_space(space_data)
        mock_post.assert_called_once_with("api/v2/spaces", data=space_data, **{})
        assert result == {"id": "NEW", "name": "New Space", "key": "NEW"}

    @patch.object(ConfluenceCloud, "put")
    def test_update_space(self, mock_put, confluence_cloud):
        """update_space calls the v2 plural endpoint."""
        space_data = {"name": "Updated Space"}
        mock_put.return_value = {"id": "TEST", "name": "Updated Space"}
        result = confluence_cloud.update_space("TEST", space_data)
        mock_put.assert_called_once_with("api/v2/spaces/TEST", data=space_data, **{})
        assert result == {"id": "TEST", "name": "Updated Space"}

    @patch.object(ConfluenceCloud, "delete")
    def test_delete_space(self, mock_delete, confluence_cloud):
        """delete_space calls the v2 plural endpoint."""
        mock_delete.return_value = {"success": True}
        result = confluence_cloud.delete_space("TEST")
        mock_delete.assert_called_once_with("api/v2/spaces/TEST", **{})
        assert result == {"success": True}

    @patch.object(ConfluenceCloud, "get")
    def test_get_space_content(self, mock_get, confluence_cloud):
        """get_space_content calls the v2 plural endpoint."""
        mock_get.return_value = {"results": [{"id": "123", "title": "Page in Space"}]}
        result = confluence_cloud.get_space_content("TEST")
        mock_get.assert_called_once_with("api/v2/spaces/TEST/content", **{})
        assert result == {"results": [{"id": "123", "title": "Page in Space"}]}

    # User Management Tests
    @patch.object(ConfluenceCloud, "get")
    def test_get_users(self, mock_get, confluence_cloud):
        """Test get_users method."""
        mock_get.return_value = {"results": [{"id": "user1", "name": "Test User"}]}
        result = confluence_cloud.get_users()
        mock_get.assert_called_once_with("rest/api/user", **{})
        assert result == {"results": [{"id": "user1", "name": "Test User"}]}

    @patch.object(ConfluenceCloud, "get")
    def test_get_user(self, mock_get, confluence_cloud):
        """Test get_user method."""
        mock_get.return_value = {"accountId": "user1", "displayName": "Test User"}
        result = confluence_cloud.get_user("user1")
        mock_get.assert_called_once_with("rest/api/user", params={"accountId": "user1"})
        assert result == {"accountId": "user1", "displayName": "Test User"}

    @patch.object(ConfluenceCloud, "get")
    def test_get_user_keeps_extra_params(self, mock_get, confluence_cloud):
        mock_get.return_value = {"accountId": "user1"}

        assert confluence_cloud.get_user("user1", params={"expand": "personalSpace"}) == {"accountId": "user1"}
        mock_get.assert_called_once_with("rest/api/user", params={"expand": "personalSpace", "accountId": "user1"})

    def test_get_user_requests_wiki_user_endpoint(self, confluence_cloud):
        response = Response()
        response.status_code = 200
        response._content = b'{"accountId": "557058:f58131cb", "displayName": "Test User"}'

        with patch.object(confluence_cloud._session, "request", return_value=response) as mock_request:
            assert confluence_cloud.get_user("557058:f58131cb") == {
                "accountId": "557058:f58131cb",
                "displayName": "Test User",
            }

        url = mock_request.call_args.kwargs["url"]
        assert url == "https://test.atlassian.net/wiki/rest/api/user?accountId=557058%3Af58131cb"

    @patch.object(ConfluenceCloud, "get")
    def test_get_user_details_by_accountid(self, mock_get, confluence_cloud):
        mock_get.return_value = {"accountId": "user1", "displayName": "Test User"}

        assert confluence_cloud.get_user_details_by_accountid("user1") == {
            "accountId": "user1",
            "displayName": "Test User",
        }
        mock_get.assert_called_once_with("rest/api/user", params={"accountId": "user1"})

    def test_get_user_details_by_accountid_requests_wiki_user_endpoint(self, confluence_cloud):
        response = Response()
        response.status_code = 200
        response._content = b'{"accountId": "557058:f58131cb", "displayName": "Test User"}'

        with patch.object(confluence_cloud._session, "request", return_value=response) as mock_request:
            assert confluence_cloud.get_user_details_by_accountid("557058:f58131cb", expand="personalSpace") == {
                "accountId": "557058:f58131cb",
                "displayName": "Test User",
            }

        url = mock_request.call_args.kwargs["url"]
        assert url == "https://test.atlassian.net/wiki/rest/api/user?expand=personalSpace&accountId=557058%3Af58131cb"

    @pytest.mark.parametrize(
        "status_code, error, message",
        [
            (403, ApiPermissionError, "does not have permission to view users"),
            (404, ApiNotFoundError, "The user with the given account does not exist"),
        ],
    )
    @patch.object(ConfluenceCloud, "get")
    def test_get_user_details_by_accountid_errors(self, mock_get, status_code, error, message, confluence_cloud):
        response = Response()
        response.status_code = status_code
        mock_get.side_effect = HTTPError(response=response)

        with pytest.raises(error, match=message):
            confluence_cloud.get_user_details_by_accountid("user1")

    @patch.object(ConfluenceCloud, "get")
    def test_get_user_details_by_accountid_through_confluence_factory(self, mock_get):
        mock_get.return_value = {"accountId": "user1"}
        confluence = Confluence(url="https://test.atlassian.net", username="user", password="api-token")

        assert confluence.get_user_details_by_accountid("user1") == {"accountId": "user1"}
        mock_get.assert_called_once_with("rest/api/user", params={"accountId": "user1"})

    @patch.object(ConfluenceCloud, "get")
    def test_get_current_user(self, mock_get, confluence_cloud):
        """Test get_current_user method."""
        mock_get.return_value = {"id": "current", "name": "Current User"}
        result = confluence_cloud.get_current_user()
        mock_get.assert_called_once_with("rest/api/user/current", **{})
        assert result == {"id": "current", "name": "Current User"}

    # Group Management Tests
    @patch.object(ConfluenceCloud, "get")
    def test_get_groups(self, mock_get, confluence_cloud):
        """Test get_groups method."""
        mock_get.return_value = {"results": [{"id": "group1", "name": "Test Group"}]}
        result = confluence_cloud.get_groups()
        mock_get.assert_called_once_with(
            "https://test.atlassian.net/wiki/rest/api/group", params={"start": 0, "limit": 1000}, absolute=True
        )
        assert result == {"results": [{"id": "group1", "name": "Test Group"}]}

    @patch.object(ConfluenceCloud, "get")
    def test_get_group(self, mock_get, confluence_cloud):
        """Test get_group method."""
        mock_get.return_value = {"id": "group1", "name": "Test Group"}
        result = confluence_cloud.get_group("group1")
        mock_get.assert_called_once_with(
            "https://test.atlassian.net/wiki/rest/api/group/by-id", params={"id": "group1"}, absolute=True
        )
        assert result == {"id": "group1", "name": "Test Group"}

    @patch.object(ConfluenceCloud, "get")
    def test_get_group_members(self, mock_get, confluence_cloud):
        """Test get_group_members method."""
        mock_get.return_value = {"results": [{"id": "user1", "name": "Test User"}]}
        result = confluence_cloud.get_group_members("group1")
        mock_get.assert_called_once_with(
            "https://test.atlassian.net/wiki/rest/api/group/group1/membersByGroupId", params={}, absolute=True
        )
        assert result == {"results": [{"id": "user1", "name": "Test User"}]}

    @patch.object(ConfluenceCloud, "get_group_members")
    def test_get_all_members(self, mock_get_group_members, confluence_cloud):
        mock_get_group_members.side_effect = [
            {"results": [{"id": "user1"}, {"id": "user2"}]},
            {"results": []},
        ]

        assert confluence_cloud.get_all_members("group1") == [{"id": "user1"}, {"id": "user2"}]
        assert mock_get_group_members.call_args_list[0].args == ("group1",)

    # Label Management Tests
    @patch.object(ConfluenceCloud, "get")
    def test_get_labels(self, mock_get, confluence_cloud):
        """Test get_labels method."""
        mock_get.return_value = {"results": [{"id": "label1", "name": "Test Label"}]}
        result = confluence_cloud.get_labels()
        mock_get.assert_called_once_with("rest/api/label", **{})
        assert result == {"results": [{"id": "label1", "name": "Test Label"}]}

    @patch.object(ConfluenceCloud, "get")
    def test_get_content_labels(self, mock_get, confluence_cloud):
        """Test get_content_labels method."""
        mock_get.return_value = {"results": [{"id": "label1", "name": "Test Label"}]}
        result = confluence_cloud.get_content_labels("123")
        mock_get.assert_called_once_with("rest/api/content/123/label", **{})
        assert result == {"results": [{"id": "label1", "name": "Test Label"}]}

    @patch.object(ConfluenceCloud, "post")
    def test_add_content_labels(self, mock_post, confluence_cloud):
        """Test add_content_labels method."""
        label_data = {"name": "New Label"}
        mock_post.return_value = {"id": "label2", "name": "New Label"}
        result = confluence_cloud.add_content_labels("123", label_data)
        mock_post.assert_called_once_with("rest/api/content/123/label", data=label_data, **{})
        assert result == {"id": "label2", "name": "New Label"}

    @patch.object(ConfluenceCloud, "delete")
    def test_remove_content_label(self, mock_delete, confluence_cloud):
        """Test remove_content_label method."""
        mock_delete.return_value = {"success": True}
        result = confluence_cloud.remove_content_label("123", "label1")
        mock_delete.assert_called_once_with("rest/api/content/123/label/label1", **{})
        assert result == {"success": True}

    @patch.object(ConfluenceCloud, "post")
    def test_set_page_label(self, mock_post, confluence_cloud):
        mock_post.return_value = {"results": [{"prefix": "global", "name": "report"}]}

        assert confluence_cloud.set_page_label("123", "report") == {"results": [{"prefix": "global", "name": "report"}]}
        mock_post.assert_called_once_with(
            path="rest/api/content/123/label",
            data={"prefix": "global", "name": "report"},
        )

    def test_set_page_label_requests_wiki_label_endpoint(self, confluence_cloud):
        response = Response()
        response.status_code = 200
        response._content = b'{"results": [{"prefix": "global", "name": "report"}]}'

        with patch.object(confluence_cloud._session, "request", return_value=response) as mock_request:
            confluence_cloud.set_page_label("123", "report")

        assert mock_request.call_args.kwargs["method"] == "POST"
        assert mock_request.call_args.kwargs["url"] == "https://test.atlassian.net/wiki/rest/api/content/123/label"
        assert mock_request.call_args.kwargs["data"] == '{"prefix": "global", "name": "report"}'

    @patch.object(ConfluenceCloud, "post")
    def test_set_page_label_404_raises_api_error(self, mock_post, confluence_cloud):
        response = Response()
        response.status_code = 404
        mock_post.side_effect = HTTPError(response=response)

        with pytest.raises(ApiError, match="There is no content with the given id"):
            confluence_cloud.set_page_label("123", "report")

    @patch.object(ConfluenceCloud, "delete")
    def test_remove_page_label(self, mock_delete, confluence_cloud):
        mock_delete.return_value = None

        assert confluence_cloud.remove_page_label("123", "report") is None
        mock_delete.assert_called_once_with(path="rest/api/content/123/label", params={"name": "report"})

    def test_remove_page_label_requests_wiki_label_endpoint(self, confluence_cloud):
        response = Response()
        response.status_code = 204

        with patch.object(confluence_cloud._session, "request", return_value=response) as mock_request:
            confluence_cloud.remove_page_label("123", "team/report")

        assert mock_request.call_args.kwargs["method"] == "DELETE"
        assert (
            mock_request.call_args.kwargs["url"]
            == "https://test.atlassian.net/wiki/rest/api/content/123/label?name=team%2Freport"
        )

    @pytest.mark.parametrize(
        "status_code, error, message",
        [
            (403, ApiPermissionError, "no edit permission to the content"),
            (404, ApiError, "The content or label doesn't exist"),
        ],
    )
    @patch.object(ConfluenceCloud, "delete")
    def test_remove_page_label_errors(self, mock_delete, status_code, error, message, confluence_cloud):
        response = Response()
        response.status_code = status_code
        mock_delete.side_effect = HTTPError(response=response)

        with pytest.raises(error, match=message):
            confluence_cloud.remove_page_label("123", "report")

    @patch.object(ConfluenceCloud, "delete")
    @patch.object(ConfluenceCloud, "post")
    def test_page_labels_through_confluence_with_cloud_url(self, mock_post, mock_delete):
        confluence = Confluence(url="https://test.atlassian.net", username="user", password="api-token")

        confluence.set_page_label("123", "report")
        confluence.remove_page_label("123", "report")

        mock_post.assert_called_once_with(
            path="rest/api/content/123/label",
            data={"prefix": "global", "name": "report"},
        )
        mock_delete.assert_called_once_with(path="rest/api/content/123/label", params={"name": "report"})

    # Attachment Management Tests
    @pytest.mark.parametrize("client_class", [Confluence, ConfluenceCloudV2])
    def test_attach_file_sends_multipart_put(self, client_class, tmp_path):
        client = client_class(url="https://test.atlassian.net", cloud=True)
        filename = tmp_path / "diagram.png"
        filename.write_bytes(b"\x89PNG\x00\xff")
        response = _json_response(b'{"results":[{"id":"att1"}]}')

        with _upload_requests(client, response):
            result = client.attach_file(filename, page_id="123", comment="Schéma")

        assert result["results"][0]["id"] == "att1"
        request = response.request
        assert request.method == "PUT"
        assert request.url == "https://test.atlassian.net/wiki/rest/api/content/123/child/attachment"
        assert request.headers["X-Atlassian-Token"] == "nocheck"
        assert request.headers["Content-Type"].startswith("multipart/form-data; boundary=")
        assert b'name="file"; filename="diagram.png"' in request.body
        assert b"Content-Type: image/png\r\n\r\n\x89PNG\x00\xff" in request.body
        assert b'name="minorEdit"\r\n\r\ntrue' in request.body
        assert 'name="comment"\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nSchéma'.encode() in request.body

    @pytest.mark.parametrize("client_class", [ConfluenceCloud, ConfluenceCloudV2])
    def test_attach_content_resolves_page_and_preserves_caller_stream(self, client_class):
        client = client_class(url="https://test.atlassian.net/wiki")
        content = io.BytesIO(b"ready")
        responses = [
            _json_response(b'{"results":[{"id":"10","key":"TEAM"}]}'),
            _json_response(b'{"results":[{"id":"42","title":"News"}]}'),
            _json_response(b'{"results":[{"id":"att1"}]}'),
        ]
        with _upload_requests(client, *responses):
            client.attach_content(content, r"reports/daily\status.txt", "text/plain", title="News", space="TEAM")

        request = responses[-1].request
        assert request.url == "https://test.atlassian.net/wiki/rest/api/content/42/child/attachment"
        assert b'name="file"; filename="status.txt"' in request.body
        assert b"Content-Type: text/plain\r\n\r\nready" in request.body
        assert not content.closed

    def test_attach_content_does_not_upload_to_an_unresolved_page(self, confluence_cloud):
        responses = [_json_response(b'{"results":[{"id":"10"}]}'), _json_response(b'{"results":[]}')]
        with _upload_requests(confluence_cloud, *responses):
            with pytest.raises(ApiNotFoundError):
                confluence_cloud.attach_content(b"content", "report.txt", space="TEAM", title="Missing")
        assert [response.request.method for response in responses] == ["GET", "GET"]

    def test_attach_content_rejects_missing_filename_or_target(self, confluence_cloud):
        with pytest.raises(ApiValueError, match="filename"):
            confluence_cloud.attach_content(b"content", "reports/", page_id="123")
        with pytest.raises(ApiValueError, match="page_id"):
            confluence_cloud.attach_content(b"content", "report.txt", space="TEAM")

    @pytest.mark.parametrize("status", [403, 404])
    def test_attach_content_preserves_upload_error(self, confluence_cloud, status):
        response = _json_response(b'{"message":"Upload denied"}', status)
        with _upload_requests(confluence_cloud, response):
            with pytest.raises(ApiError) as error:
                confluence_cloud.attach_content(b"content", "report.txt", page_id="123")
        assert error.value.reason.response is response

    @patch.object(ConfluenceCloud, "get")
    def test_get_attachments(self, mock_get, confluence_cloud):
        """Test get_attachments method."""
        mock_get.return_value = {"results": [{"id": "att1", "title": "Test Attachment"}]}
        result = confluence_cloud.get_attachments("123")
        mock_get.assert_called_once_with("rest/api/content/123/child/attachment", **{})
        assert result == {"results": [{"id": "att1", "title": "Test Attachment"}]}

    @patch.object(ConfluenceCloud, "get")
    def test_get_attachment(self, mock_get, confluence_cloud):
        """Test get_attachment method."""
        mock_get.return_value = {"id": "att1", "title": "Test Attachment"}
        result = confluence_cloud.get_attachment("att1")
        mock_get.assert_called_once_with("rest/api/content/att1", **{})
        assert result == {"id": "att1", "title": "Test Attachment"}

    @patch.object(ConfluenceCloud, "post")
    def test_create_attachment(self, mock_post, confluence_cloud):
        """Test create_attachment method."""
        attachment_data = {"title": "New Attachment"}
        mock_post.return_value = {"id": "att2", "title": "New Attachment"}
        result = confluence_cloud.create_attachment("123", attachment_data)
        mock_post.assert_called_once_with("rest/api/content/123/child/attachment", data=attachment_data, **{})
        assert result == {"id": "att2", "title": "New Attachment"}

    @patch.object(ConfluenceCloud, "put")
    def test_update_attachment(self, mock_put, confluence_cloud):
        """Test update_attachment method."""
        attachment_data = {"title": "Updated Attachment"}
        mock_put.return_value = {"id": "att1", "title": "Updated Attachment"}
        result = confluence_cloud.update_attachment("att1", attachment_data)
        mock_put.assert_called_once_with("rest/api/content/att1", data=attachment_data, **{})
        assert result == {"id": "att1", "title": "Updated Attachment"}

    @patch.object(ConfluenceCloud, "delete")
    def test_delete_attachment(self, mock_delete, confluence_cloud):
        """Test delete_attachment method."""
        mock_delete.return_value = {"success": True}
        result = confluence_cloud.delete_attachment("att1")
        mock_delete.assert_called_once_with("rest/api/content/att1", **{})
        assert result == {"success": True}

    # Comment Management Tests
    @patch.object(ConfluenceCloud, "get")
    def test_get_comments(self, mock_get, confluence_cloud):
        """Test get_comments method."""
        mock_get.return_value = {"results": [{"id": "comment1", "text": "Test Comment"}]}
        result = confluence_cloud.get_comments("123")
        mock_get.assert_called_once_with("rest/api/content/123/child/comment", **{})
        assert result == {"results": [{"id": "comment1", "text": "Test Comment"}]}

    @patch.object(ConfluenceCloud, "get")
    def test_get_comment(self, mock_get, confluence_cloud):
        """Test get_comment method."""
        mock_get.return_value = {"id": "comment1", "text": "Test Comment"}
        result = confluence_cloud.get_comment("comment1")
        mock_get.assert_called_once_with("rest/api/content/comment1", **{})
        assert result == {"id": "comment1", "text": "Test Comment"}

    @patch.object(ConfluenceCloud, "post")
    def test_create_comment(self, mock_post, confluence_cloud):
        """Test create_comment method."""
        comment_data = {"text": "New Comment"}
        mock_post.return_value = {"id": "comment2", "text": "New Comment"}
        result = confluence_cloud.create_comment("123", comment_data)
        mock_post.assert_called_once_with("rest/api/content/123/child/comment", data=comment_data, **{})
        assert result == {"id": "comment2", "text": "New Comment"}

    @patch.object(ConfluenceCloud, "put")
    def test_update_comment(self, mock_put, confluence_cloud):
        """Test update_comment method."""
        comment_data = {"text": "Updated Comment"}
        mock_put.return_value = {"id": "comment1", "text": "Updated Comment"}
        result = confluence_cloud.update_comment("comment1", comment_data)
        mock_put.assert_called_once_with("rest/api/content/comment1", data=comment_data, **{})
        assert result == {"id": "comment1", "text": "Updated Comment"}

    @patch.object(ConfluenceCloud, "delete")
    def test_delete_comment(self, mock_delete, confluence_cloud):
        """Test delete_comment method."""
        mock_delete.return_value = {"success": True}
        result = confluence_cloud.delete_comment("comment1")
        mock_delete.assert_called_once_with("rest/api/content/comment1", **{})
        assert result == {"success": True}

    @patch.object(ConfluenceCloud, "post")
    def test_add_comment(self, mock_post, confluence_cloud):
        mock_post.return_value = {"id": "456", "pageId": "123"}

        assert confluence_cloud.add_comment("123", "<p>Looks good</p>") == {"id": "456", "pageId": "123"}
        mock_post.assert_called_once_with(
            "api/v2/footer-comments",
            data={"pageId": "123", "body": {"representation": "storage", "value": "<p>Looks good</p>"}},
        )

    def test_add_comment_requests_wiki_footer_comments_endpoint(self, confluence_cloud):
        response = Response()
        response.status_code = 201
        response._content = b'{"id": "456", "pageId": "123"}'

        with patch.object(confluence_cloud._session, "request", return_value=response) as mock_request:
            assert confluence_cloud.add_comment("123", "<p>Looks good</p>") == {"id": "456", "pageId": "123"}

        assert mock_request.call_args.kwargs["method"] == "POST"
        assert mock_request.call_args.kwargs["url"] == "https://test.atlassian.net/wiki/api/v2/footer-comments"
        assert mock_request.call_args.kwargs["data"] == (
            '{"pageId": "123", "body": {"representation": "storage", "value": "<p>Looks good</p>"}}'
        )

    @patch.object(ConfluenceCloud, "post")
    def test_add_comment_404_raises_api_permission_error(self, mock_post, confluence_cloud):
        response = Response()
        response.status_code = 404
        mock_post.side_effect = HTTPError(response=response)

        with pytest.raises(ApiPermissionError, match="does not have permission to view the content"):
            confluence_cloud.add_comment("123", "<p>Looks good</p>")

    @patch.object(ConfluenceCloud, "post")
    def test_add_comment_other_errors_are_reraised(self, mock_post, confluence_cloud):
        response = Response()
        response.status_code = 400
        mock_post.side_effect = HTTPError(response=response)

        with pytest.raises(HTTPError):
            confluence_cloud.add_comment("123", "<p>Looks good</p>")

    @patch.object(ConfluenceCloud, "post")
    def test_add_comment_through_confluence_with_cloud_url(self, mock_post):
        confluence = Confluence(url="https://test.atlassian.net", username="user", password="api-token")

        confluence.add_comment("123", "<p>Looks good</p>")

        mock_post.assert_called_once_with(
            "api/v2/footer-comments",
            data={"pageId": "123", "body": {"representation": "storage", "value": "<p>Looks good</p>"}},
        )

    # Search Tests
    @patch.object(ConfluenceCloud, "get")
    def test_search_content(self, mock_get, confluence_cloud):
        """Test search_content method."""
        mock_get.return_value = {"results": [{"id": "123", "title": "Search Result"}]}
        result = confluence_cloud.search_content("type=page")
        mock_get.assert_called_once_with("rest/api/content/search", params={"cql": "type=page", **{}})
        assert result == {"results": [{"id": "123", "title": "Search Result"}]}

    @patch.object(ConfluenceCloud, "get")
    def test_search_spaces(self, mock_get, confluence_cloud):
        """Test search_spaces method."""
        mock_get.return_value = {"results": [{"id": "TEST", "name": "Test Space"}]}
        result = confluence_cloud.search_spaces("test")
        mock_get.assert_called_once_with("rest/api/space/search", params={"query": "test", **{}})
        assert result == {"results": [{"id": "TEST", "name": "Test Space"}]}

    # Page Properties Tests
    @patch.object(ConfluenceCloud, "get")
    def test_get_content_properties(self, mock_get, confluence_cloud):
        """Test get_content_properties method."""
        mock_get.return_value = {"results": [{"key": "prop1", "value": "value1"}]}
        result = confluence_cloud.get_content_properties("123")
        mock_get.assert_called_once_with("rest/api/content/123/property", **{})
        assert result == {"results": [{"key": "prop1", "value": "value1"}]}

    @patch.object(ConfluenceCloud, "get")
    def test_get_content_property(self, mock_get, confluence_cloud):
        """Test get_content_property method."""
        mock_get.return_value = {"key": "prop1", "value": "value1"}
        result = confluence_cloud.get_content_property("123", "prop1")
        mock_get.assert_called_once_with("rest/api/content/123/property/prop1", **{})
        assert result == {"key": "prop1", "value": "value1"}

    @patch.object(ConfluenceCloud, "post")
    def test_create_content_property(self, mock_post, confluence_cloud):
        """Test create_content_property method."""
        property_data = {"key": "prop2", "value": "value2"}
        mock_post.return_value = {"key": "prop2", "value": "value2"}
        result = confluence_cloud.create_content_property("123", property_data)
        mock_post.assert_called_once_with("rest/api/content/123/property", data=property_data, **{})
        assert result == {"key": "prop2", "value": "value2"}

    @patch.object(ConfluenceCloud, "put")
    def test_update_content_property(self, mock_put, confluence_cloud):
        """Test update_content_property method."""
        property_data = {"value": "updated_value"}
        mock_put.return_value = {"key": "prop1", "value": "updated_value"}
        result = confluence_cloud.update_content_property("123", "prop1", property_data)
        mock_put.assert_called_once_with("rest/api/content/123/property/prop1", data=property_data, **{})
        assert result == {"key": "prop1", "value": "updated_value"}

    @patch.object(ConfluenceCloud, "delete")
    def test_delete_content_property(self, mock_delete, confluence_cloud):
        """Test delete_content_property method."""
        mock_delete.return_value = {"success": True}
        result = confluence_cloud.delete_content_property("123", "prop1")
        mock_delete.assert_called_once_with("rest/api/content/123/property/prop1", **{})
        assert result == {"success": True}

    # Template Tests
    @patch.object(ConfluenceCloud, "get")
    def test_get_templates(self, mock_get, confluence_cloud):
        """Test get_templates method."""
        mock_get.return_value = {"results": [{"id": "template1", "name": "Test Template"}]}
        result = confluence_cloud.get_templates()
        mock_get.assert_called_once_with("rest/api/template", **{})
        assert result == {"results": [{"id": "template1", "name": "Test Template"}]}

    @patch.object(ConfluenceCloud, "get")
    def test_get_template(self, mock_get, confluence_cloud):
        """Test get_template method."""
        mock_get.return_value = {"id": "template1", "name": "Test Template"}
        result = confluence_cloud.get_template("template1")
        mock_get.assert_called_once_with("rest/api/template/template1", **{})
        assert result == {"id": "template1", "name": "Test Template"}

    # Analytics Tests
    @patch.object(ConfluenceCloud, "get")
    def test_get_content_analytics(self, mock_get, confluence_cloud):
        """Test get_content_analytics method."""
        mock_get.return_value = {"views": 100, "likes": 10}
        result = confluence_cloud.get_content_analytics("123")
        mock_get.assert_called_once_with("rest/api/content/123/analytics", **{})
        assert result == {"views": 100, "likes": 10}

    @patch.object(ConfluenceCloud, "get")
    def test_get_space_analytics(self, mock_get, confluence_cloud):
        """Test get_space_analytics method."""
        mock_get.return_value = {"totalPages": 50, "totalUsers": 25}
        result = confluence_cloud.get_space_analytics("TEST")
        mock_get.assert_called_once_with("rest/api/space/TEST/analytics", **{})
        assert result == {"totalPages": 50, "totalUsers": 25}

    # Export Tests
    @patch.object(ConfluenceCloud, "get")
    def test_export_content(self, mock_get, confluence_cloud):
        """Test export_content method."""
        mock_get.return_value = {"exportData": "base64_encoded_content"}
        result = confluence_cloud.export_content("123")
        mock_get.assert_called_once_with("rest/api/content/123/export", **{})
        assert result == {"exportData": "base64_encoded_content"}

    @patch.object(ConfluenceCloud, "get")
    def test_export_space(self, mock_get, confluence_cloud):
        """Test export_space method."""
        mock_get.return_value = {"exportData": "base64_encoded_space"}
        result = confluence_cloud.export_space("TEST")
        mock_get.assert_called_once_with("rest/api/space/TEST/export", **{})
        assert result == {"exportData": "base64_encoded_space"}

    # Utility Methods Tests
    @patch.object(ConfluenceCloud, "get")
    def test_get_metadata(self, mock_get, confluence_cloud):
        """Test get_metadata method."""
        mock_get.return_value = {"version": "2.0", "buildNumber": "123"}
        result = confluence_cloud.get_metadata()
        mock_get.assert_called_once_with("rest/api/metadata", **{})
        assert result == {"version": "2.0", "buildNumber": "123"}

    @patch.object(ConfluenceCloud, "get")
    def test_get_health(self, mock_get, confluence_cloud):
        """Test get_health method."""
        mock_get.return_value = {"status": "healthy"}
        result = confluence_cloud.get_health()
        mock_get.assert_called_once_with("rest/api/health", **{})
        assert result == {"status": "healthy"}

    # Pagination Tests for _get_paged (tested directly since Cloud has no paginated public methods yet)
    @patch.object(ConfluenceCloud, "get")
    def test_pagination_with_next_link_as_string(self, mock_get, confluence_cloud):
        """Test multi-page pagination when _links.next is a string URL."""
        mock_get.side_effect = [
            {
                "results": [{"id": "1", "title": "Page 1"}],
                "_links": {"next": "https://test.atlassian.net/wiki/api/v2/content?cursor=1"},
            },
            {
                "results": [{"id": "2", "title": "Page 2"}],
            },
        ]
        result = list(confluence_cloud._get_paged("content"))
        assert result == [{"id": "1", "title": "Page 1"}, {"id": "2", "title": "Page 2"}]
        assert mock_get.call_count == 2

    @patch.object(ConfluenceCloud, "get")
    def test_pagination_with_next_link_as_dict(self, mock_get, confluence_cloud):
        """Test multi-page pagination when _links.next is a dict with href."""
        mock_get.side_effect = [
            {
                "results": [{"id": "1", "title": "Page 1"}],
                "_links": {"next": {"href": "https://test.atlassian.net/wiki/api/v2/content?cursor=1"}},
            },
            {
                "results": [{"id": "2", "title": "Page 2"}],
            },
        ]
        result = list(confluence_cloud._get_paged("content"))
        assert result == [{"id": "1", "title": "Page 1"}, {"id": "2", "title": "Page 2"}]
        assert mock_get.call_count == 2

    @patch.object(ConfluenceCloud, "get")
    def test_pagination_stops_when_next_link_is_none(self, mock_get, confluence_cloud):
        """Test pagination stops when _links.next is explicitly None."""
        mock_get.return_value = {
            "results": [{"id": "1", "title": "Page 1"}],
            "_links": {"next": None},
        }
        result = list(confluence_cloud._get_paged("content"))
        assert result == [{"id": "1", "title": "Page 1"}]
        assert mock_get.call_count == 1

    @patch.object(ConfluenceCloud, "get")
    def test_pagination_stops_when_next_link_dict_missing_href(self, mock_get, confluence_cloud):
        """Test pagination stops when _links.next is a dict without href."""
        mock_get.return_value = {
            "results": [{"id": "1", "title": "Page 1"}],
            "_links": {"next": {}},
        }
        result = list(confluence_cloud._get_paged("content"))
        assert result == [{"id": "1", "title": "Page 1"}]
        assert mock_get.call_count == 1

    @patch.object(ConfluenceCloud, "get")
    def test_pagination_returns_empty_when_no_results_key(self, mock_get, confluence_cloud):
        """Test _get_paged returns immediately when response has no results key."""
        mock_get.return_value = {"error": "something went wrong"}
        result = list(confluence_cloud._get_paged("content"))
        assert result == []
        assert mock_get.call_count == 1

    @patch.object(ConfluenceCloud, "get")
    def test_pagination_with_relative_next_link_and_base(self, mock_get, confluence_cloud):
        """Test pagination with relative next link and base URL."""
        mock_get.side_effect = [
            {
                "results": [{"id": "1", "title": "Page 1"}],
                "_links": {
                    "next": "/rest/api/content?cursor=1",
                    "base": "https://test.atlassian.net/wiki",
                },
            },
            {
                "results": [{"id": "2", "title": "Page 2"}],
            },
        ]
        result = list(confluence_cloud._get_paged("content"))

        assert result == [{"id": "1", "title": "Page 1"}, {"id": "2", "title": "Page 2"}]

        assert mock_get.call_count == 2

        # Verify the second call used scheme+host from self.url (preserving API gateway routing)
        args, kwargs = mock_get.call_args_list[1]
        assert args[0] == "https://test.atlassian.net/rest/api/content?cursor=1"
        assert kwargs["absolute"] is True


class TestConfluenceCloudV2CqlPagination:
    """Paged CQL search on the Cloud V2 client (atlassian.ConfluenceV2)."""

    @pytest.fixture
    def confluence_v2(self):
        return ConfluenceCloudV2("https://test.atlassian.net", token="test-token")

    @patch.object(ConfluenceCloudV2, "_get_paged")
    def test_iter_cql_follows_all_result_pages(self, mock_get_paged, confluence_v2):
        mock_get_paged.return_value = iter([{"id": "1"}, {"id": "2"}])

        assert list(confluence_v2.iter_cql('type = "page"', limit=25)) == [{"id": "1"}, {"id": "2"}]
        mock_get_paged.assert_called_once_with("rest/api/search", params={"cql": 'type = "page"', "limit": 25})

    @patch.object(ConfluenceCloudV2, "_get_paged")
    def test_iter_cql_supports_text_query(self, mock_get_paged, confluence_v2):
        mock_get_paged.return_value = iter([{"id": "1"}])

        assert list(confluence_v2.iter_cql(query="meeting notes", limit=10)) == [{"id": "1"}]
        mock_get_paged.assert_called_once_with("rest/api/search", params={"cql": 'text ~ "meeting notes"', "limit": 10})

    @patch.object(ConfluenceCloudV2, "_get_paged")
    def test_iter_cql_combines_cql_and_text_query_before_order_by(self, mock_get_paged, confluence_v2):
        mock_get_paged.return_value = iter([])

        list(confluence_v2.iter_cql(cql='space.id = "42" order by lastmodified desc', query="notes"))

        assert mock_get_paged.call_args.kwargs["params"]["cql"] == (
            'space.id = "42" AND text ~ "notes" order by lastmodified desc'
        )

    @patch.object(ConfluenceCloudV2, "_get_paged")
    def test_iter_cql_maps_body_format_to_expand(self, mock_get_paged, confluence_v2):
        mock_get_paged.return_value = iter([])

        list(confluence_v2.iter_cql('type = "page"', body_format="storage"))

        assert mock_get_paged.call_args.kwargs["params"]["expand"] == "content.body.storage"

    @patch.object(ConfluenceCloudV2, "_get_paged")
    def test_iter_cql_requires_query_or_cql(self, mock_get_paged, confluence_v2):
        with pytest.raises(ValueError, match="Either 'query' or 'cql' must be provided"):
            confluence_v2.iter_cql()

        mock_get_paged.assert_not_called()

    @patch.object(ConfluenceCloudV2, "iter_cql")
    def test_cql_all_materializes_iter_cql_results(self, mock_iter_cql, confluence_v2):
        mock_iter_cql.return_value = iter([{"id": "1"}, {"id": "2"}])

        assert confluence_v2.cql_all('type = "page"') == [{"id": "1"}, {"id": "2"}]
        mock_iter_cql.assert_called_once_with('type = "page"')

    @patch.object(ConfluenceCloudV2, "_get_paged")
    def test_search_content_follows_all_result_pages(self, mock_get_paged, confluence_v2):
        mock_get_paged.return_value = iter([{"id": "1"}, {"id": "2"}, {"id": "3"}])

        results = confluence_v2.search_content("project", type="page", space_id="42", limit=25)

        assert results == [{"id": "1"}, {"id": "2"}, {"id": "3"}]
        params = mock_get_paged.call_args.kwargs["params"]
        assert params["cql"] == 'text ~ "project" AND type = "page" AND space.id = "42" AND status = "current"'
        assert params["limit"] == 25

    @patch.object(ConfluenceCloudV2, "_get_paged")
    def test_get_space_content_follows_all_result_pages(self, mock_get_paged, confluence_v2):
        mock_get_paged.return_value = iter([{"id": "1"}, {"id": "2"}])

        results = confluence_v2.get_space_content("42", depth="root", limit=25)

        assert results == [{"id": "1"}, {"id": "2"}]
        params = mock_get_paged.call_args.kwargs["params"]
        assert params["cql"] == 'space.id = "42" AND ancestor = root'

    @patch.object(ConfluenceCloudV2, "_get_paged")
    def test_get_space_content_sorts_by_cql_order(self, mock_get_paged, confluence_v2):
        mock_get_paged.return_value = iter([])

        confluence_v2.get_space_content("42", sort="-modified")

        params = mock_get_paged.call_args.kwargs["params"]
        assert params["cql"] == 'space.id = "42" order by lastmodified desc'


@patch.object(ConfluenceCloud, "get_group_members")
def test_get_all_members_continues_when_the_server_caps_the_page_size(mock_get_group_members, confluence_cloud):
    mock_get_group_members.side_effect = [
        {"results": [{"id": str(i)} for i in range(200)], "start": 0, "limit": 200, "size": 200},
        {"results": [{"id": "200"}], "start": 200, "limit": 200, "size": 1},
    ]

    assert len(confluence_cloud.get_all_members("group1")) == 201
    assert mock_get_group_members.call_args_list[1].kwargs["start"] == 200
