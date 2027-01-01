# coding=utf-8
import io
import json
import logging
import os
import re
import sys
import time
import warnings
from typing import Optional, cast
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from deprecated import deprecated
from .base import ConfluenceServerBase
from requests import HTTPError
from atlassian import utils
from atlassian.errors import (
    ApiConflictError,
    ApiError,
    ApiNotAcceptable,
    ApiNotFoundError,
    ApiPermissionError,
    ApiValueError,
    JsonRPCError,
    JsonRPCRestrictionsError,
)
from .confluence_server import ConfluenceServer  # noqa: F401

log = logging.getLogger(__name__)


if sys.version_info >= (3, 8):
    from typing import Literal  # Python 3.8+
else:
    from typing_extensions import Literal  # Python <=3.7


class Server(ConfluenceServerBase):
    """
    Confluence Server REST API wrapper
    """

    _api_resources = frozenset(
        {
            "accessmode",
            "admin",
            "audit",
            "cluster",
            "color-scheme",
            "content",
            "contentbody",
            "group",
            "health",
            "label",
            "longtask",
            "metadata",
            "permissions",
            "reindex",
            "search",
            "space",
            "template",
            "user",
            "webhooks",
        }
    )

    content_types = {
        ".gif": "image/gif",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".pdf": "application/pdf",
        ".doc": "application/msword",
        ".xls": "application/vnd.ms-excel",
        ".svg": "image/svg+xml",
    }

    def __init__(self, url, *args, **kwargs):
        api_version_is_explicit = "api_version" in kwargs
        # Set default values only if not provided
        if "cloud" not in kwargs:
            kwargs["cloud"] = False
        if "api_version" not in kwargs:
            # Confluence Data Center no longer guarantees the legacy 1.0
            # route.  An unversioned REST path is resolved by the server to
            # its supported/latest API version.
            kwargs["api_version"] = "latest"
        if "api_root" not in kwargs:
            kwargs["api_root"] = "rest/api"
        super(Server, self).__init__(url.rstrip("/"), *args, **kwargs)
        self._api_version_is_explicit = api_version_is_explicit

    def _server_api_path(self, path):
        """Prefix unrooted Server REST resources without changing legacy paths."""
        if not isinstance(path, str):
            return path

        normalized_path = path.lstrip("/")
        resource = normalized_path.split("/", 1)[0].split("?", 1)[0]
        if resource not in self._api_resources:
            return path

        api_parts = [self.api_root]
        if self._api_version_is_explicit:
            api_parts.append(self.api_version)
        api_parts.append(normalized_path)
        return "/".join(str(part).strip("/") for part in api_parts if part is not None and str(part).strip("/"))

    def _ui_url(self, path):
        """Return an absolute URL for a Confluence UI action.

        The PDF and Word exporters are UI actions, not REST resources.  Some
        existing integrations initialise the client with a REST API URL, so
        remove that suffix before resolving UI paths.
        """
        return self.url_joiner(self.url.split("/rest/api/", 1)[0], path)

    def request(
        self,
        method="GET",
        path="/",
        data=None,
        json=None,
        flags=None,
        params=None,
        headers=None,
        files=None,
        trailing=None,
        absolute=False,
        advanced_mode=False,
        allow_redirects=True,
    ):
        if not absolute:
            path = self._server_api_path(path)
        return super(Server, self).request(
            method=method,
            path=path,
            data=data,
            json=json,
            flags=flags,
            params=params,
            headers=headers,
            files=files,
            trailing=trailing,
            absolute=absolute,
            advanced_mode=advanced_mode,
            allow_redirects=allow_redirects,
        )

    # Content Management
    def get_content(self, content_id, **kwargs):
        """Get content by ID."""
        return self._get_with_query_kwargs(f"content/{content_id}", **kwargs)

    def get_content_by_type(self, content_type, **kwargs):
        """Get content by type (page, blogpost, etc.)."""
        return self.get("content", params={"type": content_type, **kwargs})

    def create_content(self, data, **kwargs):
        """Create new content."""
        return self.post("content", data=data, **kwargs)

    def update_content(self, content_id, data, **kwargs):
        """Update existing content."""
        return self.put(f"content/{content_id}", data=data, **kwargs)

    def delete_content(self, content_id, **kwargs):
        """Delete content."""
        return self.delete(f"content/{content_id}", **kwargs)

    def get_content_children(self, content_id, **kwargs):
        """Get child content."""
        return self._get_with_query_kwargs(f"content/{content_id}/child", **kwargs)

    def get_content_descendants(self, content_id, **kwargs):
        """Get descendant content."""
        return self._get_with_query_kwargs(f"content/{content_id}/descendant", **kwargs)

    def get_descendant_pages(self, content_id, **kwargs):
        """Get all descendant pages of a content item."""
        return self._get_with_query_kwargs(f"content/{content_id}/descendant/page", **kwargs)

    def get_content_ancestors(self, content_id, **kwargs):
        """Get ancestor content."""
        return self._get_with_query_kwargs(f"content/{content_id}/ancestor", **kwargs)

    def get_content_by_title(self, space_key, title, **kwargs):
        """Get content by title and space key."""
        return self.get("content", params={"spaceKey": space_key, "title": title, **kwargs})

    def get_content_by_id(self, content_id, **kwargs):
        """Get content by ID with expand options."""
        return self._get_with_query_kwargs(f"content/{content_id}", **kwargs)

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
        return self._get_paged("content", params=params)

    def get_all_blog_posts_from_space(self, space_key, **kwargs):
        """Get all blog posts from space."""
        return self._get_paged("content", params={"spaceKey": space_key, "type": "blogpost", **kwargs})

    def get_page_by_title(self, space_key, title, **kwargs):
        """Get page by title and space key."""
        return self.get("content", params={"spaceKey": space_key, "title": title, "type": "page", **kwargs})

    def get_blog_post_by_title(self, space_key, title, **kwargs):
        """Get blog post by title and space key."""
        return self.get("content", params={"spaceKey": space_key, "title": title, "type": "blogpost", **kwargs})

    def get_plugins_info(self):
        """
        Provide plugins info

        :return a json of installed plugins
        """
        url = "rest/plugins/1.0/"
        return self.get(url, headers=self.no_check_headers, trailing=True)

    def get_plugin_info(self, plugin_key: str):
        """
        Provide plugin info

        :return a json of installed plugins
        """
        url = f"rest/plugins/1.0/{plugin_key}-key"
        return self.get(url, headers=self.no_check_headers, trailing=True)

    def get_plugin_license_info(self, plugin_key: str):
        """
        Provide plugin license info

        :return a json specific License query
        """
        url = f"rest/plugins/1.0/{plugin_key}-key/license"
        return self.get(url, headers=self.no_check_headers, trailing=True)

    def upload_plugin(self, plugin_path: str):
        """
        Provide plugin path for upload into Confluence e.g. useful for auto deploy

        :param plugin_path:
        :return:
        """
        upm_token = self.request(
            method="GET",
            path="rest/plugins/1.0/",
            headers=self.no_check_headers,
            trailing=True,
        ).headers["upm-token"]
        url = f"rest/plugins/1.0/?token={upm_token}"
        with open(plugin_path, "rb") as plugin_file:
            files = {"plugin": plugin_file}
            return self.post(url, files=files, headers=self.no_check_headers)

    def delete_plugin(self, plugin_key: str):
        """
        Delete plugin

        :param plugin_key:
        :return:
        """
        url = f"rest/plugins/1.0/{plugin_key}-key"
        return self.delete(url)

    def check_plugin_manager_status(self):
        """Perform the Confluence check plugin manager status operation.

        Args:
            See the method signature for API request parameters.

        Returns:
            Decoded Confluence REST response.
        """
        url = "rest/plugins/latest/safe-mode"
        return self.request(method="GET", path=url, headers=self.safe_mode_headers)

    def update_plugin_license(self, plugin_key: str, raw_license: str):
        """
        Update license for plugin

        :param plugin_key:
        :param raw_license:
        :return:
        """
        app_headers = {
            "X-Atlassian-Token": "no-check",
            "Content-Type": "application/vnd.atl.plugins+json",
        }
        url = f"rest/plugins/1.0/{plugin_key}-key/license"
        data = {"rawLicense": raw_license}
        return self.put(url, data=data, headers=app_headers)

    def disable_plugin(self, plugin_key: str):
        """
        Disable a plugin

        :param plugin_key:
        :return:
        """
        app_headers = {
            "X-Atlassian-Token": "no-check",
            "Content-Type": "application/vnd.atl.plugins+json",
        }
        url = f"rest/plugins/1.0/{plugin_key}-key"
        data = {"status": "disabled"}
        return self.put(url, data=data, headers=app_headers)

    def enable_plugin(self, plugin_key: str):
        """
        Enable a plugin

        :param plugin_key:
        :return:
        """
        app_headers = {
            "X-Atlassian-Token": "no-check",
            "Content-Type": "application/vnd.atl.plugins+json",
        }
        url = f"rest/plugins/1.0/{plugin_key}-key"
        data = {"status": "enabled"}
        return self.put(url, data=data, headers=app_headers)

    def page_exists(self, space_key, title, **kwargs):
        """Check if page exists."""
        try:
            result = self.get_page_by_title(space_key, title, **kwargs)
        except HTTPError as error:
            if error.response is not None and error.response.status_code == 404:
                return False
            raise
        return len(result.get("results", [])) > 0

    def blog_post_exists(self, space_key, title, **kwargs):
        """Check if blog post exists."""
        result = self.get_blog_post_by_title(space_key, title, **kwargs)
        return len(result.get("results", [])) > 0

    def get_content_id(self, space_key, title, content_type="page"):
        """Get content ID by title and space key."""
        if content_type == "page":
            result = self.get_page_by_title(space_key, title)
        elif content_type == "blogpost":
            result = self.get_blog_post_by_title(space_key, title)
        else:
            raise ValueError("content_type must be 'page' or 'blogpost'")

        results = result.get("results", [])
        if results:
            return results[0]["id"]
        return None

    def get_page_space(self, page_id):
        """Get space key from page ID."""
        params = {"expand": "space"}
        page = self.get(f"content/{page_id}", params=params)
        return page.get("space", {}).get("key")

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

    def get_page_child_count(self, page_id, type="page"):
        """Return the number of direct children of ``type``.

        Confluence returns the collection size when the corresponding child
        collection is expanded, so one content request is enough unless the
        children do not fit in one page. In that case they are paginated.
        """
        page = self.get_page_by_id(page_id, expand=f"children.{type}")
        collection = page.get("children", {}).get(type, {})
        size = collection.get("size")
        if size is None:
            size = len(collection.get("results", []))
        limit = collection.get("limit")
        if "next" in collection.get("_links", {}) or (limit and size >= limit):
            # size only counts the results in this page of the collection
            return sum(1 for _ in self._get_paged(f"rest/api/content/{page_id}/child/{type}"))
        return int(size)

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

    def get_child_pages(self, page_id, **kwargs):
        """
        Get child pages for the provided page_id

        :param page_id:
        :return:
        """
        if self.cloud:
            return self._get_with_query_kwargs(f"content/{page_id}/child/page", **kwargs)
        return self.get_page_child_by_type(page_id=page_id, type="page")

    def get_page_id(self, space, title, type="page"):
        """
        Get page ID by searching for it by space key and title - returns the ID from the first result or None if not found.

        :param space: SPACE key
        :param title: title
        :param type: type of content: Page or Blogpost. Defaults to page
        :return:
        """
        json_response = self.get_page_by_title(space, title, type=type)
        if json_response and "results" in json_response and len(json_response["results"]) > 0:
            return json_response["results"][0]["id"]
        return None

    def get_parent_content_id(self, page_id):
        """
        Provide parent content id from page id

        :type page_id: str
        :return:
        """
        parent_content_id = None
        try:
            parent_content_id = (self.get_page_by_id(page_id=page_id, expand="ancestors").get("ancestors") or {})[
                -1
            ].get("id") or None
        except (KeyError, IndexError, TypeError) as e:
            log.error(e)
        return parent_content_id

    def get_parent_content_title(self, page_id):
        """
        Provide parent content title from page id

        :type page_id: str
        :return:
        """
        parent_content_title = None
        try:
            parent_content_title = (self.get_page_by_id(page_id=page_id, expand="ancestors").get("ancestors") or {})[
                -1
            ].get("title") or None
        except (KeyError, IndexError, TypeError) as e:
            log.error(e)
        return parent_content_title

    def get_pages_by_title(self, space, title, start=0, limit=200, expand=None):
        """
        Provide pages by title search

        :param space: Space key
        :param title: Title of the page
        :param start: OPTIONAL: The start point of the collection to return. Default: None (0).
        :param limit: OPTIONAL: The limit of the number of labels to return, this may be restricted by
                            fixed system limits. Default: 200.
        :param expand: OPTIONAL: expand e.g. history
        :return: The JSON data returned from searched results the content endpoint, or the results of the
                 callback. Will raise requests.HTTPError on bad input, potentially.
                 If it has IndexError then return the None.
        """
        return self.get_page_by_title(space, title, start=start, limit=limit, expand=expand)

    def get_page_by_id(self, page_id, expand=None, status=None, version=None):
        """
        Returns a piece of Content.
        Example request URI(s):
        http://example.com/confluence/rest/api/content/1234?expand=space,body.view,version,container
        http://example.com/confluence/rest/api/content/1234?status=any

        :param page_id: Content ID
        :param status: (str) list of Content statuses to filter results on. Default value: [current]
        :param version: (int)
        :param expand: OPTIONAL: Default value: history,space,version
                       We can also specify some extensions such as extensions.inlineProperties
                       (for getting inline comment-specific properties) or extensions. Resolution
                       for the resolution status of each comment in the results
        :return:
        """
        params = {}
        if expand:
            params["expand"] = expand
        if status:
            params["status"] = status
        if version:
            params["version"] = version
        url = f"content/{page_id}"

        try:
            response = self.get(url, params=params)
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

    def get_tables_from_page(self, page_id):
        """Return a consistent table summary for a page.

        The returned dictionary always contains ``page_id``,
        ``number_of_tables_in_page``, and ``tables_content``. Empty pages and
        pages without tables return a count of zero and an empty list.
        """
        try:
            page_content = self.get_page_by_id(page_id, expand="body.storage")["body"]["storage"]["value"]
        except HTTPError as e:
            if e.response.status_code == 404:
                raise ApiError(
                    "There is no content with the given pageid, pageid params is not an integer "
                    "or the calling user does not have permission to view the page",
                    reason=e,
                )
            raise

        tables_raw = []
        if page_content:
            tables_raw = [
                [[cell.text for cell in row("th") + row("td")] for row in table("tr")]
                for table in BeautifulSoup(page_content, features="html.parser")("table")
            ]
        return {
            "page_id": page_id,
            "number_of_tables_in_page": len(tables_raw),
            "tables_content": tables_raw,
        }

    def scrap_regex_from_page(self, page_id, regex):
        """
        Method scraps regex patterns from a Confluence page_id.

        :param page_id: The ID of the Confluence page.
        :param regex: The regex pattern to scrape.
        :return: A list of regex matches.
        """
        regex_output = []
        try:
            page_output = self.get_page_by_id(page_id, expand="body.storage")["body"]["storage"]["value"]
            if page_output is not None:
                description_matches = [x.group(0) for x in re.finditer(regex, page_output)]
                if description_matches:
                    regex_output.extend(description_matches)
            return regex_output
        except HTTPError as e:
            if e.response.status_code == 404:
                # Raise ApiError as the documented reason is ambiguous
                log.error("couldn't find page_id : %s", page_id)
                raise ApiNotFoundError(
                    "There is no content with the given page id,"
                    "or the calling user does not have permission to view the page",
                    reason=e,
                )
            raise

    def get_page_labels(self, page_id, prefix=None, start=None, limit=None):
        """
        Returns the list of labels on a piece of Content.

        :param page_id: A string containing the id of the labels content container.
        :param prefix: OPTIONAL: The prefixes to filter the labels with {@see Label.Prefix}.
                                Default: None.
        :param start: OPTIONAL: The start point of the collection to return. Default: None (0).
        :param limit: OPTIONAL: The limit of the number of labels to return, this may be restricted by
                            fixed system limits. Default: 200.
        :return: The JSON data returned from the content/{id}/label endpoint, or the results of the
                 callback. Will raise requests.HTTPError on bad input, potentially.
        """
        url = f"rest/api/content/{page_id}/label"
        params = {}
        if prefix:
            params["prefix"] = prefix
        if start is not None:
            params["start"] = int(start)
        if limit is not None:
            params["limit"] = int(limit)

        try:
            response = self.get(url, params=params)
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

    def get_page_comments(
        self,
        content_id,
        expand=None,
        parent_version=None,
        start=0,
        limit=25,
        location=None,
        depth=None,
    ):
        """Return a page's comments through the separate comments endpoint.

        Comments are not included in :meth:`get_page_by_id`. To retrieve a
        rendered comment body and author metadata, use
        ``expand='body.view,history,version'``. The initial author is available
        in ``history.createdBy`` and the latest editor in ``version.by``.

        :param content_id: Page/content ID
        :param expand: Content expansions, for example
            ``body.view,history,version``. Inline-comment metadata can use
            ``extensions.inlineProperties,extensions.resolution``.
        :param parent_version: Filter comments for a parent version
        :param start: Page offset
        :param limit: Number of comments per response page
        :param location: ``inline`` to request inline comments
        :param depth: Nested comment depth
        :return: Paginated Confluence comment response
        """
        params = {"id": content_id, "start": start, "limit": limit}
        if expand:
            params["expand"] = expand
        if parent_version:
            params["parentVersion"] = parent_version
        if location:
            params["location"] = location
        if depth:
            params["depth"] = depth
        url = f"rest/api/content/{content_id}/child/comment"

        try:
            response = self.get(url, params=params)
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

    def get_draft_page_by_id(self, page_id, status="draft", expand=None):
        """
        Gets content by id with status = draft

        :param page_id: Content ID
        :param status: (str) list of content statuses to filter results on. Default value: [draft]
        :param expand: OPTIONAL: Default value: history,space,version
                       We can also specify some extensions such as extensions.inlineProperties
                       (for getting inline comment-specific properties) or extensions. Resolution
                       for the resolution status of each comment in the results
        :return:
        """
        # Version not passed since draft versions don't match the page and
        # operate differently between different collaborative modes
        return self.get_page_by_id(page_id=page_id, expand=expand, status=status)

    def get_all_pages_from_space_raw(
        self,
        space,
        start=0,
        limit=50,
        status=None,
        expand=None,
        content_type="page",
    ):
        """
        Get all pages from space

        :param space:
        :param start: OPTIONAL: The start point of the collection to return. Default: None (0).
        :param limit: OPTIONAL: The limit of the number of pages to return, this may be restricted by
                            fixed system limits. Default: 50
        :param status: OPTIONAL: list of statuses the content to be found is in.
                                 Defaults to current is not specified.
                                 If set to 'any', content in 'current' and 'trashed' status will be fetched.
                                 Does not support 'historical' status for now.
        :param expand: OPTIONAL: a comma separated list of properties to expand on the content.
                                 Default value: history,space,version.
        :param content_type: the content type to return. Default value: page. Valid values: page, blogpost.
        :return:
        """
        url = "rest/api/content"
        params = {}
        if space:
            params["spaceKey"] = space
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        if status:
            params["status"] = status
        if expand:
            params["expand"] = expand
        if content_type:
            params["type"] = content_type

        try:
            response = self.get(url, params=params)
        except HTTPError as e:
            if e.response.status_code == 404:
                raise ApiPermissionError(
                    "The calling user does not have permission to view the content",
                    reason=e,
                )

            raise

        return response

    def get_all_pages_from_space_as_generator(
        self,
        space,
        start=0,
        limit=50,
        status=None,
        expand="history,space,version",
        content_type="page",
    ):
        """
        Retrieve all pages from a Confluence space using pagination.

        :param space: The space key to fetch pages from.
        :param start: OPTIONAL: The starting point of the collection. Default: 0.
        :param limit: OPTIONAL: The maximum number of pages per request. Default: 50.
        :param status: OPTIONAL: Filter pages by status ('current', 'trashed', 'any'). Default: None.
        :param expand: OPTIONAL: Comma-separated list of properties to expand. Default: history,space,version.
        :param content_type: OPTIONAL: The content type to return ('page', 'blogpost'). Default: page.
        :return: Generator yielding pages one by one.
        """
        while True:
            # Fetch a single batch of pages
            response = self.get_all_pages_from_space_raw(
                space=space,
                start=start,
                limit=limit,
                status=status,
                expand=expand,
                content_type=content_type,
            )

            # Extract results from the response
            results = response.get("results", [])
            yield from results  # Yield each page individually

            # The server may cap the page size below the requested limit, so compare
            # against the limit it applied and advance by the number of results received.
            page_limit = response.get("limit") or limit
            if not results or len(results) < min(page_limit, limit):
                break
            start += len(results)

    @deprecated(version="2.4.2", reason="Use get_all_restrictions_for_content()")
    def get_all_restictions_for_content(self, content_id):
        """Let's use the get_all_restrictions_for_content()"""
        return self.get_all_restrictions_for_content(content_id=content_id)

    def get_all_restrictions_for_content(self, content_id):
        """
        Returns info about all restrictions by operation.

        :param content_id:
        :return: Return the raw json response
        """
        url = f"rest/api/content/{content_id}/restriction/byOperation"
        return self.get(url)

    def set_restrictions_for_content(self, content_id, restrictions):
        """Set page or blog-post restrictions using the REST API.

        ``restrictions`` is a list of ContentRestriction objects. Each
        supplied operation replaces its existing restrictions; operations not
        present in the list are unchanged. Supplying an empty ``user`` or
        ``group`` list clears that subject type for the operation.

        Example::

            [{
                "operation": "read",
                "restrictions": {
                    "user": [{"type": "known", "username": "alice"}],
                    "group": [{"type": "group", "name": "engineering"}],
                },
            }]
        """
        if not isinstance(restrictions, list):
            raise ApiValueError("restrictions must be a list of ContentRestriction objects")
        return self.put(f"rest/api/content/{content_id}/restriction", data=restrictions)

    def get_all_restrictions_from_page_json_rpc(self, page_id):
        """
        The JSON-RPC APIs for Confluence are provided here to help you browse and discover APIs you have access to.
        JSON-RPC APIs operate differently than REST APIs.
        To learn more about how to use these APIs,
        please refer to the Confluence JSON-RPC documentation on Atlassian Developers.
        """
        url = "rpc/json-rpc/confluenceservice-v2"
        data = {"jsonrpc": "2.0", "method": "getContentPermissionSets", "id": 9, "params": [page_id]}
        return self.post(url, data=data).get("result") or {}

    def update_restrictions_for_page_json_rpc(self, page_id, permission_type, content_permissions):
        """
        The JSON-RPC APIs for Confluence are provided here to help you browse and discover APIs you have access to.
        JSON-RPC APIs operate differently than REST APIs.
        To learn more about how to use these APIs,
        please refer to the Confluence JSON-RPC documentation on Atlassian Developers.
        """
        url = "rpc/json-rpc/confluenceservice-v2"
        data = {
            "jsonrpc": "2.0",
            "method": "setContentPermissions",
            "id": 9,
            "params": [page_id, permission_type, content_permissions],
        }
        return self.post(url, data=data).get("result") or {}

    def get_users_from_restricts_in_page_by_type(self, page_id: str, restriction_type: Literal["View", "Edit"]):
        page_name = self.get_page_by_id(page_id=page_id)["title"]
        restrictions_in_page = self.get_all_restrictions_from_page_json_rpc(page_id=page_id)
        try:
            if len(restrictions_in_page) > 0:
                users = []
                for restriction_type_in_page in restrictions_in_page:
                    if dict(restriction_type_in_page).get("type") == restriction_type:
                        users = dict(restriction_type_in_page).get("contentPermissions") or []
                return users
            else:
                raise JsonRPCRestrictionsError(
                    f'On page "{page_name}" has no restrictions type of "{restriction_type}"'
                )
        except JsonRPCError:
            raise

    def create_restricts_from_from_user(self, user_name: str, restriction_type: Literal["View", "Edit"]):
        content = {"type": restriction_type, "userName": user_name, "groupName": None}

        return content

    def add_user_in_restricted_page(self, user_name: str, page_id: str, restriction_type: Literal["View", "Edit"]):
        page_name = self.get_page_by_id(page_id=page_id).get("title")
        user_find_view_bool = False
        user_find_edit_bool = False
        users_content_view: list = self.get_users_from_restricts_in_page_by_type(
            page_id=page_id, restriction_type="View"
        )
        users_content_edit: list = self.get_users_from_restricts_in_page_by_type(
            page_id=page_id, restriction_type="Edit"
        )
        current_user_content_view: dict = self.create_restricts_from_from_user(
            user_name=user_name, restriction_type="View"
        )
        current_user_content_edit: dict = self.create_restricts_from_from_user(
            user_name=user_name, restriction_type="Edit"
        )
        try:
            if None not in [users_content_view, users_content_edit]:
                if users_content_view is not None:
                    for user in users_content_view:
                        if dict(user).get("userName") == current_user_content_view.get("userName"):
                            user_find_view_bool = True
                if users_content_edit is not None:
                    for user in users_content_edit:
                        if dict(user).get("userName") == current_user_content_edit.get("userName"):
                            user_find_edit_bool = True
                if restriction_type == "View":
                    if user_find_view_bool is False:
                        current_user_content = self.create_restricts_from_from_user(
                            user_name=user_name, restriction_type=restriction_type
                        )
                        users_content_view.append(current_user_content)
                        self.update_restrictions_for_page_json_rpc(
                            page_id=page_id,
                            permission_type=restriction_type,
                            content_permissions=users_content_view,
                        )
                    elif user_find_view_bool:
                        raise JsonRPCRestrictionsError(
                            f'User "{user_name}" already have restrictions type of "{restriction_type}" on page "{page_name}"'
                        )
                elif restriction_type == "Edit":
                    if not user_find_edit_bool:
                        current_user_content_view = self.create_restricts_from_from_user(
                            user_name=user_name, restriction_type="View"
                        )
                        current_user_content_edit = self.create_restricts_from_from_user(
                            user_name=user_name, restriction_type=restriction_type
                        )
                        users_content_edit.append(current_user_content_edit)
                        # Without View restrictions everybody can view the page, so do not add the first one here.
                        if users_content_view and not user_find_view_bool:
                            users_content_view.append(current_user_content_view)
                            self.update_restrictions_for_page_json_rpc(
                                page_id=page_id, permission_type="View", content_permissions=users_content_view
                            )
                        self.update_restrictions_for_page_json_rpc(
                            page_id=page_id, permission_type=restriction_type, content_permissions=users_content_edit
                        )
                        log.info(
                            f'User "{user_name}" granted restrictions type of "{restriction_type}" on page "{page_name}"'
                        )
                    elif user_find_edit_bool:
                        raise JsonRPCRestrictionsError(
                            f'User "{user_name}" already have restrictions type of "{restriction_type}" on page "{page_name}"'
                        )
        except JsonRPCError:
            raise
        except Exception as e:
            log.error(e)
            raise

    def remove_user_from_restricted_page(self, user_name: str, page_id: str):
        page_name = self.get_page_by_id(page_id=page_id).get("title")
        users_content_view: list = self.get_users_from_restricts_in_page_by_type(
            page_id=page_id, restriction_type="View"
        )
        users_content_edit: list = self.get_users_from_restricts_in_page_by_type(
            page_id=page_id, restriction_type="Edit"
        )
        current_user_content_view = self.create_restricts_from_from_user(user_name=user_name, restriction_type="View")
        current_user_content_edit = self.create_restricts_from_from_user(user_name=user_name, restriction_type="Edit")
        remaining_view = [
            user
            for user in users_content_view
            if dict(user).get("userName") != current_user_content_view.get("userName")
        ]
        remaining_edit = [
            user
            for user in users_content_edit
            if dict(user).get("userName") != current_user_content_edit.get("userName")
        ]
        user_find_bool = remaining_view != users_content_view or remaining_edit != users_content_edit
        try:
            if user_find_bool:
                if remaining_view != users_content_view:
                    self.update_restrictions_for_page_json_rpc(
                        page_id=page_id, permission_type="View", content_permissions=remaining_view
                    )
                if remaining_edit != users_content_edit:
                    self.update_restrictions_for_page_json_rpc(
                        page_id=page_id, permission_type="Edit", content_permissions=remaining_edit
                    )
                log.info(f'User "{user_name}" has been deleted from restrictions on page "{page_name}"')
            elif not user_find_bool:
                raise JsonRPCRestrictionsError(
                    f'User "{user_name}" has not founded in restrictions on page "{page_name}"'
                )
        except JsonRPCError:
            raise

    def move_page(
        self,
        space_key,
        page_id,
        target_id=None,
        target_title=None,
        position="append",
    ):
        """
        Move page method

        :param space_key:
        :param page_id:
        :param target_title:
        :param target_id:
        :param position: topLevel or append , above, below
        :return:
        """
        url = "/pages/movepage.action"
        params = {"spaceKey": space_key, "pageId": page_id}
        if target_title:
            params["targetTitle"] = target_title
        if target_id:
            params["targetId"] = target_id
        if position:
            params["position"] = position
        return self.post(url, params=params, headers=self.no_check_headers)

    def remove_page_from_trash(self, page_id):
        """
        This method removes a page from trash

        :param page_id:
        :return:
        """
        return self.remove_page(page_id=page_id, status="trashed")

    def remove_page_as_draft(self, page_id):
        """
        This method removes a page from trash if it is a draft

        :param page_id:
        :return:
        """
        return self.remove_page(page_id=page_id, status="draft")

    def remove_content(self, content_id):
        """
        Remove any content

        :param content_id:
        :return:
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
            # Fetch every child before deleting any of them. Confluence uses
            # offset pagination for this resource; deleting a child while
            # consuming the generator changes the collection and can make a
            # subsequent offset skip pages shifted earlier in the collection.
            children_pages = list(self.get_page_child_by_type(page_id))
            for children_page in children_pages:
                self.remove_page(children_page.get("id"), status, recursive)
        params = {}
        if status:
            params["status"] = status

        try:
            response = self.delete(url, params=params, advanced_mode=True)
            # advanced_mode skips the status check, so the errors below would never be raised.
            if not self.advanced_mode:
                self.raise_for_status(response)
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
        """
        Create page from scratch

        :param space: **space key**, not the display name. Personal-space keys
            commonly look like ``~<account-id>``.
        :param title: page title
        :param body: page body in the selected representation
        :param parent_id: optional parent page ID
        :param type: content type; normally ``"page"``
        :param representation: OPTIONAL: either Confluence 'storage' or 'wiki' markup format
        :param editor: OPTIONAL: v2 to be created in the new editor
        :param full_width: DEFAULT: False
        :param status: either 'current' or 'draft'
        :param version_comment: optional message recorded with the first page version
        :return:
        """
        log.info('Creating %s "%s" -> "%s"', type, space, title)
        url = "rest/api/content/"
        data = {
            "type": type,
            "title": title,
            "status": status,
            "space": {"key": space},
            "body": self._create_body(body, representation),
            "metadata": {"properties": {}},
        }
        if parent_id:
            data["ancestors"] = [{"type": type, "id": parent_id}]
        if version_comment is not None:
            data["version"] = {"message": version_comment}
        if editor is not None and editor in ["v1", "v2"]:
            data["metadata"]["properties"]["editor"] = {"value": editor}
        if full_width is True:
            data["metadata"]["properties"]["content-appearance-draft"] = {"value": "full-width"}
            data["metadata"]["properties"]["content-appearance-published"] = {"value": "full-width"}
        else:
            data["metadata"]["properties"]["content-appearance-draft"] = {"value": "fixed-width"}
            data["metadata"]["properties"]["content-appearance-published"] = {"value": "fixed-width"}

        try:
            response = self.post(url, data=data)
        except HTTPError as e:
            if e.response.status_code == 403:
                raise ApiPermissionError(
                    f"Cannot create a page in space '{space}'. Use the space key "
                    "(not its display name), then verify the API user has "
                    "permission to create pages in that space.",
                    reason=e,
                )
            if e.response.status_code == 404:
                raise ApiPermissionError(
                    "The calling user does not have permission to view the content",
                    reason=e,
                )

            raise

        return response

    # Attribute Management
    def add_comment(self, page_id, text):
        """
        Add comment into page

        :param page_id
        :param text
        """
        data = {
            "type": "comment",
            "container": {"id": page_id, "type": "page", "status": "current"},
            "body": self._create_body(text, "storage"),
        }

        try:
            response = self.post("rest/api/content/", data=data)
        except HTTPError as e:
            if e.response.status_code == 404:
                raise ApiPermissionError(
                    "The calling user does not have permission to view the content",
                    reason=e,
                )

            raise

        return response

    # Inline comment management
    # These endpoints are used by the Confluence Server/Data Center web UI,
    # but are not part of Atlassian's documented REST API.
    _inline_comments_resource = "rest/inlinecomments/1.0/comments"

    def get_inline_comments(self, page_id):
        """Return the inline annotations anchored in a page's body.

        This uses Confluence Server/Data Center's undocumented inline-comment
        plugin endpoint.  Its response shape is intentionally returned
        unchanged because it varies between Confluence releases.

        :param page_id: ID of the page containing the annotations.
        """
        return self.get(self._inline_comments_resource, params={"containerId": page_id})

    def add_inline_comment(
        self,
        page_id,
        selection,
        body,
        match_index=0,
        num_matches=1,
        serialized_highlights="",
        last_fetch_time=None,
    ):
        """Create an inline annotation anchored to selected page text.

        ``selection`` must exactly match text in the current page body.
        ``match_index`` selects which matching occurrence should be annotated.
        Confluence creates the marker in storage automatically; callers must
        not update the page body or version themselves.

        This is an undocumented Server/Data Center UI endpoint.
        """
        if not selection or not isinstance(selection, str):
            raise ApiValueError("selection must be a non-empty string")
        if not body or not isinstance(body, str):
            raise ApiValueError("body must be a non-empty storage-format string")
        if not isinstance(match_index, int) or match_index < 0:
            raise ApiValueError("match_index must be a non-negative integer")
        if not isinstance(num_matches, int) or num_matches < 1:
            raise ApiValueError("num_matches must be a positive integer")

        data = {
            "containerId": page_id,
            "body": body,
            "originalSelection": selection,
            "matchIndex": match_index,
            "numMatches": num_matches,
            "lastFetchTime": int(time.time() * 1000) if last_fetch_time is None else last_fetch_time,
            "serializedHighlights": serialized_highlights,
        }
        return self.post(self._inline_comments_resource, data=data)

    def reply_to_inline_comment(self, page_id, comment_id, body):
        """Reply to an inline annotation using the regular content API.

        This is supported by Confluence's comment hierarchy even though the
        annotation itself originates from the inline-comments plugin endpoint.
        """
        if not body or not isinstance(body, str):
            raise ApiValueError("body must be a non-empty storage-format string")

        data = {
            "type": "comment",
            "container": {"id": page_id, "type": "page", "status": "current"},
            "ancestors": [{"id": comment_id}],
            "body": self._create_body(body, "storage"),
        }
        return self.post("rest/api/content", data=data)

    def resolve_inline_comment(self, page_id, comment_id, resolved=True, dangling=False):
        """Resolve or reopen an inline annotation.

        The plugin requires the complete annotation object in the PUT payload,
        so the method first retrieves annotations for ``page_id``.  ``dangling``
        should be true only when the annotation no longer has a valid anchor.

        This is an undocumented Server/Data Center UI endpoint.
        """
        comments = self.get_inline_comments(page_id)
        if isinstance(comments, dict):
            comments = comments.get("results", comments.get("comments", []))
        if not isinstance(comments, list):
            raise ApiError("Confluence returned an unexpected inline comments response")

        comment = next((item for item in comments if str(item.get("id")) == str(comment_id)), None)
        if comment is None:
            raise ApiNotFoundError(f"Inline comment '{comment_id}' was not found on page '{page_id}'")

        data = dict(comment)
        data.update(
            {
                "containerId": data.get("containerId", page_id),
                "lastFetchTime": data.get("lastFetchTime", int(time.time() * 1000)),
                "serializedHighlights": data.get("serializedHighlights", ""),
                "deleted": data.get("deleted", False),
                "active": data.get("active", True),
            }
        )
        resolve_path = (
            f"{self._inline_comments_resource}/{comment_id}/resolve/"
            f"{str(bool(resolved)).lower()}/dangling/{str(bool(dangling)).lower()}"
        )
        return self.put(resolve_path, data=data)

    # Like management
    # These endpoints are used by the Confluence Server/Data Center web UI,
    # but are not part of Atlassian's documented REST API.
    _likes_resource = "rest/likes/1.0/content"

    def get_likes(self, content_id):
        """Return likes for a page, blog post, or comment.

        The raw UI endpoint response includes both ``content_type`` and
        ``content_id``.  This is an undocumented Server/Data Center endpoint.
        """
        return self.get(f"{self._likes_resource}/{content_id}/likes")

    def add_like(self, content_id, username=None):
        """Like content as ``username`` or the configured authenticated user.

        The operation is idempotent: when Confluence reports that the user has
        already liked the content, the current like list is returned instead of
        surfacing its otherwise ambiguous HTTP 400 response.
        """
        username = username or self.username
        if not username:
            raise ApiValueError("username is required when the client has no configured username")

        try:
            return self.post(f"{self._likes_resource}/{content_id}/likes", data={"username": username})
        except HTTPError as error:
            response = error.response
            message = response.text.lower() if response is not None else ""
            if response is not None and response.status_code == 400 and "cannot be liked" in message:
                return self.get_likes(content_id)
            raise

    def remove_like(self, content_id):
        """Remove the authenticated user's like from content.

        This is an undocumented Server/Data Center UI endpoint.  Confluence
        determines the like to remove from the authenticated user.
        """
        return self.delete(f"{self._likes_resource}/{content_id}/likes")

    def attach_content(
        self,
        content,
        name,
        content_type="application/binary",
        page_id=None,
        title=None,
        space=None,
        comment=None,
    ):
        """
        Attach (upload) a file to a page, if it exists it will update automatically the
        version the new file and keep the old one.

        :param title: The page name
        :type  title: ``str``
        :param space: The space name
        :type  space: ``str``
        :param page_id: The page id to which we would like to upload the file
        :type  page_id: ``str``
        :param name: The name of the attachment
        :type  name: ``str``
        :param content: Contains the content which should be uploaded
        :type  content: ``binary``
        :param content_type: Specify the HTTP content type.
                The default is "application/binary"
        :type  content_type: ``str``
        :param comment: A comment describing this upload/file
        :type  comment: ``str``
        :return: The attachment response.
        :raises ApiNotFoundError: If no page ID is supplied and the title cannot
            be resolved in the requested space.
        """
        # Confluence attachment names are filenames, not paths. Normalize both
        # POSIX and Windows separators before Confluence can silently collapse
        # them into an existing basename.
        name = str(name).replace("\\", "/").rsplit("/", 1)[-1]
        if not name:
            raise ApiValueError("Attachment name must contain a filename")
        page_id = self.get_page_id(space=space, title=title) if page_id is None else page_id
        type = "attachment"
        if page_id is not None:
            comment = comment if comment else f"Uploaded {name}."
            data = {
                "type": type,
                "fileName": name,
                "contentType": content_type,
                "comment": comment,
                "minorEdit": "true",
            }
            headers = {
                "X-Atlassian-Token": "no-check",
                "Accept": "application/json",
            }
            path = f"rest/api/content/{page_id}/child/attachment"

            try:
                # Confluence Server doesn't support PUT on the child/attachment endpoint.
                # We need to check if the attachment exists first, then create or update accordingly.
                # GET existing attachment to check if it exists. Filter by name: the
                # unfiltered list is paginated (50 per page by default) and may miss it.
                existing_attachment = None
                try:
                    attachments = self.get(path=path, headers=headers, params={"filename": name})
                    if "results" in attachments:
                        for attachment in attachments["results"]:
                            if attachment.get("title") == name:
                                existing_attachment = attachment
                                break
                except HTTPError as e:
                    if e.response is not None and e.response.status_code == 404:
                        pass
                    else:
                        raise

                if existing_attachment:
                    # Update existing attachment on the specific attachment ID. Server/Data Center
                    # only accepts POST on the data path below the child, whatever api_version is set.
                    attachment_id = existing_attachment["id"]
                    update_path = f"{path}/{attachment_id}/data"
                    response = self.post(
                        path=update_path,
                        data=data,
                        headers=headers,
                        files={"file": (name, content, content_type)},
                    )
                else:
                    # Create new attachment using POST
                    response = self.post(
                        path=path,
                        data=data,
                        headers=headers,
                        files={"file": (name, content, content_type)},
                    )
            except HTTPError as e:
                if e.response.status_code == 403:
                    # Raise ApiError as the documented reason is ambiguous
                    raise ApiError(
                        "Attachments are disabled or the calling user does "
                        "not have permission to add attachments to this content",
                        reason=e,
                    )
                if e.response.status_code == 404:
                    # Raise ApiError as the documented reason is ambiguous
                    raise ApiError(
                        "The requested content is not found, the user does not have "
                        "permission to view it, or the attachments exceeds the maximum "
                        "configured attachment size",
                        reason=e,
                    )

                raise

            return response
        else:
            raise ApiNotFoundError("No page ID was supplied and the target page could not be found")

    def attach_file(
        self,
        filename,
        name=None,
        content_type=None,
        page_id=None,
        title=None,
        space=None,
        comment=None,
    ):
        """
        Attach (upload) a file to a page, if it exists it will update automatically the
        version the new file and keep the old one.

        :param title: The page name
        :type  title: ``str``
        :param space: The space name
        :type  space: ``str``
        :param page_id: The page id to which we would like to upload the file
        :type  page_id: ``str``
        :param filename: The file to upload (Specifies the content)
        :type  filename: ``str``
        :param name: Specifies name of the attachment. This parameter is optional.
                     Is no name give the file name is used as name
        :type  name: ``str``
        :param content_type: Specify the HTTP content type. The default is
                            The default is "application/binary"
        :type  content_type: ``str``
        :param comment: A comment describing this upload/file
        :type  comment: ``str``
        """
        # get base name of the file to get the attachment from confluence.
        if name is None:
            name = os.path.basename(filename)
        if content_type is None:
            extension = os.path.splitext(filename)[-1]
            content_type = self.content_types.get(extension, "application/binary")

        with open(filename, "rb") as infile:
            return self.attach_content(
                infile,
                name,
                content_type,
                page_id=page_id,
                title=title,
                space=space,
                comment=comment,
            )

    def download_attachments_from_page(
        self, page_id, path=None, start=0, limit=50, filename=None, to_memory=False, download_path=None
    ):
        """
        Downloads attachments from a Confluence page. Supports downloading all files or a specific file.
        Files can either be saved to disk or returned as BytesIO objects for in-memory handling.

        :param page_id: str
            The ID of the Confluence page to fetch attachments from.
        :param path: str, optional
            Directory where attachments will be saved. If None, defaults to the current working directory.
            Ignored if `to_memory` is True.
        :param download_path: str, optional
            Deprecated alias for ``path`` retained for callers of older
            documentation. Do not pass both names with different values.
        :param start: int, optional
            The start point for paginated attachment fetching. Default is 0. Ignored if `filename` is specified.
        :param limit: int, optional
            The maximum number of attachments to fetch per request. Default is 50. Ignored if `filename` is specified.
        :param filename: str, optional
            The name of a specific file to download. If provided, only this file will be fetched.
        :param to_memory: bool, optional
            If True, attachments are returned as a dictionary of {filename: BytesIO object}.
            If False, files are written to the specified directory on disk.
        :return:
            - If `to_memory` is True, returns a dictionary {filename: BytesIO object}.
            - If `to_memory` is False, returns a summary dict: {"attachments_downloaded": int, "path": str}.
        :raises:
            - FileNotFoundError: If the specified path does not exist.
            - PermissionError: If there are permission issues with the specified path.
            - requests.HTTPError: If the HTTP request to fetch an attachment fails.
            - Exception: For any unexpected errors.
        """
        if download_path is not None:
            if path is not None and path != download_path:
                raise ApiValueError("Specify only one of path or download_path")
            path = download_path

        # Default path to current working directory if not provided
        if not to_memory and path is None:
            path = os.getcwd()

        try:
            # Fetch attachments based on the specified parameters
            if filename:
                # Fetch specific file by filename
                attachments = self.get_attachments_from_content(page_id=page_id, filename=filename)["results"]
                if not attachments:
                    return {} if to_memory else {"attachments_downloaded": 0, "path": path}
            else:
                # Fetch all attachment pages. Confluence defaults to 50 results,
                # so a single request silently omits attachments on larger pages.
                attachments = []
                current_start = start
                while True:
                    attachment_page = self.get_attachments_from_content(
                        page_id=page_id, start=current_start, limit=limit
                    )
                    page_results = attachment_page.get("results", [])
                    attachments.extend(page_results)

                    total_size = attachment_page.get("totalSize")
                    if not page_results or (total_size is not None and current_start + len(page_results) >= total_size):
                        break
                    # The server may cap the page size below the requested limit
                    page_limit = attachment_page.get("limit") or limit
                    if total_size is None and len(page_results) < page_limit:
                        break
                    current_start += len(page_results)
                if not attachments:
                    return {} if to_memory else {"attachments_downloaded": 0, "path": path}

            # Prepare to handle downloads
            downloaded_files = {}
            for attachment in attachments:
                file_name = attachment["title"] or attachment["id"]  # Use attachment ID if title is unavailable
                if self.cloud:
                    # ``_links.download`` points to the deprecated Cloud
                    # attachment download route.  Use the supported REST
                    # content-attachment endpoint instead.
                    download_link = f"rest/api/content/{page_id}/child/attachment/{attachment['id']}/download"
                else:
                    download_link = attachment["_links"]["download"]
                # Fetch the file content
                response = self.get(str(download_link), not_json_response=True)

                if to_memory:
                    # Store in BytesIO object
                    file_obj = io.BytesIO(response)
                    downloaded_files[file_name] = file_obj
                else:
                    # Sanitize filename if needed
                    if re.search(r'[<>:"/\\|?*\x00-\x1F]', file_name):
                        sanitized = re.sub(r'[<>:"/\\|?*\x00-\x1F]', "_", file_name)
                        warnings.warn(
                            f"File name '{file_name}' contained invalid characters and was renamed to '{sanitized}'.",
                            UserWarning,
                        )
                        file_name = sanitized
                    file_path = os.path.join(path, file_name)
                    with open(file_path, "wb") as file:
                        file.write(response)

            # Return results based on storage mode
            if to_memory:
                return downloaded_files
            else:
                return {"attachments_downloaded": len(attachments), "path": path}
        except (FileNotFoundError, NotADirectoryError):
            raise FileNotFoundError(f"The directory '{path}' does not exist.")
        except PermissionError:
            raise PermissionError(f"Permission denied when trying to save files to '{path}'.")
        except requests.HTTPError as http_err:
            raise requests.HTTPError(
                f"HTTP error occurred while downloading attachments: {http_err}",
                response=http_err.response,
                request=http_err.request,
            )
        except Exception as err:
            raise Exception(f"An unexpected error occurred: {err}") from err

    def delete_attachment_by_id(self, attachment_id, version):
        """
        Remove completely a file if version is None or delete version

        :param attachment_id:
        :param version: file version
        :return:
        """
        if self.cloud:
            url = f"rest/api/content/{attachment_id}/version/{version}"
        else:
            url = f"rest/experimental/content/{attachment_id}/version/{version}"
        return self.delete(url)

    def move_or_update_attachment_json_rpc(
        self,
        originalContentId: str,
        originalName: str,
        newContentEntityId: Optional[str] = None,
        newName: Optional[str] = None,
    ):
        """
        Move attachment from source confluence page to destination confluence page optionally with new title
        OR
        Just update attachment from source confluence page with new title
        via JSON-RPC.

        :param str originalContentId: confluence source page id
        :param str newContentEntityId: confluence destination page id
        :param str originalName: source attachment title
        :param str newName: new attachment title
        """
        if self.api_version == "cloud" or self.cloud:
            return {}
        url = "rpc/json-rpc/confluenceservice-v2"
        data = {
            "jsonrpc": "2.0",
            "method": "moveAttachment",
            "id": 9,
            "params": [originalContentId, originalName, newContentEntityId, newName],
        }

        response = self.post(url, data=data)
        return (response or {}).get("result") or {}

    def remove_page_attachment_keep_version(self, page_id, filename, keep_last_versions):
        """
        Keep last versions

        :param filename:
        :param page_id:
        :param keep_last_versions:
        :return:
        """
        results = self.get_attachments_from_content(page_id=page_id, expand="version", filename=filename).get("results")
        if not results:
            raise ApiNotFoundError(f"No attachment named {filename} found on page {page_id}")
        attachment = results[0]
        attachment_versions = self.get_attachment_history(attachment.get("id"))
        while len(attachment_versions) > keep_last_versions:
            remove_version_attachment_number = attachment_versions[keep_last_versions].get("number")
            self.delete_attachment_by_id(
                attachment_id=attachment.get("id"),
                version=remove_version_attachment_number,
            )
            log.info(
                "Removed oldest version for %s, now versions equal more than %s",
                attachment.get("title"),
                len(attachment_versions),
            )
            attachment_versions = self.get_attachment_history(attachment.get("id"))
        log.info("Kept versions %s for %s", keep_last_versions, attachment.get("title"))

    def get_attachment_history(self, attachment_id, limit=200, start=0):
        """
        Get attachment history

        :param attachment_id
        :param limit
        :param start
        :return
        """
        params = {"limit": limit, "start": start}
        if self.cloud:
            url = f"rest/api/content/{attachment_id}/version"
        else:
            url = f"rest/experimental/content/{attachment_id}/version"
        return (self.get(url, params=params) or {}).get("results")

    # @todo prepare more attachments info
    def get_attachments_from_content(
        self,
        page_id,
        start=0,
        limit=50,
        expand=None,
        filename=None,
        media_type=None,
    ):
        """
        Get attachments for page

        :param page_id:
        :param start:
        :param limit:
        :param expand:
        :param filename:
        :param media_type:
        :return:
        """
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        if expand:
            params["expand"] = expand
        if filename:
            params["filename"] = filename
        if media_type:
            params["mediaType"] = media_type
        url = f"rest/api/content/{page_id}/child/attachment"

        try:
            response = self.get(url, params=params)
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

    def remove_page_label(self, page_id: str, label: str):
        """
        Delete Confluence page label

        :param page_id: content_id format
        :param label: label name
        :return:
        """
        url = f"rest/api/content/{page_id}/label"
        params = {"id": page_id, "name": label}

        try:
            response = self.delete(path=url, params=params)
        except HTTPError as e:
            if e.response is not None and e.response.status_code == 403:
                raise ApiPermissionError(
                    "The user has view permission, " "but no edit permission to the content",
                    reason=e,
                )
            if e.response is not None and e.response.status_code == 404:
                # Raise ApiError as the documented reason is ambiguous
                raise ApiError(
                    "The content or label doesn't exist, "
                    "or the calling user doesn't have view permission to the content",
                    reason=e,
                )

            raise

        return response

    def history(self, page_id):
        url = f"content/{page_id}/history"
        try:
            response = self.get(url)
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

    def get_content_history(self, content_id):
        return self.history(content_id)

    def iter_page_versions(self, page_id, limit=200, expand=None):
        """Yield every version of a Server/Data Center page.

        The dedicated ``content/{id}/version`` endpoint is paginated. This
        method follows its links lazily, avoiding one request per version.
        """
        params = {"limit": int(limit)}
        if expand is not None:
            params["expand"] = expand
        return self._get_paged(f"content/{page_id}/version", params=params)

    def get_all_page_versions(self, page_id, limit=200, expand=None):
        """Return every version of a Server/Data Center page as a list."""
        return list(self.iter_page_versions(page_id, limit=limit, expand=expand))

    def get_content_history_by_version_number(self, content_id, version_number, expand=None):
        """
        Get content history by version number

        :param content_id:
        :param version_number:
        :return:
        """
        # The experimental endpoint was retired by recent Server/Data Center
        # releases. Cloud and Server/Data Center now expose this operation at
        # the same REST API path.
        params = {"expand": expand} if expand is not None else {}
        return self.get(f"content/{content_id}/version/{version_number}", params=params)

    def get_page_version_contributors(self, page_id, version_number):
        """Return every known contributor to a page revision.

        Collaborative-editing revisions expose a ``collaborators`` collection.
        Older Confluence releases expose only ``by``; in that case the saving
        author is returned as a one-item list.
        """
        version = self.get_content_history_by_version_number(page_id, version_number, expand="collaborators")
        collaborators = version.get("collaborators") or version.get("version", {}).get("collaborators")
        if isinstance(collaborators, dict):
            collaborators = collaborators.get("users") or collaborators.get("results") or []
        if isinstance(collaborators, list):
            return collaborators

        author = version.get("by") or version.get("version", {}).get("by")
        return [author] if author else []

    def remove_content_history(self, page_id, version_number):
        """
        Remove content history. It works as experimental method

        :param page_id:
        :param version_number: version number
        :return:
        """
        return self.delete(f"content/{page_id}/version/{version_number}")

    def remove_page_history(self, page_id, version_number):
        """
        Remove content history. It works as experimental method

        :param page_id:
        :param version_number: version number
        :return:
        """
        self.remove_content_history(page_id, version_number)

    def remove_content_history_in_cloud(self, page_id, version_id):
        """
        Remove content history. It works in CLOUD

        :param page_id:
        :param version_id:
        :return:
        """
        return self.remove_content_history(page_id, version_id)

    def remove_page_history_keep_version(self, page_id, keep_last_versions):
        """
        Remove the oldest page versions while retaining the requested number of
        newest versions.

        Confluence version numbers are immutable: deleting version 1 does not
        cause version 2 to become version 1.  Delete each obsolete version
        number exactly once rather than repeatedly deleting version 1.

        :param page_id: Page whose history should be pruned.
        :param keep_last_versions: Number of latest versions to retain. Must be
            a positive integer.
        """
        if not isinstance(keep_last_versions, int) or isinstance(keep_last_versions, bool) or keep_last_versions < 1:
            raise ValueError("keep_last_versions must be a positive integer")

        page = self.get_page_by_id(page_id=page_id, expand="version")
        page_number = page.get("version", {}).get("number")
        if not isinstance(page_number, int):
            raise ValueError("Page response does not contain a valid version number")

        for version_number in range(1, max(page_number - keep_last_versions, 0) + 1):
            try:
                self.remove_page_history(page_id=page_id, version_number=version_number)
            except HTTPError as error:
                # Version numbers are immutable and may contain gaps when a
                # previous run already deleted an older version. That is a
                # successful pruning outcome, not a fatal error.
                if error.response is None or error.response.status_code != 404:
                    raise
                log.debug("Version %s for %s is already absent", version_number, page_id)
                continue
            log.info("Removed version %s for %s", version_number, page.get("title"))
        log.info("Kept versions %s for %s", keep_last_versions, page.get("title"))

    def has_unknown_attachment_error(self, page_id):
        """
        Check has unknown attachment error on page

        :param page_id:
        :return:
        """
        unknown_attachment_identifier = "plugins/servlet/confluence/placeholder/unknown-attachment"
        result = self.get_page_by_id(page_id, expand="body.view")
        if len(result) == 0:
            return ""
        body = ((result.get("body") or {}).get("view") or {}).get("value") or {}
        if unknown_attachment_identifier in body:
            return result.get("_links").get("base") + result.get("_links").get("tinyui")
        return ""

    def is_page_content_is_already_updated(self, page_id, body, title=None):
        """
        Compare content and check is already updated or not

        :param page_id: Content ID for retrieve storage value
        :param body: Body for compare it
        :param title: Title to compare
        :return: True if the same
        """
        if title:
            confluence_content = self.get_page_by_id(page_id)
            if self.advanced_mode:
                confluence_content = confluence_content.json() or {}
            current_title = confluence_content.get("title", None)
            if title != current_title:
                log.info("Title of %s is different", page_id)
                return False

        if self.advanced_mode:
            confluence_content = (
                (self.get_page_by_id(page_id, expand="body.storage").json() or {}).get("body") or {}
            ).get("storage") or {}
        else:
            confluence_content = ((self.get_page_by_id(page_id, expand="body.storage") or {}).get("body") or {}).get(
                "storage"
            ) or {}

        confluence_body_content = confluence_content.get("value")

        if confluence_body_content:
            # @todo move into utils
            confluence_body_content = utils.symbol_normalizer(confluence_body_content)

        log.debug('Old Content: """%s"""', confluence_body_content)
        log.debug('New Content: """%s"""', body)

        if confluence_body_content is not None and confluence_body_content.strip().lower() == body.strip().lower():
            log.info("Content of %s is exactly the same", page_id)
            return True
        else:
            log.info("Content of %s differs", page_id)
            return False

    def update_existing_page(
        self,
        page_id,
        title,
        body,
        type="page",
        representation="storage",
        minor_edit=False,
        version_comment=None,
        full_width=False,
    ):
        """Backward-compatible alias for :meth:`update_page`.

        ``body`` is sent unchanged.  In particular, callers updating a table
        that contains Confluence image macros must retain the original storage
        markup.  ``pandas.read_html`` cannot preserve those macros and its
        subsequent ``to_html`` output may replace image cells with ``NaN``.
        """
        return self.update_page(
            page_id=page_id,
            title=title,
            body=body,
            type=type,
            representation=representation,
            minor_edit=minor_edit,
            version_comment=version_comment,
            full_width=full_width,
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
        """
        Update an existing page.

        ``body`` must be Confluence storage XHTML when ``representation`` is
        ``"storage"`` (the default), not arbitrary browser HTML. Escape only
        dynamic text or attribute values; do not escape the complete markup or
        Confluence macros. A literal ``&`` in text must be ``&amp;``. Existing
        entities such as ``&quot;`` must not be escaped a second time.

        :param page_id: existing Confluence page ID
        :param title: page title
        :param body: storage XHTML or wiki markup matching ``representation``
        :param parent_id: optional parent page ID; omit to retain the parent
        :param type: content type; normally ``"page"``
        :param representation: ``"storage"`` for editable storage XHTML or
            ``"wiki"`` for legacy wiki markup
        :param minor_edit: Indicates whether to notify watchers about changes.
            If False then notifications will be sent.
        :param version_comment: Version comment
        :param always_update: Whether always to update (suppress content check)
        :param full_width: OPTIONAL: Default False
        :return: The updated page response.
        :raises ApiNotFoundError: If the page cannot be found while retrieving
            its current version.
        """
        # update current page
        params = {"status": "current"}
        log.info('Updating %s "%s" with %s', type, title, parent_id)

        if not always_update and body is not None and self.is_page_content_is_already_updated(page_id, body, title):
            return self.get_page_by_id(page_id)

        try:
            if self.advanced_mode:
                version = self.history(page_id).json()["lastUpdated"]["number"] + 1
            else:
                version = self.history(page_id)["lastUpdated"]["number"] + 1
        except (IndexError, TypeError) as e:
            raise ApiNotFoundError(f"Can't find '{title}' {type}!") from e

        data = {
            "id": page_id,
            "type": type,
            "title": title,
            "version": {"number": version, "minorEdit": minor_edit},
            "metadata": {"properties": {}},
        }
        if body is not None:
            data["body"] = self._create_body(body, representation)

        if parent_id:
            data["ancestors"] = [{"type": "page", "id": parent_id}]
        if version_comment:
            data["version"]["message"] = version_comment

        if full_width is True:
            data["metadata"]["properties"]["content-appearance-draft"] = {"value": "full-width"}
            data["metadata"]["properties"]["content-appearance-published"] = {"value": "full-width"}
        else:
            data["metadata"]["properties"]["content-appearance-draft"] = {"value": "fixed-width"}
            data["metadata"]["properties"]["content-appearance-published"] = {"value": "fixed-width"}
        try:
            response = self.put(
                f"content/{page_id}",
                data=data,
                params=params,
            )
        except HTTPError as e:
            if e.response.status_code == 400:
                raise ApiValueError(
                    "Confluence rejected the page update. Verify that the page "
                    "is current and that body is valid storage XHTML: preserve "
                    "Confluence macros, escape dynamic '&' as '&amp;', and do "
                    "not escape the complete document or existing entities.",
                    reason=e,
                )
            if e.response.status_code == 404:
                raise ApiNotFoundError("Can not find draft with current content", reason=e)

            raise

        return response

    def _insert_to_existing_page(
        self,
        page_id,
        title,
        insert_body,
        parent_id=None,
        type="page",
        representation="storage",
        minor_edit=False,
        version_comment=None,
        top_of_page=False,
    ):
        """
        Insert body to a page if already exist

        :param parent_id:
        :param page_id:
        :param title:
        :param insert_body:
        :param type:
        :param representation: OPTIONAL: either Confluence 'storage' or 'wiki' markup format
        :param minor_edit: Indicates whether to notify watchers about changes.
            If False then notifications will be sent.
        :param top_of_page: Option to add the content to the end of page body
        :return:
        """
        log.info('Updating %s "%s"', type, title)
        # update current page
        params = {"status": "current"}

        if self.is_page_content_is_already_updated(page_id, insert_body, title):
            return self.get_page_by_id(page_id)
        else:
            version = self.history(page_id)["lastUpdated"]["number"] + 1
            previous_body = (
                (self.get_page_by_id(page_id, expand="body.storage").get("body") or {}).get("storage").get("value")
            )
            previous_body = previous_body.replace("&oacute;", "ó")
            body = insert_body + previous_body if top_of_page else previous_body + insert_body
            data = {
                "id": page_id,
                "type": type,
                "title": title,
                "body": self._create_body(body, representation),
                "version": {"number": version, "minorEdit": minor_edit},
            }

            if parent_id:
                data["ancestors"] = [{"type": "page", "id": parent_id}]
            if version_comment:
                data["version"]["message"] = version_comment

            try:
                response = self.put(
                    f"rest/api/content/{page_id}",
                    data=data,
                    params=params,
                )
            except HTTPError as e:
                if e.response.status_code == 400:
                    raise ApiValueError(
                        "No space or no content type, or setup a wrong version "
                        "type set to content, or status param is not draft and "
                        "status content is current",
                        reason=e,
                    )
                if e.response.status_code == 404:
                    raise ApiNotFoundError("Can not find draft with current content", reason=e)

                raise

            return response

    def append_page(
        self,
        page_id,
        title,
        append_body,
        parent_id=None,
        type="page",
        representation="storage",
        minor_edit=False,
    ):
        """
        Append content to an existing page.

        ``append_body`` is normally a string of Confluence storage XHTML. A
        ``list`` or ``dict`` is supported with ``representation="storage"``
        and is appended as pretty-printed JSON in a Confluence code block.

        :param parent_id: optional parent page ID
        :param page_id: page ID
        :param title: page title
        :param append_body: storage XHTML, or a list/dict to render as JSON
        :param type: content type; normally ``"page"``
        :param representation: ``"storage"`` or legacy ``"wiki"`` markup
        :param minor_edit: whether to suppress watcher notifications
        :return: the updated page response
        """
        log.info('Updating %s "%s"', type, title)

        return self._insert_to_existing_page(
            page_id,
            title,
            self._coerce_structured_storage_body(append_body, representation),
            parent_id=parent_id,
            type=type,
            representation=representation,
            minor_edit=minor_edit,
            top_of_page=False,
        )

    def prepend_page(
        self,
        page_id,
        title,
        prepend_body,
        parent_id=None,
        type="page",
        representation="storage",
        minor_edit=False,
    ):
        """
        Append body to page if already exist

        :param parent_id:
        :param page_id:
        :param title:
        :param prepend_body:
        :param type:
        :param representation: OPTIONAL: either Confluence 'storage' or 'wiki' markup format
        :param minor_edit: Indicates whether to notify watchers about changes.
            If False then notifications will be sent.
        :return:
        """
        log.info('Updating %s "%s"', type, title)

        return self._insert_to_existing_page(
            page_id,
            title,
            self._coerce_structured_storage_body(prepend_body, representation),
            parent_id=parent_id,
            type=type,
            representation=representation,
            minor_edit=minor_edit,
            top_of_page=True,
        )

    @staticmethod
    def _coerce_structured_storage_body(body, representation):
        """Render structured input as a safe JSON code block for storage pages."""
        if isinstance(body, str):
            return body
        if not isinstance(body, (list, dict)):
            raise ApiValueError("Page content must be a string, list, or dictionary")
        if representation != "storage":
            raise ApiValueError("Lists and dictionaries require representation='storage'")

        # Split a CDATA terminator so arbitrary JSON cannot close the storage
        # macro's plain-text body.
        cdata_end = "]]" + ">"
        cdata_escape = "]]" + "]]><![CDATA[>"
        json_body = json.dumps(body, ensure_ascii=False, indent=2).replace(cdata_end, cdata_escape)
        return (
            '<ac:structured-macro ac:name="code">'
            '<ac:parameter ac:name="language">json</ac:parameter>'
            f"<ac:plain-text-body><![CDATA[{json_body}]]></ac:plain-text-body>"
            "</ac:structured-macro>"
        )

    def update_or_create(
        self,
        parent_id=None,
        title=None,
        body=None,
        representation="storage",
        minor_edit=False,
        version_comment=None,
        editor=None,
        full_width=False,
        space=None,
    ):
        """
        Update page or create a page if it is not exists

        :param parent_id: optional parent page ID.  Omit for a top-level page.
        :param title: page title
        :param body: page body
        :param representation: OPTIONAL: either Confluence 'storage' or 'wiki' markup format
        :param minor_edit: Update page without notification
        :param version_comment: Version comment
        :param editor: OPTIONAL: v2 to be created in the new editor
        :param full_width: OPTIONAL: Default is False
        :param space: space key. Required when ``parent_id`` is omitted.
        :return:

        Note:
            Confluence does not update archived pages through this workflow.
            Restore the page to the current state before calling this method.
        """
        if title is None or body is None:
            raise ApiValueError("title and body are required")
        if space is None:
            if parent_id is None:
                raise ApiValueError("space is required when parent_id is omitted")
            space = self.get_page_space(parent_id)

        # A title is only unique among siblings.  Searching the whole space
        # when a parent is supplied could update and move a same-titled page
        # from another branch (#956).
        if parent_id is not None:
            page_id = self.get_descendant_page_id(space, parent_id, title) or None
        else:
            page_id = self.get_page_id(space, title) if self.page_exists(space, title) else None

        if page_id is not None:
            parent_id = parent_id if parent_id is not None else self.get_parent_content_id(page_id)
            result = self.update_page(
                parent_id=parent_id,
                page_id=page_id,
                title=title,
                body=body,
                representation=representation,
                minor_edit=minor_edit,
                version_comment=version_comment,
                full_width=full_width,
            )
        else:
            create_kwargs = {
                "space": space,
                "parent_id": parent_id,
                "title": title,
                "body": body,
                "representation": representation,
                "editor": editor,
                "full_width": full_width,
            }
            if version_comment is not None:
                create_kwargs["version_comment"] = version_comment
            result = self.create_page(
                **create_kwargs,
            )

        log.info(
            "You may access your page at: %s%s",
            self.url,
            ((result or {}).get("_links") or {}).get("tinyui"),
        )
        return result

    def convert_wiki_to_storage(self, wiki):
        """
        Convert to Confluence XHTML format from wiki style

        :param wiki:
        :return:
        """
        data = {"value": wiki, "representation": "wiki"}
        return self.post("rest/api/contentbody/convert/storage", data=data)

    def convert_storage_to_view(self, storage):
        """
        Convert from Confluence XHTML format to view format

        :param storage:
        :return:
        """
        data = {"value": storage, "representation": "storage"}
        return self.post("rest/api/contentbody/convert/view", data=data)

    def set_page_property(self, page_id, data):
        """
        Set the page (content) property e.g. add hash parameters

        :param page_id: content_id format
        :param data: property dictionary, or a JSON string representing one
        :return:
        """
        url = f"content/{page_id}/property"
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except json.JSONDecodeError as error:
                raise ApiValueError("Page property data must be valid JSON", reason=error)
        if not isinstance(data, dict):
            raise ApiValueError("Page property data must be a dictionary")

        try:
            response = self.post(path=url, data=data)
        except HTTPError as e:
            if e.response.status_code == 400:
                raise ApiValueError(
                    "The given property has a different content id to the one in the "
                    "path, or the content already has a value with the given key, or "
                    "the value is missing, or the value is too long",
                    reason=e,
                )
            if e.response.status_code == 403:
                raise ApiPermissionError(
                    "The user does not have permission to " "edit the content with the given id",
                    reason=e,
                )
            if e.response.status_code == 413:
                raise ApiValueError("The value is too long", reason=e)

            raise

        return response

    def update_page_property(self, page_id, data):
        """
        Update the page (content) property.
        Use json data or independent keys

        :param data: property dictionary, or a JSON string representing one
        :param page_id: content_id format
        :data: property data in json format
        :return:
        """
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except json.JSONDecodeError as error:
                raise ApiValueError("Page property data must be valid JSON", reason=error)
        if not isinstance(data, dict):
            raise ApiValueError("Page property data must be a dictionary")

        url = f"content/{page_id}/property/{data.get('key')}"
        try:
            response = self.put(path=url, data=data)
        except HTTPError as e:
            if e.response.status_code == 400:
                raise ApiValueError(
                    "The given property has a different content id to the one in the "
                    "path, or the content already has a value with the given key, or "
                    "the value is missing, or the value is too long",
                    reason=e,
                )
            if e.response.status_code == 403:
                raise ApiPermissionError(
                    "The user does not have permission to " "edit the content with the given id",
                    reason=e,
                )
            if e.response.status_code == 404:
                raise ApiNotFoundError(
                    "There is no content with the given id, or no property with the given key, "
                    "or if the calling user does not have permission to view the content.",
                    reason=e,
                )
            if e.response.status_code == 409:
                raise ApiConflictError(
                    "The given version is does not match the expected " "target version of the updated property",
                    reason=e,
                )
            if e.response.status_code == 413:
                raise ApiValueError("The value is too long", reason=e)
            raise
        return response

    def delete_page_property(self, page_id, page_property):
        """
        Delete the page (content) property e.g. delete key of hash

        :param page_id: content_id format
        :param page_property: key of property
        :return:
        """
        url = f"content/{page_id}/property/{str(page_property)}"
        try:
            response = self.delete(path=url)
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

    def get_page_property(self, page_id, page_property_key):
        """
        Get the page (content) property e.g. get key of hash

        :param page_id: content_id format
        :param page_property_key: key of property
        :return:
        """
        url = f"content/{page_id}/property/{str(page_property_key)}"
        try:
            response = self.get(path=url)
        except HTTPError as e:
            if e.response.status_code == 404:
                # Raise ApiError as the documented reason is ambiguous
                raise ApiError(
                    "There is no content with the given id, or no property with the "
                    "given key, or the calling user does not have permission to view "
                    "the content",
                    reason=e,
                )

            raise

        return response

    def get_page_properties(self, page_id, limit=100, expand=None):
        """Return every property attached to a page.

        Confluence paginates this endpoint and otherwise returns only its small
        server-defined default page (commonly ten properties).  Pagination is
        handled internally; ``limit`` controls the size of each HTTP request,
        not the number of properties returned.

        :param page_id: content ID
        :param limit: maximum properties requested per API call
        :param expand: optional property fields to expand
        :return: list of page property objects
        """
        if limit <= 0:
            raise ValueError("limit must be greater than zero")

        params = {"limit": limit}
        if expand:
            params["expand"] = expand

        try:
            return list(self._get_paged(f"content/{page_id}/property", params=params))
        except HTTPError as e:
            if e.response.status_code == 404:
                # Raise ApiError as the documented reason is ambiguous
                raise ApiError(
                    "There is no content with the given id, "
                    "or the calling user does not have permission to view the content",
                    reason=e,
                )

            raise

    def get_page_ancestors(self, page_id):
        """
        Provide the ancestors from the page (content) id

        :param page_id: content_id format
        :return: get properties
        """
        url = f"rest/api/content/{page_id}?expand=ancestors"

        try:
            response = self.get(path=url)
        except HTTPError as e:
            if e.response.status_code == 404:
                raise ApiPermissionError(
                    "The calling user does not have permission to view the content",
                    reason=e,
                )

            raise

        return response.get("ancestors")

    # Space Management
    def get_all_spaces(
        self,
        start=0,
        limit=50,
        expand=None,
        space_type=None,
        space_status=None,
        label=None,
    ):
        """
        Get all spaces with provided limit

        :param start: OPTIONAL: The start point of the collection to return. Default: None (0).
        :param limit: OPTIONAL: The limit of the number of pages to return, this may be restricted by
                            fixed system limits. Default: 500
        :param space_type: OPTIONAL: Filter the list of spaces returned by type (global, personal)
        :param space_status: OPTIONAL: Filter the list of spaces returned by status (current, archived)
        :param label: OPTIONAL: Filter the list of spaces by a category label.
        :param expand: OPTIONAL: additional info, e.g. metadata, icon, description, homepage
        """
        url = "rest/api/space"
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        if expand:
            params["expand"] = expand
        if space_type:
            params["type"] = space_type
        if space_status:
            params["status"] = space_status
        if label:
            params["label"] = label
        return self.get(url, params=params)

    def get_space_names(self, start=0, limit=50, space_type=None, space_status=None, label=None):
        """Return every visible Server/Data Center space name.

        Only the space directory metadata endpoint is requested; no page or
        space content is downloaded.
        """
        names = []
        current_start = start
        while True:
            response = self.get_all_spaces(
                start=current_start,
                limit=limit,
                space_type=space_type,
                space_status=space_status,
                label=label,
            )
            spaces = response.get("results", [])
            names.extend(space["name"] for space in spaces if space.get("name"))
            total_size = response.get("totalSize")
            if not spaces or (total_size is not None and current_start + len(spaces) >= total_size):
                return names
            page_limit = response.get("limit") or limit
            if total_size is None and len(spaces) < page_limit:
                return names
            current_start += len(spaces)

    def archive_space(self, space_key):
        """
        Archive space

        :param space_key:
        :return:
        """
        url = f"rest/api/space/{space_key}/archive"
        return self.put(url)

    def get_trashed_contents_by_space(self, space_key, cursor=None, expand=None, limit=100):
        """
        Get trashed contents by space

        :param space_key:
        :param cursor:
        :param expand:
        :param limit:
        :return:
        """
        url = f"rest/api/space/{space_key}/content/trash"
        params = {"limit": limit}
        if cursor:
            params["cursor"] = cursor
        if expand:
            params["expand"] = expand
        return self.get(url, params=params)

    def remove_trashed_contents_by_space(self, space_key):
        """
        Remove all content from the trash in the given space,
        deleting them permanently.Example request URI:

        :param space_key:
        :return:
        """
        url = f"rest/api/space/{space_key}/content/trash"
        return self.delete(url)

    def get_spaces(self, **kwargs):
        """Get all spaces."""
        return self._get_with_query_kwargs("space", **kwargs)

    def get_space(self, space_key, expand=None, params=None, **kwargs):
        """
        Get information about a space through space key

        :param space_key: The unique space key name
        :param expand: OPTIONAL: additional info from description, homepage
        :param params: OPTIONAL: dictionary of additional URL parameters
        :return: Returns the space along with its ID
        """
        url = f"space/{space_key}"
        request_params = params.copy() if params else {}
        if expand:
            request_params["expand"] = expand
        request_kwargs = dict(kwargs)
        if request_params:
            request_kwargs["params"] = request_params
        try:
            response = self.get(url, **request_kwargs)
        except HTTPError as e:
            if e.response.status_code == 404:
                raise ApiError(
                    "There is no space with the given key, "
                    "or the calling user does not have permission to view the space",
                    reason=e,
                )
            raise
        return response

    def create_space(self, space_key, space_name=None, **kwargs):
        """
        Create space.
        Accepts either a full data dictionary or the legacy space_key/space_name pair.
        """
        data = space_key if isinstance(space_key, dict) else {"key": space_key, "name": space_name}
        return self.post("space", data=data, **kwargs)

    def update_space(self, space_key, data, **kwargs):
        """Update an existing Server/Data Center space with a REST payload."""
        return self.put(f"space/{space_key}", data=data, **kwargs)

    def set_space_homepage(self, space_key, homepage_id):
        """Set a Server/Data Center space's homepage to an existing page.

        ``homepage_id`` must identify a page in the target space. The caller
        needs permission to administer the space and view the chosen page.
        """
        return self.update_space(space_key, {"homepage": {"id": homepage_id}})

    def delete_space(self, space_key, **kwargs):
        """Delete a space by key.

        Raises:
            ApiNotFoundError: If Confluence responds with HTTP 404. Confluence
                may use this status to avoid revealing an inaccessible space.
        """
        url = f"space/{space_key}"

        try:
            response = self.delete(url, **kwargs)
        except HTTPError as e:
            if e.response.status_code == 404:
                raise ApiNotFoundError(
                    "There is no space with the given key, "
                    "or the calling user does not have permission to delete it",
                    reason=e,
                )

            raise

        return response

    def get_space_property(self, space_key, expand=None):
        url = f"rest/api/space/{space_key}/property"
        params = {}
        if expand:
            params["expand"] = expand

        try:
            response = self.get(url, params=params)
        except HTTPError as e:
            if e.response.status_code == 404:
                # Raise ApiError as the documented reason is ambiguous
                raise ApiError(
                    "There is no space with the given key, "
                    "or the calling user does not have permission to view the space",
                    reason=e,
                )

            raise

        return response

    def get_space_content(
        self,
        space_key,
        depth=None,
        start=None,
        limit=None,
        content_type=None,
        expand=None,
        **kwargs,
    ):
        """
        Get space content.
        You can specify which type of content want to receive, or get all content types.
        Use expand to get specific content properties or page

        :param content_type:
        :param space_key: The unique space key name
        :param depth: OPTIONAL: all|root
        :param start: OPTIONAL: The start point of the collection to return.
        :param limit: OPTIONAL: The limit of the number of pages to return.
        :param expand: OPTIONAL: additional content properties to expand.
        :return: Returns the space content
        """
        params = {"spaceKey": space_key, **kwargs}
        if depth is not None:
            params["depth"] = depth
        if start is not None:
            params["start"] = start
        if limit is not None:
            params["limit"] = limit
        if content_type is not None:
            params["type"] = content_type
        if expand is not None:
            params["expand"] = expand
        try:
            response = self.get("content", params=params)
        except HTTPError as e:
            if e.response.status_code == 404:
                raise ApiError(
                    "There is no space with the given key, "
                    "or the calling user does not have permission to view the space",
                    reason=e,
                )
            raise
        return response

    def get_home_page_of_space(self, space_key):
        """
        Get information about a space through space key

        :param space_key: The unique space key name
        :return: Returns homepage
        """
        return self.get_space(space_key, expand="homepage").get("homepage")

    @deprecated(
        version="5.0.7",
        reason="Endpoint space/{key}/settings does not exist on Confluence Server/Data Center (Cloud v2 only); no DC replacement",
    )
    def get_space_settings(self, space_key, **kwargs):
        """Get space settings."""
        return self._get_with_query_kwargs(f"space/{space_key}/settings", **kwargs)

    # User Management
    def get_user_details_by_username(self, username, expand=None):
        """
        Get information about a user through username

        :param username: The username
        :param expand: OPTIONAL expand for get status of user.
                Possible param is "status". Results are "Active, Deactivated"
        :return: Returns the user details
        """
        url = "rest/api/user"
        params = {"username": username}
        if expand:
            params["expand"] = expand

        try:
            response = self.get(url, params=params)
        except HTTPError as e:
            if e.response.status_code == 403:
                raise ApiPermissionError(
                    "The calling user does not have permission to view users",
                    reason=e,
                )
            if e.response.status_code == 404:
                raise ApiNotFoundError(
                    "The user with the given username or userkey does not exist",
                    reason=e,
                )

            raise

        return response

    def get_user_details_by_accountid(self, accountid, expand=None):
        """
        Get information about a user through accountid

        :param accountid: The account id
        :param expand: OPTIONAL expand for get status of user.
                Possible param is "status". Results are "Active, Deactivated"
        :return: Returns the user details
        """
        url = "rest/api/user"
        params = {"accountId": accountid}
        if expand:
            params["expand"] = expand

        try:
            response = self.get(url, params=params)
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

        return response

    def get_user_details_by_userkey(self, userkey, expand=None):
        """
        Get information about a user through user key

        :param userkey: The user key
        :param expand: OPTIONAL expand for get status of user.
                Possible param is "status". Results are "Active, Deactivated"
        :return: Returns the user details
        """
        url = "rest/api/user"
        params = {"key": userkey}
        if expand:
            params["expand"] = expand

        try:
            response = self.get(url, params=params)
        except HTTPError as e:
            if e.response.status_code == 403:
                raise ApiPermissionError(
                    "The calling user does not have permission to view users",
                    reason=e,
                )
            if e.response.status_code == 404:
                raise ApiNotFoundError(
                    "The user with the given username or userkey does not exist",
                    reason=e,
                )

            raise

        return response

    def get_users(self, **kwargs):
        """Get all users."""
        return self._get_with_query_kwargs("user", **kwargs)

    def get_user(self, username, **kwargs):
        """Get user by username."""
        return self.get("user", params={"username": username, **kwargs})

    def get_current_user(self, **kwargs):
        """Get current user."""
        return self._get_with_query_kwargs("user/current", **kwargs)

    def get_user_by_key(self, user_key, **kwargs):
        """Get user by key."""
        return self.get("user", params={"key": user_key, **kwargs})

    def get_user_group_memberships(self, key=None, username=None, expand=None, start=None, limit=None, **kwargs):
        """
        Get the groups the given user belongs to.

        :param key: OPTIONAL: user key (takes precedence over username)
        :param username: OPTIONAL: username
        """
        return self._get_with_query_kwargs(
            "user/memberof", key=key, username=username, expand=expand, start=start, limit=limit, **kwargs
        )

    def get_user_list(self, expand=None, start=None, limit=None, **kwargs):
        """Get a list of all users known to Confluence."""
        return self._get_with_query_kwargs("user/list", expand=expand, start=start, limit=limit, **kwargs)

    def update_current_user(self, data, **kwargs):
        """Update the current user's details (fullname, email)."""
        return self.put("user/current", data=data, **kwargs)

    def change_current_user_password(self, new_password, **kwargs):
        """Change the password of the current user."""
        return self.post("user/current/password", data={"password": new_password}, **kwargs)

    def get_content_watcher(self, content_id, key=None, username=None, **kwargs):
        """
        Check whether a user watches the given content.

        :param content_id: Content ID to check
        :param key: OPTIONAL: user key (defaults to the current user)
        :param username: OPTIONAL: username
        """
        return self._get_with_query_kwargs(f"user/watch/content/{content_id}", key=key, username=username, **kwargs)

    def watch_content(self, content_id, key=None, username=None, **kwargs):
        """Make the user watch the given content."""
        params = {k: v for k, v in {"key": key, "username": username}.items() if v is not None}
        return self.post(f"user/watch/content/{content_id}", params=params or None, **kwargs)

    def stop_watching_content(self, content_id, key=None, username=None, **kwargs):
        """Make the user stop watching the given content."""
        params = {k: v for k, v in {"key": key, "username": username}.items() if v is not None}
        return self.delete(f"user/watch/content/{content_id}", params=params or None, **kwargs)

    def get_space_watcher(self, space_key, key=None, username=None, content_type=None, **kwargs):
        """
        Check whether a user watches a space (optionally only for a content type).

        :param space_key: Space key to check
        :param key: OPTIONAL: user key (defaults to the current user)
        :param username: OPTIONAL: username
        :param content_type: OPTIONAL: restrict the watch to a content type (page, blogpost)
        """
        return self._get_with_query_kwargs(
            f"user/watch/space/{space_key}",
            key=key,
            username=username,
            contentType=content_type,
            **kwargs,
        )

    def watch_space(self, space_key, key=None, username=None, content_type=None, **kwargs):
        """Make the user watch the given space."""
        params = {
            k: v for k, v in {"key": key, "username": username, "contentType": content_type}.items() if v is not None
        }
        return self.post(f"user/watch/space/{space_key}", params=params or None, **kwargs)

    def stop_watching_space(self, space_key, key=None, username=None, content_type=None, **kwargs):
        """Make the user stop watching the given space."""
        params = {
            k: v for k, v in {"key": key, "username": username, "contentType": content_type}.items() if v is not None
        }
        return self.delete(f"user/watch/space/{space_key}", params=params or None, **kwargs)

    # Group Management
    def get_groups(self, **kwargs):
        """Get all groups."""
        return self._get_with_query_kwargs("group", **kwargs)

    def get_group(self, group_name, **kwargs):
        """Get group by name."""
        return self.get("group", params={"groupname": group_name, **kwargs})

    def get_group_members(self, group_name="confluence-users", start=None, limit=None, expand=None, **kwargs):
        """
        Get a paginated collection of users in the given group

        :param group_name
        :param start: OPTIONAL: The start point of the collection to return.
        :param limit: OPTIONAL: The limit of the number of users to return.
        :param expand: OPTIONAL: A comma separated list of properties to expand.
        :return:
        """
        request_kwargs = dict(kwargs)
        params = {}
        if start is not None:
            params["start"] = start
        if limit is not None:
            params["limit"] = limit
        if expand is not None:
            params["expand"] = expand
        if params:
            request_kwargs["params"] = params

        try:
            response = self.get(f"group/{group_name}/member", **request_kwargs)
        except HTTPError as e:
            if e.response.status_code == 403:
                raise ApiPermissionError(
                    "The calling user does not have permission to view users",
                    reason=e,
                )

            raise

        returned_limit = response.get("limit") if isinstance(response, dict) else None
        if limit is not None and isinstance(returned_limit, int) and returned_limit < limit:
            warnings.warn(
                f"Confluence capped get_group_members limit from {limit} to {returned_limit}; "
                "use get_all_members to retrieve every member.",
                UserWarning,
            )

        return response

    def get_group_by_name(self, group_name, expand=None, **kwargs):
        """
        Get a group by name (path-parameter form).

        :param group_name: Name of the group
        :param expand: OPTIONAL: a comma separated list of properties to expand
        """
        return self._get_with_query_kwargs(f"group/{group_name}", expand=expand, **kwargs)

    def get_group_ancestors(self, group_name=None, start=None, limit=None, **kwargs):
        """
        Get the ancestor groups of the given group.

        :param group_name: OPTIONAL: without it, lists all ancestor relationships
        """
        return self._get_with_query_kwargs(
            "group/groupancestor", groupName=group_name, start=start, limit=limit, **kwargs
        )

    def get_group_ancestors_by_name(self, group_name, start=None, limit=None, **kwargs):
        """Get the ancestor groups of the given group (path-parameter form)."""
        return self._get_with_query_kwargs(f"group/{group_name}/groupancestor", start=start, limit=limit, **kwargs)

    def get_group_parents(self, group_name=None, expand=None, start=None, limit=None, **kwargs):
        """
        Get the direct parent groups of the given group.

        :param group_name: OPTIONAL: without it, lists all parent relationships
        """
        return self._get_with_query_kwargs(
            "group/groupparent", groupName=group_name, expand=expand, start=start, limit=limit, **kwargs
        )

    def get_group_parents_by_name(self, group_name, expand=None, start=None, limit=None, **kwargs):
        """Get the direct parent groups of the given group (path-parameter form)."""
        return self._get_with_query_kwargs(
            f"group/{group_name}/groupparent", expand=expand, start=start, limit=limit, **kwargs
        )

    # Label Management
    def get_labels(self, **kwargs):
        """Get all labels."""
        return self._get_with_query_kwargs("label", **kwargs)

    def get_content_labels(self, content_id, **kwargs):
        """Get content labels."""
        return self._get_with_query_kwargs(f"content/{content_id}/label", **kwargs)

    def get_popular_labels(self, start=None, limit=None, **kwargs):
        """Get the most popular labels (used by the most content)."""
        return self._get_with_query_kwargs("label/popular", start=start, limit=limit, **kwargs)

    def get_recently_used_labels(self, start=None, limit=None, **kwargs):
        """Get the most recently used labels."""
        return self._get_with_query_kwargs("label/recent", start=start, limit=limit, **kwargs)

    def get_related_labels(self, label_name, start=None, limit=None, **kwargs):
        """Get labels that are used together with the given label."""
        return self._get_with_query_kwargs(f"label/{label_name}/related", start=start, limit=limit, **kwargs)

    def get_labels_detailed(self, label_name=None, owner=None, namespace=None, space_key=None, **kwargs):
        """
        Get detailed information about labels matching the filters.

        :param label_name: OPTIONAL: filter by label name
        :param owner: OPTIONAL: filter by label owner
        :param namespace: OPTIONAL: filter by label namespace (e.g. ``my``, ``team``)
        :param space_key: OPTIONAL: filter by space key
        """
        params = dict(kwargs.pop("params", {}))
        if label_name is not None:
            params["labelName"] = label_name
        if owner is not None:
            params["owner"] = owner
        if namespace is not None:
            params["namespace"] = namespace
        if space_key is not None:
            params["spaceKey"] = space_key
        return self.get("label/labels", params=params, **kwargs)

    def get_space_labels(self, space_key, start=None, limit=None, **kwargs):
        """Get the labels used in the given space."""
        return self._get_with_query_kwargs(f"space/{space_key}/labels", start=start, limit=limit, **kwargs)

    def get_space_popular_labels(self, space_key, start=None, limit=None, **kwargs):
        """Get the most popular labels used in the given space."""
        return self._get_with_query_kwargs(f"space/{space_key}/labels/popular", start=start, limit=limit, **kwargs)

    def get_space_recent_labels(self, space_key, start=None, limit=None, **kwargs):
        """Get the most recently used labels in the given space."""
        return self._get_with_query_kwargs(f"space/{space_key}/labels/recent", start=start, limit=limit, **kwargs)

    def get_space_related_labels(self, space_key, label_name, start=None, limit=None, **kwargs):
        """Get labels used together with the given label inside the given space."""
        return self._get_with_query_kwargs(
            f"space/{space_key}/labels/{label_name}/related", start=start, limit=limit, **kwargs
        )

    def add_content_labels(self, content_id, data, **kwargs):
        """Add labels to content."""
        return self.post(f"content/{content_id}/label", data=data, **kwargs)

    def remove_content_label(self, content_id, label_name, **kwargs):
        """Remove label from content."""
        return self.delete(f"content/{content_id}/label/{label_name}", **kwargs)

    def get_all_pages_by_label(self, label, **kwargs):
        """Get all pages by label."""
        return self._get_paged("content/search", params={"cql": f'type=page AND label="{label}"', **kwargs})

    def get_all_blog_posts_by_label(self, label, **kwargs):
        """Get all blog posts by label."""
        return self._get_paged("content/search", params={"cql": f'type=blogpost AND label="{label}"', **kwargs})

    # Attachment Management
    def get_attachments(self, content_id, **kwargs):
        """Get content attachments."""
        return self._get_with_query_kwargs(f"content/{content_id}/child/attachment", **kwargs)

    def get_attachment(self, attachment_id, **kwargs):
        """Get attachment by ID."""
        return self._get_with_query_kwargs(f"content/{attachment_id}", **kwargs)

    def create_attachment(self, content_id, data, **kwargs):
        """Create new attachment."""
        return self.post(f"content/{content_id}/child/attachment", data=data, **kwargs)

    def update_attachment(self, attachment_id, data, **kwargs):
        """Update existing attachment."""
        return self.put(f"content/{attachment_id}", data=data, **kwargs)

    def delete_attachment(self, attachment_id, filename="", version=None, **kwargs):
        """
        Delete an attachment by content ID, or remove a legacy page attachment when filename/version is supplied.
        """
        if filename or version:
            params = {"pageId": attachment_id}
            if filename:
                params["filename"] = filename
            if version:
                params["version"] = version
            return self.post(
                "json/removeattachment.action",
                params=params,
                headers=self.form_token_headers,
            )
        return self.delete(f"content/{attachment_id}", **kwargs)

    def download_attachment(self, attachment_id, **kwargs):
        """Download attachment."""
        return self._get_with_query_kwargs(f"content/{attachment_id}/download", **kwargs)

    # Comment Management
    def get_comments(self, content_id, **kwargs):
        """Get content comments."""
        return self._get_with_query_kwargs(f"content/{content_id}/child/comment", **kwargs)

    def get_comment(self, comment_id, **kwargs):
        """Get comment by ID."""
        return self._get_with_query_kwargs(f"content/{comment_id}", **kwargs)

    def create_comment(self, content_id, data, **kwargs):
        """Create new comment."""
        return self.post(f"content/{content_id}/child/comment", data=data, **kwargs)

    def update_comment(self, comment_id, data, **kwargs):
        """Update existing comment."""
        return self.put(f"content/{comment_id}", data=data, **kwargs)

    def delete_comment(self, comment_id, **kwargs):
        """Delete comment."""
        return self.delete(f"content/{comment_id}", **kwargs)

    # Search
    def search_content(self, query, **kwargs):
        """Search content using CQL."""
        return self.get("content/search", params={"cql": query, **kwargs})

    def search_spaces(self, query, **kwargs):
        """Search spaces."""
        return self.get("space/search", params={"query": query, **kwargs})

    # Page Properties
    def get_content_properties(self, content_id, **kwargs):
        """Get content properties."""
        return self._get_with_query_kwargs(f"content/{content_id}/property", **kwargs)

    def get_content_property(self, content_id, property_key, **kwargs):
        """Get content property by key."""
        return self._get_with_query_kwargs(f"content/{content_id}/property/{property_key}", **kwargs)

    def create_content_property(self, content_id, data, **kwargs):
        """Create new content property."""
        return self.post(f"content/{content_id}/property", data=data, **kwargs)

    def update_content_property(self, content_id, property_key, data, **kwargs):
        """Update existing content property."""
        return self.put(f"content/{content_id}/property/{property_key}", data=data, **kwargs)

    def delete_content_property(self, content_id, property_key, **kwargs):
        """Delete content property."""
        return self.delete(f"content/{content_id}/property/{property_key}", **kwargs)

    # Templates
    @deprecated(
        version="5.0.7",
        reason="Confluence Server/Data Center removed the /rest/api/template endpoints; no replacement REST route exists",
    )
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
        """
        Creates a new or updates an existing content template.

        Note, blueprint templates cannot be created or updated via the REST API.

        If you provide a ``template_id`` then this method will update the template with the provided settings.
        If no ``template_id`` is provided, then this method assumes you are creating a new template.

        :param str name: If creating, the name of the new template. If updating, the name to change
            the template name to. Set to the current name if this field is not being updated.
        :param dict body: This object is used when creating or updating content.
            ::

                {
                    "storage": {
                        "value": "<string>",
                        "representation": "view"
                    }
                }

        :param str template_type: OPTIONAL: The type of the new template. Default: "page".
        :param str template_id: OPTIONAL: The ID of the template being updated. REQUIRED if updating a template.
        :param str description: OPTIONAL: A description of the new template. Max length 255.
        :param list labels: OPTIONAL: Labels for the new template. An array like:
            ::

                [
                    {
                        "prefix": "<string>",
                        "name": "<string>",
                        "id": "<string>",
                        "label": "<string>",
                    }
                ]

        :param dict space: OPTIONAL: The key for the space of the new template. Only applies to space templates.
            If not specified, the template will be created as a global template.
        :return:
        """
        data = {"name": name, "templateType": template_type, "body": body}

        if description:
            data["description"] = description

        if labels:
            data["labels"] = labels

        if space:
            data["space"] = {"key": space}

        if template_id:
            data["templateId"] = template_id
            # ``AtlassianRestAPI.put`` serializes ``data`` to JSON.  Passing a
            # pre-serialized value here turns the complete template into a JSON
            # string, which Confluence rejects with JsonMappingException.
            return self.put("rest/api/template", data=data)

        return self.post("rest/api/template", json=data)

    @deprecated(version="3.7.0", reason="Use get_content_template()")
    def get_template_by_id(self, template_id):
        """
        Get user template by id. Experimental API
        Use case is get template body and create page from that
        """
        url = f"rest/experimental/template/{template_id}"

        try:
            response = self.get(url)
        except HTTPError as e:
            if e.response.status_code == 403:
                # Raise ApiError as the documented reason is ambiguous
                raise ApiError(
                    "There is no content with the given id, "
                    "or the calling user does not have permission to view the content",
                    reason=e,
                )

            raise
        return response

    @deprecated(
        version="5.0.7",
        reason="Confluence Server/Data Center removed the /rest/api/template endpoints; no replacement REST route exists",
    )
    def get_content_template(self, template_id):
        """
        Get a content template.

        This includes information about the template, like the name, the space or blueprint
        that the template is in, the body of the template, and more.

        :param str template_id: The ID of the content template to be returned
        :return:
        """
        url = f"rest/api/template/{template_id}"

        try:
            response = self.get(url)
        except HTTPError as e:
            if e.response.status_code == 403:
                # Raise ApiError as the documented reason is ambiguous
                raise ApiError(
                    "There is no content with the given id, "
                    "or the calling user does not have permission to view the content",
                    reason=e,
                )

            raise

        return response

    def create_page_from_template(self, space, title, template_id, parent_id=None, replacements=None, **kwargs):
        """Create a page from a Server/Data Center content template.

        Template bodies are read from the ``storage`` representation so that
        Confluence macros are retained. ``replacements`` maps literal template
        placeholders (for example ``{"{{REPORT_DATE}}": "2026-08-15"}``) to
        their replacement values.
        """
        template = self.get_content_template(template_id)
        try:
            body = template["body"]["storage"]["value"]
        except (KeyError, TypeError) as error:
            raise ApiValueError("The template does not contain a storage body", reason=error)

        for placeholder, value in (replacements or {}).items():
            body = body.replace(str(placeholder), str(value))

        return self.create_page(space, title, body, parent_id=parent_id, representation="storage", **kwargs)

    @deprecated(version="3.7.0", reason="Use get_blueprint_templates()")
    def get_all_blueprints_from_space(self, space, start=0, limit=None, expand=None):
        """
        Get all users blueprints from space. Experimental API

        :param space: Space Key
        :param start: OPTIONAL: The start point of the collection to return. Default: None (0).
        :param limit: OPTIONAL: The limit of the number of pages to return, this may be restricted by
                            fixed system limits. Default: 20
        :param expand: OPTIONAL: expand e.g. body
        """
        url = "rest/experimental/template/blueprint"
        params = {}
        if space:
            params["spaceKey"] = space
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        if expand:
            params["expand"] = expand

        try:
            response = self.get(url, params=params)
        except HTTPError as e:
            if e.response.status_code == 403:
                raise ApiPermissionError(
                    "The calling user does not have permission to view the content",
                    reason=e,
                )

            raise

        return response.get("results") or []

    @deprecated(
        version="5.0.7",
        reason="Confluence Server/Data Center removed the /rest/api/template endpoints; no replacement REST route exists",
    )
    def get_blueprint_templates(self, space=None, start=0, limit=None, expand=None):
        """
        Gets all templates provided by blueprints.

        Use this method to retrieve all global blueprint templates or all blueprint templates in a space.

        :param space: OPTIONAL: The key of the space to be queried for templates. If ``space`` is not
            specified, global blueprint templates will be returned.
        :param start: OPTIONAL: The starting index of the returned templates. Default: None (0).
        :param limit: OPTIONAL: The limit of the number of pages to return, this may be restricted by
                            fixed system limits. Default: 25
        :param expand: OPTIONAL: A multi-value parameter indicating which properties of the template to expand.
        """
        url = "rest/api/template/blueprint"
        params = {}
        if space:
            params["spaceKey"] = space
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        if expand:
            params["expand"] = expand

        try:
            response = self.get(url, params=params)
        except HTTPError as e:
            if e.response.status_code == 403:
                raise ApiPermissionError(
                    "The calling user does not have permission to view the content",
                    reason=e,
                )

            raise

        return response.get("results") or []

    @deprecated(version="3.7.0", reason="Use get_content_templates()")
    def get_all_templates_from_space(self, space, start=0, limit=None, expand=None):
        """
        Get all users templates from space. Experimental API

        Reference:
        https://docs.atlassian.com/atlassian-confluence/1000.73.0/com/atlassian/confluence/plugins/restapi/resources/TemplateResource.html

        :param space: Space Key
        :param start: OPTIONAL: The start point of the collection to return. Default: None (0).
        :param limit: OPTIONAL: The limit of the number of pages to return, this may be restricted by
                                fixed system limits. Default: 20
        :param expand: OPTIONAL: expand e.g. body
        """
        url = "rest/experimental/template/page"
        params = {}
        if space:
            params["spaceKey"] = space
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        if expand:
            params["expand"] = expand

        try:
            response = self.get(url, params=params)
        except HTTPError as e:
            if e.response.status_code == 403:
                raise ApiPermissionError(
                    "The calling user does not have permission to view the content",
                    reason=e,
                )
            raise

        return response.get("results") or []

    @deprecated(
        version="5.0.7",
        reason="Confluence Server/Data Center removed the /rest/api/template endpoints; no replacement REST route exists",
    )
    def get_content_templates(self, space=None, start=0, limit=None, expand=None):
        """
        Get all content templates.
        Use this method to retrieve all global content templates or all content templates in a space.

        :param space: OPTIONAL: The key of the space to be queried for templates. If ``space`` is not
            specified, global templates will be returned.
        :param start: OPTIONAL: The start point of the collection to return. Default: None (0).
        :param limit: OPTIONAL: The limit of the number of pages to return, this may be restricted by
                            fixed system limits. Default: 25
        :param expand: OPTIONAL: A multi-value parameter indicating which properties of the template to expand.
            e.g. ``body``
        """
        url = "rest/api/template/page"
        params = {}
        if space:
            params["spaceKey"] = space
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        if expand:
            params["expand"] = expand

        try:
            response = self.get(url, params=params)
        except HTTPError as e:
            if e.response.status_code == 403:
                raise ApiPermissionError(
                    "The calling user does not have permission to view the content",
                    reason=e,
                )

            raise

        return response.get("results") or []

    @deprecated(
        version="5.0.7",
        reason="Confluence Server/Data Center removed the /rest/api/template endpoints; no replacement REST route exists",
    )
    def remove_template(self, template_id):
        """
        Deletes a template.

        This results in different actions depending on the type of template:

        * If the template is a content template, it is deleted.
        * If the template is a modified space-level blueprint template, it reverts to the template
          inherited from the global-level blueprint template.
        * If the template is a modified global-level blueprint template, it reverts to the default
          global-level blueprint template.

        Note: Unmodified blueprint templates cannot be deleted.

        :param str template_id: The ID of the template to be deleted.
        :return:
        """
        return self.delete(f"rest/api/template/{template_id}")

    @deprecated(
        version="5.0.7",
        reason="Confluence Server/Data Center removed the /rest/api/template endpoints; no replacement REST route exists",
    )
    def get_templates(self, **kwargs):
        """Get all templates."""
        return self._get_with_query_kwargs("template", **kwargs)

    @deprecated(
        version="5.0.7",
        reason="Confluence Server/Data Center removed the /rest/api/template endpoints; no replacement REST route exists",
    )
    def get_template(self, template_id, **kwargs):
        """Get template by ID."""
        return self._get_with_query_kwargs(f"template/{template_id}", **kwargs)

    # Draft Management
    def get_draft_content(self, content_id, **kwargs):
        """Get draft content."""
        return self.get(f"content/{content_id}", params={"status": "draft", **kwargs})

    def get_all_draft_pages_from_space(self, space_key, **kwargs):
        """Get all draft pages from space."""
        return self._get_paged("content", params={"spaceKey": space_key, "type": "page", "status": "draft", **kwargs})

    def get_all_draft_pages_from_space_through_cql(self, space, start=0, limit=500, status="draft"):
        """
        Search list of draft pages by space key
        Use case is cleanup old drafts from Confluence

        :param space: Space Key
        :param status: Can be changed
        :param start: OPTIONAL: The start point of the collection to return. Default: None (0).
        :param limit: OPTIONAL: The limit of the number of pages to return, this may be restricted by
                            fixed system limits. Default: 500
        :return:
        """
        url = f"rest/api/content?cql=space=spaceKey={space} and status={status}"
        params = {}
        if limit:
            params["limit"] = limit
        if start:
            params["start"] = start

        try:
            response = self.get(url, params=params)
        except HTTPError as e:
            if e.response.status_code == 404:
                raise ApiPermissionError(
                    "The calling user does not have permission to view the content",
                    reason=e,
                )

            raise

        return response.get("results")

    def get_all_draft_blog_posts_from_space(self, space_key, **kwargs):
        """Get all draft blog posts from space."""
        return self._get_paged(
            "content", params={"spaceKey": space_key, "type": "blogpost", "status": "draft", **kwargs}
        )

    # Trash Management
    def get_trash_content(self, space_key, **kwargs):
        """Get trash content."""
        return self._get_paged("content", params={"spaceKey": space_key, "status": "trashed", **kwargs})

    def get_all_pages_from_space_trash(self, space_key, **kwargs):
        """Get all pages from space trash."""
        return self._get_paged("content", params={"spaceKey": space_key, "type": "page", "status": "trashed", **kwargs})

    def get_all_blog_posts_from_space_trash(self, space_key, **kwargs):
        """Get all blog posts from space trash."""
        return self._get_paged(
            "content", params={"spaceKey": space_key, "type": "blogpost", "status": "trashed", **kwargs}
        )

    # Share Plugin Management
    def share_with_others(self, page_id, group, message):
        """
        Notify members (currently only groups implemented) about something on that page
        link: https://jira.atlassian.com/browse/CONFSERVER-96030
        """
        url = "rest/share-page/latest/share"
        params = {
            "contextualPageId": page_id,
            # "emails": [],
            "entityId": page_id,
            "entityType": "page",
            "groups": group,
            "note": message,
            # "users":[]
        }
        r = self.post(url, json=params, headers={"contentType": "application/json; charset=utf-8"}, advanced_mode=True)
        if r.status_code != 200:
            raise Exception(f"failed sharing content {r.status_code}: {r.text}")

    # Export
    def export_content(self, content_id, **kwargs):
        """Export content."""
        return self._get_with_query_kwargs(f"content/{content_id}/export", **kwargs)

    def export_space(self, space_key, **kwargs):
        """Export space."""
        return self._get_with_query_kwargs(f"space/{space_key}/export", **kwargs)

    # Group Management (Admin only)
    def get_all_groups(self, start=0, limit=1000):
        """
        Get all groups from Confluence User management

        :param start: OPTIONAL: The start point of the collection to return. Default: None (0).
        :param limit: OPTIONAL: The limit of the number of groups to return, this may be restricted by
                                fixed system limits. Default: 1000
        :return:
        """
        url = f"rest/api/group?limit={limit}&start={start}"

        try:
            response = self.get(url)
        except HTTPError as e:
            if e.response.status_code == 403:
                raise ApiPermissionError(
                    "The calling user does not have permission to view groups",
                    reason=e,
                )

            raise

        return response.get("results")

    def create_group(self, name):
        """
        Create a group by given group parameter

        :param name: str
        :return: New group params
        """
        url = "rest/api/admin/group"
        data = {"name": name, "type": "group"}
        return self.post(url, data=data)

    def remove_group(self, name):
        """
        Delete a group by given group parameter
        If you delete a group and content is restricted to that group, the content will be hidden from all users

        :param name: str
        :return:
        """
        log.info("Removing group:  %s  during Confluence remove_group method execution", name)
        url = f"rest/api/admin/group/{name}"

        try:
            response = self.delete(url)
        except HTTPError as e:
            if e.response.status_code == 404:
                # Raise ApiError as the documented reason is ambiguous
                raise ApiError(
                    "There is no group with the given name, "
                    "or the calling user does not have permission to delete it",
                    reason=e,
                )
            raise

        return response

    def get_all_members(self, group_name="confluence-users", expand=None):
        """
        Get  collection of all users in the given group

        :param group_name
        :param expand: OPTIONAL: A comma separated list of properties to expand on the content. status
        :return:
        """
        limit = 50
        members = []
        while True:
            response = self.get_group_members(
                group_name=group_name,
                start=len(members),
                limit=limit,
                expand=expand,
            )
            values = response.get("results", []) if isinstance(response, dict) else response or []
            members.extend(values)

            total_count = response.get("totalSize", response.get("totalCount")) if isinstance(response, dict) else None
            returned_limit = response.get("limit", limit) if isinstance(response, dict) else limit
            if not values or (total_count is not None and len(members) >= total_count):
                return members
            if total_count is None and len(values) < returned_limit:
                return members

    # Generic
    def cql(
        self,
        cql,
        start=0,
        limit=None,
        expand=None,
        include_archived_spaces=None,
        excerpt=None,
    ):
        """
        Get results from cql search result with all related fields
        Search for entities in Confluence using the Confluence Query Language (CQL)

        :param cql:
        :param start: OPTIONAL: The start point of the collection to return. Default: 0.
        :param limit: OPTIONAL: The limit of the number of issues to return, this may be restricted by
                        fixed system limits. Default by built-in method: 25
        :param excerpt: the excerpt strategy to apply to the result, one of : indexed, highlight, none.
                        This defaults to highlight
        :param expand: OPTIONAL: the properties to expand on the search result,
                        this may cause database requests for some properties
        :param include_archived_spaces: OPTIONAL: whether to include content in archived spaces in the result,
                                    this defaults to false
        :return:
        """
        params = {}
        if start is not None:
            params["start"] = int(start)
        if limit is not None:
            params["limit"] = int(limit)
        if cql is not None:
            params["cql"] = cql
        if expand is not None:
            params["expand"] = expand
        if include_archived_spaces is not None:
            params["includeArchivedSpaces"] = include_archived_spaces
        if excerpt is not None:
            params["excerpt"] = excerpt

        try:
            response = self.get("rest/api/search", params=params)
        except HTTPError as e:
            if e.response.status_code == 400:
                raise ApiValueError("The query cannot be parsed", reason=e)

            raise

        return response

    def iter_cql(
        self,
        cql,
        start=0,
        limit=None,
        expand=None,
        include_archived_spaces=None,
        excerpt=None,
    ):
        """Yield every result of a CQL search, following Confluence pagination.

        Unlike :meth:`cql`, this does not materialize all results in memory.
        """
        params = {"start": int(start)} if start is not None else {}
        if limit is not None:
            params["limit"] = int(limit)
        if cql is not None:
            params["cql"] = cql
        if expand is not None:
            params["expand"] = expand
        if include_archived_spaces is not None:
            params["includeArchivedSpaces"] = include_archived_spaces
        if excerpt is not None:
            params["excerpt"] = excerpt
        return self._get_paged("rest/api/search", params=params)

    def cql_all(self, *args, **kwargs):
        """Return all paginated CQL results as a list.

        Prefer :meth:`iter_cql` for large result sets.
        """
        return list(self.iter_cql(*args, **kwargs))

    def get_page_as_pdf(self, page_id):
        """
        Export page as standard pdf exporter

        :param page_id: Page ID
        :return: PDF File
        """
        headers = self.form_token_headers
        url = self._ui_url(f"spaces/flyingpdf/pdfpageexport.action?pageId={page_id}")
        response = self.get(url, headers=headers, absolute=True, advanced_mode=True)
        content = response.content
        if not content.startswith(b"%PDF-"):
            raise ApiError(
                "Confluence returned non-PDF content while exporting the page from "
                f"{getattr(response, 'url', url)}. Check the page permissions, "
                "authentication configuration, and Confluence context path."
            )
        return content

    def iter_page_tree_as_pdf(self, page_id):
        """Yield ``(page_id, pdf_bytes)`` for a page and all descendant pages.

        Confluence exposes single-page PDF export but does not provide a
        supported REST operation for one merged arbitrary subtree PDF. Results
        are yielded in depth-first page-tree order so callers can stream files
        to disk or merge them with their preferred PDF library.
        """
        pending_page_ids = [page_id]
        while pending_page_ids:
            current_page_id = pending_page_ids.pop()
            yield current_page_id, self.get_page_as_pdf(current_page_id)
            children = list(self.get_page_child_by_type(current_page_id, type="page"))
            pending_page_ids.extend(child["id"] for child in reversed(children))

    def export_page_tree_as_pdf(self, page_id):
        """Return individual PDFs for a page subtree keyed by page ID.

        Prefer :meth:`iter_page_tree_as_pdf` for large hierarchies to avoid
        keeping every PDF in memory.
        """
        return dict(self.iter_page_tree_as_pdf(page_id))

    def get_page_as_word(self, page_id):
        """Export a page through Confluence's legacy Word exporter.

        Returns the response bytes exactly as provided by Confluence. The
        exporter does not produce a DOCX file (nor necessarily a binary DOC
        file); its output is a Word-readable multipart HTML document. There is
        no supported Confluence REST endpoint for DOCX export.

        :param page_id: Page ID
        :return: Legacy Word-export bytes
        """
        headers = self.form_token_headers
        url = self._ui_url(f"exportword?pageId={page_id}")
        return self.get(url, headers=headers, not_json_response=True, absolute=True)

    def get_space_export(self, space_key: str, export_type: str) -> str:
        """
        Export a Confluence space to a file of the specified type.
        (!) This method was developed for Confluence Cloud and may not work with Confluence on-prem.
        (!) This is an experimental method that does not trigger an officially supported REST endpoint.
        It may break if Atlassian changes the space export front-end logic.

        :param space_key: The key of the space to export.
        :param export_type: The type of export to perform. Valid values are: 'html', 'csv', 'xml', 'pdf'.
        :return: The URL to download the exported file.
        """

        # Space export is a browser workflow, not a REST resource. ``self.url``
        # normally ends in ``/rest/api/<version>``, so derive the Confluence UI
        # context before requesting its action endpoints.
        ui_base_url = self.url.split("/rest/api/", 1)[0]

        def ui_url(path: str) -> str:
            return self.url_joiner(ui_base_url, path)

        def get_atl_request(link: str):
            # Nested function  used to get atl_token used for XSRF protection.
            # This is only applicable to html/csv/xml space exports
            try:
                response = self.get(ui_url(link), absolute=True, advanced_mode=True)
                parsed_html = BeautifulSoup(response.text, "html.parser")
                atl_token = parsed_html.find("input", {"name": "atl_token"}).get("value")  # type: ignore[union-attr]
                return atl_token
            except Exception as e:
                raise ApiError("Problems with getting the atl_token for get_space_export method :", reason=e)

        try:
            log.info(
                "Initiated experimental get_space_export method for export type: "
                + export_type
                + " from Confluence space: "
                + space_key
            )
            if export_type == "csv":
                form_data = dict(
                    atl_token=get_atl_request(f"spaces/exportspacecsv.action?key={space_key}"),
                    exportType="TYPE_CSV",
                    contentOption="all",
                    includeComments="true",
                    confirm="Export",
                )
            elif export_type == "html":
                form_data = {
                    "atl_token": get_atl_request(f"spaces/exportspacehtml.action?key={space_key}"),
                    "exportType": "TYPE_HTML",
                    "contentOption": "visibleOnly",
                    "includeComments": "true",
                    "confirm": "Export",
                }
            elif export_type == "xml":
                form_data = {
                    "atl_token": get_atl_request(f"spaces/exportspacexml.action?key={space_key}"),
                    "exportType": "TYPE_XML",
                    "contentOption": "all",
                    "includeComments": "true",
                    "confirm": "Export",
                }
            elif export_type == "pdf":
                url = "spaces/flyingpdf/doflyingpdf.action?key=" + space_key
                log.info("Initiated PDF  space export")
                raise ValueError("PDF space export is not supported yet for Server/Data Center")
            else:
                raise ValueError("Invalid export_type parameter value. Valid values are: 'html/csv/xml/pdf'")
            url = ui_url(f"spaces/doexportspace.action?key={space_key}")

            # Sending a POST request that triggers the space export.
            response = self.session.post(
                url,
                headers=self.form_token_headers,
                data=form_data,
                timeout=self.timeout,
                verify=self.verify_ssl,
                proxies=self.proxies,
            )
            response.raise_for_status()
            parsed_html = BeautifulSoup(response.text, "html.parser")
            # Getting the poll URL to get the export progress status
            try:
                poll_tag = parsed_html.find("meta", {"name": "ajs-pollURI"})
                if poll_tag is None:
                    raise ValueError("poll URL meta tag not found in export response")
                poll_url = cast("str", poll_tag.get("content"))
            except Exception as e:
                raise ApiError("Problems with getting the poll_url for get_space_export method :", reason=e)
            running_task = True
            while running_task:
                try:
                    progress_url = urljoin(ui_base_url + "/", poll_url)
                    progress_response = self.get(progress_url, absolute=True) or {}
                    log.info(f"Space {space_key} export status: {progress_response.get('message', 'None')}")
                    if progress_response and progress_response.get("complete"):
                        parsed_html = BeautifulSoup(progress_response.get("message") or "", "html.parser")
                        download_tag = parsed_html.find("a", {"class": "space-export-download-path"})
                        if download_tag is None:
                            raise ValueError("download link not found in export completion message")
                        download_url = cast("str", download_tag.get("href"))
                        return urljoin(ui_base_url + "/", download_url)
                    time.sleep(30)
                except Exception as e:
                    raise ApiError(
                        "Encountered error during space export status check from space " + space_key, reason=e
                    )

            raise ApiError(f"Space export for {space_key} did not complete")
        except Exception as e:
            raise ApiError("Encountered error during space export from space " + space_key, reason=e)

    def iter_space_exports(self, space_keys, export_type: str):
        """Yield exported-space download URLs one space at a time.

        The underlying Confluence export is an asynchronous browser workflow.
        Confluence limits concurrent exports, so this iterator intentionally
        waits for each export to finish before starting the next one. It is a
        safer alternative to invoking :meth:`get_space_export` concurrently
        from multiple threads.

        :param space_keys: Iterable of Confluence space keys.
        :param export_type: Export type accepted by :meth:`get_space_export`.
        :return: Iterator of ``(space_key, download_url)`` tuples.
        """
        for space_key in space_keys:
            yield space_key, self.get_space_export(space_key, export_type)

    def export_page(self, page_id):
        """
        Alias method for export page as pdf

        :param page_id: Page ID
        :return: PDF File
        """
        return self.get_page_as_pdf(page_id)

    def get_descendant_page_id(self, space, parent_id, title):
        """
        Provide  space, parent_id and title of the descendant page, it will return the descendant page_id

        :param space: str
        :param parent_id: int
        :param title: str
        :return: page_id of the page whose title is passed in argument
        """
        url = "rest/api/content/search"
        cql = f'parent={parent_id} AND space="{space}"'

        try:
            # A parent can have more children than fit on one page of results.
            for each_page in self._get_paged(url, params={"cql": cql}):
                if each_page.get("title") == title:
                    return each_page.get("id")
        except HTTPError as e:
            if e.response.status_code == 400:
                raise ApiValueError("The CQL is invalid or missing", reason=e)

            raise

        return ""

    # Utility Methods
    def clean_all_caches(self):
        """Clean all caches from cache management"""
        headers = self.form_token_headers
        return self.delete("rest/cacheManagement/1.0/cacheEntries", headers=headers)

    def clean_package_cache(self, cache_name="com.gliffy.cache.gon"):
        """Clean caches from cache management
        e.g.
        com.gliffy.cache.gon
        org.hibernate.cache.internal.StandardQueryCache_v5
        """
        headers = self.form_token_headers
        data = {"cacheName": cache_name}
        return self.delete("rest/cacheManagement/1.0/cacheEntries", data=data, headers=headers)

    def get_metadata(self, **kwargs):
        """Get API metadata."""
        return self._get_with_query_kwargs("metadata", **kwargs)

    def get_health(self, **kwargs):
        """Get API health status."""
        return self._get_with_query_kwargs("health", **kwargs)

    def health_check(self):
        """
        Get health status
        https://confluence.atlassian.com/jirakb/how-to-retrieve-health-check-results-using-rest-api-867195158.html

        :return:
        """
        # check as Troubleshooting & Support Tools Plugin
        response = self.get("rest/troubleshooting/1.0/check/")
        if not response:
            # check as support tools
            response = self.get("rest/supportHealthCheck/1.0/check/")
        return response

    def reindex(self):
        """
        Trigger reindexing of Confluence content
        It is not public method for reindex Confluence

        :return:
        """
        return self.post("reindex")

    def get_reindex_progress(self, **kwargs):
        """Get reindex progress."""
        return self._get_with_query_kwargs("reindex", **kwargs)

    def reindex_get_status(self):
        """
        Get reindex status of Confluence

        :return:
        """
        url = "rest/prototype/1/index/reindex"
        return self.get(url)

    def synchrony_enable(self):
        """
        Enable Synchrony

        :return:
        """
        headers = {"X-Atlassian-Token": "no-check"}
        url = "rest/synchrony-interop/enable"
        return self.post(url, headers=headers)

    def synchrony_disable(self):
        """
        Disable Synchrony

        :return:
        """
        headers = {"X-Atlassian-Token": "no-check"}
        url = "rest/synchrony-interop/disable"
        return self.post(url, headers=headers)

    def check_access_mode(self):
        return self.get("rest/api/accessmode")

    def anonymous(self):
        """
        Get information about how anonymous is represented in confluence

        :return:
        """
        try:
            response = self.get("rest/api/user/anonymous")
        except HTTPError as e:
            if e.response.status_code == 403:
                raise ApiPermissionError(
                    "The calling user does not have permission to use Confluence",
                    reason=e,
                )

            raise

        return response

    def check_long_tasks_result(self, start=None, limit=None, expand=None):
        """
        Get result of long tasks

        :param start: OPTIONAL: The start point of the collection to return. Default: None (0).
        :param limit: OPTIONAL: The limit of the number of pages to return, this may be restricted by
                            fixed system limits. Default: 50
        :param expand:
        :return:
        """
        params = {}
        if expand:
            params["expand"] = expand
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        return self.get("rest/api/longtask", params=params)

    def check_long_task_result(self, task_id, expand=None):
        """
        Get result of long tasks

        :param task_id: task id
        :param expand:
        :return:
        """
        params = None
        if expand:
            params = {"expand": expand}

        try:
            response = self.get(f"rest/api/longtask/{task_id}", params=params)
        except HTTPError as e:
            if e.response.status_code == 404:
                # Raise ApiError as the documented reason is ambiguous
                raise ApiError(
                    "There is no task with the given key, " "or the calling user does not have permission to view it",
                    reason=e,
                )

            raise

        return response

    def audit(
        self,
        start_date=None,
        end_date=None,
        start=None,
        limit=None,
        search_string=None,
    ):
        """
        Fetch a paginated list of AuditRecord instances dating back to a certain time

        :param start_date:
        :param end_date:
        :param start:
        :param limit:
        :param search_string:
        :return:
        """
        url = "rest/api/audit"
        params = {}
        if start_date:
            params["startDate"] = start_date
        if end_date:
            params["endDate"] = end_date
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        if search_string:
            params["searchString"] = search_string
        return self.get(url, params=params)

    """
        ##############################################################################################
        #   Team Calendars REST API implements  (https://jira.atlassian.com/browse/CONFSERVER-51003) #
        ##############################################################################################
        """

    def team_calendars_get_sub_calendars(self, include=None, viewing_space_key=None, calendar_context=None):
        """
        Get subscribed calendars

        :param include:
        :param viewing_space_key:
        :param calendar_context:
        :return:
        """
        url = "rest/calendar-services/1.0/calendar/subcalendars"
        params = {}
        if include:
            params["include"] = include
        if viewing_space_key:
            params["viewingSpaceKey"] = viewing_space_key
        if calendar_context:
            params["calendarContext"] = calendar_context
        return self.get(url, params=params)

    def team_calendars_get_sub_calendars_watching_status(self, include=None):
        url = "rest/calendar-services/1.0/calendar/subcalendars/watching/status"
        params = {}
        if include:
            params["include"] = include
        return self.get(url, params=params)

    def team_calendar_events(self, sub_calendar_id, start, end, user_time_zone_id=None):
        """
        Get calendar event status

        :param sub_calendar_id:
        :param start:
        :param end:
        :param user_time_zone_id:
        :return:
        """
        url = "rest/calendar-services/1.0/calendar/events"
        params = {}
        if sub_calendar_id:
            params["subCalendarId"] = sub_calendar_id
        if user_time_zone_id:
            params["userTimeZoneId"] = user_time_zone_id
        if start:
            params["start"] = start
        if end:
            params["end"] = end
        return self.get(url, params=params)

    def get_mobile_parameters(self, username):
        """
        Get mobile paramaters

        :param username:
        :return:
        """
        url = f"rest/mobile/1.0/profile/{username}"
        return self.get(url)

    def avatar_upload_for_user(self, user_key, data):
        """

        :param user_key:
        :param data: json like {"avatarDataURI":"image in base64"}
        :return:
        """
        url = f"rest/user-profile/1.0/{user_key}/avatar/upload"
        return self.post(url, data=data)

    def avatar_set_default_for_user(self, user_key):
        """
        :param user_key:
        :return:
        """
        url = f"rest/user-profile/1.0/{user_key}/avatar/default"
        return self.get(url)

    def add_user(self, email, fullname, username, password):
        """
        Create a user.
        Uses ``POST /rest/api/admin/user`` (the legacy JSON-RPC plugin was removed in
        Confluence 9 and silently returned an HTML page instead of creating the user).
        Requires Confluence administrator permissions.

        :param email: str - email address of the user
        :param fullname: str - full name of the user
        :param username: str - username of the user
        :param password: str - initial password of the user
        :return: Creation result with the new user key
        """
        data = {"userName": username, "fullName": fullname, "email": email, "password": password}
        return self.post(
            "rest/api/admin/user",
            data=data,
            headers={"X-Atlassian-Token": "no-check", "Content-Type": "application/json"},
        )

    def change_user_password(self, username, password):
        """
        That method related to changing user password via json rpc for Confluence Server
        """
        params = {"name": username}
        url = "rpc/json-rpc/confluenceservice-v2"
        data = {
            "jsonrpc": "2.0",
            "method": "changeUserPassword",
            "params": [params, password],
        }
        self.post(url, data=data)

    def change_my_password(self, oldpass, newpass):
        """
        That method related to changing calling user's own password via json rpc for Confluence Server
        """
        url = "rpc/json-rpc/confluenceservice-v2"
        data = {
            "jsonrpc": "2.0",
            "method": "changeMyPassword",
            "params": [oldpass, newpass],
        }
        self.post(url, data=data)

    def add_user_to_group(self, group_name, username, **kwargs):
        """
        Add given user to a group.
        Uses the documented endpoint ``PUT /rest/api/user/{username}/group/{groupName}``
        (the former ``POST group/{name}/member`` route was never a valid Confluence
        Server/Data Center endpoint and returns 405).

        :param group_name: str - name of group to add user to
        :param username: str - username of user to add to group
        :return: Current state of the group
        """
        return self.put(f"user/{username}/group/{group_name}", **kwargs)

    def remove_user_from_group(self, group_name, username, **kwargs):
        """
        Remove the given {@link User} identified by username from the given {@link Group} identified by groupName.
        Uses the documented endpoint ``DELETE /rest/api/user/{username}/group/{groupName}``
        (the former ``DELETE group/{name}/member/{username}`` route does not exist on
        Confluence Server/Data Center and returns 404).
        This method is idempotent i.e. if the membership is not present then no action will be taken.

        :param username: str - username of user to add to group
        :param group_name: str - name of group to add user to
        :return: Current state of the group
        """
        return self.delete(f"user/{username}/group/{group_name}", **kwargs)

    # Space Permissions
    def get_all_space_permissions(self, space_key):
        """
        Returns list of permissions granted to users and groups in the particular space.

        :param space_key:
        :return:
        """
        url = f"rest/api/space/{space_key}/permissions"
        return self.get(url)

    def set_permissions_to_multiple_items_for_space(self, space_key, user_key=None, group_name=None, operations=None):
        """
        Sets permissions to multiple users/groups in the given space.
        Request should contain all permissions that user/group/anonymous user will have in a given space.
        If permission is absent in the request, but was granted before, it will be revoked.
        If empty list of permissions passed to user/group/anonymous user,
        then all their existing permissions will be revoked.
        If user/group/anonymous user not mentioned in the request, their permissions will not be revoked.

        Maximum 40 different users/groups/anonymous user could be passed in the request.

        :param space_key:
        :param user_key:
        :param group_name:
        :param operations:
        :return:
        """
        url = f"rest/api/space/{space_key}/permissions"
        params = []

        if user_key:
            params.append({"userKey": user_key, "operations": operations or []})

        if group_name:
            params.append({"groupName": group_name, "operations": operations or []})

        if not user_key and not group_name:
            params.append({"operations": operations or []})
        payload_json = json.dumps(params)
        return self.post(url, data=payload_json)

    def get_permissions_granted_to_anonymous_for_space(self, space_key):
        """
        Get permissions granted to anonymous user for the given space

        :param space_key:
        :return:
        """
        url = f"rest/api/space/{space_key}/permissions/anonymous"
        return self.get(url)

    def set_permissions_to_anonymous_for_space(self, space_key, operations=None):
        """
        Grant permissions to anonymous user in the given space. Operation doesn't override existing permissions,
        will only add those one that weren't granted before. Multiple permissions could be passed in one request.
        Supported targetType and operationKey pairs:

        space read
        space administer
        space export
        space restrict
        space delete_own
        space delete_mail
        page create
        page delete
        blogpost create
        blogpost delete
        comment create
        comment delete
        attachment create
        attachment delete

        :param space_key:
        :param operations:
        :return:
        """
        url = f"rest/api/space/{space_key}/permissions/anonymous/grant"
        return self.put(url, data=operations or [])

    def remove_permissions_from_anonymous_for_space(self, space_key, operations=None):
        """
        Revoke permissions from anonymous user in the given space.
        If anonymous user doesn't have permissions that we are trying to revoke,
        those permissions will be silently skipped. Multiple permissions could be passed in one request.
        Supported targetType and operationKey pairs:

        space read
        space administer
        space export
        space restrict
        space delete_own
        space delete_mail
        page create
        page delete
        blogpost create
        blogpost delete
        comment create
        comment delete
        attachment create
        attachment delete

        :param space_key:
        :param operations:
        :return:
        """
        url = f"rest/api/space/{space_key}/permissions/anonymous/revoke"
        return self.put(url, data=operations or [])

    def get_permissions_granted_to_group_for_space(self, space_key, group_name):
        """
        Get permissions granted to group for the given space

        :param space_key:
        :param group_name:
        :return:
        """
        url = f"rest/api/space/{space_key}/permissions/group/{group_name}"
        return self.get(url)

    def set_permissions_to_group_for_space(self, space_key, group_name, operations=None):
        """
        Grant permissions to group in the given space.
        Operation doesn't override existing permissions, will only add those one that weren't granted before.
        Multiple permissions could be passed in one request. Supported targetType and operationKey pairs:

        space read
        space administer
        space export
        space restrict
        space delete_own
        space delete_mail
        page create
        page delete
        blogpost create
        blogpost delete
        comment create
        comment delete
        attachment create
        attachment delete

        :param space_key:
        :param group_name:
        :param operations:
        :return:
        """
        url = f"rest/api/space/{space_key}/permissions/group/{group_name}/grant"
        return self.put(url, data=operations or [])

    def remove_permissions_from_group_for_space(self, space_key, group_name, operations=None):
        """
        Revoke permissions from a group in the given space.
        If group doesn't have permissions that we are trying to revoke,
        those permissions will be silently skipped. Multiple permissions could be passed in one request.
        Supported targetType and operationKey pairs:

        space read
        space administer
        space export
        space restrict
        space delete_own
        space delete_mail
        page create
        page delete
        blogpost create
        blogpost delete
        comment create
        comment delete
        attachment create
        attachment delete

        :param space_key:
        :param group_name:
        :param operations:
        :return:
        """
        url = f"rest/api/space/{space_key}/permissions/group/{group_name}/revoke"
        return self.put(url, data=operations or [])

    def get_permissions_granted_to_user_for_space(self, space_key, user_key):
        """
        Get permissions granted to user for the given space

        :param space_key:
        :param user_key:
        :return:
        """
        url = f"rest/api/space/{space_key}/permissions/user/{user_key}"
        return self.get(url)

    def set_permissions_to_user_for_space(self, space_key, user_key, operations=None):
        """
        Grant permissions to user in the given space.
        Operation doesn't override existing permissions, will only add those one that weren't granted before.
        Multiple permissions could be passed in one request. Supported targetType and operationKey pairs:

        space read
        space administer
        space export
        space restrict
        space delete_own
        space delete_mail
        page create
        page delete
        blogpost create
        blogpost delete
        comment create
        comment delete
        attachment create
        attachment delete

        :param space_key:
        :param user_key:
        :param operations:
        :return:
        """
        url = f"rest/api/space/{space_key}/permissions/user/{user_key}/grant"
        return self.put(url, data=operations or [])

    def remove_permissions_from_user_for_space(self, space_key, user_key, operations=None):
        """
        Revoke permissions from a user in the given space.
        If user doesn't have permissions that we are trying to revoke,
        those permissions will be silently skipped. Multiple permissions could be passed in one request.
        Supported targetType and operationKey pairs:

        space read
        space administer
        space export
        space restrict
        space delete_own
        space delete_mail
        page create
        page delete
        blogpost create
        blogpost delete
        comment create
        comment delete
        attachment create
        attachment delete

        :param space_key:
        :param user_key:
        :param operations:
        :return:
        """
        url = f"rest/api/space/{space_key}/permissions/user/{user_key}/revoke"
        return self.put(url, data=operations or [])

    def add_space_permissions(
        self,
        space_key,
        subject_type,
        subject_id,
        operation_key,
        operation_target,
    ):
        """
        Add permissions to a space

        :param space_key: str - key of space to add permissions to
        :param subject_type: str - type of subject to add permissions for
        :param subject_id: str - id of subject to add permissions for
        :param operation_key: str - key of operation to add permissions for
        :param operation_target: str - target of operation to add permissions for
        :return: Current permissions of space
        """
        url = f"rest/api/space/{space_key}/permissions"
        data = [
            {
                ("userKey" if subject_type == "user" else "groupName"): subject_id,
                "operations": [{"targetType": operation_target, "operationKey": operation_key}],
            }
        ]

        return self.post(url, data=data, headers=self.experimental_headers)

    def add_space_permission_json_rpc(self, space_key, user, permission):
        """
        The JSON-RPC APIs for Confluence are provided here to help you browse and discover APIs you have access to.
        JSON-RPC APIs operate differently than REST APIs.
        To learn more about how to use these APIs,
        please refer to the Confluence JSON-RPC documentation on Atlassian Developers.
        """
        url = "rpc/json-rpc/confluenceservice-v2"
        data = {
            "jsonrpc": "2.0",
            "method": "addPermissionToSpace",
            "id": 9,
            "params": [permission, user, space_key],
        }
        return self.post(url, data=data).get("result") or {}

    def remove_space_permission(self, space_key, user, permission):
        """
        The JSON-RPC APIs for Confluence are provided here to help you browse and discover APIs you have access to.
        JSON-RPC APIs operate differently than REST APIs.
        To learn more about how to use these APIs,
        please refer to the Confluence JSON-RPC documentation on Atlassian Developers.
        """
        url = "rpc/json-rpc/confluenceservice-v2"
        data = {
            "jsonrpc": "2.0",
            "method": "removePermissionFromSpace",
            "id": 9,
            "params": [permission, user, space_key],
        }
        return self.post(url, data=data).get("result") or {}

    def get_space_permissions(self, space_key, **kwargs):
        """
        Get space permissions.
        """
        return self._get_with_query_kwargs(f"space/{space_key}/permissions", **kwargs)

    def get_global_permissions(self, **kwargs):
        """Get the global permissions granted to groups and users."""
        return self.get("permissions", **kwargs)

    def get_anonymous_permissions(self, **kwargs):
        """Get the permissions granted to anonymous users."""
        return self.get("permissions/anonymous", **kwargs)

    def get_unlicensed_permissions(self, **kwargs):
        """Get the permissions granted to unlicensed users."""
        return self.get("permissions/unlicensed", **kwargs)

    def get_group_permissions(self, group_name, **kwargs):
        """Get the global permissions granted to the given group."""
        return self.get(f"permissions/group/{group_name}", **kwargs)

    def get_user_permissions(self, user_key, **kwargs):
        """Get the global permissions granted to the given user (by key)."""
        return self.get(f"permissions/user/{user_key}", **kwargs)

    def get_space_group_permissions(self, space_key, group_name, **kwargs):
        """Get the permissions granted to the given group in the given space."""
        return self.get(f"space/{space_key}/permissions/group/{group_name}", **kwargs)

    def get_space_user_permissions(self, space_key, user_key, **kwargs):
        """Get the permissions granted to the given user (by key) in the given space."""
        return self.get(f"space/{space_key}/permissions/user/{user_key}", **kwargs)

    def get_content_watchers(self, content_id, start=None, limit=None, **kwargs):
        """Get the users watching the given content."""
        return self._get_with_query_kwargs(f"content/{content_id}/watchers", start=start, limit=limit, **kwargs)

    def get_space_watchers(self, space_key, start=None, limit=None, **kwargs):
        """Get the users watching the given space."""
        return self._get_with_query_kwargs(f"space/{space_key}/watchers", start=start, limit=limit, **kwargs)

    def get_descendant_page_count(self, content_id, **kwargs):
        """Get the counts of descendant pages of each type below the given content."""
        return self._get_with_query_kwargs(f"content/{content_id}/descendant/page/count", **kwargs)

    def get_subtree_of_content_ids(self, page_id):
        """
        Get subtree of page ids

        :param page_id:
        :return: Set of page ID
        """
        output = list()
        output.append(page_id)
        children_pages = self.get_page_child_by_type(page_id)
        for page in children_pages:
            child_subtree = self.get_subtree_of_content_ids(page.get("id"))
            if child_subtree:
                output.extend([p for p in child_subtree])
        return set(output)

    def set_inline_tasks_checkbox(self, page_id, task_id, status):
        """
        Set inline task element value
        status is CHECKED or UNCHECKED

        :return:
        """
        url = f"rest/inlinetasks/1/task/{page_id}/{task_id}/"
        data = {"status": status, "trigger": "VIEW_PAGE"}
        return self.post(url, json=data)

    def get_jira_metadata(self, page_id):
        """
        Get linked Jira ticket metadata
        PRIVATE method

        :param page_id: Page Id
        :return:
        """
        url = "rest/jira-metadata/1.0/metadata"
        params = {"pageId": page_id}
        return self.get(url, params=params)

    def get_jira_metadata_aggregated(self, page_id):
        """
        Get linked Jira ticket aggregated metadata
        PRIVATE method

        :param page_id: Page Id
        :return:
        """
        url = "rest/jira-metadata/1.0/metadata/aggregate"
        params = {"pageId": page_id}
        return self.get(url, params=params)

    def clean_jira_metadata_cache(self, global_id):
        """
        Clean cache for linked Jira app link
        PRIVATE method

        :param global_id: ID of Jira app link
        :return:
        """
        url = "rest/jira-metadata/1.0/metadata/cache"
        params = {"globalId": global_id}
        return self.delete(url, params=params)

    # Collaborative editing
    def collaborative_editing_get_configuration(self):
        """
        Get collaborative editing configuration
        Related to the on-prem setup Confluence Data Center

        :return:
        """
        if self.cloud:
            return ApiNotAcceptable
        url = "rest/synchrony-interop/configuration"
        return self.get(url, headers=self.no_check_headers)

    def collaborative_editing_disable(self):
        """
        Disable collaborative editing
        Related to the on-prem setup Confluence Data Center

        :return:
        """
        if self.cloud:
            return ApiNotAcceptable
        url = "rest/synchrony-interop/disable"
        return self.post(url, headers=self.no_check_headers)

    def collaborative_editing_enable(self):
        """
        Disable collaborative editing
        Related to the on-prem setup Confluence Data Center

        :return:
        """
        if self.cloud:
            return ApiNotAcceptable
        url = "rest/synchrony-interop/enable"
        return self.post(url, headers=self.no_check_headers)

    def collaborative_editing_restart(self):
        """
        Disable collaborative editing
        Related to the on-prem setup Confluence Data Center

        :return:
        """
        if self.cloud:
            return ApiNotAcceptable
        url = "rest/synchrony-interop/restart"
        return self.post(url, headers=self.no_check_headers)

    def collaborative_editing_shared_draft_status(self):
        """
        Status of collaborative editing
        Related to the on-prem setup Confluence Data Center

        :return: false or true parameter in json
            ::

                {
                     "sharedDraftsEnabled": false
                }
        """
        if self.cloud:
            return ApiNotAcceptable
        url = "rest/synchrony-interop/status"
        return self.get(url, headers=self.no_check_headers)

    def collaborative_editing_synchrony_status(self):
        """
        Status of collaborative editing
        Related to the on-prem setup Confluence Data Center

        :return: stopped or running parameter in json
            ::

                {
                    "status": "stopped"
                }
        """
        if self.cloud:
            return ApiNotAcceptable
        url = "rest/synchrony-interop/synchrony-status"
        return self.get(url, headers=self.no_check_headers)

    def synchrony_get_configuration(self):
        """
        Status of collaborative editing
        Related to the on-prem setup Confluence Data Center

        :return:
        """
        if self.cloud:
            return ApiNotAcceptable
        url = "rest/synchrony/1.0/config/status"
        return self.get(url, headers=self.no_check_headers)

    def synchrony_remove_draft(self, page_id):
        """
        Status of collaborative editing
        Related to the on-prem setup Confluence Data Center

        :return:
        """
        if self.cloud:
            return ApiNotAcceptable
        url = f"rest/synchrony/1.0/content/{page_id}/changes/unpublished"
        return self.delete(url)

    def get_license_details(self):
        """
        Returns the license detailed information
        """
        if self.cloud:
            raise ApiNotAcceptable("Confluence Cloud does not provide license details through this API")
        url = "rest/license/1.0/license/details"
        return self.get(url)

    def get_license_user_count(self):
        """
        Returns the total used seats in the license
        """
        if self.cloud:
            raise ApiNotAcceptable("Confluence Cloud does not provide license details through this API")
        url = "rest/license/1.0/license/userCount"
        return self.get(url)

    def get_license_remaining(self):
        """
        Returns the available license seats remaining
        """
        if self.cloud:
            raise ApiNotAcceptable("Confluence Cloud does not provide license details through this API")
        url = "rest/license/1.0/license/remainingSeats"
        return self.get(url)

    def get_license_max_users(self):
        """
        Returns the license max users
        """
        if self.cloud:
            raise ApiNotAcceptable("Confluence Cloud does not provide license details through this API")
        url = "rest/license/1.0/license/maxUsers"
        return self.get(url)

    def get_server_info(self):
        """
        Returns general information about the current Confluence server.
        """
        if self.cloud:
            url = "rest/api/settings/systemInfo"
        else:
            url = "rest/api/server-information"
        return self.get(url)

    # Webhooks
    def get_webhooks(self, event=None, statistics=None, start=None, limit=None, **kwargs):
        """
        Get webhooks registered on this Confluence instance.

        :param event: OPTIONAL: filter by event (comma separated list)
        :param statistics: OPTIONAL: include webhook statistics
        """
        return self._get_with_query_kwargs(
            "webhooks", event=event, statistics=statistics, start=start, limit=limit, **kwargs
        )

    def create_webhook(self, data, **kwargs):
        """
        Create a new webhook.

        :param data: webhook payload, e.g.
            ``{"url": "https://example.com/hook", "events": ["page_created"], "name": "hook"}``
        """
        return self.post("webhooks", data=data, **kwargs)

    def get_webhook(self, webhook_id, statistics=None, **kwargs):
        """
        Get a webhook by ID.

        :param statistics: OPTIONAL: include webhook statistics
        """
        return self._get_with_query_kwargs(f"webhooks/{webhook_id}", statistics=statistics, **kwargs)

    def update_webhook(self, webhook_id, data, **kwargs):
        """Update a webhook."""
        return self.put(f"webhooks/{webhook_id}", data=data, **kwargs)

    def delete_webhook(self, webhook_id, **kwargs):
        """Delete a webhook."""
        return self.delete(f"webhooks/{webhook_id}", **kwargs)

    def get_webhook_latest_invocations(self, webhook_id, event=None, outcome=None, **kwargs):
        """
        Get the latest invocations of a webhook.

        :param event: OPTIONAL: filter by event
        :param outcome: OPTIONAL: filter by outcome (SUCCESS, FAILURE)
        """
        return self._get_with_query_kwargs(f"webhooks/{webhook_id}/latest", event=event, outcome=outcome, **kwargs)

    def get_webhook_statistics(self, webhook_id, event=None, **kwargs):
        """Get statistics (counters) of a webhook's invocations."""
        return self._get_with_query_kwargs(f"webhooks/{webhook_id}/statistics", event=event, **kwargs)

    def get_webhook_statistics_summary(self, webhook_id, **kwargs):
        """Get a summary of a webhook's statistics over successive periods."""
        return self._get_with_query_kwargs(f"webhooks/{webhook_id}/statistics/summary", **kwargs)

    def test_webhook(self, url, **kwargs):
        """Send a test event to the given webhook URL."""
        return self.post("webhooks/test", params={"url": url}, **kwargs)

    # Cluster
    def get_cluster_nodes(self, start=None, limit=None, **kwargs):
        """Get the nodes of the Confluence cluster."""
        return self._get_with_query_kwargs("cluster/nodes", start=start, limit=limit, **kwargs)

    # Color schemes
    def get_color_schemes(self, **kwargs):
        """Get all custom color schemes."""
        return self.get("color-scheme", **kwargs)

    def get_default_color_scheme(self, **kwargs):
        """Get the global default color scheme."""
        return self.get("color-scheme/default", **kwargs)

    def update_color_schemes(self, data, **kwargs):
        """Update custom color schemes."""
        return self.put("color-scheme", data=data, **kwargs)

    def reset_color_schemes(self, **kwargs):
        """Reset all custom color schemes to defaults."""
        return self.put("color-scheme/reset", **kwargs)

    def get_space_color_scheme(self, space_key, **kwargs):
        """Get the color scheme of the given space."""
        return self.get(f"space/{space_key}/color-scheme", **kwargs)

    def set_space_color_scheme(self, space_key, data, **kwargs):
        """Set a custom color scheme for the given space."""
        return self.put(f"space/{space_key}/color-scheme", data=data, **kwargs)

    def reset_space_color_scheme(self, space_key, **kwargs):
        """Reset the color scheme of the given space to the global scheme."""
        return self.put(f"space/{space_key}/color-scheme/reset", **kwargs)

    def get_space_color_scheme_type(self, space_key, **kwargs):
        """Get whether the given space uses the global or a custom color scheme."""
        return self.get(f"space/{space_key}/color-scheme/type", **kwargs)

    def set_space_color_scheme_type(self, space_key, data, **kwargs):
        """Set whether the given space uses the global or a custom color scheme."""
        return self.put(f"space/{space_key}/color-scheme/type", data=data, **kwargs)
