# coding: utf8
"""Tests for Jira issue transitions by status/transition name."""

from unittest import TestCase
from unittest.mock import patch

from atlassian import Jira

TRANSITIONS = {
    "transitions": [
        {"id": "11", "name": "Start Progress", "to": {"name": "In Progress"}},
        {"id": "21", "name": "Frist verlängern", "to": {"name": "Waiting"}},
        {"id": "31", "name": "Done", "to": {"name": "Closed"}},
        {"id": "41", "name": "Close", "to": {"name": "Done"}},
    ]
}


class TestJiraTransitions(TestCase):
    def setUp(self):
        self.jira = Jira("https://jira.example.com", username="u", password="p")
        patcher = patch.object(self.jira, "get_issue_transitions_full", return_value=TRANSITIONS)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_matches_target_status(self):
        self.assertEqual(self.jira.get_transition_id_to_status_name("TEST-1", "In Progress"), 11)

    def test_target_status_wins_over_transition_name(self):
        self.assertEqual(self.jira.get_transition_id_to_status_name("TEST-1", "Done"), 41)

    def test_falls_back_to_transition_name_ignoring_case_and_whitespace(self):
        self.assertEqual(self.jira.get_transition_id_to_status_name("TEST-1", " frist VERLÄNGERN "), 21)

    def test_no_match_returns_none(self):
        self.assertIsNone(self.jira.get_transition_id_to_status_name("TEST-1", "Unknown"))

    @patch.object(Jira, "post")
    def test_set_issue_status_by_transition_name(self, mock_post):
        self.jira.set_issue_status("TEST-1", "Frist verlängern ", {"duedate": "2026-12-31"})
        mock_post.assert_called_once_with(
            "rest/api/2/issue/TEST-1/transitions",
            data={"transition": {"id": 21}, "fields": {"duedate": "2026-12-31"}},
        )

    @patch.object(Jira, "post")
    def test_set_issue_status_unknown_raises_before_post(self, mock_post):
        with self.assertRaises(ValueError) as ctx:
            self.jira.set_issue_status("TEST-1", "Unknown")
        message = str(ctx.exception)
        self.assertIn("TEST-1", message)
        self.assertIn("'Unknown'", message)
        self.assertIn("'Start Progress' -> 'In Progress'", message)
        mock_post.assert_not_called()
