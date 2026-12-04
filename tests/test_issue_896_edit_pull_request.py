from unittest import TestCase
from unittest.mock import patch

from atlassian.bitbucket import Bitbucket


class TestEditPullRequest(TestCase):
    def setUp(self):
        self.bitbucket = Bitbucket("https://bitbucket.example.com", username="admin", password="password")
        self.current = {
            "id": 5,
            "version": 3,
            "title": "Old title",
            "description": "Old description",
            "reviewers": [{"user": {"name": "alice", "slug": "alice"}, "approved": False}],
            "toRef": {"id": "refs/heads/master"},
        }
        self.url = "rest/api/1.0/projects/PRJ/repos/repo/pull-requests/5"

    def test_keeps_current_fields_and_version(self):
        with (
            patch.object(self.bitbucket, "get", return_value=self.current) as get,
            patch.object(self.bitbucket, "put", return_value={}) as put,
        ):
            self.bitbucket.edit_pull_request("PRJ", "repo", 5, title="New title")

        get.assert_called_once_with(self.url)
        put.assert_called_once_with(
            self.url,
            data={
                "version": 3,
                "title": "New title",
                "description": "Old description",
                "reviewers": [{"user": {"name": "alice"}}],
            },
        )

    def test_replaces_reviewers_and_retargets(self):
        with (
            patch.object(self.bitbucket, "get", return_value=self.current),
            patch.object(self.bitbucket, "put", return_value={}) as put,
        ):
            self.bitbucket.edit_pull_request(
                "PRJ", "repo", 5, description="", reviewers=["bob", "carol"], destination_branch="develop"
            )

        data = put.call_args.kwargs["data"]
        self.assertEqual(data["title"], "Old title")
        self.assertEqual(data["description"], "")
        self.assertEqual(data["reviewers"], [{"user": {"name": "bob"}}, {"user": {"name": "carol"}}])
        self.assertEqual(data["toRef"], {"id": "refs/heads/develop"})

    def test_all_fields_and_version_given_skips_fetch(self):
        with patch.object(self.bitbucket, "get") as get, patch.object(self.bitbucket, "put", return_value={}) as put:
            self.bitbucket.edit_pull_request(
                "PRJ",
                "repo",
                5,
                title="T",
                description="D",
                reviewers="bob",
                destination_branch="refs/heads/release",
                version=7,
            )

        get.assert_not_called()
        self.assertEqual(
            put.call_args.kwargs["data"],
            {
                "version": 7,
                "title": "T",
                "description": "D",
                "reviewers": [{"user": {"name": "bob"}}],
                "toRef": {"id": "refs/heads/release"},
            },
        )
