"""Tests for Jira Server methods discovered via the REST API Browser catalog (Jira 11.3 DC)."""

from unittest import TestCase
from unittest.mock import patch

from atlassian import JiraServer


class TestJiraServerRabEndpoints(TestCase):
    def setUp(self):
        self.jira = JiraServer("https://jira.example.com")

    def _assert_get(self, method, expected_path, *args, expected_params=None, **kwargs):
        with patch.object(self.jira, "get", return_value={}) as get:
            result = getattr(self.jira, method)(*args, **kwargs)
        self.assertEqual(result, {})
        if expected_params is not None:
            get.assert_called_once_with(expected_path, params=expected_params)
        else:
            get.assert_called_once_with(expected_path)
        return get

    def test_get_my_preferences_requires_key(self):
        self._assert_get("get_my_preferences", "rest/api/2/mypreferences", "timezone", expected_params={"key": "timezone"})

    def test_get_issue_types_paginated(self):
        self._assert_get(
            "get_issue_types_paginated",
            "rest/api/2/issuetype/page",
            expected_params={"startAt": 0, "maxResults": 5},
            start_at=0,
            max_results=5,
        )

    def test_get_priorities_paginated(self):
        self._assert_get(
            "get_priorities_paginated", "rest/api/2/priority/page", expected_params={"startAt": 0, "maxResults": 50}
        )

    def test_get_statuses_paginated(self):
        self._assert_get("get_statuses_paginated", "rest/api/2/status/page", expected_params={"startAt": 0, "maxResults": 50})

    def test_get_resolutions_paginated(self):
        self._assert_get(
            "get_resolutions_paginated", "rest/api/2/resolution/page", expected_params={"startAt": 0, "maxResults": 50}
        )

    def test_get_components_paginated(self):
        self._assert_get(
            "get_components_paginated",
            "rest/api/2/component/page",
            10000,
            expected_params={"startAt": 0, "maxResults": 50, "projectIds": 10000},
        )

    def test_get_email_templates_requests_zip(self):
        with patch.object(self.jira, "get", return_value=b"PK") as get:
            result = self.jira.get_email_templates()
        self.assertEqual(result, b"PK")
        get.assert_called_once_with(
            "rest/api/2/email-templates", headers={"Accept": "application/zip"}, not_json_response=True
        )

    def test_get_email_template_types(self):
        self._assert_get("get_email_template_types", "rest/api/2/email-templates/types")

    def test_get_pinned_comments(self):
        self._assert_get("get_pinned_comments", "rest/api/2/issue/PROJ-1/pinned-comments", "PROJ-1")

    def test_get_subtasks(self):
        self._assert_get("get_subtasks", "rest/api/2/issue/PROJ-1/subtask", "PROJ-1")

    def test_get_search_limits(self):
        self._assert_get("get_search_limit_max_result_window", "rest/api/2/searchLimits/maxResultWindow")
        self._assert_get(
            "get_search_limit_max_aggregation_buckets", "rest/api/2/searchLimits/maxAggregationBuckets"
        )

    def test_get_user_avatars(self):
        self._assert_get(
            "get_user_avatars", "rest/api/2/user/avatars", expected_params={"username": "admin"}, username="admin"
        )

    def test_get_user_list(self):
        self._assert_get(
            "get_user_list", "rest/api/2/user/list", expected_params={"maxResults": 100}
        )

    def test_get_password_policy(self):
        self._assert_get("get_password_policy", "rest/api/2/password/policy")

    def test_get_index_summary(self):
        self._assert_get("get_index_summary", "rest/api/2/index/summary")

    def test_get_projects_picker(self):
        self._assert_get("get_projects_picker", "rest/api/2/projects/picker")

    def test_get_version_remote_links(self):
        self._assert_get("get_version_remote_links", "rest/api/2/version/10000/remotelink", "10000")

    def test_get_version_remote_link(self):
        self._assert_get(
            "get_version_remote_link", "rest/api/2/version/10000/remotelink/20000", "10000", "20000"
        )

    def test_create_version_remote_link(self):
        with patch.object(self.jira, "post", return_value={"id": 1}) as post:
            result = self.jira.create_version_remote_link(
                10000, "global-id", "causes", {"url": "https://example.com", "title": "Example"}
            )
        self.assertEqual(result, {"id": 1})
        post.assert_called_once_with(
            "rest/api/2/version/10000/remotelink",
            data={
                "globalId": "global-id",
                "relationship": "causes",
                "object": {"url": "https://example.com", "title": "Example"},
            },
        )

    def test_delete_version_remote_link(self):
        with patch.object(self.jira, "delete", return_value=None) as delete:
            self.jira.delete_version_remote_link(10000, 20000)
        delete.assert_called_once_with("rest/api/2/version/10000/remotelink/20000")

    def test_get_reindex_progress(self):
        self._assert_get("get_reindex_progress", "rest/api/2/reindex/progress")

    def test_get_reindex_request(self):
        self._assert_get("get_reindex_request", "rest/api/2/reindex/request/1", "1")

    def test_get_search_error_lookup(self):
        self._assert_get(
            "get_search_error_lookup", "rest/api/2/search/error/lookup", expected_params={"query": "project = X"}, query="project = X"
        )

    def test_set_my_preferences(self):
        with patch.object(self.jira, "put", return_value={}) as put:
            self.jira.set_my_preferences({"key": "timezone", "value": "UTC"})
        put.assert_called_once_with(
            "rest/api/2/mypreferences", data={"key": "timezone", "value": "UTC"}
        )
