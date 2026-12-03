# coding=utf-8
from unittest import TestCase
from unittest.mock import patch

from atlassian import JiraServer

SEARCH_URL = "rest/api/2/search"
ME = {"name": "jdoe", "key": "JIRAUSER1", "displayName": "John Doe"}
OTHER = {"name": "asmith", "key": "JIRAUSER2", "displayName": "Anna Smith"}


def comment(comment_id, created, author=ME, body="text"):
    return {"id": str(comment_id), "created": created, "author": author, "body": body}


def issue(key, updated, comments, total=None, summary="Summary"):
    return {
        "key": key,
        "fields": {
            "summary": summary,
            "updated": updated,
            "comment": {"comments": comments, "total": len(comments) if total is None else total},
        },
    }


def page(issues, total, start=0, is_last=None):
    result = {"issues": issues, "startAt": start, "maxResults": 100, "total": total}
    if is_last is not None:
        result["isLast"] = is_last
    return result


class FakeJira:
    """Dispatch mocked ``get`` calls by URL."""

    def __init__(self, search_pages, users=None, comment_pages=None, me=ME):
        self.search_pages = list(search_pages)
        self.users = users if users is not None else [ME]
        self.comment_pages = comment_pages or {}
        self.me = me
        self.calls = []

    def __call__(self, url, params=None, **kwargs):
        self.calls.append((url, params))
        if url == SEARCH_URL:
            return self.search_pages.pop(0)
        if url == "rest/api/2/myself":
            return self.me
        if url == "rest/api/2/user/search":
            return self.users
        if url.endswith("/comment"):
            return self.comment_pages[url].pop(0)
        raise AssertionError(f"unexpected GET {url}")

    def search_calls(self):
        return [params for url, params in self.calls if url == SEARCH_URL]


