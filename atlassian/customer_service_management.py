# coding=utf-8
import logging

from .rest_client import AtlassianRestAPI

log = logging.getLogger(__name__)

ADMIN_URL = "https://api.atlassian.com"


class CustomerServiceManagement(AtlassianRestAPI):
    def __init__(self, cloud_id, *args, **kwargs):
        kwargs["api_root"] = f"jsm/csm/cloudid/{cloud_id}/api"
        kwargs["api_version"] = "v1"
        super().__init__(url=ADMIN_URL, *args, **kwargs)


    def get_organization_detail_fields(self):
        """
        Returns all organization detail fields, including their configuration.

        :return:
        """
        url = self.resource_url("organization/details")
        return self.get(url)

    def create_organization_detail_fields(self, name, type_name, options=None):
        """
        Creates an organization detail field.

        :param name: name of the detail field
        :param type_name: type of the detail field (e.g. SELECT, MULTISELECT)
        :param options: optional list of options for SELECT/MULTISELECT fields
        :return:
        """
        data = {
            "name": name,
            "type": {
                "name": type_name,
                "options": options,
            },
        }
        url = self.resource_url("organization/details")
        return self.post(url, data=data)

    def get_managed_accounts_in_organization(self, org_id, cursor=None):
        """
        Returns a list of accounts managed by the organization.

        :param org_id: organization id
        :param cursor: optional pagination cursor
        :return:
        """
        url = self.resource_url(f"orgs/{org_id}/users")
        params = {}
        if cursor:
            params["cursor"] = cursor
        return self.get(url, params=params or None)

    def get_organization(self, org_id):
        """
        Returns information about a single organization by ID.

        :param org_id: organization id
        :return:
        """
        url = self.resource_url(f"organization/{org_id}")
        return self.get(url)

    def set_organization_detail(self, org_id, field_name, values):
        """
        Sets the values of an organization detail field.

        :param org_id: organization id
        :param field_name: name of the detail field
        :param values: list of values to set
        :return:
        """
        data = {
            "values": values,
        }
        url = self.resource_url(f"organization/{org_id}/details")
        return self.put(url, data=data, params={"fieldName": field_name})

    def get_customer_detail_fields(self):
        """
        Returns all customer detail fields, including their configuration.

        :return:
        """
        url = self.resource_url("customer/details")
        return self.get(url)

    def create_customer_detail_fields(self, name, type_name, options=None):
        """
        Creates a customer detail field.

        :param name: name of the detail field
        :param type_name: type of the detail field (e.g. SELECT, MULTISELECT)
        :param options: optional list of options for SELECT/MULTISELECT fields
        :return:
        """
        data = {
            "name": name,
            "type": {
                "name": type_name,
                "options": options,
            },
        }
        url = self.resource_url("customer/details")
        return self.post(url, data=data)

    def get_customer(self, account_id):
        """
        Returns information about a single customer by account id.

        :param account_id: customer account id
        :return:
        """
        url = self.resource_url(f"customer/{account_id}")
        return self.get(url)

    def set_customer_detail(self, account_id, field_name, values):
        """
        Sets the values of a customer detail field.

        :param account_id: customer account id
        :param field_name: name of the detail field
        :param values: list of values to set
        :return:
        """
        data = {
            "values": values,
        }
        url = self.resource_url(f"customer/{account_id}/details")
        return self.put(url, data=data, params={"fieldName": field_name})
