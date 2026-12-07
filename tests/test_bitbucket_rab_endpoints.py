"""Tests for Bitbucket Server methods discovered via the REST API Browser catalog (Bitbucket 10.2 DC)."""

from unittest import TestCase
from unittest.mock import patch

from atlassian.bitbucket import Bitbucket


class TestBitbucketRabEndpoints(TestCase):
    def setUp(self):
        self.bitbucket = Bitbucket("http://localhost:7990", token="token")
        self.project_key = "PRJ"
        self.repo_slug = "my-repo"
        self.commit_id = "0149cf1f41f7ab7b13bf5d52ea55701ff83a028a"

    def test_get_repo_readme(self):
        with patch.object(self.bitbucket, "get", return_value={"readme": "x"}) as get:
            result = self.bitbucket.get_repo_readme(self.project_key, self.repo_slug)
        self.assertEqual(result, {"readme": "x"})
        get.assert_called_once_with("rest/api/1.0/projects/PRJ/repos/my-repo/readme", params=None)

    def test_get_repo_readme_with_params(self):
        with patch.object(self.bitbucket, "get", return_value={}) as get:
            self.bitbucket.get_repo_readme(
                self.project_key, self.repo_slug, at="refs/heads/dev", markup_format="markdown"
            )
        get.assert_called_once_with(
            "rest/api/1.0/projects/PRJ/repos/my-repo/readme",
            params={"at": "refs/heads/dev", "markupFormat": "markdown"},
        )

    def test_get_repo_related(self):
        with patch.object(self.bitbucket, "get", return_value={}) as get:
            self.bitbucket.get_repo_related(self.project_key, self.repo_slug)
        get.assert_called_once_with("rest/api/1.0/projects/PRJ/repos/my-repo/related")

    def test_get_repo_forks(self):
        with patch.object(self.bitbucket, "get", return_value={}) as get:
            self.bitbucket.get_repo_forks(self.project_key, self.repo_slug, start=5, limit=10)
        get.assert_called_once_with("rest/api/1.0/projects/PRJ/repos/my-repo/forks", params={"start": 5, "limit": 10})

    def test_get_repo_license_and_contributing(self):
        with patch.object(self.bitbucket, "get", return_value={}) as get:
            self.bitbucket.get_repo_license(self.project_key, self.repo_slug, at="refs/heads/dev")
            self.bitbucket.get_repo_contributing(self.project_key, self.repo_slug)
        self.assertEqual(
            get.call_args_list[0],
            (("rest/api/1.0/projects/PRJ/repos/my-repo/license",), {"params": {"at": "refs/heads/dev"}}),
        )
        self.assertEqual(
            get.call_args_list[1], (("rest/api/1.0/projects/PRJ/repos/my-repo/contributing",), {"params": None})
        )

    def test_get_repo_participants(self):
        with patch.object(self.bitbucket, "get", return_value={}) as get:
            self.bitbucket.get_repo_participants(self.project_key, self.repo_slug)
        get.assert_called_once_with(
            "rest/api/1.0/projects/PRJ/repos/my-repo/participants", params={"start": 0, "limit": 25}
        )

    def test_get_commit_diff(self):
        with patch.object(self.bitbucket, "get", return_value={}) as get:
            self.bitbucket.get_commit_diff(self.project_key, self.repo_slug, self.commit_id, context_lines=5)
        args, kwargs = get.call_args
        self.assertEqual(args[0], f"rest/api/1.0/projects/PRJ/repos/my-repo/commits/{self.commit_id}/diff")
        self.assertEqual(kwargs["params"], {"withComments": True, "contextLines": 5})

    def test_get_commit_comment_page(self):
        with patch.object(self.bitbucket, "get", return_value={}) as get:
            self.bitbucket.get_commit_comment_page(self.project_key, self.repo_slug, self.commit_id, path="README.md")
        args, kwargs = get.call_args
        self.assertEqual(args[0], f"rest/api/1.0/projects/PRJ/repos/my-repo/commits/{self.commit_id}/comments")
        self.assertEqual(kwargs["params"], {"path": "README.md", "start": 0, "limit": 25})

    def test_capabilities(self):
        with patch.object(self.bitbucket, "get", return_value={}) as get:
            self.bitbucket.get_build_capabilities()
            self.bitbucket.get_deployment_capabilities()
        self.assertEqual(get.call_args_list[0][0][0], "rest/api/1.0/build/capabilities")
        self.assertEqual(get.call_args_list[1][0][0], "rest/api/1.0/deployment/capabilities")

    def test_labels(self):
        with patch.object(self.bitbucket, "get", return_value={}) as get:
            self.bitbucket.get_labels(start=10, limit=5)
            self.bitbucket.get_label("mylabel")
            self.bitbucket.get_label_usage("mylabel")
        self.assertEqual(get.call_args_list[0][0][0], "rest/api/1.0/labels")
        self.assertEqual(get.call_args_list[0][1]["params"], {"start": 10, "limit": 5})
        self.assertEqual(get.call_args_list[1][0][0], "rest/api/1.0/labels/mylabel")
        self.assertEqual(get.call_args_list[2][0][0], "rest/api/1.0/labels/mylabel/labeled")

    def test_recent_repositories_and_properties(self):
        with patch.object(self.bitbucket, "get", return_value={}) as get:
            self.bitbucket.get_recent_repositories()
            self.bitbucket.get_application_properties()
        self.assertEqual(get.call_args_list[0][0][0], "rest/api/1.0/profile/recent/repos")
        self.assertEqual(get.call_args_list[1][0][0], "rest/api/1.0/application-properties")
