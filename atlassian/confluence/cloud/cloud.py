#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# mypy: disable-error-code="arg-type, assignment, call-overload, index, operator, return-value, union-attr"

"""
Confluence Cloud API implementation
"""
import functools
import logging
import re
import warnings
from typing import Any, Dict, List, Optional

from requests import HTTPError

from .attachments import AttachmentOperations
from .blogposts import BlogPostOperations
from .classification_levels import ClassificationLevelOperations
from .content_properties import ContentPropertyOperations
from .databases import DatabaseOperations
from .folders import FolderOperations
from .graphql import GraphQLOperations
from .page_extras import PageExtrasOperations
from .smart_links import SmartLinkOperations
from .tasks import TaskOperations
from .whiteboards import WhiteboardOperations
from .admin_management import AdminManagementOperations

log = logging.getLogger(__name__)


class ConfluenceCloud(
    ClassificationLevelOperations,
    AttachmentOperations,
    BlogPostOperations,
    ContentPropertyOperations,
    GraphQLOperations,
    PageExtrasOperations,
    SmartLinkOperations,
    WhiteboardOperations,
    TaskOperations,
    FolderOperations,
    DatabaseOperations,
    AdminManagementOperations,
):
    """
    Confluence Cloud API implementation class
    """

    def __init__(self, url: str, *args, **kwargs):
        """
        Initialize the ConfluenceCloud instance

        Args:
            url: The Confluence Cloud URL
            *args: Arguments to pass to ConfluenceBase
            **kwargs: Keyword arguments to pass to ConfluenceBase
        """
        # Cloud always uses V2 API
        kwargs.setdefault("api_version", 2)
        super().__init__(url, *args, **kwargs)

        # Initialize the compatibility method mapping
        self._compatibility_method_mapping: Dict[str, str] = {
            "get_content_children": "get_child_pages",
            "get_all_spaces": "get_spaces",
            "get_space_by_name": "get_space_by_key",
            "add_content_label": "add_page_label",
        }
        # Add compatibility mapping here if needed
        # self._compatibility_method_mapping = {
        #    "old_method_name": "new_method_name"
        # }
        # V1 method names emit their own DeprecationWarning when they are
        # called, so creating the client itself does not warn.

    def __getattr__(self, name):
        """
        Intercept attribute lookup to provide compatibility with v1 method names.

        Args:
            name: The attribute name being looked up

        Returns:
            The corresponding v2 method if a mapping exists

        Raises:
            AttributeError: If no mapping exists and the attribute isn't found
        """
        if hasattr(self, "_compatibility_method_mapping") and name in self._compatibility_method_mapping:
            v2_method_name = self._compatibility_method_mapping[name]
            v2_method = getattr(self, v2_method_name)

            @functools.wraps(v2_method)
            def compatibility_wrapper(*args, **kwargs):
                warnings.warn(
                    f"The method '{name}' is deprecated in ConfluenceCloud. " f"Use '{v2_method_name}' instead.",
                    DeprecationWarning,
                    stacklevel=2,
                )
                return v2_method(*args, **kwargs)

            return compatibility_wrapper

        raise AttributeError(f"'{self.__class__.__name__}' object has no attribute '{name}'")

    def get_page_space(self, page_id: str) -> Dict[str, Any]:
        """Return the space associated with a page (V1 compatibility helper)."""
        if self.api_version == 1:
            return self.get(self.get_endpoint("page_by_id", id=page_id), params={"expand": "space"})
        page = self.get_page_by_id(page_id)
        return page.get("space", page)

    def add_label(self, page_id: str, label: str) -> Dict[str, Any]:
        """Add a label to a page using the selected API version."""
        if self.api_version == 1:
            return self.post(self.get_endpoint("page_labels", id=page_id), data=[{"name": label}])
        return self.add_page_label(page_id, label)

    def create_space(self, key: str, name: str, **kwargs) -> Dict[str, Any]:
        """Create a space; retained for callers migrating from the V1 API."""
        if self.api_version == 1:
            data = {"key": key, "name": name, **kwargs}
            return self.post(self.get_endpoint("spaces"), data=data)
        return self.post(self.get_endpoint("spaces"), data={"key": key, "name": name, **kwargs})

    def get_page_by_id(
        self, page_id: str, body_format: Optional[str] = None, get_body: bool = True, expand: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Returns a page by ID in the v2 API format.

        API Version: 2 (Cloud only)

        Compatibility: This method provides similar functionality to the v1 get_page_by_id
        but with a different parameter set and response structure.

        Args:
            page_id: The ID of the page to be returned
            body_format: (optional) The format of the page body to be returned.
                         Valid values are 'storage', 'atlas_doc_format', or 'view'
            get_body: (optional) Whether to retrieve the page body. Default: True
            expand: (optional) A list of properties to expand in the response
                    Valid values: 'childTypes', 'children.page.metadata', 'children.attachment.metadata',
                    'children.comment.metadata', 'children', 'history', 'ancestors',
                    'body.atlas_doc_format', 'body.storage', 'body.view', 'version'

        Returns:
            The page object in v2 API format

        Raises:
            HTTPError: If the API call fails
            ApiError: If the page does not exist or the user doesn't have permission to view it
        """
        endpoint = self.get_endpoint("page_by_id", id=page_id)
        params = {}

        if body_format:
            if body_format not in ("storage", "atlas_doc_format", "view"):
                raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', or 'view'")
            params["body-format"] = body_format

        if not get_body:
            # "none" is not a valid body-format and Confluence answers 400.
            # Leaving body-format out returns the page without a body.
            params.pop("body-format", None)

        if expand:
            params["expand"] = ",".join(expand)

        return self.get(endpoint, params=params)

    def get_pages(
        self,
        space_id: Optional[str] = None,
        title: Optional[str] = None,
        status: Optional[str] = "current",
        body_format: Optional[str] = None,
        get_body: bool = False,
        expand: Optional[List[str]] = None,
        limit: int = 25,
        sort: Optional[str] = None,
        cursor: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Returns a list of pages based on the provided filters.

        API Version: 2 (Cloud only)

        Compatibility: This method is equivalent to get_all_pages_from_space in v1,
        but uses cursor-based pagination and supports more filtering options.

        Args:
            space_id: (optional) The ID of the space to get pages from
            title: (optional) Filter pages by title
            status: (optional) Filter pages by status, default is 'current'.
                   Valid values: 'current', 'archived', 'draft', 'trashed', 'deleted', 'any'
            body_format: (optional) The format of the page body to be returned.
                         Valid values are 'storage', 'atlas_doc_format', or 'view'
            get_body: (optional) Whether to retrieve the page body. If True and
                      `body_format` is not provided, defaults to `'storage'`. Default: False
            expand: (optional) A list of properties to expand in the response
            limit: (optional) Maximum number of pages to return per request. Default: 25
            sort: (optional) Sorting of the results. Format: [field] or [-field] for descending order
                 Valid fields: 'id', 'created-date', 'modified-date', 'title'
            cursor: (optional) Cursor for pagination. Use the cursor from _links.next in previous response

        Returns:
            Dictionary containing results list and pagination information in v2 API format

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("page")
        params = {"limit": limit}

        if space_id:
            params["space-id"] = space_id

        if title:
            params["title"] = title

        if status:
            if status not in ("current", "archived", "draft", "trashed", "deleted", "any"):
                raise ValueError("Status must be one of 'current', 'archived', 'draft', 'trashed', 'deleted', 'any'")
            params["status"] = status

        if body_format:
            if body_format not in ("storage", "atlas_doc_format", "view"):
                raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', or 'view'")
            params["body-format"] = body_format
        elif get_body:
            params["body-format"] = "storage"

        if expand:
            params["expand"] = ",".join(expand)

        if sort:
            valid_sort_fields = [
                "id",
                "-id",
                "created-date",
                "-created-date",
                "modified-date",
                "-modified-date",
                "title",
                "-title",
            ]
            if sort not in valid_sort_fields:
                raise ValueError(f"Sort must be one of: {', '.join(valid_sort_fields)}")
            params["sort"] = sort

        if cursor:
            params["cursor"] = cursor

        try:
            return list(self._get_paged(endpoint, params=params))
        except Exception as e:
            log.error(f"Failed to retrieve pages: {e}")
            raise

    def get_page_by_title(self, space_key: str, title: str, body_format: str = "storage", **kwargs) -> Dict[str, Any]:
        """
        Get page by space key and title using the V2 API.
        Resolves the space key to space_id and queries the V2 page endpoint.
        Returns a dictionary with 'results' key containing matching pages
        to maintain backward compatibility with V1 callers.
        """
        try:
            space = self.get_space_by_key(space_key)
        except HTTPError as e:
            if e.response is not None and e.response.status_code == 404:
                return {"results": []}
            raise

        if not space or "id" not in space:
            return {"results": []}

        pages = self.get_pages(
            space_id=space["id"],
            title=title,
            status="current",
            body_format=body_format,
            limit=1,
            **kwargs,
        )
        return {"results": pages if isinstance(pages, list) else []}

    def _get_blogposts_by_title(self, space_key: str, title: str) -> List[Dict[str, Any]]:
        """
        Find current blog posts with the given title in a space using the V2 blogposts endpoint.
        Returns an empty list if the space does not exist.
        """
        try:
            space = self.get_space_by_key(space_key)
        except HTTPError as e:
            if e.response is not None and e.response.status_code == 404:
                return []
            raise

        if not space or "id" not in space:
            return []

        params = {"space-id": space["id"], "title": title, "status": "current", "limit": 1}
        return list(self._get_paged(self.get_endpoint("blogpost"), params=params))

    def get_page_id(self, space: str, title: str, type: str = "page") -> Optional[str]:
        """
        Get page ID by space key and title using the V2 API.
        Pass type="blogpost" to look up a blog post instead of a page.
        Returns the ID from the first result or None if not found.
        """
        if type == "blogpost":
            results = self._get_blogposts_by_title(space, title)
        else:
            results = self.get_page_by_title(space, title).get("results", [])
        if results:
            return str(results[0]["id"])
        return None

    def get_page_versions(
        self,
        page_id: str,
        body_format: Optional[str] = None,
        limit: int = 25,
        sort: Optional[str] = None,
        cursor: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Return the version history for a Confluence Cloud page.

        This uses the Cloud V2 version endpoint. Cloud V2 exposes version
        retrieval only; deletion remains unavailable in that API.
        """
        if body_format is not None and body_format not in ("storage", "atlas_doc_format", "view"):
            raise ValueError("body_format must be 'storage', 'atlas_doc_format', or 'view'")
        params: Dict[str, Any] = {"limit": limit}
        if body_format is not None:
            params["body-format"] = body_format
        if sort is not None:
            params["sort"] = sort
        if cursor is not None:
            params["cursor"] = cursor
        return self.get(self.get_endpoint("page_versions", id=page_id), params=params)

    def iter_page_versions(
        self,
        page_id: str,
        body_format: Optional[str] = None,
        limit: int = 25,
        sort: Optional[str] = None,
    ):
        """Yield every version of a Confluence Cloud page lazily."""
        if body_format is not None and body_format not in ("storage", "atlas_doc_format", "view"):
            raise ValueError("body_format must be 'storage', 'atlas_doc_format', or 'view'")
        params: Dict[str, Any] = {"limit": limit}
        if body_format is not None:
            params["body-format"] = body_format
        if sort is not None:
            params["sort"] = sort
        return self._get_paged(self.get_endpoint("page_versions", id=page_id), params=params)

    def get_all_page_versions(
        self,
        page_id: str,
        body_format: Optional[str] = None,
        limit: int = 25,
        sort: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Return every version of a Confluence Cloud page as a list."""
        return list(self.iter_page_versions(page_id, body_format=body_format, limit=limit, sort=sort))

    def get_page_version(self, page_id: str, version_number: int) -> Dict[str, Any]:
        """Return details for one Confluence Cloud page version."""
        return self.get(self.get_endpoint("page_version", id=page_id, version_number=version_number), params={})

    def remove_page_history(self, page_id: str, version_number: int):
        """Remove one historical page version through the Cloud V1 content endpoint."""
        endpoint = self.get_endpoint("page_version_delete", id=page_id, version_number=version_number)
        response = self.delete(endpoint)
        if self.advanced_mode:
            self.raise_for_status(response)
        return response

    def remove_page_history_keep_version(self, page_id: str, keep_last_versions: int) -> None:
        """
        Remove old page versions while retaining the requested number of newest versions.

        Version numbers are immutable and may contain gaps. Read and sort the full
        history before deleting anything so pagination cannot shift during pruning.
        Deletion uses Cloud V1 because Cloud V2 only exposes version retrieval.
        """
        if not isinstance(keep_last_versions, int) or isinstance(keep_last_versions, bool) or keep_last_versions < 1:
            raise ValueError("keep_last_versions must be a positive integer")

        versions = sorted(self.get_all_page_versions(page_id), key=lambda version: version["number"])
        for version in versions[:-keep_last_versions]:
            try:
                self.remove_page_history(page_id, version["number"])
            except HTTPError as error:
                if error.response is None or error.response.status_code != 404:
                    raise
                log.debug("Version %s for page %s is already absent", version["number"], page_id)

    def get_child_pages(
        self,
        parent_id: str,
        status: Optional[str] = "current",
        body_format: Optional[str] = None,
        get_body: bool = False,
        expand: Optional[List[str]] = None,
        limit: int = 25,
        sort: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Returns a list of child pages for the specified parent page.

        Args:
            parent_id: The ID of the parent page
            status: (optional) Filter pages by status, default is 'current'.
                   Valid values: 'current', 'archived', 'any'
            body_format: (optional) The format of the page body to be returned.
                         Valid values are 'storage', 'atlas_doc_format', or 'view'
            get_body: (optional) Whether to retrieve the page body. Default: False
            expand: (optional) A list of properties to expand in the response
            limit: (optional) Maximum number of pages to return per request. Default: 25
            sort: (optional) Sorting of the results. Format: [field] or [-field] for descending order
                 Valid fields: 'id', 'created-date', 'modified-date', 'child-position'

        Returns:
            List of child page objects in v2 API format

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("child_pages", id=parent_id)
        params = {"limit": limit}

        if status:
            # For child pages, only 'current', 'archived', and 'any' are valid
            if status not in ("current", "archived", "any"):
                raise ValueError("Status must be one of 'current', 'archived', 'any'")
            params["status"] = status

        if body_format:
            if body_format not in ("storage", "atlas_doc_format", "view"):
                raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', or 'view'")
            params["body-format"] = body_format

        if expand:
            params["expand"] = ",".join(expand)

        if sort:
            valid_sort_fields = [
                "id",
                "-id",
                "created-date",
                "-created-date",
                "modified-date",
                "-modified-date",
                "child-position",
                "-child-position",
            ]
            if sort not in valid_sort_fields:
                raise ValueError(f"Sort must be one of: {', '.join(valid_sort_fields)}")
            params["sort"] = sort

        try:
            return list(self._get_paged(endpoint, params=params))
        except Exception as e:
            log.error(f"Failed to retrieve child pages: {e}")
            raise

    def create_page(
        self,
        space_id: Optional[str] = None,
        title: str = "",
        body: str = "",
        parent_id: Optional[str] = None,
        body_format: str = "storage",
        status: str = "current",
        representation: Optional[str] = None,
        space: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Creates a new page in Confluence.

        API Version: 2 (Cloud only)

        Compatibility: This method is equivalent to create_page in v1, but with parameter
        differences: space_id instead of space, simplified body format, and no content type.

        Args:
            space_id: The ID of the space where the page will be created
            title: The title of the page
            body: The content of the page
            parent_id: (optional) The ID of the parent page
            body_format: (optional) The format of the body. Default is 'storage'.
                         Valid values: 'storage', 'atlas_doc_format', 'wiki'
            status: (optional) The status of the page. Default is 'current'.
                    Valid values: 'current', 'draft'
            representation: (optional) The content representation - used only for wiki format.
                           Valid value: 'wiki'

        Returns:
            The created page object in v2 API format

        Raises:
            HTTPError: If the API call fails
            ValueError: If invalid parameters are provided
        """
        space_id = space_id or space
        if not space_id:
            raise ValueError("space_id or space is required")
        endpoint = self.get_endpoint("page")

        if body_format not in ("storage", "atlas_doc_format", "wiki"):
            raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', 'wiki'")

        if status not in ("current", "draft"):
            raise ValueError("status must be one of 'current', 'draft'")

        if body_format == "wiki" and representation != "wiki":
            raise ValueError("representation must be 'wiki' when body_format is 'wiki'")

        data = {
            "spaceId": space_id,
            "status": status,
            "title": title,
            "body": {body_format: {"value": body, "representation": representation or body_format}},
        }

        # Add parent ID if provided
        if parent_id:
            data["parentId"] = parent_id

        return self.post(endpoint, data=data)

    def update_page(
        self,
        page_id: str,
        title: Optional[str] = None,
        body: Optional[str] = None,
        body_format: str = "storage",
        status: Optional[str] = None,
        version: Optional[int] = None,
        representation: Optional[str] = None,
        parent_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Updates an existing page.

        API Version: 2 (Cloud only)

        Compatibility: This method is equivalent to update_page in v1, but uses a
        simplified body format. The v2 endpoint requires ``id``, ``status``, ``title``,
        ``body`` and ``version`` in every request; any of ``status``, ``title``, ``body``
        or ``version`` that is not passed is taken from the current page, which is
        fetched once. No extra request is made when all four are passed.

        Args:
            page_id: The ID of the page to update
            title: (optional) The new title of the page. Defaults to the current title.
            body: (optional) The new content of the page. Defaults to the current body,
                  fetched in ``body_format`` ('storage' when ``body_format`` is 'wiki').
            body_format: (optional) The format of the body. Default is 'storage'.
                         Valid values: 'storage', 'atlas_doc_format', 'wiki'
            status: (optional) The new status of the page.
                    Valid values: 'current', 'draft', 'archived'.
                    Defaults to the current status of the page ('current' if unknown).
            version: (optional) The page's current version number. The request sends
                     ``version + 1`` as the new version. If not provided, the current
                     version number is read from the page.
            representation: (optional) The content representation - used only for wiki format.
                           Valid value: 'wiki'
            parent_id: (optional) The ID of the new parent page. Moves the page under
                       that parent within the same space.

        Returns:
            The updated page object in v2 API format

        Raises:
            HTTPError: If the API call fails
            ValueError: If invalid parameters are provided
        """
        endpoint = self.get_endpoint("page_by_id", id=page_id)

        # Validate parameters
        if body and body_format not in ("storage", "atlas_doc_format", "wiki"):
            raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', 'wiki'")

        if status and status not in ("current", "draft", "archived"):
            raise ValueError("status must be one of 'current', 'draft', 'archived'")

        if body_format == "wiki" and representation != "wiki":
            raise ValueError("representation must be 'wiki' when body_format is 'wiki'")

        body_data = None
        if body:
            body_data = {body_format: {"value": body, "representation": representation or body_format}}

        # The v2 PUT requires id, status, title, body and version: fill the
        # missing ones from the current page with a single request.
        if version is None or not status or not title or body_data is None:
            # Wiki markup cannot be read back, so keep the current body as storage.
            current_format = body_format if body_format in ("storage", "atlas_doc_format") else "storage"
            if body_data is None:
                current_page = self.get_page_by_id(page_id, body_format=current_format)
                current_body = (current_page.get("body") or {}).get(current_format) or {}
                if "value" in current_body:
                    body_data = {current_format: {"value": current_body["value"], "representation": current_format}}
            else:
                current_page = self.get_page_by_id(page_id, get_body=False)
            if version is None:
                version = current_page.get("version", {}).get("number", 1)
            status = status or current_page.get("status") or "current"
            title = title or current_page.get("title")

        data = {
            "id": page_id,
            "status": status,
            "title": title,
            "version": {"number": version + 1, "message": "Updated via Python API"},
        }
        if body_data is not None:
            data["body"] = body_data

        if parent_id:
            data["parentId"] = parent_id

        return self.put(endpoint, data=data)

    def update_or_create(
        self,
        parent_id: Optional[str] = None,
        title: Optional[str] = None,
        body: Optional[str] = None,
        body_format: str = "storage",
        representation: Optional[str] = None,
        space: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Updates the page with the given title, or creates it if it does not exist.

        API Version: 2 (Cloud only)

        Compatibility: This method is equivalent to update_or_create in v1, but takes
        ``body_format`` and does not support ``minor_edit``, ``version_comment``,
        ``editor`` or ``full_width``.

        Args:
            parent_id: (optional) The ID of the parent page. Only a direct child of this
                       page is updated; a page with the same title elsewhere in the space
                       is not updated or moved.
            title: The title of the page
            body: The content of the page. An empty string creates an empty page, but
                  leaves the content of an existing page as it is, see ``update_page``.
            body_format: (optional) The format of the body. Default is 'storage'.
                         Valid values: 'storage', 'atlas_doc_format', 'wiki'
            representation: (optional) The content representation - used only for wiki format.
                           Valid value: 'wiki'
            space: (optional) The key of the space. Required when ``parent_id`` is omitted or
                   is not a page, for example a folder. Defaults to the space of the parent page.

        Returns:
            The updated or created page object in v2 API format

        Raises:
            HTTPError: If the API call fails
            ValueError: If invalid parameters are provided
        """
        if not title or body is None:
            raise ValueError("title and body are required")

        if space:
            space_id = self.get_space_by_key(space)["id"]
        elif parent_id:
            space_id = self.get_page_by_id(parent_id, get_body=False)["spaceId"]
        else:
            raise ValueError("space is required when parent_id is omitted")

        pages: Any = self.get_pages(space_id=space_id, title=title)
        if parent_id:
            pages = [page for page in pages if str(page.get("parentId")) == str(parent_id)]

        if pages:
            return self.update_page(
                pages[0]["id"], title=title, body=body, body_format=body_format, representation=representation
            )
        return self.create_page(
            space_id=space_id,
            title=title,
            body=body,
            parent_id=parent_id,
            body_format=body_format,
            representation=representation,
        )

    def delete_page(self, page_id: str, *, purge: bool = False) -> bool:
        """
        Move a page to the trash, or permanently delete an already-trashed page.

        Args:
            page_id: The ID of the page to delete
            purge: Set to True to permanently delete a page from the trash.

        Returns:
            True on success.

        Raises:
            TypeError: If purge is not a boolean
            HTTPError: If the API call fails
        """
        if not isinstance(purge, bool):
            raise TypeError("purge must be a boolean")

        endpoint = self.get_endpoint("page_by_id", id=page_id)

        try:
            if purge:
                params = {"status": "trashed"} if self.api_version == 1 else {"purge": "true"}
                response = self.delete(endpoint, params=params)
                if self.advanced_mode:
                    # In advanced mode the transport leaves HTTP error handling to the caller.
                    self.raise_for_status(response)
            else:
                self.delete(endpoint)
            return True
        except Exception as e:
            log.error(f"Failed to delete page: {e}")
            raise

    def search(
        self,
        query: str,
        cql: Optional[str] = None,
        cursor: Optional[str] = None,
        limit: int = 25,
        excerpt: bool = True,
        body_format: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Search for content in Confluence.

        Confluence Cloud offers CQL search only on the v1 API, so this call is made
        against the v1 search endpoint.

        Args:
            query: Text to search for. It is sent as a ``text ~`` CQL clause
            cql: (optional) Confluence Query Language (CQL) expression to filter by
            cursor: (optional) Cursor to start searching from for pagination
            limit: (optional) Maximum number of results to return per request. Default: 25
            excerpt: (optional) Whether to include excerpts in the response. Default: True
            body_format: (optional) The format for the excerpt if excerpts are included.
                       Valid values: 'view', 'storage', or 'atlas_doc_format'

        Returns:
            Dictionary with search results

        Raises:
            HTTPError: If the API call fails
            ValueError: If invalid parameters are provided
        """
        endpoint = self.get_endpoint("search")
        params = self._search_params(query=query, cql=cql, limit=limit, excerpt=excerpt, body_format=body_format)
        if cursor:
            params["cursor"] = cursor

        try:
            return self.get(endpoint, params=params)
        except Exception as e:
            log.error(f"Failed to perform search: {e}")
            raise

    def cql(
        self,
        cql: str,
        limit: int = 25,
        expand: Optional[str] = None,
        cursor: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Return one page of CQL search results.

        Confluence Cloud offers CQL search only on the v1 API, so this call is made
        against the v1 search endpoint. Use :meth:`iter_cql` to follow the cursor
        through every page.

        Args:
            cql: Confluence Query Language (CQL) expression
            limit: (optional) Maximum number of results to return per request. Default: 25
            expand: (optional) Properties to expand on each result, e.g. 'content.body.storage'
            cursor: (optional) Cursor from the ``_links.next`` of a previous response

        Returns:
            Dictionary with search results

        Raises:
            HTTPError: If the API call fails
        """
        params: Dict[str, Any] = {"cql": cql, "limit": limit}
        if expand:
            params["expand"] = expand
        if cursor:
            params["cursor"] = cursor
        return self.get(self.get_endpoint("search"), params=params)

    def iter_cql(
        self,
        cql: Optional[str] = None,
        query: str = "",
        limit: int = 25,
        excerpt: bool = True,
        body_format: Optional[str] = None,
    ):
        """Yield every Cloud V2 search result, following cursor pagination.

        Args:
            cql: (optional) Confluence Query Language (CQL) expression to filter by
            query: (optional) Text to search for; either *cql* or *query* is required
            limit: Maximum number of results per request. Default: 25
            excerpt: Whether to include excerpts in the response. Default: True
            body_format: (optional) The format for the excerpt if excerpts are included.
                One of 'view', 'storage', or 'atlas_doc_format'

        Yields:
            Each search result element
        """
        params = self._search_params(query=query, cql=cql, limit=limit, excerpt=excerpt, body_format=body_format)
        return self._get_paged(self.get_endpoint("search"), params=params)

    def cql_all(self, *args, **kwargs) -> List[Dict[str, Any]]:
        """Return all paginated Cloud V2 search results as a list.

        Prefer :meth:`iter_cql` for large result sets.
        """
        return list(self.iter_cql(*args, **kwargs))

    @staticmethod
    def _add_text_clause(cql: str, query: str) -> str:
        """Add a ``text ~`` clause for *query* to *cql*, keeping ORDER BY last."""
        text_clause = 'text ~ "{}"'.format(query.replace('"', '\\"'))
        order_by = re.search(r"\border\s+by\b", cql, re.IGNORECASE)
        if order_by:
            return f"{cql[: order_by.start()].rstrip()} AND {text_clause} {cql[order_by.start() :]}"
        return f"{cql} AND {text_clause}"

    def _search_params(
        self,
        query: str = "",
        cql: Optional[str] = None,
        limit: int = 25,
        excerpt: bool = True,
        body_format: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Build query parameters for the v1 CQL search endpoint.

        The endpoint takes a CQL expression only, so a free text *query* becomes a
        ``text ~`` clause and *body_format* becomes the matching ``expand`` value.
        A ValueError is raised when neither *query* nor *cql* is given, or when
        *body_format* is not 'view', 'storage' or 'atlas_doc_format'.
        """
        if not query and not cql:
            raise ValueError("Either 'query' or 'cql' must be provided")
        if cql and query:
            cql = self._add_text_clause(cql, query)
        elif query:
            cql = 'text ~ "{}"'.format(query.replace('"', '\\"'))
        params: Dict[str, Any] = {"limit": limit, "cql": cql}
        if not excerpt:
            params["excerpt"] = "none"
        if body_format:
            if body_format not in ("view", "storage", "atlas_doc_format"):
                raise ValueError("body_format must be one of 'view', 'storage', or 'atlas_doc_format'")
            params["expand"] = f"content.body.{body_format}"
        return params

    def search_content(
        self,
        query: str,
        type: Optional[str] = None,
        space_id: Optional[str] = None,
        status: Optional[str] = "current",
        limit: int = 25,
    ) -> List[Dict[str, Any]]:
        """
        Search for content with specific filters. This is a convenience method
        that builds a CQL query and follows cursor pagination.

        Args:
            query: Text to search for
            _type: (optional) Content type to filter by. Valid values: 'page', 'blogpost', 'comment'
            space_id: (optional) Space ID to restrict search to
            status: (optional) Content status. Valid values: 'current', 'archived', 'draft', 'any'
            limit: (optional) Maximum number of results to fetch per request. All pages are
                   fetched, so the result may be larger. Default: 25

        Returns:
            List of content items matching the search criteria

        Raises:
            HTTPError: If the API call fails
            ValueError: If invalid parameters are provided
        """
        cql_parts = []

        # Add text query
        cql_parts.append(f'text ~ "{query}"')

        # Add type filter
        if type:
            valid_types = ["page", "blogpost", "comment"]
            if type not in valid_types:
                raise ValueError(f"Type must be one of: {', '.join(valid_types)}")
            cql_parts.append(f'type = "{type}"')

        # Add space filter
        if space_id:
            cql_parts.append(f'space.id = "{space_id}"')

        # Add status filter
        if status:
            valid_statuses = ["current", "archived", "draft", "any"]
            if status not in valid_statuses:
                raise ValueError(f"Status must be one of: {', '.join(valid_statuses)}")
            if status != "any":
                cql_parts.append(f'status = "{status}"')

        # Combine all CQL parts
        cql = " AND ".join(cql_parts)

        # Follow pagination so large result sets are not silently truncated
        return list(self.iter_cql(cql=cql, limit=limit))

    def get_spaces(
        self,
        ids: Optional[List[str]] = None,
        keys: Optional[List[str]] = None,
        type: Optional[str] = None,
        status: Optional[str] = None,
        labels: Optional[List[str]] = None,
        sort: Optional[str] = None,
        cursor: Optional[str] = None,
        limit: int = 25,
    ) -> List[Dict[str, Any]]:
        """
        Returns all spaces, optionally filtered by provided parameters.

        Args:
            ids: (optional) List of space IDs to filter by
            keys: (optional) List of space keys to filter by
            type: (optional) Type of spaces to filter by. Valid values: 'global', 'personal'
            status: (optional) Status of spaces to filter by. Valid values: 'current', 'archived'
            labels: (optional) List of labels to filter by (matches any)
            sort: (optional) Sort order. Format: [field] or [-field] for descending
                  Valid fields: 'id', 'key', 'name', 'type', 'status'
            cursor: (optional) Cursor for pagination
            limit: (optional) Maximum number of spaces to return per request. Default: 25

        Returns:
            List of space objects

        Raises:
            HTTPError: If the API call fails
            ValueError: If invalid parameters are provided
        """
        endpoint = self.get_endpoint("spaces")
        params = {"limit": limit}

        # Add optional filters
        if ids:
            params["ids"] = ids

        if keys:
            params["keys"] = keys

        if type:
            if type not in ("global", "personal"):
                raise ValueError("Type must be one of 'global', 'personal'")
            params["type"] = type

        if status:
            if status not in ("current", "archived"):
                raise ValueError("Status must be one of 'current', 'archived'")
            params["status"] = status

        if labels:
            params["labels"] = labels

        if sort:
            valid_sort_fields = ["id", "-id", "key", "-key", "name", "-name", "type", "-type", "status", "-status"]
            if sort not in valid_sort_fields:
                raise ValueError(f"Sort must be one of: {', '.join(valid_sort_fields)}")
            params["sort"] = sort

        if cursor:
            params["cursor"] = cursor

        try:
            if self.api_version == 1:
                return self.get(endpoint, params=params)
            return list(self._get_paged(endpoint, params=params))
        except Exception as e:
            log.error(f"Failed to retrieve spaces: {e}")
            raise

    def get_space_names(self, **kwargs) -> List[str]:
        """Return every visible space name without retrieving page content."""
        return [space["name"] for space in self.get_spaces(**kwargs) if space.get("name")]

    def get_space(self, space_id: str) -> Dict[str, Any]:
        """
        Returns a specific space by ID.

        Args:
            space_id: The ID of the space to retrieve

        Returns:
            Space object with details

        Raises:
            HTTPError: If the API call fails or the space doesn't exist
        """
        endpoint = self.get_endpoint("space_by_id", id=space_id)

        try:
            return self.get(endpoint)
        except Exception as e:
            log.error(f"Failed to retrieve space with ID {space_id}: {e}")
            raise

    def get_space_by_key(self, space_key: str) -> Dict[str, Any]:
        """
        Returns a specific space by key.
        This uses the get_spaces method with a key filter and returns the first match.

        Args:
            space_key: The key of the space to retrieve

        Returns:
            Space object with details

        Raises:
            HTTPError: If the API call fails
            ValueError: If no space with the specified key exists
        """
        try:
            spaces = self.get_spaces(keys=[space_key], limit=1)
            if not spaces:
                raise ValueError(f"No space found with key '{space_key}'")
            return spaces[0]
        except Exception as e:
            log.error(f"Failed to retrieve space with key {space_key}: {e}")
            raise

    def get_space_content(
        self, space_id: str, depth: Optional[str] = None, sort: Optional[str] = None, limit: int = 25
    ) -> List[Dict[str, Any]]:
        """
        Returns the content of a space using the search method, following
        cursor pagination so large spaces are not truncated.

        Args:
            space_id: The ID of the space
            depth: (optional) Depth of the search. Valid values: 'root', 'all'
            sort: (optional) Sort order. Format: [field] or [-field] for descending
                  Valid fields: 'created', 'modified'
            limit: (optional) Maximum number of items to fetch per request. All pages
                   are fetched, so the result may be larger. Default: 25

        Returns:
            List of content items in the space

        Raises:
            HTTPError: If the API call fails
        """
        cql_parts = [f'space.id = "{space_id}"']

        # Add depth filter
        if depth == "root":
            cql_parts.append("ancestor = root")

        # Combine CQL parts
        cql = " AND ".join(cql_parts)

        # Define sort for the search
        if sort:
            # Map sort fields to CQL sort fields
            sort_mappings = {
                "created": "created asc",
                "-created": "created desc",
                "modified": "lastmodified asc",
                "-modified": "lastmodified desc",
            }

            if sort in sort_mappings:
                cql += f" order by {sort_mappings[sort]}"
            else:
                valid_sorts = list(sort_mappings.keys())
                raise ValueError(f"Sort must be one of: {', '.join(valid_sorts)}")

        # Follow pagination so large spaces are not silently truncated
        return list(self.iter_cql(cql=cql, limit=limit))

    def archive_space(self, space_key: str) -> Dict[str, Any]:
        """
        Archive a space.

        Args:
            space_key: The key of the space to archive

        Returns:
            Response from the API

        Raises:
            HTTPError: If the API call fails or the space doesn't exist
        """
        endpoint = f"rest/api/space/{space_key}/archive"

        try:
            return self.put(endpoint, absolute=False)
        except Exception as e:
            log.error(f"Failed to archive space {space_key}: {e}")
            raise

    def get_trashed_contents_by_space(
        self, space_key: str, cursor: Optional[str] = None, expand: Optional[List[str]] = None, limit: int = 100
    ) -> Dict[str, Any]:
        """
        Get trashed contents by space.

        Args:
            space_key: The key of the space
            cursor: (optional) Cursor for pagination
            expand: (optional) List of properties to expand
            limit: (optional) Maximum number of results to return. Default: 100

        Returns:
            Response containing trashed content items

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = f"rest/api/space/{space_key}/content/trash"
        params = {"limit": limit}

        if cursor:
            params["cursor"] = cursor

        if expand:
            params["expand"] = ",".join(expand)

        try:
            return self.get(endpoint, params=params, absolute=False)
        except Exception as e:
            log.error(f"Failed to get trashed contents for space {space_key}: {e}")
            raise

    # --------------------------------------------------
    # Page Property Methods (Phase 3)
    # --------------------------------------------------

    def get_page_properties(self, page_id: str, cursor: Optional[str] = None, limit: int = 25) -> List[Dict[str, Any]]:
        """
        Returns all properties for a page.

        Args:
            page_id: The ID of the page
            cursor: (optional) Cursor for pagination
            limit: (optional) Maximum number of properties to return per request. Default: 25

        Returns:
            List of page property objects

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("page_properties", id=page_id)
        params = {"limit": limit}

        if cursor:
            params["cursor"] = cursor

        try:
            if self.api_version == 1:
                return self.get(endpoint, params=params)
            return list(self._get_paged(endpoint, params=params))
        except Exception as e:
            log.error(f"Failed to retrieve properties for page {page_id}: {e}")
            raise

    def get_page_property_by_key(self, page_id: str, property_key: str) -> Dict[str, Any]:
        """
        Returns a page property by key.

        Args:
            page_id: The ID of the page
            property_key: The key of the property to retrieve

        Returns:
            The page property object

        Raises:
            HTTPError: If the API call fails
            ValueError: If no V2 property matches the key
        """
        if self.api_version == 1:
            return self.get(self.get_endpoint("page_property_by_key", id=page_id, key=property_key))
        return self._get_v2_property_by_key("page", page_id, property_key)

    def create_page_property(self, page_id: str, property_key: str, property_value: Any) -> Dict[str, Any]:
        """
        Creates a new property for a page.

        Args:
            page_id: The ID of the page
            key: The key of the property to create. Must only contain alphanumeric
                characters and periods
            value: The value of the property. Can be any JSON-serializable value

        Returns:
            The created property object

        Raises:
            HTTPError: If the API call fails
            ValueError: If the key has invalid characters
        """
        # Validate key format
        if not re.match(r"^[a-zA-Z0-9.]+$", property_key):
            raise ValueError("Property key must only contain alphanumeric characters and periods.")

        endpoint = self.get_endpoint("page_properties", id=page_id)

        data = {"key": property_key, "value": property_value}

        try:
            return self.post(endpoint, data=data)
        except Exception as e:
            log.error(f"Failed to create property {property_key} for page {page_id}: {e}")
            raise

    def update_page_property(
        self, page_id: str, property_key: str, property_value: Any, version: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Updates an existing property for a page.

        Args:
            page_id: The ID of the page
            property_key: The key of the property to update
            property_value: The new value of the property. Can be any JSON-serializable value
            version: (optional) The version number of the property for concurrency control.
                    If not provided, the current version will be retrieved and incremented

        Returns:
            The updated page property object

        Raises:
            HTTPError: If the API call fails
            ValueError: If the property doesn't exist
        """
        if self.api_version == 2 or version is None:
            current_property = self.get_page_property_by_key(page_id, property_key)
            if version is None:
                version = current_property["version"]["number"]

        data = {
            "key": property_key,
            "value": property_value,
            "version": {"number": version + 1, "message": "Updated via Python API"},
        }

        if self.api_version == 1:
            return self.put(self.get_endpoint("page_property_by_key", id=page_id, key=property_key), data=data)
        return self.update_v2_content_property("page", page_id, current_property["id"], data)

    def delete_page_property(self, page_id: str, property_key: str) -> bool:
        """
        Deletes a property from a page.

        Args:
            page_id: The ID of the page
            property_key: The key of the property to delete

        Returns:
            True if the property was successfully deleted.

        Raises:
            HTTPError: If the API call fails
            ValueError: If no V2 property matches the key
        """
        if self.api_version == 1:
            response = self.delete(self.get_endpoint("page_property_by_key", id=page_id, key=property_key))
        else:
            prop = self.get_page_property_by_key(page_id, property_key)
            response = self.delete_v2_content_property("page", page_id, prop["id"])
        if self.advanced_mode:
            self.raise_for_status(response)
        return True

    # --------------------------------------------------
    # Label Methods (Phase 3)
    # --------------------------------------------------

    def get_page_labels(
        self, page_id: str, prefix: Optional[str] = None, cursor: Optional[str] = None, limit: int = 25
    ) -> List[Dict[str, Any]]:
        """
        Returns all labels for a page.

        Args:
            page_id: The ID of the page
            prefix: (optional) Filter the results to labels with a specific prefix
            cursor: (optional) Cursor for pagination
            limit: (optional) Maximum number of labels to return per request. Default: 25

        Returns:
            List of label objects

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("page_labels", id=page_id)
        params = {"limit": limit}

        if prefix:
            params["prefix"] = prefix

        if cursor:
            params["cursor"] = cursor

        try:
            if self.api_version == 1:
                return self.get(endpoint, params=params)
            return list(self._get_paged(endpoint, params=params))
        except Exception as e:
            log.error(f"Failed to retrieve labels for page {page_id}: {e}")
            raise

    def add_page_label(self, page_id: str, label: str) -> Dict[str, Any]:
        """
        Adds a label to a page.

        The Confluence Cloud v2 API only exposes labels for reading, so this call is
        made against the v1 endpoint.

        Args:
            page_id: The ID of the page
            label: The label to add

        Returns:
            The response of the v1 label endpoint, holding the created labels in
            its ``results`` list

        Raises:
            HTTPError: If the API call fails
            ValueError: If the label is invalid
        """
        if not label:
            raise ValueError("Label cannot be empty")

        endpoint = self.get_endpoint("page_labels_write", id=page_id)

        data = [{"prefix": "global", "name": label}]

        try:
            return self.post(endpoint, data=data)
        except Exception as e:
            log.error(f"Failed to add label '{label}' to page {page_id}: {e}")
            raise

    def add_page_labels(self, page_id: str, labels: List[str]) -> List[Dict[str, Any]]:
        """
        Adds multiple labels to a page.

        The Confluence Cloud v2 API only exposes labels for reading, so this call is
        made against the v1 endpoint.

        Args:
            page_id: The ID of the page
            labels: List of labels to add

        Returns:
            The response of the v1 label endpoint, holding the created labels in
            its ``results`` list

        Raises:
            HTTPError: If the API call fails
            ValueError: If any of the labels are invalid
        """
        if not labels:
            raise ValueError("Labels list cannot be empty")

        endpoint = self.get_endpoint("page_labels_write", id=page_id)

        data = [{"prefix": "global", "name": label} for label in labels]

        try:
            return self.post(endpoint, data=data)
        except Exception as e:
            log.error(f"Failed to add labels {labels} to page {page_id}: {e}")
            raise

    def delete_page_label(self, page_id: str, label: str) -> bool:
        """
        Deletes a label from a page.

        The Confluence Cloud v2 API only exposes labels for reading, so this call is
        made against the v1 endpoint.

        Args:
            page_id: The ID of the page
            label: The label to delete

        Returns:
            True if the label was successfully deleted, False otherwise

        Raises:
            HTTPError: If the API call fails
        """
        if not label:
            raise ValueError("Label cannot be empty")

        endpoint = self.get_endpoint("page_labels_write", id=page_id)
        params = {"name": label}

        try:
            self.delete(endpoint, params=params)
            return True
        except Exception as e:
            log.error(f"Failed to delete label '{label}' from page {page_id}: {e}")
            raise

    def get_space_labels(
        self, space_id: str, prefix: Optional[str] = None, cursor: Optional[str] = None, limit: int = 25
    ) -> List[Dict[str, Any]]:
        """
        Returns all labels for a space.

        Args:
            space_id: The ID of the space
            prefix: (optional) Filter the results to labels with a specific prefix
            cursor: (optional) Cursor for pagination
            limit: (optional) Maximum number of labels to return per request. Default: 25

        Returns:
            List of label objects

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("space_labels", id=space_id)
        params = {"limit": limit}

        if prefix:
            params["prefix"] = prefix

        if cursor:
            params["cursor"] = cursor

        try:
            return list(self._get_paged(endpoint, params=params))
        except Exception as e:
            log.error(f"Failed to retrieve labels for space {space_id}: {e}")
            raise

    def add_space_label(self, space_id: str, label: str) -> Dict[str, Any]:
        """
        Adds a label to a space.

        Args:
            space_id: The ID of the space
            label: The label to add

        Returns:
            The created label object

        Raises:
            HTTPError: If the API call fails
            ValueError: If the label is invalid
        """
        if not label:
            raise ValueError("Label cannot be empty")

        endpoint = self.get_endpoint("space_labels", id=space_id)

        data = {"name": label}

        try:
            return self.post(endpoint, data=data)
        except Exception as e:
            log.error(f"Failed to add label '{label}' to space {space_id}: {e}")
            raise

    def add_space_labels(self, space_id: str, labels: List[str]) -> List[Dict[str, Any]]:
        """
        Adds multiple labels to a space.

        Args:
            space_id: The ID of the space
            labels: List of labels to add

        Returns:
            List of created label objects

        Raises:
            HTTPError: If the API call fails
            ValueError: If any of the labels are invalid
        """
        if not labels:
            raise ValueError("Labels list cannot be empty")

        endpoint = self.get_endpoint("space_labels", id=space_id)

        data = [{"name": label} for label in labels]

        try:
            return self.post(endpoint, data=data)
        except Exception as e:
            log.error(f"Failed to add labels {labels} to space {space_id}: {e}")
            raise

    def delete_space_label(self, space_id: str, label: str) -> bool:
        """
        Delete a label from a space.

        Args:
            space_id: The ID of the space
            label: The name of the label to delete

        Returns:
            True if successful

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("space_labels", id=space_id)

        try:
            self.delete(f"{endpoint}/{label}")
            return True
        except Exception as e:
            log.error(f"Failed to delete label '{label}' from space {space_id}: {e}")
            raise

    # Comment methods

    def get_page_footer_comments(
        self,
        page_id: str,
        body_format: Optional[str] = None,
        cursor: Optional[str] = None,
        limit: int = 25,
        sort: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Get footer comments for a page.

        Args:
            page_id: ID of the page
            body_format: (optional) Format of the body to be returned.
                        Valid values: 'storage', 'atlas_doc_format', 'view'
            cursor: (optional) Cursor to use for pagination
            limit: (optional) Maximum number of comments to return per request. Default: 25
            sort: (optional) Sort order for comments
                Valid values: 'created-date', '-created-date', 'modified-date', '-modified-date'

        Returns:
            List of footer comments

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("page_footer_comments", id=page_id)
        params = {"limit": limit}

        if body_format:
            if body_format not in ("storage", "atlas_doc_format", "view"):
                raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', or 'view'")
            params["body-format"] = body_format

        if cursor:
            params["cursor"] = cursor

        if sort:
            valid_sort_fields = ["created-date", "-created-date", "modified-date", "-modified-date"]
            if sort not in valid_sort_fields:
                raise ValueError(f"Sort must be one of: {', '.join(valid_sort_fields)}")
            params["sort"] = sort

        try:
            return list(self._get_paged(endpoint, params=params))
        except Exception as e:
            log.error(f"Failed to get footer comments for page {page_id}: {e}")
            raise

    def get_page_inline_comments(
        self,
        page_id: str,
        body_format: Optional[str] = None,
        cursor: Optional[str] = None,
        limit: int = 25,
        sort: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Get inline comments for a page.

        Args:
            page_id: ID of the page
            body_format: (optional) Format of the body to be returned.
                        Valid values: 'storage', 'atlas_doc_format', 'view'
            cursor: (optional) Cursor to use for pagination
            limit: (optional) Maximum number of comments to return per request. Default: 25
            sort: (optional) Sort order for comments
                Valid values: 'created-date', '-created-date', 'modified-date', '-modified-date'

        Returns:
            List of inline comments

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("page_inline_comments", id=page_id)
        params = {"limit": limit}

        if body_format:
            if body_format not in ("storage", "atlas_doc_format", "view"):
                raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', or 'view'")
            params["body-format"] = body_format

        if cursor:
            params["cursor"] = cursor

        if sort:
            valid_sort_fields = ["created-date", "-created-date", "modified-date", "-modified-date"]
            if sort not in valid_sort_fields:
                raise ValueError(f"Sort must be one of: {', '.join(valid_sort_fields)}")
            params["sort"] = sort

        try:
            return list(self._get_paged(endpoint, params=params))
        except Exception as e:
            log.error(f"Failed to get inline comments for page {page_id}: {e}")
            raise

    def get_blogpost_footer_comments(
        self,
        blogpost_id: str,
        body_format: Optional[str] = None,
        cursor: Optional[str] = None,
        limit: int = 25,
        sort: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Get footer comments for a blog post.

        Args:
            blogpost_id: ID of the blog post
            body_format: (optional) Format of the body to be returned.
                        Valid values: 'storage', 'atlas_doc_format', 'view'
            cursor: (optional) Cursor to use for pagination
            limit: (optional) Maximum number of comments to return per request. Default: 25
            sort: (optional) Sort order for comments
                Valid values: 'created-date', '-created-date', 'modified-date', '-modified-date'

        Returns:
            List of footer comments

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("blogpost_footer_comments", id=blogpost_id)
        params = {"limit": limit}

        if body_format:
            if body_format not in ("storage", "atlas_doc_format", "view"):
                raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', or 'view'")
            params["body-format"] = body_format

        if cursor:
            params["cursor"] = cursor

        if sort:
            valid_sort_fields = ["created-date", "-created-date", "modified-date", "-modified-date"]
            if sort not in valid_sort_fields:
                raise ValueError(f"Sort must be one of: {', '.join(valid_sort_fields)}")
            params["sort"] = sort

        try:
            return list(self._get_paged(endpoint, params=params))
        except Exception as e:
            log.error(f"Failed to get footer comments for blog post {blogpost_id}: {e}")
            raise

    def get_blogpost_inline_comments(
        self,
        blogpost_id: str,
        body_format: Optional[str] = None,
        cursor: Optional[str] = None,
        limit: int = 25,
        sort: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Get inline comments for a blog post.

        Args:
            blogpost_id: ID of the blog post
            body_format: (optional) Format of the body to be returned.
                        Valid values: 'storage', 'atlas_doc_format', 'view'
            cursor: (optional) Cursor to use for pagination
            limit: (optional) Maximum number of comments to return per request. Default: 25
            sort: (optional) Sort order for comments
                Valid values: 'created-date', '-created-date', 'modified-date', '-modified-date'

        Returns:
            List of inline comments

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("blogpost_inline_comments", id=blogpost_id)
        params = {"limit": limit}

        if body_format:
            if body_format not in ("storage", "atlas_doc_format", "view"):
                raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', or 'view'")
            params["body-format"] = body_format

        if cursor:
            params["cursor"] = cursor

        if sort:
            valid_sort_fields = ["created-date", "-created-date", "modified-date", "-modified-date"]
            if sort not in valid_sort_fields:
                raise ValueError(f"Sort must be one of: {', '.join(valid_sort_fields)}")
            params["sort"] = sort

        try:
            return list(self._get_paged(endpoint, params=params))
        except Exception as e:
            log.error(f"Failed to get inline comments for blog post {blogpost_id}: {e}")
            raise

    def get_attachment_comments(
        self,
        attachment_id: str,
        body_format: Optional[str] = None,
        cursor: Optional[str] = None,
        limit: int = 25,
        sort: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Get comments for an attachment.

        Args:
            attachment_id: ID of the attachment
            body_format: (optional) Format of the body to be returned.
                        Valid values: 'storage', 'atlas_doc_format', 'view'
            cursor: (optional) Cursor to use for pagination
            limit: (optional) Maximum number of comments to return per request. Default: 25
            sort: (optional) Sort order for comments
                Valid values: 'created-date', '-created-date', 'modified-date', '-modified-date'

        Returns:
            List of comments

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("attachment_comments", id=attachment_id)
        params = {"limit": limit}

        if body_format:
            if body_format not in ("storage", "atlas_doc_format", "view"):
                raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', or 'view'")
            params["body-format"] = body_format

        if cursor:
            params["cursor"] = cursor

        if sort:
            valid_sort_fields = ["created-date", "-created-date", "modified-date", "-modified-date"]
            if sort not in valid_sort_fields:
                raise ValueError(f"Sort must be one of: {', '.join(valid_sort_fields)}")
            params["sort"] = sort

        try:
            return list(self._get_paged(endpoint, params=params))
        except Exception as e:
            log.error(f"Failed to get comments for attachment {attachment_id}: {e}")
            raise

    def get_custom_content_comments(
        self,
        custom_content_id: str,
        body_format: Optional[str] = None,
        cursor: Optional[str] = None,
        limit: int = 25,
        sort: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Get comments for custom content.

        Args:
            custom_content_id: ID of the custom content
            body_format: (optional) Format of the body to be returned.
                        Valid values: 'storage', 'atlas_doc_format', 'view'
            cursor: (optional) Cursor to use for pagination
            limit: (optional) Maximum number of comments to return per request. Default: 25
            sort: (optional) Sort order for comments
                Valid values: 'created-date', '-created-date', 'modified-date', '-modified-date'

        Returns:
            List of comments

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("custom_content_comments", id=custom_content_id)
        params = {"limit": limit}

        if body_format:
            if body_format not in ("storage", "atlas_doc_format", "view"):
                raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', or 'view'")
            params["body-format"] = body_format

        if cursor:
            params["cursor"] = cursor

        if sort:
            valid_sort_fields = ["created-date", "-created-date", "modified-date", "-modified-date"]
            if sort not in valid_sort_fields:
                raise ValueError(f"Sort must be one of: {', '.join(valid_sort_fields)}")
            params["sort"] = sort

        try:
            return list(self._get_paged(endpoint, params=params))
        except Exception as e:
            log.error(f"Failed to get comments for custom content {custom_content_id}: {e}")
            raise

    def get_comment_children(
        self,
        comment_id: str,
        body_format: Optional[str] = None,
        cursor: Optional[str] = None,
        limit: int = 25,
        sort: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Get child comments for a comment.

        Args:
            comment_id: ID of the parent comment
            body_format: (optional) Format of the body to be returned.
                        Valid values: 'storage', 'atlas_doc_format', 'view'
            cursor: (optional) Cursor to use for pagination
            limit: (optional) Maximum number of comments to return per request. Default: 25
            sort: (optional) Sort order for comments
                Valid values: 'created-date', '-created-date', 'modified-date', '-modified-date'

        Returns:
            List of child comments

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("comment_children", id=comment_id)
        params = {"limit": limit}

        if body_format:
            if body_format not in ("storage", "atlas_doc_format", "view"):
                raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', or 'view'")
            params["body-format"] = body_format

        if cursor:
            params["cursor"] = cursor

        if sort:
            valid_sort_fields = ["created-date", "-created-date", "modified-date", "-modified-date"]
            if sort not in valid_sort_fields:
                raise ValueError(f"Sort must be one of: {', '.join(valid_sort_fields)}")
            params["sort"] = sort

        try:
            return list(self._get_paged(endpoint, params=params))
        except Exception as e:
            log.error(f"Failed to get child comments for comment {comment_id}: {e}")
            raise

    def get_comment_by_id(
        self,
        comment_id: str,
        body_format: Optional[str] = None,
        version: Optional[int] = None,
        comment_type: str = "footer-comments",
    ) -> Dict[str, Any]:
        """
        Get a comment by ID.

        Args:
            comment_id: ID of the comment
            body_format: (optional) Format of the body to be returned.
                        Valid values: 'storage', 'atlas_doc_format', 'view'
            version: (optional) Version number to retrieve
            comment_type: (optional) 'footer-comments' or 'inline-comments'

        Returns:
            Comment details

        Raises:
            HTTPError: If the API call fails
        """
        if comment_type not in ("footer-comments", "inline-comments"):
            raise ValueError("comment_type must be 'footer-comments' or 'inline-comments'")
        endpoint = self.get_endpoint(
            "footer_comment" if comment_type == "footer-comments" else "inline_comment", id=comment_id
        )
        params = {}

        if body_format:
            if body_format not in ("storage", "atlas_doc_format", "view"):
                raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', or 'view'")
            params["body-format"] = body_format

        if version:
            params["version"] = version

        try:
            return self.get(endpoint, params=params)
        except Exception as e:
            log.error(f"Failed to get comment {comment_id}: {e}")
            raise

    def create_page_footer_comment(self, page_id: str, body: str, body_format: str = "storage") -> Dict[str, Any]:
        """
        Create a footer comment on a page.

        Args:
            page_id: ID of the page
            body: Body of the comment
            body_format: (optional) Format of the comment body.
                        Valid values: 'storage', 'atlas_doc_format', 'wiki'

        Returns:
            The created comment

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("comment")

        if body_format not in ("storage", "atlas_doc_format", "wiki"):
            raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', 'wiki'")

        data = {"pageId": page_id, "body": {body_format: {"representation": body_format, "value": body}}}

        try:
            return self.post(endpoint, data=data)
        except Exception as e:
            log.error(f"Failed to create footer comment on page {page_id}: {e}")
            raise

    def create_page_inline_comment(
        self, page_id: str, body: str, inline_comment_properties: Dict[str, Any], body_format: str = "storage"
    ) -> Dict[str, Any]:
        """
        Create an inline comment on a page.

        Args:
            page_id: ID of the page
            body: Body of the comment
            inline_comment_properties: Properties for inline comment, e.g.::

                {
                   "textSelection": "text to highlight",
                   "textSelectionMatchCount": 3,
                   "textSelectionMatchIndex": 1
                }
            body_format: (optional) Format of the comment body.
                        Valid values: 'storage', 'atlas_doc_format', 'wiki'

        Returns:
            The created comment

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("inline_comments")

        if body_format not in ("storage", "atlas_doc_format", "wiki"):
            raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', 'wiki'")

        required_props = ["textSelection", "textSelectionMatchCount", "textSelectionMatchIndex"]
        for prop in required_props:
            if prop not in inline_comment_properties:
                raise ValueError(f"inline_comment_properties must contain '{prop}'")

        data = {
            "pageId": page_id,
            "body": {body_format: {"representation": body_format, "value": body}},
            "inlineCommentProperties": inline_comment_properties,
        }

        try:
            return self.post(endpoint, data=data)
        except Exception as e:
            log.error(f"Failed to create inline comment on page {page_id}: {e}")
            raise

    def create_blogpost_footer_comment(
        self, blogpost_id: str, body: str, body_format: str = "storage"
    ) -> Dict[str, Any]:
        """
        Create a footer comment on a blog post.

        Args:
            blogpost_id: ID of the blog post
            body: Body of the comment
            body_format: (optional) Format of the comment body.
                        Valid values: 'storage', 'atlas_doc_format', 'wiki'

        Returns:
            The created comment

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("comment")

        if body_format not in ("storage", "atlas_doc_format", "wiki"):
            raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', 'wiki'")

        data = {"blogPostId": blogpost_id, "body": {body_format: {"representation": body_format, "value": body}}}

        try:
            return self.post(endpoint, data=data)
        except Exception as e:
            log.error(f"Failed to create footer comment on blog post {blogpost_id}: {e}")
            raise

    def create_custom_content_comment(
        self, custom_content_id: str, body: str, body_format: str = "storage"
    ) -> Dict[str, Any]:
        """
        Create a comment on custom content.

        Args:
            custom_content_id: ID of the custom content
            body: Body of the comment
            body_format: (optional) Format of the comment body.
                        Valid values: 'storage', 'atlas_doc_format', 'wiki'

        Returns:
            The created comment

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("comment")

        if body_format not in ("storage", "atlas_doc_format", "wiki"):
            raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', 'wiki'")

        data = {
            "customContentId": custom_content_id,
            "body": {body_format: {"representation": body_format, "value": body}},
        }

        try:
            return self.post(endpoint, data=data)
        except Exception as e:
            log.error(f"Failed to create comment on custom content {custom_content_id}: {e}")
            raise

    def create_attachment_comment(self, attachment_id: str, body: str, body_format: str = "storage") -> Dict[str, Any]:
        """
        Create a comment on an attachment.

        Args:
            attachment_id: ID of the attachment
            body: Body of the comment
            body_format: (optional) Format of the comment body.
                        Valid values: 'storage', 'atlas_doc_format', 'wiki'

        Returns:
            The created comment

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("comment")

        if body_format not in ("storage", "atlas_doc_format", "wiki"):
            raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', 'wiki'")

        data = {"attachmentId": attachment_id, "body": {body_format: {"representation": body_format, "value": body}}}

        try:
            return self.post(endpoint, data=data)
        except Exception as e:
            log.error(f"Failed to create comment on attachment {attachment_id}: {e}")
            raise

    def create_comment_reply(self, parent_comment_id: str, body: str, body_format: str = "storage") -> Dict[str, Any]:
        """
        Create a reply to an existing comment.

        Args:
            parent_comment_id: ID of the parent comment
            body: Body of the comment
            body_format: (optional) Format of the comment body.
                        Valid values: 'storage', 'atlas_doc_format', 'wiki'

        Returns:
            The created comment

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("comment")

        if body_format not in ("storage", "atlas_doc_format", "wiki"):
            raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', 'wiki'")

        data = {
            "parentCommentId": parent_comment_id,
            "body": {body_format: {"representation": body_format, "value": body}},
        }

        try:
            return self.post(endpoint, data=data)
        except Exception as e:
            log.error(f"Failed to create reply to comment {parent_comment_id}: {e}")
            raise

    def update_comment(
        self,
        comment_id: str,
        body: str,
        version: int,
        body_format: str = "storage",
        resolved: Optional[bool] = None,
        comment_type: str = "footer-comments",
    ) -> Dict[str, Any]:
        """
        Update an existing comment.

        Args:
            comment_id: ID of the comment
            body: Updated body of the comment
            version: Current version number of the comment (will increment by 1)
            body_format: (optional) Format of the comment body.
                        Valid values: 'storage', 'atlas_doc_format', 'wiki'
            resolved: (optional) For inline comments - whether to mark as resolved
            comment_type: (optional) 'footer-comments' or 'inline-comments'

        Returns:
            The updated comment

        Raises:
            HTTPError: If the API call fails
        """
        if comment_type not in ("footer-comments", "inline-comments"):
            raise ValueError("comment_type must be 'footer-comments' or 'inline-comments'")
        endpoint = self.get_endpoint(
            "footer_comment" if comment_type == "footer-comments" else "inline_comment", id=comment_id
        )

        if body_format not in ("storage", "atlas_doc_format", "wiki"):
            raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', 'wiki'")

        data = {
            "version": {"number": version + 1},
            "body": {body_format: {"representation": body_format, "value": body}},
        }

        if resolved is not None:
            data["resolved"] = resolved

        try:
            return self.put(endpoint, data=data)
        except Exception as e:
            log.error(f"Failed to update comment {comment_id}: {e}")
            raise

    def delete_comment(self, comment_id: str, comment_type: str = "footer-comments") -> bool:
        """
        Delete a comment.

        Args:
            comment_id: ID of the comment to delete
            comment_type: (optional) 'footer-comments' or 'inline-comments'

        Returns:
            True if successful

        Raises:
            HTTPError: If the API call fails
        """
        if comment_type not in ("footer-comments", "inline-comments"):
            raise ValueError("comment_type must be 'footer-comments' or 'inline-comments'")
        endpoint = self.get_endpoint(
            "footer_comment" if comment_type == "footer-comments" else "inline_comment", id=comment_id
        )

        try:
            self.delete(endpoint)
            return True
        except Exception as e:
            log.error(f"Failed to delete comment {comment_id}: {e}")
            raise

    """
    ##############################################################################################
    #   Confluence Custom Content API (Cloud only)  #
    ##############################################################################################
    """

    def create_custom_content(
        self,
        type: str,
        title: str,
        body: str,
        space_id: Optional[str] = None,
        page_id: Optional[str] = None,
        blog_post_id: Optional[str] = None,
        custom_content_id: Optional[str] = None,
        status: str = "current",
        body_format: str = "storage",
    ) -> Dict[str, Any]:
        """
        Creates a new custom content.

        Args:
            type: Type of custom content
            title: Title of the custom content
            body: Content body in the specified format
            space_id: (optional) ID of the containing space
            page_id: (optional) ID of the containing page
            blog_post_id: (optional) ID of the containing blog post
            custom_content_id: (optional) ID of the containing custom content
            status: (optional) Status of the custom content, default is "current".
                   Valid values are "current" or "draft"
            body_format: (optional) Format of the body. Default is "storage".
                        Valid values are "storage", "atlas_doc_format", or "raw"

        Returns:
            Created custom content data

        Raises:
            HTTPError: If the API call fails
            ValueError: If invalid parameters are provided
        """
        endpoint = self.get_endpoint("custom_content")

        if body_format not in ("storage", "atlas_doc_format", "raw"):
            raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', 'raw'")

        if status not in ("current", "draft"):
            raise ValueError("status must be one of 'current', 'draft'")

        # At least one container ID must be provided
        if not any([space_id, page_id, blog_post_id, custom_content_id]):
            raise ValueError(
                "At least one container ID (space_id, page_id, blog_post_id, or custom_content_id) must be provided"
            )

        data = {
            "type": type,
            "title": title,
            "body": {body_format: {"representation": body_format, "value": body}},
            "status": status,
        }

        if space_id:
            data["spaceId"] = space_id
        if page_id:
            data["pageId"] = page_id
        if blog_post_id:
            data["blogPostId"] = blog_post_id
        if custom_content_id:
            data["customContentId"] = custom_content_id

        try:
            return self.post(endpoint, data=data)
        except Exception as e:
            log.error(f"Failed to create custom content: {e}")
            raise

    def get_custom_content_by_id(self, custom_content_id: str, body_format: Optional[str] = None) -> Dict[str, Any]:
        """
        Get custom content by its ID.

        Args:
            custom_content_id: ID of the custom content to retrieve
            body_format: (optional) Format to retrieve the body in.
                        Valid values: "storage", "atlas_doc_format", "raw", "view"

        Returns:
            Custom content data

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("custom_content_by_id", id=custom_content_id)

        params = {}
        if body_format:
            if body_format not in ("storage", "atlas_doc_format", "raw", "view"):
                raise ValueError("body_format must be one of 'storage', 'atlas_doc_format', 'raw', 'view'")
            params["body-format"] = body_format

        try:
            return self.get(endpoint, params=params)
        except Exception as e:
            log.error(f"Failed to get custom content {custom_content_id}: {e}")
            raise

    def get_custom_content(
        self,
        type: Optional[str] = None,
        space_id: Optional[str] = None,
        page_id: Optional[str] = None,
        blog_post_id: Optional[str] = None,
        custom_content_id: Optional[str] = None,
        ids: Optional[List[str]] = None,
        status: Optional[str] = None,
        body_format: Optional[str] = None,
        sort: Optional[str] = None,
        cursor: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Get custom content with optional filtering.

        Args:
            _type: (optional) Filter by custom content type
            space_id: (optional) Filter by space ID
            page_id: (optional) Filter by page ID
            blog_post_id: (optional) Filter by blog post ID
            custom_content_id: (optional) Filter by parent custom content ID
            ids: (optional) List of custom content IDs to filter by
            status: (optional) Filter by status. Valid values: "current", "draft", "archived", "trashed", "deleted", "any"
            body_format: (optional) Format to retrieve the body in.
                        Valid values: "storage", "atlas_doc_format", "raw", "view"
            sort: (optional) Sort order. Example: "id", "-created-date"
            cursor: (optional) Cursor for pagination
            limit: (optional) Maximum number of results to return

        Returns:
            List of custom content

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("custom_content")

        params = {}
        if type:
            params["type"] = type
        if space_id:
            params["space-id"] = space_id
        if page_id:
            params["page-id"] = page_id
        if blog_post_id:
            params["blog-post-id"] = blog_post_id
        if custom_content_id:
            params["custom-content-id"] = custom_content_id
        if ids:
            params["id"] = ",".join(ids)
        if status:
            params["status"] = status
        if body_format:
            params["body-format"] = body_format
        if sort:
            params["sort"] = sort
        if limit:
            params["limit"] = limit
        if cursor:
            params["cursor"] = cursor

        try:
            return list(self._get_paged(endpoint, params=params))
        except Exception as e:
            log.error(f"Failed to retrieve custom content: {e}")
            raise

    def add_custom_content_label(self, custom_content_id: str, label: str, prefix: str = "global") -> Dict[str, Any]:
        """
        Adds a label to custom content.

        Args:
            custom_content_id: The ID of the custom content
            label: The label to add
            prefix: (optional) The prefix of the label. Default is "global"

        Returns:
            The created label object

        Raises:
            HTTPError: If the API call fails
            ValueError: If the label is invalid
        """
        if not label:
            raise ValueError("Label cannot be empty")

        endpoint = self.get_endpoint("custom_content_labels", id=custom_content_id)

        data = {"name": label, "prefix": prefix}

        try:
            return self.post(endpoint, data=data)
        except Exception as e:
            log.error(f"Failed to add label '{label}' to custom content {custom_content_id}: {e}")
            raise

    def delete_custom_content_label(self, custom_content_id: str, label: str, prefix: str = "global") -> bool:
        """
        Delete a label from custom content.

        Args:
            custom_content_id: The ID of the custom content
            label: The label to delete
            prefix: (optional) The prefix of the label. Default is "global"

        Returns:
            True if the label was successfully deleted, False otherwise

        Raises:
            HTTPError: If the API call fails
            ValueError: If the label is invalid
        """
        if not label:
            raise ValueError("Label cannot be empty")

        endpoint = self.get_endpoint("custom_content_labels", id=custom_content_id)
        params = {"name": label, "prefix": prefix}

        try:
            self.delete(endpoint, params=params)
            return True
        except Exception as e:
            log.error(f"Failed to delete label '{label}' from custom content {custom_content_id}: {e}")
            raise

    def get_custom_content_labels(
        self,
        custom_content_id: str,
        prefix: Optional[str] = None,
        cursor: Optional[str] = None,
        sort: Optional[str] = None,
        limit: int = 25,
    ) -> List[Dict[str, Any]]:
        """
        Returns all labels for custom content.

        Args:
            custom_content_id: The ID of the custom content
            prefix: (optional) Filter the results to labels with a specific prefix
            cursor: (optional) Cursor for pagination
            sort: (optional) Sort order for the results. Valid values: 'name', '-name'
            limit: (optional) Maximum number of labels to return per request. Default: 25

        Returns:
            List of label objects

        Raises:
            HTTPError: If the API call fails
        """
        endpoint = self.get_endpoint("custom_content_labels", id=custom_content_id)
        params = {"limit": limit}

        if prefix:
            params["prefix"] = prefix

        if cursor:
            params["cursor"] = cursor

        if sort:
            if sort not in ("name", "-name"):
                raise ValueError("Sort must be one of 'name', '-name'")
            params["sort"] = sort

        try:
            return list(self._get_paged(endpoint, params=params))
        except Exception as e:
            log.error(f"Failed to retrieve labels for custom content {custom_content_id}: {e}")
            raise

    def create_custom_content_property(self, custom_content_id: str, key: str, value: Any) -> Dict[str, Any]:
        """
        Creates a new property for custom content.

        Args:
            custom_content_id: The ID of the custom content
            key: The key of the property to create. Must only contain alphanumeric
                characters, periods, and hyphens
            value: The value of the property. Can be any JSON-serializable value

        Returns:
            The created property object

        Raises:
            HTTPError: If the API call fails
            ValueError: If the key has invalid characters
        """
        # Validate key format
        if not re.match(r"^[a-zA-Z0-9.\-]+$", key):
            raise ValueError("Property key must only contain alphanumeric characters, periods, and hyphens.")

        endpoint = self.get_endpoint("custom_content_properties", id=custom_content_id)

        data = {"key": key, "value": value}

        try:
            return self.post(endpoint, data=data)
        except Exception as e:
            log.error(f"Failed to create property {key} for custom content {custom_content_id}: {e}")
            raise

    def update_custom_content_property(
        self, custom_content_id: str, key: str, value: Any, version_number: int, version_message: str = ""
    ) -> Dict[str, Any]:
        """
        Updates an existing property for custom content.

        Args:
            custom_content_id: The ID of the custom content
            key: The key of the property to update
            value: The new value of the property. Can be any JSON-serializable value
            version_number: The version number for concurrency control
            version_message: (optional) A message describing the change

        Returns:
            The updated property object

        Raises:
            HTTPError: If the API call fails
        """
        prop = self.get_custom_content_property_by_key(custom_content_id, key)
        data = {
            "key": key,
            "value": value,
            "version": {"number": version_number, "message": version_message},
        }

        return self.update_v2_content_property("custom_content", custom_content_id, prop["id"], data)

    def delete_custom_content_property(self, custom_content_id: str, key: str) -> bool:
        """
        Deletes a property from custom content.

        Args:
            custom_content_id: The ID of the custom content
            key: The key of the property to delete

        Returns:
            True if the property was successfully deleted.

        Raises:
            HTTPError: If the API call fails
            ValueError: If no property matches the key
        """
        prop = self.get_custom_content_property_by_key(custom_content_id, key)
        response = self.delete_v2_content_property("custom_content", custom_content_id, prop["id"])
        if self.advanced_mode:
            self.raise_for_status(response)
        return True

    def update_custom_content(
        self,
        custom_content_id: str,
        type: str,
        title: str,
        body: str,
        status: str,
        version_number: int,
        space_id: str,
        version_message: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Update a custom-content item."""
        data = {
            "id": custom_content_id,
            "type": type,
            "title": title,
            "body": {"storage": {"representation": "storage", "value": body}},
            "status": status,
            "version": {"number": version_number, "message": version_message},
            "spaceId": space_id,
        }
        return self.put(self.get_endpoint("custom_content_by_id", id=custom_content_id), data=data)

    def get_custom_content_properties(self, custom_content_id: str, sort: Optional[str] = None, limit: int = 25):
        """Return all properties attached to a custom-content item."""
        return self._get_paged(
            self.get_endpoint("custom_content_properties", id=custom_content_id), params={"sort": sort, "limit": limit}
        )

    def get_custom_content_property_by_key(self, custom_content_id: str, property_key: str):
        """Return a custom-content property by key."""
        return self._get_v2_property_by_key("custom_content", custom_content_id, property_key)

    def delete_custom_content(self, custom_content_id: str):
        """Delete a custom-content item."""
        return self.delete(self.get_endpoint("custom_content_by_id", id=custom_content_id))

    def get_custom_content_children(self, custom_content_id: str, cursor: Optional[str] = None, limit: int = 25):
        return self._get_paged(
            self.get_endpoint("custom_content_children", id=custom_content_id),
            params={"cursor": cursor, "limit": limit},
        )

    def get_custom_content_ancestors(self, custom_content_id: str):
        response = self.get(self.get_endpoint("custom_content_ancestors", id=custom_content_id))
        return response.get("results", []) if response else []

    def get_content_by_id(self, content_id: str, **kwargs) -> Dict[str, Any]:
        """Deprecated v1-compatible alias for :meth:`get_page_by_id`."""
        warnings.warn("get_content_by_id is deprecated; use get_page_by_id", DeprecationWarning, stacklevel=2)
        return self.get_page_by_id(content_id, **kwargs)

    def get_content(self, **kwargs):
        """Deprecated v1-compatible alias for :meth:`get_pages`."""
        warnings.warn("get_content is deprecated; use get_pages", DeprecationWarning, stacklevel=2)
        return self.get_pages(**kwargs)

    def get_content_property(self, content_id: str, key: str) -> Dict[str, Any]:
        """Deprecated v1-compatible alias for a page property lookup."""
        warnings.warn(
            "get_content_property is deprecated; use get_page_property_by_key",
            DeprecationWarning,
            stacklevel=2,
        )
        return self.get_page_property_by_key(content_id, key)

    def create_content(self, **kwargs):
        warnings.warn("create_content is deprecated; use create_page", DeprecationWarning, stacklevel=2)
        return self.create_page(**kwargs)

    def update_content(self, content_id: Optional[str] = None, **kwargs):
        warnings.warn("update_content is deprecated; use update_page", DeprecationWarning, stacklevel=2)
        if content_id is not None:
            kwargs["page_id"] = content_id
        return self.update_page(**kwargs)

    def delete_content(self, content_id: str):
        warnings.warn("delete_content is deprecated; use delete_page", DeprecationWarning, stacklevel=2)
        return self.delete_page(content_id)
