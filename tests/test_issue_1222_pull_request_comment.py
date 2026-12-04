from unittest import TestCase
from unittest.mock import patch

from atlassian.bitbucket import Bitbucket


class TestAddPullRequestComment(TestCase):
    def test_cloud_sends_content_raw(self):
        bitbucket = Bitbucket(url="https://api.bitbucket.org", username="user", password="password", cloud=True)
        with patch.object(bitbucket, "post", return_value={}) as post:
            bitbucket.add_pull_request_comment("workspace", "repo", 101, "Looks good", parent_id=7)

        self.assertEqual(
            post.call_args.args[0].lstrip("/"), "2.0/repositories/workspace/repo/pullrequests/101/comments"
        )
        self.assertEqual(post.call_args.kwargs["data"], {"content": {"raw": "Looks good"}, "parent": {"id": 7}})

    def test_server_sends_text(self):
        bitbucket = Bitbucket("https://bitbucket.example.com", username="admin", password="password")
        with patch.object(bitbucket, "post", return_value={}) as post:
            bitbucket.add_pull_request_comment("PRJ", "repo", 101, "Looks good", parent_id=7)

        self.assertEqual(post.call_args.args[0], "rest/api/1.0/projects/PRJ/repos/repo/pull-requests/101/comments")
        self.assertEqual(post.call_args.kwargs["data"], {"text": "Looks good", "parent": {"id": 7}})
