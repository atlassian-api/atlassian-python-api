from unittest import TestCase
from unittest.mock import patch

from atlassian.bitbucket import Bitbucket


class TestSetBranchesPermissionsExceptions(TestCase):
    def setUp(self):
        self.bitbucket = Bitbucket("https://bitbucket.example.com", username="admin", password="password")

    def _call(self, **kwargs):
        return self.bitbucket.set_branches_permissions(
            "PRJ",
            matcher_type="branch",
            matcher_value="master",
            permission_type="no-deletes",
            repository_slug="repo",
            **kwargs,
        )

    def test_exception_lists_are_sent_as_lists(self):
        with patch.object(self.bitbucket, "post", return_value={"id": 1}) as post:
            self._call(except_users=("jsmith",), except_groups=["release-managers"], except_access_keys=[123])

        body = post.call_args.kwargs["data"]
        self.assertEqual(body["users"], ["jsmith"])
        self.assertEqual(body["groups"], ["release-managers"])
        self.assertEqual(body["accessKeys"], [123])

    def test_exception_lists_default_to_empty(self):
        with patch.object(self.bitbucket, "post", return_value={"id": 1}) as post:
            self._call()

        body = post.call_args.kwargs["data"]
        self.assertEqual((body["users"], body["groups"], body["accessKeys"]), ([], [], []))

    def test_bare_string_is_rejected(self):
        for name in ("except_users", "except_groups", "except_access_keys"):
            with self.subTest(name=name), patch.object(self.bitbucket, "post") as post:
                with self.assertRaisesRegex(TypeError, name):
                    self._call(**{name: "release-managers"})
                post.assert_not_called()
