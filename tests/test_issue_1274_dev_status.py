from unittest import TestCase
from unittest.mock import patch

from atlassian import JiraServer

SUMMARY_URL = "rest/dev-status/latest/issue/summary"
DETAIL_URL = "rest/dev-status/latest/issue/detail"


class TestIssueDevStatus(TestCase):
    def setUp(self):
        self.jira = JiraServer("https://jira.example.com")

    def test_summary_with_numeric_id_does_not_resolve_key(self):
        with patch.object(self.jira, "get", return_value={"summary": {}}) as get:
            result = self.jira.get_issue_dev_status_summary(10001)

        self.assertEqual(result, {"summary": {}})
        get.assert_called_once_with(SUMMARY_URL, params={"issueId": "10001"})

    def test_detail_resolves_key_to_numeric_id(self):
        responses = [{"id": "10002", "key": "DEMO-2"}, {"detail": []}]
        with patch.object(self.jira, "get", side_effect=responses) as get:
            result = self.jira.get_issue_dev_status_detail("DEMO-2", "stash", data_type="pullrequest")

        self.assertEqual(result, {"detail": []})
        self.assertEqual(get.call_count, 2)
        self.assertEqual(
            get.call_args_list[0].kwargs["params"],
            {"fields": "id", "updateHistory": "false"},
        )
        self.assertEqual(get.call_args_list[0].args[0], "rest/api/2/issue/DEMO-2")
        get.assert_called_with(
            DETAIL_URL,
            params={"issueId": "10002", "applicationType": "stash", "dataType": "pullrequest"},
        )

    def test_detail_defaults_to_repository_data_type(self):
        with patch.object(self.jira, "get", return_value={"detail": []}) as get:
            self.jira.get_issue_dev_status_detail("10003", "github")

        get.assert_called_once_with(
            DETAIL_URL,
            params={"issueId": "10003", "applicationType": "github", "dataType": "repository"},
        )
