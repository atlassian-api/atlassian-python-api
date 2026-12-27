# coding: utf8
import io
import unittest
from unittest.mock import Mock, patch

from requests import HTTPError

from atlassian import Bitbucket
from atlassian.errors import ApiConflictError, ApiNotFoundError, ApiValueError

REPO_URL = "rest/api/1.0/projects/PRJ/repos/repo"


def _http_error(status_code):
    return HTTPError(f"HTTP {status_code}", response=Mock(status_code=status_code))


class TestBitbucketServerFiles(unittest.TestCase):
    def setUp(self):
        self.bitbucket = Bitbucket("https://bitbucket.example.com", username="user", password="secret")

    def test_browse_directory_follows_children_pages(self):
        pages = [
            {
                "path": {"toString": "src"},
                "children": {
                    "values": [{"path": {"toString": "app.py"}, "type": "FILE"}],
                    "isLastPage": False,
                    "nextPageStart": 1,
                },
            },
            {
                "path": {"toString": "src"},
                "children": {
                    "values": [{"path": {"toString": "lib"}, "type": "DIRECTORY"}],
                    "isLastPage": True,
                },
            },
        ]
        with patch.object(self.bitbucket, "get", side_effect=pages) as get:
            result = self.bitbucket.browse("PRJ", "repo", "src dir/#1", at="refs/heads/dev")

        self.assertEqual(result["type"], "DIRECTORY")
        self.assertEqual([e["path"]["toString"] for e in result["entries"]], ["app.py", "lib"])
        self.assertEqual(result["lines"], [])
        self.assertEqual(get.call_count, 2)
        first_url = get.call_args_list[0].args[0]
        self.assertEqual(first_url, f"{REPO_URL}/browse/src%20dir/%231")
        self.assertEqual(get.call_args_list[1].kwargs["params"], {"at": "refs/heads/dev", "start": 1})

    def test_browse_file_and_get_file_join_lines(self):
        pages = [
            {"lines": [{"text": "line 1"}, {"text": "line 2"}], "isLastPage": False, "nextPageStart": 2},
            {"lines": [{"text": "line 3"}], "isLastPage": True},
        ]
        with patch.object(self.bitbucket, "get", side_effect=pages):
            self.assertEqual(
                self.bitbucket.get_file("PRJ", "repo", "src/app.py", at="master"), "line 1\nline 2\nline 3"
            )

        with patch.object(self.bitbucket, "get", side_effect=pages):
            result = self.bitbucket.browse("PRJ", "repo", "src/app.py")
        self.assertEqual(result["type"], "FILE")
        self.assertEqual(result["entries"], [])
        self.assertEqual(len(result["lines"]), 3)

    def test_get_file_on_directory_raises(self):
        response = {"children": {"values": [{"path": {"toString": "a"}}], "isLastPage": True}}
        with patch.object(self.bitbucket, "get", return_value=response):
            with self.assertRaisesRegex(ApiValueError, "is a directory"):
                self.bitbucket.get_file("PRJ", "repo", "src")

    def test_get_file_not_found_raises_api_not_found(self):
        with patch.object(self.bitbucket, "get", side_effect=_http_error(404)):
            with self.assertRaises(ApiNotFoundError):
                self.bitbucket.get_file("PRJ", "repo", "missing.txt")

    def test_set_file_sends_multipart_fields(self):
        content = io.BytesIO(b"print('hi')\n")
        with patch.object(self.bitbucket, "put", return_value={"id": "abc"}) as put:
            result = self.bitbucket.set_file(
                "PRJ",
                "repo",
                "src/app.py",
                content,
                branch="feature",
                message="Edit app",
                source_commit_id="0123abc",
                source_branch="master",
            )

        self.assertEqual(result, {"id": "abc"})
        url = put.call_args.args[0]
        self.assertEqual(url, f"{REPO_URL}/browse/src/app.py")
        self.assertEqual(
            put.call_args.kwargs["files"],
            {
                "content": content,
                "message": "Edit app",
                "branch": "feature",
                "sourceCommitId": "0123abc",
                "sourceBranch": "master",
            },
        )
        self.assertEqual(put.call_args.kwargs["headers"], {"Accept": "application/json"})

    def test_set_file_omits_optional_fields(self):
        with patch.object(self.bitbucket, "put", return_value={}) as put:
            self.bitbucket.set_file("PRJ", "repo", "new.txt", "text", branch="master", message="Add")
        self.assertEqual(put.call_args.kwargs["files"], {"content": "text", "message": "Add", "branch": "master"})

    def test_set_file_maps_conflict(self):
        with patch.object(self.bitbucket, "put", side_effect=_http_error(409)):
            with self.assertRaisesRegex(ApiConflictError, "stale"):
                self.bitbucket.set_file(
                    "PRJ", "repo", "a.txt", b"x", branch="master", message="m", source_commit_id="old"
                )

    def test_set_file_keeps_other_errors(self):
        with patch.object(self.bitbucket, "put", side_effect=_http_error(400)):
            with self.assertRaises(HTTPError):
                self.bitbucket.set_file("PRJ", "repo", "a.txt", b"x", branch="bad", message="m")

    def test_watch_and_unwatch_repo(self):
        with patch.object(self.bitbucket, "post", return_value=None) as post:
            self.assertIsNone(self.bitbucket.watch_repo("PRJ", "repo"))
        post.assert_called_once_with(f"{REPO_URL}/watch")

        with patch.object(self.bitbucket, "delete", return_value=None) as delete:
            self.assertIsNone(self.bitbucket.unwatch_repo("PRJ", "repo"))
        delete.assert_called_once_with(f"{REPO_URL}/watch")

    def test_pull_requests_containing_commit_follow_server_offsets(self):
        pages = [
            {"values": [{"id": 7}], "isLastPage": False, "nextPageStart": 25},
            {"values": [], "isLastPage": False, "nextPageStart": 91},
            {"values": [{"id": 3}], "isLastPage": True},
        ]
        starts = []

        def get_page(url, params, **kwargs):
            self.assertEqual(url, f"{REPO_URL}/commits/abc123/pull-requests")
            starts.append(params.get("start", 0))
            return pages[len(starts) - 1]

        with patch.object(self.bitbucket, "get", side_effect=get_page):
            result = self.bitbucket.get_pull_requests_contain_commit("PRJ", "repo", "abc123")

        self.assertEqual(starts, [0, 25, 91])
        self.assertEqual(result, [{"id": 7}, {"id": 3}])

    def test_commit_without_pull_requests_returns_empty_list(self):
        with patch.object(self.bitbucket, "get", return_value={"values": [], "isLastPage": True}):
            self.assertEqual(self.bitbucket.get_pull_requests_contain_commit("PRJ", "repo", "abc123"), [])

    def test_get_commit_comments_paginates(self):
        pages = [
            {"values": [{"id": 1, "text": "first"}], "isLastPage": False, "nextPageStart": 25},
            {"values": [{"id": 2, "text": "second"}], "isLastPage": True},
        ]
        with patch.object(self.bitbucket, "get", side_effect=pages) as get:
            comments = list(self.bitbucket.get_commit_comments("PRJ", "repo", "abc123", limit=25))

        self.assertEqual([c["text"] for c in comments], ["first", "second"])
        self.assertEqual(get.call_count, 2)
        self.assertEqual(get.call_args_list[0].args[0], f"{REPO_URL}/commits/abc123/comments")
        self.assertEqual(get.call_args_list[1].kwargs["params"], {"limit": 25, "start": 25})

    def test_add_commit_comment(self):
        with patch.object(self.bitbucket, "post", return_value={"id": 7, "text": "Nice"}) as post:
            result = self.bitbucket.add_commit_comment("PRJ", "repo", "abc123", "Nice")
        self.assertEqual(result["id"], 7)
        post.assert_called_once_with(f"{REPO_URL}/commits/abc123/comments", data={"text": "Nice"})


if __name__ == "__main__":
    unittest.main()
