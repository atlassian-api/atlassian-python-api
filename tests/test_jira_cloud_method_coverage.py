"""Structural tests for the complete, concrete Jira Cloud method surface."""

import inspect
from unittest import TestCase

from atlassian.jira.core_methods import JiraCloudCoreMethods
from atlassian.jira.jira_server import Jira as JiraServer
from atlassian.jira.service_management_methods import JiraServiceManagementMethods
from atlassian.jira.software_methods import JiraSoftwareMethods


class RecordingClient:
    """Minimal REST client that records requests made by generated methods."""

    api_version = 3

    def __init__(self):
        self.calls = []

    def resource_url(self, resource, api_root=None, api_version=None):
        return "/".join(str(part).strip("/") for part in (api_root, api_version, resource) if part is not None)

    def __getattr__(self, method):
        if method not in {"get", "post", "put", "delete", "patch"}:
            raise AttributeError(method)

        def request(url, **kwargs):
            self.calls.append((method, url, kwargs))
            return {"method": method, "url": url}

        return request


class TestJiraCloudMethodCoverage(TestCase):
    METHOD_GROUPS = (
        (JiraCloudCoreMethods, 619, "rest/"),
        (JiraSoftwareMethods, 105, "rest/"),
        (JiraServiceManagementMethods, 75, "rest/servicedeskapi/"),
    )

    @staticmethod
    def _required_arguments(method):
        signature = inspect.signature(method)
        return [
            "value"
            for parameter in list(signature.parameters.values())[1:]
            if parameter.default is inspect.Parameter.empty
            and parameter.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        ]

    def test_every_documented_method_is_concrete_and_dispatches(self):
        for method_group, expected_count, prefix in self.METHOD_GROUPS:
            methods = [method for _, method in inspect.getmembers(method_group, inspect.isfunction)]
            self.assertEqual(len(methods), expected_count)

            for method in methods:
                client = RecordingClient()
                result = method(client, *self._required_arguments(method))

                self.assertEqual(result["method"], client.calls[0][0])
                self.assertTrue(client.calls[0][1].startswith(prefix))
                self.assertNotIn("/rest/", client.calls[0][1])
                self.assertNotIn("{", client.calls[0][1])
                self.assertEqual(client.calls[0][2]["data"], None)

    def test_core_methods_outside_the_platform_api_use_their_own_root(self):
        connect = "rest/atlassian-connect/1"
        properties = "rest/forge/1/app/properties"
        expected = {
            "addon_properties_resource_get_addon_properties_get": ("get", f"{connect}/addons/value/properties"),
            "addon_properties_resource_delete_addon_property_delete": (
                "delete",
                f"{connect}/addons/value/properties/value",
            ),
            "addon_properties_resource_get_addon_property_get": ("get", f"{connect}/addons/value/properties/value"),
            "addon_properties_resource_put_addon_property_put": ("put", f"{connect}/addons/value/properties/value"),
            "dynamic_modules_resource_remove_modules_delete": ("delete", f"{connect}/app/module/dynamic"),
            "dynamic_modules_resource_get_modules_get": ("get", f"{connect}/app/module/dynamic"),
            "dynamic_modules_resource_register_modules_post": ("post", f"{connect}/app/module/dynamic"),
            "app_issue_field_value_update_resource_update_issue_fields_put": ("put", f"{connect}/migration/field"),
            "migration_resource_update_entity_properties_value_put": ("put", f"{connect}/migration/properties/value"),
            "migration_resource_workflow_rule_search_post": ("post", f"{connect}/migration/workflow/rule/search"),
            "connect_to_forge_migration_fetch_task_resource_fetch_migration_task_get": (
                "get",
                f"{connect}/migration/value/value/task",
            ),
            "connect_to_forge_migration_task_submission_resource_submit_task_post": (
                "post",
                f"{connect}/migration/value/value/task",
            ),
            "service_registry_resource_services_get": ("get", f"{connect}/service-registry"),
            "get_forge_app_property_keys": ("get", properties),
            "delete_forge_app_property": ("delete", f"{properties}/value"),
            "get_forge_app_property": ("get", f"{properties}/value"),
            "put_forge_app_property": ("put", f"{properties}/value"),
            "get_worklogs_by_issue_id_and_worklog_id": ("post", "rest/internal/api/latest/worklog/bulk"),
        }
        actual = {}
        for name, method in inspect.getmembers(JiraCloudCoreMethods, inspect.isfunction):
            client = RecordingClient()
            method(client, *self._required_arguments(method))
            if not client.calls[0][1].startswith("rest/api/3/"):
                actual[name] = client.calls[0][:2]

        self.assertEqual(actual, expected)

    def test_every_cloud_method_has_a_complete_docstring(self):
        for method_group, _, _ in self.METHOD_GROUPS:
            for _, method in inspect.getmembers(method_group, inspect.isfunction):
                docstring = inspect.getdoc(method)
                self.assertIsNotNone(docstring)
                self.assertIn("Args:", docstring)
                self.assertIn("Returns:", docstring)

    def test_every_public_jira_server_method_has_a_docstring(self):
        methods = inspect.getmembers(JiraServer, inspect.isfunction)
        undocumented = [name for name, method in methods if not name.startswith("_") and not inspect.getdoc(method)]

        self.assertEqual(undocumented, [])
