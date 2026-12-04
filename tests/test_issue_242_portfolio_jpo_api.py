# coding=utf-8
import unittest
from unittest.mock import patch

from atlassian.portfolio import Portfolio


class TestPortfolioJpoApi(unittest.TestCase):
    def setUp(self):
        self.portfolio = Portfolio(url="https://jira.example.com", username="u", password="p")

    def test_plan_id_is_optional(self):
        self.assertIsNone(self.portfolio.plan_id)
        self.assertEqual(Portfolio(7, "https://jira.example.com").plan_id, 7)

    def test_get_plans_page_and_ids(self):
        with patch.object(self.portfolio, "get", return_value=[]) as get:
            self.portfolio.get_plans(page=2, size=50)
            self.portfolio.get_plans(ids=(10, 11))
            self.portfolio.get_plans()
        self.assertEqual(
            [c.args + (c.kwargs["params"],) for c in get.call_args_list],
            [
                ("rest/jpo-api/1.0/plan", {"page": 2, "size": 50}),
                ("rest/jpo-api/1.0/plan", {"ids": [10, 11]}),
                ("rest/jpo-api/1.0/plan", {}),
            ],
        )

    def test_list_ids_are_sent_as_repeated_query_parameters(self):
        with patch.object(self.portfolio._session, "request") as request:
            request.return_value.status_code = 200
            request.return_value.json.return_value = []
            self.portfolio.get_plans(ids=[10, 11])
        url = request.call_args.kwargs.get("url") or request.call_args.args[1]
        self.assertTrue(url.endswith("rest/jpo-api/1.0/plan?ids=10&ids=11"), url)

    def test_create_plan_merges_title_into_dto(self):
        with patch.object(self.portfolio, "post", return_value=42) as post:
            result = self.portfolio.create_plan("Project X", data={"planTeams": [3], "title": "ignored"})
        self.assertEqual(result, 42)
        post.assert_called_once_with("rest/jpo-api/1.0/plan", data={"planTeams": [3], "title": "Project X"})

    def test_update_plan_posts_dto_with_id(self):
        with patch.object(self.portfolio, "post") as post:
            self.portfolio.update_plan(42, {"title": "New", "excludedVersions": [1]})
        post.assert_called_once_with(
            "rest/jpo-api/1.0/plan/42", data={"title": "New", "excludedVersions": [1], "id": 42}
        )

    def test_plan_count_exists_get_delete(self):
        with (
            patch.object(self.portfolio, "get") as get,
            patch.object(self.portfolio, "post") as post,
            patch.object(self.portfolio, "delete") as delete,
        ):
            self.portfolio.get_plans_count()
            self.portfolio.get_plan_by_id(42)
            self.portfolio.plans_exist((1, 2))
            self.portfolio.delete_plan(42)
        self.assertEqual(
            [c.args[0] for c in get.call_args_list], ["rest/jpo-api/1.0/plan/count", "rest/jpo-api/1.0/plan/42"]
        )
        post.assert_called_once_with("rest/jpo-api/1.0/plan/exists", data=[1, 2])
        delete.assert_called_once_with("rest/jpo-api/1.0/plan/42")

    def test_create_program_omits_unset_fields(self):
        with patch.object(self.portfolio, "post", return_value=5) as post:
            self.portfolio.create_program("ART A")
            self.portfolio.create_program("ART B", owner="jsmith", description="d")
        self.assertEqual(
            [c.kwargs["data"] for c in post.call_args_list],
            [{"title": "ART A"}, {"title": "ART B", "owner": "jsmith", "description": "d"}],
        )
        self.assertEqual(post.call_args.args[0], "rest/jpo-api/1.0/program")

    def test_update_and_delete_program(self):
        with patch.object(self.portfolio, "post") as post, patch.object(self.portfolio, "delete") as delete:
            self.portfolio.update_program(5, {"title": "T"})
            self.portfolio.delete_program(5)
        post.assert_called_once_with("rest/jpo-api/1.0/program/5", data={"title": "T", "id": 5})
        delete.assert_called_once_with("rest/jpo-api/1.0/program/5")

    def test_non_working_days(self):
        with patch.object(self.portfolio, "get") as get, patch.object(self.portfolio, "post") as post:
            self.portfolio.get_plan_non_working_days(42)
            self.portfolio.create_non_working_day(42, "Holiday", 1000, 2000)
        get.assert_called_once_with("rest/jpo-api/1.0/nonworkingday/plan/42")
        post.assert_called_once_with(
            "rest/jpo-api/1.0/nonworkingday", data={"planId": 42, "title": "Holiday", "start": 1000, "end": 2000}
        )

    def test_non_working_days_default_to_client_plan(self):
        portfolio = Portfolio(9, "https://jira.example.com")
        with patch.object(portfolio, "get") as get:
            portfolio.get_plan_non_working_days()
        get.assert_called_once_with("rest/jpo-api/1.0/nonworkingday/plan/9")
        with self.assertRaises(ValueError):
            self.portfolio.get_plan_non_working_days()


if __name__ == "__main__":
    unittest.main()
