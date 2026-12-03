from unittest import TestCase
from unittest.mock import patch

from atlassian import JiraServer

URL = "rest/api/2/issue/DEMO-1/worklog"


class TestIssueGetWorklogPaging(TestCase):
    def setUp(self):
        self.jira = JiraServer("https://jira.example.com")

    def test_default_call_sends_no_paging_params(self):
        with patch.object(self.jira, "get", return_value={"worklogs": []}) as get:
            result = self.jira.issue_get_worklog("DEMO-1")

        self.assertEqual(result, {"worklogs": []})
        get.assert_called_once_with(URL, params={})

    def test_paging_and_time_filters_are_sent(self):
        with patch.object(self.jira, "get", return_value={}) as get:
            self.jira.issue_get_worklog("DEMO-1", start=0, limit=20, started_after=1000, started_before=2000)

        get.assert_called_once_with(
            URL,
            params={"startAt": 0, "maxResults": 20, "startedAfter": 1000, "startedBefore": 2000},
        )

    def test_get_all_worklogs_follows_pages_by_actual_page_length(self):
        pages = [
            {"startAt": 0, "maxResults": 2, "total": 5, "worklogs": [{"id": "1"}, {"id": "2"}]},
            {"startAt": 2, "maxResults": 2, "total": 5, "worklogs": [{"id": "3"}]},
            {"startAt": 3, "maxResults": 2, "total": 5, "worklogs": [{"id": "4"}, {"id": "5"}]},
        ]
        with patch.object(self.jira, "get", side_effect=pages) as get:
            result = self.jira.issue_get_all_worklogs("DEMO-1", started_after=1000)

        self.assertEqual([w["id"] for w in result], ["1", "2", "3", "4", "5"])
        self.assertEqual(
            [c.kwargs["params"] for c in get.call_args_list],
            [
                {"startAt": 0, "startedAfter": 1000},
                {"startAt": 2, "startedAfter": 1000},
                {"startAt": 3, "startedAfter": 1000},
            ],
        )

    def test_get_all_worklogs_stops_on_empty_page(self):
        pages = [
            {"startAt": 0, "total": 10, "worklogs": [{"id": "1"}]},
            {"startAt": 1, "total": 10, "worklogs": []},
        ]
        with patch.object(self.jira, "get", side_effect=pages) as get:
            result = self.jira.issue_get_all_worklogs("DEMO-1")

        self.assertEqual(result, [{"id": "1"}])
        self.assertEqual(get.call_count, 2)
