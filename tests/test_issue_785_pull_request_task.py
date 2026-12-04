# coding=utf-8
import json
import unittest
from unittest.mock import patch

from atlassian.bitbucket import Bitbucket

PR_URL = "rest/api/1.0/projects/PRJ/repos/repo/pull-requests/7"


class TestPullRequestTask(unittest.TestCase):
    def setUp(self):
        self.bitbucket = Bitbucket("https://bitbucket.example.com", cloud=False)

    def test_add_pull_request_task_keeps_line_breaks_in_request_body(self):
        with patch.object(self.bitbucket._session, "request") as request:
            request.return_value.status_code = 201
            request.return_value.json.return_value = {"id": 1}
            self.bitbucket.add_pull_request_task("PRJ", "repo", 7, "line1\n line2\n\tline3")
        kwargs = request.call_args.kwargs
        self.assertEqual(kwargs["method"], "POST")
        self.assertTrue(kwargs["url"].endswith(f"{PR_URL}/comments"), kwargs["url"])
        self.assertEqual(json.loads(kwargs["data"]), {"text": "line1\n line2\n\tline3", "severity": "BLOCKER"})

    def test_add_pull_request_task_on_comment(self):
        with patch.object(self.bitbucket, "post") as post:
            self.bitbucket.add_pull_request_task("PRJ", "repo", 7, "fix it", parent_id=12)
        post.assert_called_once_with(
            f"{PR_URL}/comments", data={"text": "fix it", "severity": "BLOCKER", "parent": {"id": 12}}
        )

    def test_add_pull_request_task_rejects_cloud(self):
        bitbucket = Bitbucket("https://api.bitbucket.org", cloud=True)
        with patch.object(bitbucket, "post") as post, self.assertRaises(ValueError):
            bitbucket.add_pull_request_task("ws", "repo", 7, "text")
        post.assert_not_called()

    def test_set_pull_request_task_state(self):
        with patch.object(self.bitbucket, "put") as put:
            self.bitbucket.set_pull_request_task_state("PRJ", "repo", 7, 15, "resolved", 3)
        put.assert_called_once_with(f"{PR_URL}/comments/15", data={"version": 3, "state": "RESOLVED"})

    def test_set_pull_request_task_state_rejects_unknown_state(self):
        with patch.object(self.bitbucket, "put") as put, self.assertRaises(ValueError):
            self.bitbucket.set_pull_request_task_state("PRJ", "repo", 7, 15, "DONE", 3)
        put.assert_not_called()


if __name__ == "__main__":
    unittest.main()
