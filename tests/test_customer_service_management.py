"""Tests for the CustomerServiceManagement (JSM CSM) client."""

from unittest import TestCase
from unittest.mock import patch

from atlassian import CustomerServiceManagement


class TestCustomerServiceManagement(TestCase):
    def setUp(self):
        self.csm = CustomerServiceManagement("cloud-id-123", token="token")

    def test_init_builds_api_root(self):
        self.assertEqual(self.csm.api_root, "jsm/csm/cloudid/cloud-id-123/api")
        self.assertEqual(self.csm.api_version, "v1")

    def test_get_organization_detail_fields(self):
        with patch.object(self.csm, "get", return_value={}) as get:
            self.csm.get_organization_detail_fields()
        get.assert_called_once_with("jsm/csm/cloudid/cloud-id-123/api/v1/organization/details")

    def test_create_organization_detail_fields(self):
        with patch.object(self.csm, "post", return_value={}) as post:
            self.csm.create_organization_detail_fields("Region", "SELECT", options=["AU", "EU"])
        post.assert_called_once_with(
            "jsm/csm/cloudid/cloud-id-123/api/v1/organization/details",
            data={"name": "Region", "type": {"name": "SELECT", "options": ["AU", "EU"]}},
        )

    def test_get_organization(self):
        with patch.object(self.csm, "get", return_value={}) as get:
            self.csm.get_organization(42)
        get.assert_called_once_with("jsm/csm/cloudid/cloud-id-123/api/v1/organization/42")

    def test_set_organization_detail(self):
        with patch.object(self.csm, "put", return_value={}) as put:
            self.csm.set_organization_detail(42, "Region", ["EU"])
        put.assert_called_once_with(
            "jsm/csm/cloudid/cloud-id-123/api/v1/organization/42/details",
            data={"values": ["EU"]},
            params={"fieldName": "Region"},
        )

    def test_get_managed_accounts_in_organization(self):
        with patch.object(self.csm, "get", return_value={}) as get:
            self.csm.get_managed_accounts_in_organization(42)
        get.assert_called_once_with("jsm/csm/cloudid/cloud-id-123/api/v1/orgs/42/users", params=None)

    def test_get_customer_detail_fields(self):
        with patch.object(self.csm, "get", return_value={}) as get:
            self.csm.get_customer_detail_fields()
        get.assert_called_once_with("jsm/csm/cloudid/cloud-id-123/api/v1/customer/details")

    def test_get_customer(self):
        with patch.object(self.csm, "get", return_value={}) as get:
            self.csm.get_customer("account-id")
        get.assert_called_once_with("jsm/csm/cloudid/cloud-id-123/api/v1/customer/account-id")

    def test_set_customer_detail(self):
        with patch.object(self.csm, "put", return_value={}) as put:
            self.csm.set_customer_detail("account-id", "Tier", ["Gold"])
        put.assert_called_once_with(
            "jsm/csm/cloudid/cloud-id-123/api/v1/customer/account-id/details",
            data={"values": ["Gold"]},
            params={"fieldName": "Tier"},
        )
