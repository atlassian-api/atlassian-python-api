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
