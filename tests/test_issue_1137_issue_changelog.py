from unittest import TestCase
from unittest.mock import patch

from requests import Response

from atlassian import JiraServer

HISTORIES = [{"id": str(i)} for i in range(5)]
ISSUE = {"key": "DEMO-1", "changelog": {"startAt": 0, "maxResults": 5, "total": 5, "histories": HISTORIES}}


class TestGetIssueChangelog(TestCase):
    def test_server_sends_expand_as_param_and_returns_changelog(self):
        jira = JiraServer("https://jira.example.com")
        with patch.object(jira, "get", return_value=ISSUE) as get:
            result = jira.get_issue_changelog("DEMO-1")

        get.assert_called_once_with("rest/api/2/issue/DEMO-1", params={"expand": "changelog"})
        self.assertEqual(result, ISSUE["changelog"])

    def test_server_applies_start_and_limit_to_histories(self):
        jira = JiraServer("https://jira.example.com")
        with patch.object(jira, "get", return_value=ISSUE):
            result = jira.get_issue_changelog("DEMO-1", start=1, limit=2)

        self.assertEqual(result["histories"], [{"id": "1"}, {"id": "2"}])
        self.assertEqual((result["startAt"], result["maxResults"], result["total"]), (1, 2, 5))
        self.assertEqual(len(ISSUE["changelog"]["histories"]), 5)

    def test_server_start_without_limit_returns_the_rest(self):
        jira = JiraServer("https://jira.example.com")
        with patch.object(jira, "get", return_value=ISSUE):
            result = jira.get_issue_changelog("DEMO-1", start=3)

        self.assertEqual(result["histories"], [{"id": "3"}, {"id": "4"}])

    def test_server_client_advanced_mode_returns_response(self):
        jira = JiraServer("https://jira.example.com", advanced_mode=True)
        response = Response()
        with patch.object(jira, "request", return_value=response):
            result = jira.get_issue_changelog("DEMO-1", start=1, limit=2)

        self.assertIs(result, response)

    def test_server_per_call_advanced_mode_returns_response(self):
        jira = JiraServer("https://jira.example.com")
        response = Response()
        with patch.object(jira, "request", return_value=response) as request:
            result = jira.get_issue_changelog("DEMO-1", advanced_mode=True)

        self.assertIs(result, response)
        self.assertEqual(request.call_args.kwargs["params"], {"expand": "changelog"})

    def test_cloud_uses_paged_changelog_resource(self):
        jira = JiraServer("https://example.atlassian.net", cloud=True)
        page = {"startAt": 10, "maxResults": 20, "values": []}
        with patch.object(jira, "get", return_value=page) as get:
            result = jira.get_issue_changelog("DEMO-1", start=10, limit=20)

        self.assertEqual(result, page)
        get.assert_called_once_with("rest/api/2/issue/DEMO-1/changelog", params={"startAt": 10, "maxResults": 20})
