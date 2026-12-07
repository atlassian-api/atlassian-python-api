"""Tests for Bamboo methods discovered via the REST API Browser catalog (Bamboo 12.1 DC)."""

from unittest import TestCase
from unittest.mock import patch

from atlassian.bamboo import Bamboo


class TestBambooRabEndpoints(TestCase):
    def setUp(self):
        self.bamboo = Bamboo("http://localhost:8085", token="token")

    def test_deployment_project_versioning_variables(self):
        with patch.object(self.bamboo, "get", return_value={}) as get:
            self.bamboo.get_deployment_project_versioning_variables(7)
        get.assert_called_once_with("rest/api/latest/deploy/projectVersioning/7/variables")

    def test_deployment_project_next_version(self):
        with patch.object(self.bamboo, "get", return_value={}) as get:
            self.bamboo.get_deployment_project_next_version(7)
        get.assert_called_once_with("rest/api/latest/deploy/projectVersioning/7/nextVersion")

    def test_deployment_project_naming_preview(self):
        with patch.object(self.bamboo, "get", return_value={}) as get:
            self.bamboo.get_deployment_project_naming_preview(7, "release-2.0", increment_numbers=True)
        get.assert_called_once_with(
            "rest/api/latest/deploy/projectVersioning/7/namingPreview",
            params={"nextVersionName": "release-2.0", "incrementNumbers": True},
        )

    def test_parse_deployment_project_version_variables(self):
        with patch.object(self.bamboo, "get", return_value={}) as get:
            self.bamboo.parse_deployment_project_version_variables(7, "release-2.0")
        get.assert_called_once_with(
            "rest/api/latest/deploy/projectVersioning/7/parseVariables",
            params={"nextVersionName": "release-2.0"},
        )

    def test_search_agent_assignments(self):
        with patch.object(self.bamboo, "get", return_value={}) as get:
            self.bamboo.search_agent_assignments(
                assignment_type="ENVIRONMENT", executor_type="AGENT", executor_id=3, search_term="deploy"
            )
        get.assert_called_once_with(
            "rest/api/latest/agent/assignment/search",
            params={"assignmentType": "ENVIRONMENT", "executorType": "AGENT", "executorId": 3, "searchTerm": "deploy"},
        )

    def test_get_elastic_image_configurations_for_job(self):
        with patch.object(self.bamboo, "get", return_value={}) as get:
            self.bamboo.get_elastic_image_configurations_for_job("PROJ-PLAN-JOB1", filter="linux")
        get.assert_called_once_with(
            "rest/api/latest/executableJob/elasticImageConfiguration/PROJ-PLAN-JOB1",
            params={"filter": "linux"},
        )
