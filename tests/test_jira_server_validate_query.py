from unittest import TestCase
from unittest.mock import patch

from atlassian import Jira

CALLS = [
    ("get_issues_for_epic", ("1", "EPIC-1"), "validate_query"),
    ("get_issues_without_epic", ("1",), "validate_query"),
    ("get_issues_in_epic", ("EPIC-1",), "validate_query"),
    ("get_all_issues_for_sprint_in_board", ("1", "2"), "validateQuery"),
]


class TestJiraServerValidateQuery(TestCase):
    def setUp(self):
        self.jira = Jira("https://jira.example.com")

    def _params(self, method, args, **kwargs):
        with patch.object(self.jira, "get", return_value={}) as get:
            getattr(self.jira, method)(*args, **kwargs)
        return get.call_args.kwargs["params"]

    def test_false_is_sent(self):
        for method, args, name in CALLS:
            with self.subTest(method=method):
                params = self._params(method, args, **{name: False})
                self.assertIs(params["validateQuery"], False)

    def test_empty_default_is_still_omitted(self):
        for method, args, name in CALLS[:3]:
            with self.subTest(method=method):
                self.assertNotIn("validateQuery", self._params(method, args))
