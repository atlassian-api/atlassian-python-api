from unittest import TestCase
from unittest.mock import patch

from atlassian.insight import Insight


class TestInsightObjectTypeAttributes(TestCase):
    def test_query_params_use_the_documented_api_names(self):
        insight = Insight("https://jira.example.com")

        with patch.object(insight, "get", return_value={}) as get:
            insight.get_object_type_attributes(
                "1",
                only_value_editable=True,
                order_by_name=True,
                query="name",
                include_values_exist=True,
                exclude_parent_attributes=True,
                include_children=True,
                order_by_required=True,
            )

        self.assertEqual(
            get.call_args.kwargs["params"],
            {
                "onlyValueEditable": True,
                "orderByName": True,
                "query": "name",
                "includeValuesExist": True,
                "excludeParentAttributes": True,
                "includeChildren": True,
                "orderByRequired": True,
            },
        )

    def test_unset_params_are_omitted(self):
        insight = Insight("https://jira.example.com")

        with patch.object(insight, "get", return_value={}) as get:
            insight.get_object_type_attributes("1", include_children=False)

        self.assertEqual(get.call_args.kwargs["params"], {"includeChildren": False})


class TestInsightUpdateIssueField(TestCase):
    def _assert_sent(self, action, **kwargs):
        insight = Insight("https://jira.example.com")

        with patch.object(insight, "put", return_value=None) as put:
            insight.update_issue_insight_field("SFT-446", "customfield_10200", ["IT-1", "IT-2"], **kwargs)

        put.assert_called_once_with(
            "rest/api/2/issue/SFT-446",
            data={"update": {"customfield_10200": [{action: [{"key": "IT-1"}, {"key": "IT-2"}]}]}},
        )

    def test_field_is_set_by_default(self):
        self._assert_sent("set")

    def test_add_keeps_the_existing_objects(self):
        self._assert_sent("add", add=True)
