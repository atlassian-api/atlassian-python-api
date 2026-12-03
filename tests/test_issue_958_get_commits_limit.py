from unittest import TestCase
from unittest.mock import patch

from atlassian.bitbucket import Bitbucket


class TestGetCommitsLimit(TestCase):
    def setUp(self):
        self.bitbucket = Bitbucket("https://bitbucket.example.com", username="admin", password="password")
        self.pages = [
            {"values": [{"id": "c1"}, {"id": "c2"}], "nextPageStart": 2},
            {"values": [{"id": "c3"}, {"id": "c4"}], "nextPageStart": 4},
            {"values": [{"id": "c5"}], "nextPageStart": None},
        ]

    def test_limit_caps_total_commits(self):
        with patch.object(self.bitbucket, "get", side_effect=self.pages) as get:
            commits = list(self.bitbucket.get_commits("PRJ", "repo", limit=3))

        self.assertEqual([c["id"] for c in commits], ["c1", "c2", "c3"])
        self.assertEqual(get.call_count, 2)
        self.assertEqual(get.call_args.kwargs["params"]["limit"], 3)

    def test_limit_one_fetches_a_single_page(self):
        with patch.object(self.bitbucket, "get", side_effect=self.pages) as get:
            commit = next(self.bitbucket.get_commits("PRJ", "repo", limit=1))

        self.assertEqual(commit["id"], "c1")
        self.assertEqual(get.call_count, 1)

    def test_without_limit_all_pages_are_followed(self):
        with patch.object(self.bitbucket, "get", side_effect=self.pages):
            commits = list(self.bitbucket.get_commits("PRJ", "repo"))

        self.assertEqual([c["id"] for c in commits], ["c1", "c2", "c3", "c4", "c5"])
