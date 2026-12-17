# coding=utf-8

import logging
import re
import time
import warnings
from urllib.parse import quote

from deprecated import deprecated
from .base import ConfluenceCloudBase
from requests import HTTPError
from atlassian import utils
from atlassian.errors import (
    ApiConflictError,
    ApiError,
    ApiNotFoundError,
    ApiPermissionError,
)
from .cloud import ConfluenceCloud  # noqa: F401

log = logging.getLogger(__name__)


class Cloud(ConfluenceCloudBase):
    """
    Confluence Cloud REST API wrapper
    """

    def __init__(self, url="https://api.atlassian.com/", *args, **kwargs):
        if kwargs.get("api_version") == "cloud":
            warnings.warn(
                "api_version='cloud' is deprecated; ConfluenceCloud already " "selects Cloud endpoints.",
                DeprecationWarning,
                stacklevel=2,
            )
            kwargs.pop("api_version")
        # Set default values only if not provided
        if "cloud" not in kwargs:
            kwargs["cloud"] = True
        if "api_version" not in kwargs:
            kwargs["api_version"] = "2"
        if "api_root" not in kwargs:
            kwargs["api_root"] = "wiki/api/v2"
        url = url.strip("/")
        super(Cloud, self).__init__(url, *args, **kwargs)
        # Tenant URLs (e.g. ``https://example.atlassian.net``) serve the REST
        # API under the ``/wiki`` context path.  API-gateway URLs already
        # carry their tenant prefix and must not be rewritten.
        from ...confluence_base import ConfluenceBase as VersionedConfluenceBase

        if (
            VersionedConfluenceBase._is_cloud_url(self.url)
            and not VersionedConfluenceBase._is_api_gateway_url(self.url)
            and "/wiki" not in self.url
        ):
            self.url = self.url_joiner(self.url, "wiki")

    def _cloud_wiki_url(self, path):
        """Return an absolute Cloud URL under the site's ``/wiki`` context."""
        base_url = self.url.rstrip("/")
        if not base_url.endswith("/wiki"):
            base_url += "/wiki"
        return self.url_joiner(base_url, path)

    def create_or_update_template(
        self,
        name,
        body,
        template_type="page",
        template_id=None,
        description=None,
        labels=None,
        space=None,
    ):
        """Create or update a legacy Confluence Cloud content template.

        The template API remains a V1 endpoint in Confluence Cloud.  It is
        therefore addressed explicitly rather than through this client's V2
        root.  ``body`` must be the body object returned by
        :meth:`get_content_template`, or a storage body such as
        ``{"storage": {"value": "...", "representation": "storage"}}``.
        """
        data = {"name": name, "templateType": template_type, "body": body}
        if description:
            data["description"] = description
        if labels:
            data["labels"] = labels
        if space:
            data["space"] = {"key": space}

        endpoint = self._cloud_wiki_url("rest/api/template")
        if template_id:
            data["templateId"] = template_id
            return self.put(endpoint, data=data, absolute=True)
        return self.post(endpoint, json=data, absolute=True)

    def get_content_template(self, template_id):
        """Return a legacy Confluence Cloud content template by ID."""
        endpoint = self._cloud_wiki_url(f"rest/api/template/{template_id}")
        return self.get(endpoint, absolute=True)

    def get_pdf_download_url_for_confluence_cloud(self, url):
        """Start a Cloud PDF export and return its signed download URL.

        Confluence Cloud creates PDF exports asynchronously.  The legacy task
        endpoint was removed; the current task state is available from the V2
        ``pdfexporttask`` endpoint.
        """
        try:
            response = self.get(url, headers=self.form_token_headers, not_json_response=True, absolute=True)
            task_match = re.search(rb'name="ajs-taskId"\s+content="([^"]+)"', response)
            if not task_match:
                log.error("Could not find the PDF export task ID in the response")
                return None

            task_id = task_match.group(1).decode("utf-8", errors="ignore")
            poll_url = self._cloud_wiki_url(f"api/v2/pdfexporttask/progress/{task_id}")

            while True:
                log.info("Check if PDF export task has completed.")
                progress_response = self.get(poll_url, absolute=True) or {}
                task_state = progress_response.get("state")
                if task_state == "FAILED" or progress_response.get("status") == "failed":
                    log.error("PDF conversion was not successful.")
                    return None

                download_url = progress_response.get("result")
                if isinstance(download_url, str) and download_url:
                    return self._cloud_wiki_url(download_url) if download_url.startswith("/") else download_url

                percentage_complete = int(progress_response.get("progress", 0))
                log.info("%s%% - %s", percentage_complete, task_state)
                time.sleep(3)
        except (AttributeError, TypeError, ValueError) as error:
            log.error("Could not initiate or poll the PDF export: %s", error)
            return None

    def get_page_as_pdf(self, page_id):
        """Export a Cloud page as PDF using Confluence's asynchronous exporter."""
        export_url = self._cloud_wiki_url(f"spaces/flyingpdf/pdfpageexport.action?pageId={page_id}")
        download_url = self.get_pdf_download_url_for_confluence_cloud(export_url)
        if not download_url:
            raise ApiNotFoundError("Failed to export page as PDF", reason="Failed to get download PDF URL")
        response = self.session.get(
            download_url, timeout=self.timeout, verify=self.verify_ssl, proxies=self.proxies, cert=self.cert
        )
        response.raise_for_status()
        if not response.content.startswith(b"%PDF-"):
            raise ApiError(
                "Confluence returned non-PDF content while exporting the page. "
                "Check the page permissions and authentication configuration."
            )
        return response.content

    def export_page(self, page_id):
        """Alias for :meth:`get_page_as_pdf`."""
        return self.get_page_as_pdf(page_id)

    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud v2 pages/blogposts endpoints",
    )
    # Content Management
    def get_content(self, content_id, **kwargs):
        """Get content by ID."""
        return self._get_with_query_kwargs(f"rest/api/content/{content_id}", **kwargs)

    def iter_page_versions(self, page_id, limit=200, expand=None):
        """Yield every version of a legacy Confluence Cloud page lazily."""
        params = {"limit": int(limit)}
        if expand is not None:
            params["expand"] = expand
        return self._get_paged(f"rest/api/content/{page_id}/version", params=params)

    def get_all_page_versions(self, page_id, limit=200, expand=None):
        """Return every version of a legacy Confluence Cloud page as a list."""
        return list(self.iter_page_versions(page_id, limit=limit, expand=expand))

    def remove_content_history(self, page_id, version_number):
        """Remove one historical page version from Confluence Cloud.

        The old implementation used the retired ``rest/experimental`` route.
        Cloud exposes the operation through the versioned v1 content endpoint.
        """
        endpoint = self._cloud_wiki_url(f"rest/api/content/{page_id}/version/{version_number}")
        return self.delete(endpoint, absolute=True)

    def remove_page_history(self, page_id, version_number):
        """Alias for :meth:`remove_content_history`."""
        return self.remove_content_history(page_id, version_number)

    def remove_content_history_in_cloud(self, page_id, version_id):
        """Backward-compatible alias for removing a Cloud page version."""
        return self.remove_content_history(page_id, version_id)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud v2 pages/blogposts endpoints",
    )

    def get_content_by_type(self, content_type, **kwargs):
        """Get content by type (page, blogpost, etc.)."""
        return self.get("rest/api/content", params={"type": content_type, **kwargs})

    def get_all_pages_from_space(self, space_key, **kwargs):
        """
        Get all pages from space.

        :param space_key: The space key to fetch pages from.
        :param content_type: OPTIONAL: The content type to return ('page', 'blogpost'). Default: page.
        :param kwargs: OPTIONAL: Other query parameters, such as start, limit, status and expand.
                                 Parameters set to None are not sent.
        :return: Generator yielding pages one by one, following pagination.
        """
        params = {"spaceKey": space_key, "type": kwargs.pop("content_type", None) or "page"}
        params.update({key: value for key, value in kwargs.items() if value is not None})
        return self._get_paged("rest/api/content", params=params)

    def get_all_blog_posts_from_space(self, space_key, **kwargs):
        """Get all blog posts from space."""
        return self._get_paged("rest/api/content", params={"spaceKey": space_key, "type": "blogpost", **kwargs})
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud create_page / create_blogpost",
    )

    def create_content(self, data, **kwargs):
        """Create new content."""
        return self.post("rest/api/content", data=data, **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud v2 page/blogpost update",
    )

    def update_content(self, content_id, data, **kwargs):
        """Update existing content."""
        return self.put(f"rest/api/content/{content_id}", data=data, **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud v2 DELETE /pages/{id} or /blogposts/{id}",
    )

    def delete_content(self, content_id, **kwargs):
        """Delete content."""
        return self.delete(f"rest/api/content/{content_id}", **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud get_page_children (v2 /pages/{id}/children)",
    )

    def get_content_children(self, content_id, **kwargs):
        """Get child content."""
        return self._get_with_query_kwargs(f"rest/api/content/{content_id}/child", **kwargs)

    def get_content_descendants(self, content_id, **kwargs):
        """Get descendant content."""
        return self._get_with_query_kwargs(f"rest/api/content/{content_id}/descendant", **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud get_page_children (v2 /pages/{id}/children)",
    )

    def get_child_pages(self, content_id, **kwargs):
        """Get child pages of a content item."""
        return self._get_with_query_kwargs(f"rest/api/content/{content_id}/child/page", **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud v2 /pages/{id}/children",
    )

    def get_descendant_pages(self, content_id, **kwargs):
        """Get all descendant pages of a content item."""
        return self._get_with_query_kwargs(f"rest/api/content/{content_id}/descendant/page", **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use v2 /pages/{id}/ancestors",
    )

    def get_content_ancestors(self, content_id, **kwargs):
        """Get ancestor content.

        The v1 content API has no ancestors endpoint, so the ancestors are read
        from the content itself with ``expand=ancestors``.

        :return: list of ancestors, from the top-level page down to the parent
        """
        params = {**(kwargs.pop("params", None) or {}), "expand": "ancestors"}
        content = self._get_with_query_kwargs(f"rest/api/content/{content_id}", params=params, **kwargs)
        return (content or {}).get("ancestors", [])
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud get_pages (title filter) or CQL search",
    )

    def get_page_by_title(self, space_key, title, **kwargs):
        """Get page by title and space key."""
        return self.get("rest/api/content", params={"spaceKey": space_key, "title": title, "type": "page", **kwargs})
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud v2 /blogposts (title filter)",
    )

    def get_blog_post_by_title(self, space_key, title, **kwargs):
        """Get blog post by title and space key."""
        return self.get(
            "rest/api/content", params={"spaceKey": space_key, "title": title, "type": "blogpost", **kwargs}
        )

    def blog_post_exists(self, space_key, title, **kwargs):
        """Check if blog post exists."""
        result = self.get_blog_post_by_title(space_key, title, **kwargs)
        return len(result.get("results", [])) > 0

    def _get_v2_content_by_title(self, space_key, title, type=None, **kwargs):
        """Return the V2 pages (or blog posts) matching a space key and title.

        V2 page queries require a space ID, so resolve the key first and
        request only one match. Pass type="blogpost" to query the V2 blog post
        endpoint instead. Returns an empty list when nothing matches.
        """
        try:
            spaces = self.get("api/v2/spaces", params={"keys": [space_key], "limit": 1})
        except HTTPError as error:
            if error.response is not None and error.response.status_code == 404:
                return []
            raise
        space_results = spaces.get("results", [])
        if not space_results:
            return []

        try:
            result = self.get(
                "api/v2/blogposts" if type == "blogpost" else "api/v2/pages",
                params={
                    "space-id": space_results[0]["id"],
                    "title": title,
                    "status": "current",
                    "body-format": "none",
                    "limit": 1,
                    **kwargs,
                },
            )
        except HTTPError as error:
            if error.response is not None and error.response.status_code == 404:
                return []
            raise
        return result.get("results", [])

    def page_exists(self, space_key, title, type=None, **kwargs):
        """Check whether a page exists using the Cloud V2 page endpoint.

        The retired V1 content lookup accepted a space key directly. V2 page
        queries require a space ID, so resolve the key first and request only
        one matching page. Pass type="blogpost" to check the V2 blog post
        endpoint instead.
        """
        return bool(self._get_v2_content_by_title(space_key, title, type=type, **kwargs))

    def get_page_id(self, space, title, type="page"):
        """Get a page ID by space key and title using the Cloud V2 API.

        Pass type="blogpost" to look up a blog post instead of a page.
        Returns the ID of the first match, or None if there is none.
        """
        results = self._get_v2_content_by_title(space, title, type=type)
        if results:
            return str(results[0]["id"])
        return None

    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud get_page_children (v2 /pages/{id}/children)",
    )
    def get_page_child_by_type(self, page_id, type="page", start=None, limit=None, expand=None):
        """
        Provide content by type (page, blog, comment)
        :param page_id: A string containing the id of the type content container.
        :param type:
        :param start: OPTIONAL: The start point of the collection to return. Default: None (0).
        :param limit: OPTIONAL: how many items should be returned after the start index. Default: Site limit 200.
        :param expand: OPTIONAL: expand e.g. history
        :return:
        """
        params = {}
        if start is not None:
            params["start"] = int(start)
        if limit is not None:
            params["limit"] = int(limit)
        if expand is not None:
            params["expand"] = expand

        url = f"rest/api/content/{page_id}/child/{type}"
        log.info(url)

        try:
            if not self.advanced_mode and start is None and limit is None:
                return self._get_paged(url, params=params)
            else:
                response = self.get(url, params=params)
                if self.advanced_mode:
                    return response
                return response.get("results")
        except HTTPError as e:
            if e.response.status_code == 404:
                # Raise ApiError as the documented reason is ambiguous
                raise ApiError(
                    "There is no content with the given id, "
                    "or the calling user does not have permission to view the content",
                    reason=e,
                )

            raise
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud get_page_by_id (v2 /pages/{id})",
    )

    def get_page_by_id(self, page_id, **kwargs):
        """Get a page (or other content) by ID from the Cloud V1 content API."""
        return self._get_with_query_kwargs(f"rest/api/content/{page_id}", **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use read spaceId from the v2 page payload",
    )

    def get_page_space(self, page_id):
        """Get the space key of a page (or other content) by ID."""
        page = self.get(f"rest/api/content/{page_id}", params={"expand": "space"})
        return page.get("space", {}).get("key")
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud create_page (v2 /pages)",
    )

    def create_page(
        self,
        space,
        title,
        body,
        parent_id=None,
        type="page",
        representation="storage",
        editor=None,
        full_width=False,
        status="current",
        version_comment=None,
    ):
        """Create a page through the Cloud V1 content API.

        Takes the same arguments as the Server ``create_page``, so ``space``
        is the space key. ``ConfluenceV2.create_page`` creates pages by space
        ID through the V2 API instead.
        """
        width = "full-width" if full_width else "fixed-width"
        data = {
            "type": type,
            "title": title,
            "status": status,
            "space": {"key": space},
            "body": self._create_body(body, representation),
            "metadata": {
                "properties": {
                    "content-appearance-draft": {"value": width},
                    "content-appearance-published": {"value": width},
                }
            },
        }
        if parent_id:
            data["ancestors"] = [{"type": type, "id": parent_id}]
        if version_comment is not None:
            data["version"] = {"message": version_comment}
        if editor in ("v1", "v2"):
            data["metadata"]["properties"]["editor"] = {"value": editor}
        return self.post("rest/api/content", data=data)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud update_page (v2 /pages/{id})",
    )

    def update_page(
        self,
        page_id,
        title,
        body=None,
        parent_id=None,
        type="page",
        representation="storage",
        minor_edit=False,
        version_comment=None,
        always_update=False,
        full_width=False,
    ):
        """Update a page through the Cloud V1 content API.

        Takes the same arguments as the Server ``update_page``. The next
        version number is read from the page. Unless ``always_update`` is set,
        the page is returned without an update when its title and storage
        body already match.
        """
        page = self.get_page_by_id(page_id, params={"expand": "body.storage,version"})
        if not always_update and body is not None and page.get("title") == title:
            current_body = ((page.get("body") or {}).get("storage") or {}).get("value")
            if (
                current_body is not None
                and utils.symbol_normalizer(current_body).strip().lower() == body.strip().lower()
            ):
                log.info("Content of %s is exactly the same", page_id)
                return page

        width = "full-width" if full_width else "fixed-width"
        data = {
            "id": page_id,
            "type": type,
            "title": title,
            "version": {"number": page["version"]["number"] + 1, "minorEdit": minor_edit},
            "metadata": {
                "properties": {
                    "content-appearance-draft": {"value": width},
                    "content-appearance-published": {"value": width},
                }
            },
        }
        if body is not None:
            data["body"] = self._create_body(body, representation)
        if parent_id:
            data["ancestors"] = [{"type": "page", "id": parent_id}]
        if version_comment:
            data["version"]["message"] = version_comment
        return self.put(f"rest/api/content/{page_id}", data=data, params={"status": "current"})
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud delete_page (v2 DELETE /pages/{id})",
    )

    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud delete_page (v2 DELETE /pages/{id})",
    )
    def remove_page(self, page_id, status=None, recursive=False):
        """
        Remove a page and optionally its child pages.

        :param page_id: page ID
        :param status: optional content status (for example ``"trashed"``)
        :param recursive: if True, remove child pages before this page
        :return: the successful HTTP status code (normally ``204``). When the
            client has ``advanced_mode=True``, return the raw response instead.
        """
        url = f"rest/api/content/{page_id}"
        if recursive:
            # List every child before deleting any of them, so offset
            # pagination cannot skip pages that shift after a delete.
            children_pages = list(self.get_page_child_by_type(page_id))
            for children_page in children_pages:
                self.remove_page(children_page.get("id"), status, recursive)
        params = {}
        if status:
            params["status"] = status

        try:
            response = self.delete(url, params=params, advanced_mode=True)
        except HTTPError as e:
            if e.response.status_code == 403:
                raise ApiPermissionError(
                    "The calling user does not have permission to trash or purge the content",
                    reason=e,
                )
            if e.response.status_code == 404:
                # Raise ApiError as the documented reason is ambiguous
                raise ApiError(
                    "There is no content with the given id, or the calling "
                    "user does not have permission to trash or purge the content",
                    reason=e,
                )
            if e.response.status_code == 409:
                raise ApiConflictError(
                    "There is a stale data object conflict when trying to delete a draft",
                    reason=e,
                )

            raise

        if self.advanced_mode:
            return response
        return response.status_code

    def remove_page_from_trash(self, page_id):
        """
        Purge a page that is already in the trash.

        :param page_id: page ID
        :return: the same value as :meth:`remove_page`
        """
        return self.remove_page(page_id=page_id, status="trashed")

    def remove_page_as_draft(self, page_id):
        """
        Remove a draft page.

        :param page_id: page ID
        :return: the same value as :meth:`remove_page`
        """
        return self.remove_page(page_id=page_id, status="draft")
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud v2 DELETE /pages/{id} or /blogposts/{id}",
    )

    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud v2 DELETE /pages/{id} or /blogposts/{id}",
    )
    def remove_content(self, content_id):
        """
        Remove any content (page, blog post, comment, attachment, ...).

        :param content_id: content ID
        :return: the response of the DELETE request
        """
        try:
            response = self.delete(f"rest/api/content/{content_id}")
        except HTTPError as e:
            if e.response.status_code == 403:
                raise ApiPermissionError(
                    "The calling user does not have permission to trash or purge the content",
                    reason=e,
                )
            if e.response.status_code == 404:
                # Raise ApiError as the documented reason is ambiguous
                raise ApiError(
                    "There is no content with the given id, or the calling "
                    "user does not have permission to trash or purge the content",
                    reason=e,
                )
            if e.response.status_code == 409:
                raise ApiConflictError(
                    "There is a stale data object conflict when trying to delete a draft",
                    reason=e,
                )

            raise

        return response

    def get_page_child_count(self, page_id, type="page"):
        """Return the number of direct children of ``type`` without listing them."""
        page = self.get_page_by_id(page_id, expand=f"children.{type}")
        collection = page.get("children", {}).get(type, {})
        size = collection.get("size")
        if size is not None:
            return int(size)
        return len(collection.get("results", []))

    def page_has_children(self, page_id, type="page"):
        """Return whether a page has at least one direct child of ``type``."""
        return self.get_page_child_count(page_id, type=type) > 0

    def get_child_title_list(self, page_id, type="page", start=None, limit=None):
        """
        Find a list of Child title
        :param page_id: A string containing the id of the type content container.
        :param type:
        :param start: OPTIONAL: The start point of the collection to return. Default: None (0).
        :param limit: OPTIONAL: how many items should be returned after the start index. Default: Site limit 200.
        :return:
        """
        child_page = self.get_page_child_by_type(page_id, type, start, limit)
        child_title_list = [child["title"] for child in child_page]
        return child_title_list

    def get_child_id_list(self, page_id, type="page", start=None, limit=None):
        """
        Find a list of Child id
        :param page_id: A string containing the id of the type content container.
        :param type:
        :param start: OPTIONAL: The start point of the collection to return. Default: None (0).
        :param limit: OPTIONAL: how many items should be returned after the start index. Default: Site limit 200.
        :return:
        """
        child_page = self.get_page_child_by_type(page_id, type, start, limit)
        child_id_list = [child["id"] for child in child_page]
        return child_id_list

    # Space Management
    def get_spaces(self, **kwargs):
        """
        Get all spaces (single page).

        Calls the Confluence Cloud v2 endpoint ``/wiki/api/v2/spaces``.
        For paginated enumeration of every space, use :meth:`get_all_spaces`.
        """
        return self._get_with_query_kwargs("api/v2/spaces", **kwargs)

    def get_all_spaces(self, **kwargs):
        """
        Get all spaces with full pagination.

        Returns a generator yielding each space dict from the Confluence Cloud
        v2 endpoint ``/wiki/api/v2/spaces``. Replaces the legacy v1
        ``get_all_spaces`` (which hit ``/rest/api/space``) — that endpoint is
        not available on the OAuth API gateway and returns
        ``GoneException: This deprecated endpoint has been removed``.
        """
        return self._get_paged("api/v2/spaces", params=kwargs)

    def get_space_names(self, **kwargs):
        """Return the names of every space without fetching page content."""
        return [space["name"] for space in self.get_all_spaces(**kwargs) if space.get("name")]

    def get_space(self, space_id, **kwargs):
        """Get space by ID."""
        return self._get_with_query_kwargs(f"api/v2/spaces/{space_id}", **kwargs)

    def create_space(self, data, **kwargs):
        """Create new space."""
        return self.post("api/v2/spaces", data=data, **kwargs)

    def update_space(self, space_id, data, **kwargs):
        """Update existing space."""
        return self.put(f"api/v2/spaces/{space_id}", data=data, **kwargs)

    def delete_space(self, space_id, **kwargs):
        """Delete space."""
        return self.delete(f"api/v2/spaces/{space_id}", **kwargs)

    def get_space_content(self, space_id, **kwargs):
        """Get space content."""
        return self._get_with_query_kwargs(f"api/v2/spaces/{space_id}/content", **kwargs)

    # User Management
    def get_users(self, **kwargs):
        """Get all users."""
        return self._get_with_query_kwargs("rest/api/user", **kwargs)

    def get_user(self, user_id, **kwargs):
        """Get user by account ID.

        :param user_id: the user's account ID
        """
        params = {**(kwargs.pop("params", None) or {}), "accountId": user_id}
        return self._get_with_query_kwargs("rest/api/user", params=params, **kwargs)

    def get_user_details_by_accountid(self, accountid, expand=None):
        """
        Get information about a user through account ID.

        :param accountid: the user's account ID
        :param expand: OPTIONAL user properties to expand, for example
                "personalSpace" or "operations"
        :return: the user details
        """
        params = {"expand": expand} if expand else {}

        try:
            return self.get_user(accountid, params=params)
        except HTTPError as e:
            if e.response.status_code == 403:
                raise ApiPermissionError(
                    "The calling user does not have permission to view users",
                    reason=e,
                )
            if e.response.status_code == 404:
                raise ApiNotFoundError(
                    "The user with the given account does not exist",
                    reason=e,
                )

            raise

    def get_current_user(self, **kwargs):
        """Get current user."""
        return self._get_with_query_kwargs("rest/api/user/current", **kwargs)

    # Group Management
    def get_groups(self, start=0, limit=1000, **kwargs):
        """Get a page of Cloud groups from the supported V1 group API."""
        params = {"start": start, "limit": limit, **kwargs}
        return self.get(self._cloud_wiki_url("rest/api/group"), params=params, absolute=True)

    def get_group(self, group_id, **kwargs):
        """Get a Cloud group by its ID."""
        return self.get(
            self._cloud_wiki_url("rest/api/group/by-id"),
            params={"id": group_id, **kwargs},
            absolute=True,
        )

    def get_all_groups(self, start=0, limit=1000):
        """Return the groups from a Cloud group result page.

        This retains the legacy return shape while using the supported Cloud
        endpoint.  Use each group's ``id`` with :meth:`get_group_members`.
        """
        return self.get_groups(start=start, limit=limit).get("results", [])

    def get_group_members(self, group_id, start=None, limit=None, expand=None, **kwargs):
        """Get a paginated collection of members for a Cloud group ID."""
        params = dict(kwargs)
        if start is not None:
            params["start"] = start
        if limit is not None:
            params["limit"] = limit
        if expand is not None:
            params["expand"] = expand
        return self.get(
            self._cloud_wiki_url(f"rest/api/group/{quote(str(group_id), safe='')}/membersByGroupId"),
            params=params,
            absolute=True,
        )

    def get_all_members(self, group_id, expand=None):
        """Return all members of a Cloud group identified by its ID."""
        members = []
        start = 0
        limit = 1000
        while True:
            response = self.get_group_members(group_id, start=start, limit=limit, expand=expand)
            values = response.get("results", [])
            members.extend(values)
            if not values or len(values) < limit:
                return members
            start += len(values)

    # Label Management
    def get_labels(self, **kwargs):
        """Get all labels."""
        return self._get_with_query_kwargs("rest/api/label", **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud get_page_labels (v2 /pages/{id}/labels)",
    )

    def get_content_labels(self, content_id, **kwargs):
        """Get content labels."""
        return self._get_with_query_kwargs(f"rest/api/content/{content_id}/label", **kwargs)

    def add_content_labels(self, content_id, data, **kwargs):
        """Add labels to content."""
        return self.post(f"rest/api/content/{content_id}/label", data=data, **kwargs)

    def remove_content_label(self, content_id, label_id, **kwargs):
        """Remove label from content."""
        return self.delete(f"rest/api/content/{content_id}/label/{label_id}", **kwargs)

    def set_page_label(self, page_id, label):
        """
        Set a label on the page
        :param page_id: content_id format
        :param label: label to add
        :return:
        """
        url = f"rest/api/content/{page_id}/label"
        data = {"prefix": "global", "name": label}

        try:
            response = self.post(path=url, data=data)
        except HTTPError as e:
            if e.response.status_code == 404:
                # Raise ApiError as the documented reason is ambiguous
                raise ApiError(
                    "There is no content with the given id, "
                    "or the calling user does not have permission to view the content",
                    reason=e,
                )

            raise

        return response

    def remove_page_label(self, page_id, label):
        """
        Delete Confluence page label
        :param page_id: content_id format
        :param label: label name
        :return:
        """
        url = f"rest/api/content/{page_id}/label"
        # The label goes in the query string so names containing "/" work too
        params = {"name": label}

        try:
            response = self.delete(path=url, params=params)
        except HTTPError as e:
            if e.response.status_code == 403:
                raise ApiPermissionError(
                    "The user has view permission, but no edit permission to the content",
                    reason=e,
                )
            if e.response.status_code == 404:
                # Raise ApiError as the documented reason is ambiguous
                raise ApiError(
                    "The content or label doesn't exist, "
                    "or the calling user doesn't have view permission to the content",
                    reason=e,
                )

            raise

        return response

    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud v2 /pages/{id}/attachments",
    )
    # Attachment Management
    def get_attachments(self, content_id, **kwargs):
        """Get content attachments."""
        return self._get_with_query_kwargs(f"rest/api/content/{content_id}/child/attachment", **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud v2 /attachments/{id}",
    )

    def get_attachment(self, attachment_id, **kwargs):
        """Get attachment by ID."""
        return self._get_with_query_kwargs(f"rest/api/content/{attachment_id}", **kwargs)

    def create_attachment(self, content_id, data, **kwargs):
        """Create new attachment."""
        return self.post(f"rest/api/content/{content_id}/child/attachment", data=data, **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use v2 PUT /attachments/{id}",
    )

    def update_attachment(self, attachment_id, data, **kwargs):
        """Update existing attachment."""
        return self.put(f"rest/api/content/{attachment_id}", data=data, **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use v2 DELETE /attachments/{id}",
    )

    def delete_attachment(self, attachment_id, **kwargs):
        """Delete attachment."""
        return self.delete(f"rest/api/content/{attachment_id}", **kwargs)

    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud v2 footer/inline comments endpoints",
    )
    # Comment Management
    def get_comments(self, content_id, **kwargs):
        """Get content comments."""
        return self._get_with_query_kwargs(f"rest/api/content/{content_id}/child/comment", **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use v2 GET /comments/{id}",
    )

    def get_comment(self, comment_id, **kwargs):
        """Get comment by ID."""
        return self._get_with_query_kwargs(f"rest/api/content/{comment_id}", **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud create_page_footer_comment (v2)",
    )

    def create_comment(self, content_id, data, **kwargs):
        """Create new comment."""
        return self.post(f"rest/api/content/{content_id}/child/comment", data=data, **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use v2 PUT /comments/{id}",
    )

    def update_comment(self, comment_id, data, **kwargs):
        """Update existing comment."""
        return self.put(f"rest/api/content/{comment_id}", data=data, **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use v2 DELETE /comments/{id}",
    )

    def delete_comment(self, comment_id, **kwargs):
        """Delete comment."""
        return self.delete(f"rest/api/content/{comment_id}", **kwargs)

    def add_comment(self, page_id, text):
        """
        Add comment into page

        Cloud no longer accepts comments through ``POST /rest/api/content``,
        so this creates a footer comment with the v2 API.

        :param page_id: content_id format
        :param text: comment body in storage format
        :return: the created footer comment
        """
        data = {"pageId": page_id, "body": {"representation": "storage", "value": text}}

        try:
            response = self.post("api/v2/footer-comments", data=data)
        except HTTPError as e:
            if e.response.status_code == 404:
                raise ApiPermissionError(
                    "The calling user does not have permission to view the content",
                    reason=e,
                )

            raise

        return response

    # Search
    def search_content(self, query, **kwargs):
        """Search content."""
        return self.get("rest/api/content/search", params={"cql": query, **kwargs})

    def cql(self, cql, **kwargs):
        """Return one page of Cloud CQL search results."""
        return self.search_content(cql, **kwargs)

    def iter_cql(self, cql, **kwargs):
        """Yield every Cloud CQL result, following pagination links."""
        return self._get_paged("rest/api/content/search", params={"cql": cql, **kwargs})

    def cql_all(self, cql, **kwargs):
        """Return all paginated Cloud CQL results as a list.

        Prefer :meth:`iter_cql` for large result sets.
        """
        return list(self.iter_cql(cql, **kwargs))
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud get_spaces (v2 /spaces)",
    )

    def search_spaces(self, query, **kwargs):
        """Search spaces."""
        return self.get("rest/api/space/search", params={"query": query, **kwargs})

    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use v2 /pages/{id}/properties",
    )
    # Page Properties
    def get_content_properties(self, content_id, **kwargs):
        """Get content properties."""
        return self._get_with_query_kwargs(f"rest/api/content/{content_id}/property", **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use v2 /pages/{id}/properties/{key}",
    )

    def get_content_property(self, content_id, property_key, **kwargs):
        """Get content property by key."""
        return self._get_with_query_kwargs(f"rest/api/content/{content_id}/property/{property_key}", **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud create_page_property (v2)",
    )

    def create_content_property(self, content_id, data, **kwargs):
        """Create new content property."""
        return self.post(f"rest/api/content/{content_id}/property", data=data, **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud update_page_property (v2)",
    )

    def update_content_property(self, content_id, property_key, data, **kwargs):
        """Update existing content property."""
        return self.put(f"rest/api/content/{content_id}/property/{property_key}", data=data, **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use ConfluenceCloud delete_page_property (v2)",
    )

    def delete_content_property(self, content_id, property_key, **kwargs):
        """Delete content property."""
        return self.delete(f"rest/api/content/{content_id}/property/{property_key}", **kwargs)

    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use no v2 replacement for global template listing yet",
    )
    # Templates
    def get_templates(self, **kwargs):
        """Get all templates."""
        return self._get_with_query_kwargs("rest/api/template", **kwargs)

    def get_template(self, template_id, **kwargs):
        """Get template by ID."""
        return self._get_with_query_kwargs(f"rest/api/template/{template_id}", **kwargs)

    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use v1 analytics endpoints were removed without a v2 replacement",
    )
    # Analytics
    def get_content_analytics(self, content_id, **kwargs):
        """Get content analytics."""
        return self._get_with_query_kwargs(f"rest/api/content/{content_id}/analytics", **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use v1 analytics endpoints were removed without a v2 replacement",
    )

    def get_space_analytics(self, space_id, **kwargs):
        """Get space analytics."""
        return self._get_with_query_kwargs(f"rest/api/space/{space_id}/analytics", **kwargs)

    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use v2 long-running PDF export task (create_pdf_export_task)",
    )
    # Export
    def export_content(self, content_id, **kwargs):
        """Export content."""
        return self._get_with_query_kwargs(f"rest/api/content/{content_id}/export", **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use v2 long-running export; no direct space export replacement",
    )

    def export_space(self, space_id, **kwargs):
        """Export space."""
        return self._get_with_query_kwargs(f"rest/api/space/{space_id}/export", **kwargs)

    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use removed with the v1 content APIs; no v2 replacement",
    )
    # Utility Methods
    def get_metadata(self, **kwargs):
        """Get API metadata."""
        return self._get_with_query_kwargs("rest/api/metadata", **kwargs)
    @deprecated(
        version="5.0.7",
        reason="Confluence Cloud removed the v1 route from service (March 31, 2025); use no cloud replacement (was v1-only)",
    )

    def get_health(self, **kwargs):
        """Get API health status."""
        return self._get_with_query_kwargs("rest/api/health", **kwargs)