class TestJiraRecentComments(TestCase):
    def setUp(self):
        self.jira = JiraServer("https://jira.example.com/")

    def run_recent(self, fake, *args, **kwargs):
        with patch.object(self.jira, "get", side_effect=fake):
            return self.jira.recent_comments(*args, **kwargs)

    def test_returns_only_target_author_comments_newest_first(self):
        fake = FakeJira(
            [
                page(
                    [
                        issue(
                            "DEMO-2",
                            "2026-11-16T18:40:00.000+0300",
                            [
                                comment(21, "2026-11-16T18:30:00.000+0300"),
                                comment(22, "2026-11-16T18:37:49.444+0300", author=OTHER),
                            ],
                        ),
                        issue(
                            "DEMO-1",
                            "2026-11-16T12:00:00.000+0300",
                            [
                                comment(11, "2026-11-15T10:00:00.000+0300"),
                                comment(12, "2026-11-16T11:00:00.000+0300"),
                            ],
                        ),
                    ],
                    total=2,
                )
            ]
        )

        rows = self.run_recent(fake, "jdoe", limit=10)

        self.assertEqual([row["comment_id"] for row in rows], ["21", "12", "11"])
        self.assertEqual(
            rows[0],
            {
                "key": "DEMO-2",
                "comment_id": "21",
                "created": "2026-11-16T18:30:00.000+0300",
                "author": "John Doe",
                "summary": "Summary",
                "body": "text",
                "url": "https://jira.example.com/browse/DEMO-2?focusedCommentId=21#comment-21",
            },
        )
        self.assertEqual(
            fake.search_calls(),
            [
                {
                    "jql": "updated >= -90d ORDER BY updated DESC",
                    "startAt": 0,
                    "maxResults": 100,
                    "fields": "summary,comment,updated",
                }
            ],
        )

    def test_defaults_to_current_user_and_matches_by_key(self):
        author_by_key = {"key": "JIRAUSER1", "displayName": "John Doe"}
        fake = FakeJira(
            [
                page(
                    [
                        issue(
                            "DEMO-1",
                            "2026-11-16T12:00:00.000+0300",
                            [comment(1, "2026-11-16T11:00:00.000+0300", author=author_by_key)],
                        )
                    ],
                    total=1,
                )
            ]
        )

        rows = self.run_recent(fake)

        self.assertEqual([row["comment_id"] for row in rows], ["1"])
        self.assertIn(("rest/api/2/myself", None), fake.calls)

    def test_deep_link_points_to_comment(self):
        fake = FakeJira(
            [page([issue("DEMO-7", "2026-11-16T12:00:00.000+0300", [comment(10501, "2026-11-16T11:00:00+0300")])], 1)]
        )

        rows = self.run_recent(fake, "jdoe")

        self.assertEqual(rows[0]["url"], "https://jira.example.com/browse/DEMO-7?focusedCommentId=10501#comment-10501")

    def test_stops_after_one_search_when_limit_reached(self):
        fake = FakeJira(
            [
                page(
                    [
                        issue("DEMO-2", "2026-11-16T12:00:00.000+0300", [comment(2, "2026-11-16T11:00:00.000+0300")]),
                        issue("DEMO-1", "2026-11-16T10:00:00.000+0300", [comment(1, "2026-11-16T09:00:00.000+0300")]),
                    ],
                    total=500,
                ),
            ]
        )

        rows = self.run_recent(fake, "jdoe", limit=1)

        self.assertEqual([row["comment_id"] for row in rows], ["2"])
        self.assertEqual(len(fake.search_calls()), 1)

    def test_same_second_comment_on_next_page_not_lost(self):
        fake = FakeJira(
            [
                page(
                    [issue("DEMO-2", "2026-11-16T10:00:00.700+0300", [comment(1, "2026-11-16T10:00:00.100+0300")])],
                    total=2,
                ),
                page(
                    [issue("DEMO-1", "2026-11-16T10:00:00.700+0300", [comment(2, "2026-11-16T10:00:00.700+0300")])],
                    total=2,
                    start=1,
                ),
            ]
        )

        rows = self.run_recent(fake, "jdoe", limit=1)

        self.assertEqual([row["comment_id"] for row in rows], ["2"])
        self.assertEqual(len(fake.search_calls()), 2)

    def test_different_utc_offsets_ordered_as_instants(self):
        fake = FakeJira(
            [
                page(
                    [
                        issue(
                            "DEMO-1",
                            "2026-11-16T02:00:00.000+0000",
                            [
                                comment(1, "2026-11-16T01:45:00.000+0100"),  # 00:45 UTC
                                comment(2, "2026-11-16T01:15:00.000+0000"),  # 01:15 UTC
                            ],
                        )
                    ],
                    total=1,
                )
            ]
        )

        rows = self.run_recent(fake, "jdoe")

        self.assertEqual([row["comment_id"] for row in rows], ["2", "1"])

    def test_truncated_thread_fetches_issue_comments(self):
        comment_url = "rest/api/2/issue/DEMO-1/comment"
        fake = FakeJira(
            [
                page(
                    [
                        issue(
                            "DEMO-1",
                            "2026-11-16T12:00:00.000+0300",
                            [comment(1, "2026-11-16T09:00:00.000+0300", author=OTHER)],
                            total=3,
                        )
                    ],
                    total=1,
                )
            ],
            comment_pages={
                comment_url: [
                    {
                        "comments": [
                            comment(1, "2026-11-16T09:00:00.000+0300", author=OTHER),
                            comment(2, "2026-11-16T10:00:00.000+0300", author=OTHER),
                        ],
                        "startAt": 0,
                        "total": 3,
                    },
                    {"comments": [comment(3, "2026-11-16T11:00:00.000+0300")], "startAt": 2, "total": 3},
                ]
            },
        )

        rows = self.run_recent(fake, "jdoe")

        self.assertEqual([row["comment_id"] for row in rows], ["3"])
        self.assertEqual(
            [params for url, params in fake.calls if url == comment_url],
            [{"startAt": 0, "maxResults": 100}, {"startAt": 2, "maxResults": 100}],
        )

    def test_advances_start_by_actual_page_length(self):
        first = [issue(f"DEMO-{n}", "2026-11-16T12:00:00.000+0300", []) for n in range(100, 50, -1)]
        second = [issue("DEMO-1", "2026-11-16T11:00:00.000+0300", [comment(1, "2026-11-16T10:00:00.000+0300")])]
        fake = FakeJira([page(first, total=51), page(second, total=51, start=50)])

        rows = self.run_recent(fake, "jdoe")

        self.assertEqual([row["comment_id"] for row in rows], ["1"])
        self.assertEqual([params["startAt"] for params in fake.search_calls()], [0, 50])

    def test_ambiguous_user_raises_with_candidate_logins(self):
        fake = FakeJira(
            [],
            users=[
                {"name": "jdoe2", "key": "JIRAUSER3", "displayName": "John Doe"},
                {"name": "jdoe1", "key": "JIRAUSER4", "displayName": "John Doe"},
            ],
        )

        with self.assertRaises(ValueError) as ctx:
            self.run_recent(fake, "John Doe")

        self.assertIn("jdoe1, jdoe2", str(ctx.exception))
        self.assertEqual(fake.search_calls(), [])

    def test_display_name_resolves_to_single_login(self):
        by_other = comment(1, "2026-11-16T11:00:00+0300", author=OTHER)
        fake = FakeJira(
            [
                page(
                    [
                        issue(
                            "DEMO-1", "2026-11-16T12:00:00.000+0300", [by_other, comment(2, "2026-11-16T11:30:00+0300")]
                        )
                    ],
                    1,
                )
            ],
            users=[OTHER],
        )

        rows = self.run_recent(fake, "Anna Smith")

        self.assertEqual([row["comment_id"] for row in rows], ["1"])
        self.assertIn(
            (
                "rest/api/2/user/search",
                {
                    "includeActive": "true",
                    "includeInactive": "false",
                    "startAt": 0,
                    "maxResults": 50,
                    "username": "Anna Smith",
                },
            ),
            fake.calls,
        )

    def test_regex_filter_is_case_insensitive(self):
        fake = FakeJira(
            [
                page(
                    [
                        issue(
                            "DEMO-1",
                            "2026-11-16T12:00:00.000+0300",
                            [
                                comment(1, "2026-11-16T09:00:00.000+0300", body="Deployed to PROD"),
                                comment(2, "2026-11-16T10:00:00.000+0300", body="looks good"),
                            ],
                        )
                    ],
                    total=1,
                )
            ]
        )

        rows = self.run_recent(fake, "jdoe", text=r"deployed\s+to\s+prod")

        self.assertEqual([row["comment_id"] for row in rows], ["1"])

    def test_project_added_to_jql(self):
        fake = FakeJira([page([], total=0)])

        self.run_recent(fake, "jdoe", days=7, project="DEMO")

        self.assertEqual(fake.search_calls()[0]["jql"], 'updated >= -7d AND project = "DEMO" ORDER BY updated DESC')

    def test_invalid_arguments_rejected_before_any_request(self):
        invalid = [
            {"days": 0},
            {"days": -1},
            {"days": "90"},
            {"days": True},
            {"limit": 0},
            {"limit": 2.5},
            {"project": 'DEMO" OR project = "X'},
            {"project": "1DEMO"},
            {"project": ""},
        ]
        for kwargs in invalid:
            with self.subTest(kwargs=kwargs), patch.object(self.jira, "get") as get:
                with self.assertRaises(ValueError):
                    self.jira.recent_comments("jdoe", **kwargs)
                get.assert_not_called()
