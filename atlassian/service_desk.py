# coding=utf-8
import json
import logging

from requests import HTTPError

from .rest_client import AtlassianRestAPI

log = logging.getLogger(__name__)


class ServiceDesk(AtlassianRestAPI):
    """
    JIRA ServiceDesk API object
    """

    # Information actions
    def get_info(self):
        """Get info about Service Desk app"""

        return self.get("rest/servicedeskapi/info", headers=self.experimental_headers)

    def get_service_desks(self, start=0, limit=50, fetch_all=True):
        """
        Return service desks available to the authenticated user.

        By default every API page is retrieved. Set ``fetch_all=False`` to
        retrieve only one page when a bounded request is required.

        :return: Service Desks
        :param start: Index of the first service desk to return.
        :param limit: Maximum number of service desks to return.
        :param fetch_all: Whether to retrieve subsequent API pages.
        """
        params = {}
        if start is not None:
            params["start"] = int(start)
        if limit is not None:
            params["limit"] = int(limit)
        service_desks_list = self.get(
            "rest/servicedeskapi/servicedesk",
            headers=self.experimental_headers,
            params=params,
        )
        if self.advanced_mode:
            return service_desks_list

        service_desks = (service_desks_list or {}).get("values", [])
        if not fetch_all:
            return service_desks

        return self._get_all_values("rest/servicedeskapi/servicedesk", params, service_desks_list)

    def _get_all_values(self, url, params, page):
        """Follow the remaining pages of a Service Desk list, starting from an already fetched ``page``."""
        values = (page or {}).get("values", [])
        current_start = params.get("start", 0)
        while page and not page.get("isLastPage", True):
            next_start = page.get("nextPageStart")
            if next_start is None:
                next_start = current_start + len(page.get("values", []))
            if next_start == current_start:
                break

            current_start = int(next_start)
            page = self.get(url, headers=self.experimental_headers, params=dict(params, start=current_start))
            values.extend((page or {}).get("values", []))

        return values

    def get_service_desk_by_id(self, service_desk_id):
        """
        Returns the service desk for a given service desk ID

        :param service_desk_id: str
        :return: Service Desk
        """

        return self.get(
            f"rest/servicedeskapi/servicedesk/{service_desk_id}",
            headers=self.experimental_headers,
        )

    # Customers actions
    def create_customer(self, full_name, email):
        """
        Creating customer user.
        :param full_name: str - full name
        :param email: str - email address
        :return: New customer
        """
        log.info("Creating customer using create_customer method...")
        data = {"fullName": full_name, "email": email}

        return self.post(
            "rest/servicedeskapi/customer",
            headers=self.experimental_headers,
            data=data,
        )

    def get_customer_request(self, issue_id_or_key):
        """
        Get single request

        :param issue_id_or_key: str
        :return: Customer request
        """

        return self.get(
            f"rest/servicedeskapi/request/{issue_id_or_key}",
            headers=self.experimental_headers,
        )

    def get_my_customer_requests(self, start=0, limit=50, fetch_all=True):
        """
        Return customer requests of the authenticated user.

        By default every API page is retrieved. Set ``fetch_all=False`` to
        retrieve only one page when a bounded request is required.

        :return: Customer requests
        :param start: Index of the first request to return.
        :param limit: Maximum number of requests per page.
        :param fetch_all: Whether to retrieve subsequent API pages.
        """
        params = {}
        if start is not None:
            params["start"] = int(start)
        if limit is not None:
            params["limit"] = int(limit)
        response = self.get("rest/servicedeskapi/request", headers=self.experimental_headers, params=params)
        if self.advanced_mode:
            return response
        if not fetch_all:
            return (response or {}).get("values", [])
        return self._get_all_values("rest/servicedeskapi/request", params, response)

    def create_customer_request(
        self,
        service_desk_id,
        request_type_id,
        values_dict,
        raise_on_behalf_of=None,
        request_participants=None,
        form=None,
        is_adf_request=None,
        channel=None,
    ):
        """
        Creating customer request

        :param service_desk_id: str
        :param request_type_id: str
        :param values_dict: dict or JSON string of request field values.
            May be None when ``form`` is provided.
        :param raise_on_behalf_of: str
        :param request_participants: list
        :param form: dict, JSM form answers (Cloud), e.g.
            ``{"answers": {"1": {"text": "Answer"}}}``
        :param is_adf_request: bool, whether text fields are sent in Atlassian Document Format (Cloud)
        :param channel: str, the channel the request is raised through (Cloud)
        :return: New request
        """
        if values_dict is None:
            if form is None:
                raise TypeError("values_dict must be a dictionary or JSON string")
        elif isinstance(values_dict, str):
            values_dict = json.loads(values_dict)
        elif not isinstance(values_dict, dict):
            raise TypeError("values_dict must be a dictionary or JSON string")

        log.info("Creating request...")
        data = {
            "serviceDeskId": service_desk_id,
            "requestTypeId": request_type_id,
        }
        if values_dict is not None:
            data["requestFieldValues"] = values_dict

        if raise_on_behalf_of:
            data["raiseOnBehalfOf"] = raise_on_behalf_of

        if request_participants:
            data["requestParticipants"] = request_participants

        if form is not None:
            data["form"] = form

        if is_adf_request is not None:
            data["isAdfRequest"] = is_adf_request

        if channel is not None:
            data["channel"] = channel

        # The create-request endpoint is a stable JSON endpoint.  Passing the
        # complete payload through ``json`` avoids form/data coercion and keeps
        # nested request field values intact on both Cloud and Server.
        return self.post("rest/servicedeskapi/request", json=data, headers=self.default_headers)

    def get_customer_request_status(self, issue_id_or_key):
        """
        Get customer request status name

        :param issue_id_or_key: str
        :return: Status name
        """
        request = self.get(
            f"rest/servicedeskapi/request/{issue_id_or_key}/status",
            headers=self.experimental_headers,
        )
        if self.advanced_mode:
            return request
        if request:
            if request.get("values", []):
                return request.get("values", [])[0].get("status", {})
        return {}

    def get_customer_transitions(self, issue_id_or_key):
        """
        Returns a list of transitions that customers can perform on the request

        :param issue_id_or_key: str
        :return:
        """
        url = f"rest/servicedeskapi/request/{issue_id_or_key}/transition"

        return self.get(url, headers=self.experimental_headers)

    def get_request_types(self, service_desk_id):
        """
        Gets request types

        :param service_desk_id: str
        :return: all service desk request types
        """

        return self.get(
            f"rest/servicedeskapi/servicedesk/{service_desk_id}/requesttype",
            headers=self.experimental_headers,
        )

    def get_request_type(self, service_desk_id, request_type_id):
        """
        Fetches detailed information about a specific request type within a service desk.

        :param service_desk_id: The ID of the service desk where the request type
            exists.
        :type service_desk_id: str
        :param request_type_id: The ID of the request type to retrieve.
        :type request_type_id: str
        :return: A dictionary containing the details of the specified request type.
        :rtype: dict
        """
        return self.get(
            f"rest/servicedeskapi/servicedesk/{service_desk_id}/requesttype/{request_type_id}",
            headers=self.experimental_headers,
        )

    def get_request_type_fields(self, service_desk_id, request_type_id):
        """
        Retrieve the fields for a specific request type in a service desk.

        :param service_desk_id: The ID of the service desk for which the request type
            fields are to be retrieved.
        :type service_desk_id: str
        :param request_type_id: The ID of the request type within the specified service
            desk.
        :type request_type_id: str
        :return: A response object containing the fields information for the specified
            request type.
        :rtype: requests.Response
        """

        return self.get(
            f"rest/servicedeskapi/servicedesk/{service_desk_id}/requesttype/{request_type_id}/field",
            headers=self.experimental_headers,
        )

    # Participants actions
    def get_request_participants(self, issue_id_or_key, start=0, limit=50):
        """
        Get request participants

        :param issue_id_or_key: str
        :param start: OPTIONAL: int
        :param limit: OPTIONAL: int
        :return: Request participants
        """
        url = f"rest/servicedeskapi/request/{issue_id_or_key}/participant"
        params = {}
        if start is not None:
            params["start"] = int(start)
        if limit is not None:
            params["limit"] = int(limit)

        response = self.get(url, params=params, headers=self.experimental_headers)
        if self.advanced_mode:
            return response
        return (response or {}).get("values")

    def add_request_participants(self, issue_id_or_key, users_list=None, account_list=None):
        """
        Add users as participants to an existing customer request
        The calling user must have permission to manage participants for this customer request

        :param issue_id_or_key: str
        :param users_list: list
        :param account_list: list
        :return:
        """
        url = f"rest/servicedeskapi/request/{issue_id_or_key}/participant"
        data = {}
        if users_list is not None:
            data["usernames"] = users_list
        if account_list is not None:
            data["accountIds"] = account_list

        return self.post(url, data=data, headers=self.experimental_headers)

    def remove_request_participants(self, issue_id_or_key, users_list=None, account_list=None):
        """
        Remove participants from an existing customer request
        The calling user must have permission to manage participants for this customer request

        :param issue_id_or_key: str
        :param users_list: list
        :param account_list: list
        :return:
        """
        url = f"rest/servicedeskapi/request/{issue_id_or_key}/participant"
        data = {}
        if users_list is not None:
            data["usernames"] = users_list
        if account_list is not None:
            data["accountIds"] = account_list

        return self.delete(url, data=data, headers=self.experimental_headers)

    # Transitions actions
    def perform_transition(self, issue_id_or_key, transition_id, comment=None):
        """
        Perform a customer transition for a given request and transition ID.
        An optional comment can be included to provide a reason for the transition.

        :param issue_id_or_key: str
        :param transition_id: str
        :param comment: OPTIONAL: str
        :return: None
        """
        log.info("Performing transition for issue: " + issue_id_or_key)
        data = {"id": transition_id, "additionalComment": {"body": comment}}
        url = f"rest/servicedeskapi/request/{issue_id_or_key}/transition"

        return self.post(url, headers=self.experimental_headers, data=data)

    # Comments actions
    def create_request_comment(self, issue_id_or_key, body, public=True):
        """
        Creating request comment

        :param issue_id_or_key: str
        :param body: str
        :param public: OPTIONAL: bool (default is True)
        :return: New comment
        """
        log.info("Creating comment...")
        data = {"body": body, "public": public}
        url = f"rest/servicedeskapi/request/{issue_id_or_key}/comment"

        return self.post(path=url, data=data, headers=self.experimental_headers)

    def get_request_comments(self, issue_id_or_key, start=0, limit=50, public=True, internal=True):
        """
        Get all comments in issue

        :param issue_id_or_key: str
        :param start: OPTIONAL: int
        :param limit: OPTIONAL: int
        :param public: OPTIONAL: bool
        :param internal: OPTIONAL: bool
        :return: Issue comments
        """
        url = f"rest/servicedeskapi/request/{issue_id_or_key}/comment"
        params = {}
        if start is not None:
            params["start"] = int(start)
        if limit is not None:
            params["limit"] = int(limit)
        if public is not None:
            params["public"] = bool(public)
        if internal is not None:
            params["internal"] = bool(internal)

        response = self.get(url, params=params, headers=self.experimental_headers)
        if self.advanced_mode:
            return response
        return (response or {}).get("values")

    def get_request_comment_by_id(self, issue_id_or_key, comment_id):
        """
        Get single comment by ID

        :param issue_id_or_key: str
        :param comment_id: str
        :return: Single comment
        """

        return self.get(
            f"rest/servicedeskapi/request/{issue_id_or_key}/comment/{comment_id}",
            headers=self.experimental_headers,
        )

    # Organizations actions
    def get_organisations(self, service_desk_id=None, start=0, limit=50):
        """
        Returns a list of organizations in the Jira instance. If the user is not an agent,
        the resource returns a list of organizations the user is a member of.

        :param service_desk_id: OPTIONAL: str Get organizations from single Service Desk
        :param start: OPTIONAL: int The starting index of the returned objects.
                     Base index: 0. See the Pagination section for more details.
        :param limit: OPTIONAL: int The maximum number of users to return per page.
                     Default: 50. See the Pagination section for more details.
        :return:
        """
        url_without_sd_id = "rest/servicedeskapi/organization"
        url_with_sd_id = f"rest/servicedeskapi/servicedesk/{service_desk_id}/organization"
        params = {}
        if start is not None:
            params["start"] = int(start)
        if limit is not None:
            params["limit"] = int(limit)

        if service_desk_id is None:
            return self.get(
                url_without_sd_id,
                headers=self.experimental_headers,
                params=params,
            )
        return self.get(url_with_sd_id, headers=self.experimental_headers, params=params)

    # add alias for spelling consistency
    get_organizations = get_organisations

    def get_organization(self, organization_id):
        """
        Get an organization for a given organization ID

        :param organization_id: str
        :return: Organization
        """
        url = f"rest/servicedeskapi/organization/{organization_id}"

        return self.get(url, headers=self.experimental_headers)

    def get_users_in_organization(self, organization_id, start=0, limit=50):
        """
        Get all the users of a specified organization

        :param organization_id: str
        :param start: OPTIONAL: int
        :param limit: OPTIONAL: int
        :return: Users list in organization
        """
        url = f"rest/servicedeskapi/organization/{organization_id}/user"
        params = {}
        if start is not None:
            params["start"] = int(start)
        if limit is not None:
            params["limit"] = int(limit)

        return self.get(url, headers=self.experimental_headers, params=params)

    def create_organization(self, name):
        """
        To create an organization Jira administrator global or agent
        permission is required depending on the settings

        :param name: str
        :return: Organization data
        """
        log.info("Creating organization: " + name)
        url = "rest/servicedeskapi/organization"
        data = {"name": name}

        return self.post(url, headers=self.experimental_headers, data=data)

    def add_organization(self, service_desk_id, organization_id):
        """
        Adds an organization to a servicedesk for a given servicedesk ID and organization ID

        :param service_desk_id: str
        :param organization_id: int
        :return:
        """
        log.info("Adding organization...")
        url = f"rest/servicedeskapi/servicedesk/{service_desk_id}/organization"
        data = {"organizationId": organization_id}

        return self.post(url, headers=self.experimental_headers, data=data)

    def remove_organization(self, service_desk_id, organization_id):
        """
        Removes an organization from a servicedesk for a given servicedesk ID and organization ID

        :param service_desk_id: str
        :param organization_id: int
        :return:
        """
        log.info("Removing organization...")
        url = f"rest/servicedeskapi/servicedesk/{service_desk_id}/organization"
        data = {"organizationId": organization_id}

        return self.delete(url, headers=self.experimental_headers, data=data)

    def delete_organization(self, organization_id):
        """
        Deletes an organization for a given organization ID

        :param organization_id:
        :return:
        """
        log.info("Deleting organization: %s ", organization_id)
        url = f"rest/servicedeskapi/organization/{organization_id}"

        return self.delete(url, headers=self.experimental_headers)

    def add_users_to_organization(self, organization_id, users_list=None, account_list=None):
        """
        Adds users to an organization
        users_list is a list of strings
        account_list is a list of accountIds

        :param account_list:
        :param organization_id: str
        :param users_list: list
        :return:
        """
        log.info("Adding users: %s ", str(users_list))
        url = f"rest/servicedeskapi/organization/{organization_id}/user"
        data = {"usernames": users_list or [], "accountIds": account_list or []}

        return self.post(url, headers=self.experimental_headers, data=data)

    def remove_users_from_organization(self, organization_id, users_list=None, account_list=None):
        """
        Removes users from an organization
        users_list is a list of strings
        account_list is a list of accountIds

        :param organization_id: str
        :param users_list: list
        :param account_list: list
        :return:
        """
        log.info("Removing users: %s", str(users_list))
        url = f"rest/servicedeskapi/organization/{organization_id}/user"
        data = {"usernames": users_list or [], "accountIds": account_list or []}

        return self.delete(url, headers=self.experimental_headers, data=data)

    # Attachments actions
    def create_attachments(
        self,
        service_desk_id,
        issue_id_or_key,
        filenames,
        public=True,
        comment=None,
    ):
        """
        Add attachment as a comment.
        Setting attachment visibility is dependent on the user's permission. For example,
        Agents can create either public or internal attachments,
        while Unlicensed users can only create internal attachments,
        and Customers can only create public attachments.
        An additional comment may be provided which will be prepended to the attachments.
        :param service_desk_id: str
        :param issue_id_or_key: str
        :param filenames: Union(List[str], str), name, if file in current directory or full path to file
        :param public: OPTIONAL: bool (default is True)
        :param comment: OPTIONAL: str (default is None)
        :return: Request info
        """
        # Create temporary attachment
        temp_attachment_ids = []
        if not isinstance(filenames, list):
            filenames = [filenames]

        for filename in filenames:
            temp_attachment_id = self.attach_temporary_file(service_desk_id, filename)
            temp_attachment_ids.append(temp_attachment_id)

        # Add attachments
        return self.add_attachments(issue_id_or_key, temp_attachment_ids, public, comment)

    def create_attachment(
        self,
        service_desk_id,
        issue_id_or_key,
        filename,
        public=True,
        comment=None,
    ):
        """
        Add attachment as a comment.
        Setting attachment visibility is dependent on the user's permission. For example,
        Agents can create either public or internal attachments,
        while Unlicensed users can only create internal attachments,
        and Customers can only create public attachments.
        An additional comment may be provided which will be prepended to the attachments.
        :param service_desk_id: str
        :param issue_id_or_key: str
        :param filename: str, name, if file in current directory or full path to file
        :param public: OPTIONAL: bool (default is True)
        :param comment: OPTIONAL: str (default is None)
        :return: Request info
        """
        log.info("Creating attachment...")
        return self.create_attachments(
            service_desk_id,
            issue_id_or_key,
            filename,
            public=public,
            comment=comment,
        )

    def attach_temporary_file(self, service_desk_id, filename):
        """
        Create temporary attachment, which can later be converted into permanent attachment
        :param service_desk_id: str
        :param filename: str
        :return: Temporary Attachment ID
        """
        url = f"rest/servicedeskapi/servicedesk/{service_desk_id}/attachTemporaryFile"

        # no application/json content type and an additional X-Atlassian-Token header
        # https://docs.atlassian.com/jira-servicedesk/REST/4.14.1/#servicedeskapi/servicedesk/{serviceDeskId}/attachTemporaryFile-attachTemporaryFile
        experimental_headers = self.experimental_headers.copy()
        del experimental_headers["Content-Type"]
        experimental_headers["X-Atlassian-Token"] = "no-check"

        with open(filename, "rb") as file:
            # bug https://github.com/atlassian-api/atlassian-python-api/issues/1056
            # in advanced_mode it returns the raw response therefore .json() is needed
            # in normal mode this is not needed and would fail
            if self.advanced_mode:
                result = (
                    self.post(path=url, headers=experimental_headers, files={"file": file})
                    .json()
                    .get("temporaryAttachments")
                )
            else:
                result = self.post(path=url, headers=experimental_headers, files={"file": file}).get(
                    "temporaryAttachments"
                )
            if not result:
                raise HTTPError(f"No temporary attachment was created for {filename}")
            temp_attachment_id = result[0].get("temporaryAttachmentId")

            return temp_attachment_id

    def add_attachments(self, issue_id_or_key, temp_attachment_ids, public=True, comment=None):
        """
        Adds temporary attachment to customer request using attach_temporary_file function
        :param issue_id_or_key: str
        :param temp_attachment_ids: List[str], ID from result attach_temporary_file function
        :param public: bool (default is True)
        :param comment: str (default is None)
        :return:
        """
        data = {
            "temporaryAttachmentIds": temp_attachment_ids,
            "public": public,
        }
        if comment is not None:
            data["additionalComment"] = {"body": comment}
        url = f"rest/servicedeskapi/request/{issue_id_or_key}/attachment"

        return self.post(url, headers=self.experimental_headers, data=data)

    def add_attachment(self, issue_id_or_key, temp_attachment_id, public=True, comment=None):
        """
        Adds temporary attachment to customer request using attach_temporary_file function
        :param issue_id_or_key: str
        :param temp_attachment_id: str, ID from result attach_temporary_file function
        :param public: bool (default is True)
        :param comment: str (default is None)
        :return:
        """
        log.info("Adding attachment")
        return self.add_attachments(
            issue_id_or_key,
            [temp_attachment_id],
            public=public,
            comment=comment,
        )

    # SLA actions
    def get_sla(self, issue_id_or_key, start=0, limit=50):
        """
        Get the SLA information for a customer request for a given request ID or key
        A request can have zero or more SLA values
        IMPORTANT: The calling user must be an agent

        :param issue_id_or_key: str
        :param start: OPTIONAL: int
        :param limit: OPTIONAL: int
        :return: SLA information
        """
        url = f"rest/servicedeskapi/request/{issue_id_or_key}/sla"
        params = {}
        if start is not None:
            params["start"] = int(start)
        if limit is not None:
            params["limit"] = int(limit)

        response = self.get(url, params=params, headers=self.experimental_headers)
        if self.advanced_mode:
            return response
        return (response or {}).get("values")

    def get_sla_by_id(self, issue_id_or_key, sla_id):
        """
        Get customer request SLA information for given request ID or key and SLA metric ID
        IMPORTANT: The calling user must be an agent

        :param issue_id_or_key: str
        :param sla_id: str
        :return: SLA information
        """
        url = f"rest/servicedeskapi/request/{issue_id_or_key}/sla/{sla_id}"

        return self.get(url, headers=self.experimental_headers)

    def get_sla_metrics(self, service_desk_id, start=None, limit=None):
        """Return SLA metric configuration for a service desk.

        Jira Service Management exposes this configuration through an internal
        agent endpoint used by the service-desk settings UI. It is not part of
        the public ``rest/servicedeskapi`` contract and may require an agent
        or Jira administrator permission.

        :param service_desk_id: Service desk/project identifier used by Jira.
        :param start: Optional result offset, when supported by the instance.
        :param limit: Optional result limit, when supported by the instance.
        :return: SLA metric configuration response.
        """
        params = {key: value for key, value in {"start": start, "limit": limit}.items() if value is not None}
        url = f"rest/servicedesk/1/servicedesk/agent/{service_desk_id}/sla/metrics"
        return self.get(url, params=params or None, headers=self.experimental_headers)

    def update_sla_metric(self, service_desk_id, sla_id, data):
        """Update an SLA metric configuration for a service desk.

        This uses Jira Service Management's internal agent endpoint. The
        payload is passed through unchanged because its schema varies between
        Jira releases and contains the metric definition, goals and calendars.

        :param service_desk_id: Service desk/project identifier used by Jira.
        :param sla_id: SLA metric identifier.
        :param data: Metric configuration payload accepted by Jira.
        :return: Updated SLA metric response.
        """
        url = f"rest/servicedesk/1/servicedesk/agent/{service_desk_id}/sla/metrics/{sla_id}"
        return self.put(url, data=data, headers=self.experimental_headers)

    def set_sla_metric(self, service_desk_id, sla_id, data):
        """Backward-compatible alias for :meth:`update_sla_metric`."""
        return self.update_sla_metric(service_desk_id, sla_id, data)

    def sla_rebuild(self, tickets=None):
        """
        Fix corrupted or missing sla
        https://confluence.atlassian.com/jirakb/missing-or-corrupted-sla-data-in-jira-service-management-828790603.html
        :param tickets: list of tickets like [XXX-123, XXX-124]
        :return:
        """
        if tickets is None:
            tickets = []
        url = "rest/servicedesk/1/servicedesk/sla/admin/task/destructive/reconstruct"
        return self.post(url, data=tickets)

    # Approvals

    def get_approvals(self, issue_id_or_key, start=0, limit=50):
        """
        Get all approvals on a request, for a given request ID/Key

        :param issue_id_or_key: str
        :param start: OPTIONAL: int
        :param limit: OPTIONAL: int
        :return:
        """
        url = f"rest/servicedeskapi/request/{issue_id_or_key}/approval"
        params = {}
        if start is not None:
            params["start"] = int(start)
        if limit is not None:
            params["limit"] = int(limit)

        response = self.get(url, headers=self.experimental_headers, params=params)
        if self.advanced_mode:
            return response
        return (response or {}).get("values")

    def get_approval_by_id(self, issue_id_or_key, approval_id):
        """
        Get an approval for a given approval ID

        :param issue_id_or_key: str
        :param approval_id: str
        :return:
        """
        url = f"rest/servicedeskapi/request/{issue_id_or_key}/approval/{approval_id}"

        return self.get(url, headers=self.experimental_headers)

    def answer_approval(self, issue_id_or_key, approval_id, decision):
        """
        Answer a pending approval

        :param issue_id_or_key: str
        :param approval_id: str
        :param decision: str
        :return:
        """
        url = f"rest/servicedeskapi/request/{issue_id_or_key}/approval/{approval_id}"
        data = {"decision": decision}

        return self.post(url, headers=self.experimental_headers, data=data)

    def get_queue_settings(self, project_key):
        """
        Get queue settings on project

        https://docs.atlassian.com/jira-servicedesk/REST/server/11.3/#servicedeskapi/admin/queues/{projectKey}-getQueueSettingsOnProject
        :param project_key: str
        :return:
        """
        url = f"rest/servicedeskapi/admin/queues/{project_key}"

        return self.get(url, headers=self.experimental_headers)

    def get_customers(self, service_desk_id, query=None, start=0, limit=50):
        """
        Returns a list of the customers on a service desk.

        The returned list of customers can be filtered using the query parameter.
        The parameter is matched against customers' displayName, name, or email.
        For example, searching for "John", "Jo", "Smi", or "Smith" will match a
        user with display name "John Smith"..

        :param query:
        :param start:
        :param limit:
        :param service_desk_id: str
        :return: the customers added to the service desk
        """
        url = f"rest/servicedeskapi/servicedesk/{service_desk_id}/customer"
        params = {}
        if start is not None:
            params["start"] = int(start)
        if limit is not None:
            params["limit"] = int(limit)
        if query is not None:
            params["query"] = query

        return self.get(url, headers=self.experimental_headers, params=params)

    def add_customers(self, service_desk_id, list_of_usernames=None, list_of_accountids=None):
        """
        Adds one or more existing customers to the given service desk.
        If you need to create a customer, see Create customer method.

        Administer project permission is required, or agents if public signups
        and invites are enabled for the Service Desk project.

        :param service_desk_id: str
        :param list_of_usernames: list
        :param list_of_accountids: list
        :return: the customers added to the service desk
        """
        url = f"rest/servicedeskapi/servicedesk/{service_desk_id}/customer"
        data = {
            "usernames": list_of_usernames or [],
            "accountIds": list_of_accountids or [],
        }

        log.info("Adding customers...")
        return self.post(url, headers=self.experimental_headers, data=data)

    def remove_customers(self, service_desk_id, list_of_usernames=None, list_of_accountids=None):
        """
        Removes one or more customers from a service desk. The service
        desk must have closed access. If any of the passed customers are
        not associated with the service desk, no changes will be made for
        those customers and the resource returns a 204 success code.

        :param service_desk_id: str
        :param list_of_usernames: list
        :param list_of_accountids: list
        :return: the customers added to the service desk
        """
        url = f"rest/servicedeskapi/servicedesk/{service_desk_id}/customer"
        data = {
            "usernames": list_of_usernames or [],
            "accountIds": list_of_accountids or [],
        }

        log.info("Removing customers...")
        return self.delete(url, headers=self.experimental_headers, data=data)

    def get_queues(self, service_desk_id, include_count=False, start=0, limit=50):
        """
        Returns a page of queues defined inside a service desk, for a given service desk ID.
        The returned queues will include issue counts for each queue (issueCount field)
        if the query param includeCount is set to true (default=false).

        Permissions: The calling user must be an agent of the given service desk.

        :param service_desk_id: str
        :param include_count: bool
        :param start: int
        :param limit: int
        :return: a page of queues
        """
        url = f"rest/servicedeskapi/servicedesk/{service_desk_id}/queue"
        params = {}

        if include_count is not None:
            params["includeCount"] = bool(include_count)
        if start is not None:
            params["start"] = int(start)
        if limit is not None:
            params["limit"] = int(limit)

        return self.get(url, headers=self.experimental_headers, params=params)

    def get_issues_in_queue(self, service_desk_id, queue_id, start=0, limit=50):
        """
        Returns a page of issues inside a queue for a given queue ID.
        Only fields that the queue is configured to show are returned.
        For example, if a queue is configured to show only Description and Due Date,
        then only those two fields are returned for each issue in the queue.

        Permissions: The calling user must have permission to view the requested queue,
        i.e. they must be an agent of the service desk that the queue belongs to.

        :param service_desk_id: str
        :param queue_id: str
        :param start: int
        :param limit: int
        :return: a page of issues
        """
        url = f"rest/servicedeskapi/servicedesk/{service_desk_id}/queue/{queue_id}/issue"
        params = {}

        if start is not None:
            params["start"] = int(start)
        if limit is not None:
            params["limit"] = int(limit)

        return self.get(url, headers=self.experimental_headers, params=params)

    def get_queue(self, service_desk_id, queue_id, include_count=False):
        """
        Get a single queue inside a service desk.

        The returned queue will include an issue count (issueCount field) if
        ``include_count`` is True. The calling user must be an agent of the
        service desk the queue belongs to.

        :param service_desk_id: str
        :param queue_id: str
        :param include_count: bool, whether to include the issue count
        :return: the queue
        """
        url = f"rest/servicedeskapi/servicedesk/{service_desk_id}/queue/{queue_id}"
        params = {}
        if include_count:
            params["includeCount"] = "true"
        return self.get(url, headers=self.experimental_headers, params=params)

    def create_queue(self, service_desk_id, name, jql=None, fields=None):
        """
        Create a queue inside a service desk.

        The calling user must be an admin of the service desk.

        :param service_desk_id: str
        :param name: str, the queue name
        :param jql: str, the JQL query that defines the issues shown in the queue
        :param fields: list, the issue fields shown for each issue in the queue
        :return: the created queue
        """
        url = f"rest/servicedeskapi/servicedesk/{service_desk_id}/queue"
        data = {"name": name}
        if jql is not None:
            data["jql"] = jql
        if fields is not None:
            data["fields"] = fields
        return self.post(url, headers=self.experimental_headers, data=data)

    def update_queue(self, service_desk_id, queue_id, name=None, jql=None, fields=None):
        """
        Update an existing queue inside a service desk.

        Only the provided fields are updated. The calling user must be an admin
        of the service desk.

        :param service_desk_id: str
        :param queue_id: str
        :param name: str, the new queue name
        :param jql: str, the new JQL query for the queue
        :param fields: list, the issue fields shown for each issue in the queue
        :return: the updated queue
        """
        url = f"rest/servicedeskapi/servicedesk/{service_desk_id}/queue/{queue_id}"
        data = {}
        if name is not None:
            data["name"] = name
        if jql is not None:
            data["jql"] = jql
        if fields is not None:
            data["fields"] = fields
        return self.post(url, headers=self.experimental_headers, data=data)

    def delete_queue(self, service_desk_id, queue_id):
        """
        Delete a queue inside a service desk.

        The calling user must be an admin of the service desk.

        :param service_desk_id: str
        :param queue_id: str
        :return:
        """
        url = f"rest/servicedeskapi/servicedesk/{service_desk_id}/queue/{queue_id}"
        return self.delete(url, headers=self.experimental_headers)

    def reorder_queues(self, service_desk_id, queue_order):
        """
        Reorder the queues inside a service desk.

        The API requires all queue IDs to be passed in the desired order. The
        calling user must be an admin of the service project.

        :param service_desk_id: str
        :param queue_order: list or str, queue IDs in the desired order, e.g. [3, 1, 2]
        :return:
        """
        url = f"rest/servicedeskapi/servicedesk/{service_desk_id}/queue/reorder"
        data = queue_order if isinstance(queue_order, str) else ",".join(str(q) for q in queue_order)
        return self.post(url, headers=self.experimental_headers, data=data)

    def set_should_queues_use_count_cache_globally(self, value):
        """
        Set whether queues use the count cache, globally.

        The calling user must be an instance admin.

        :param value: bool, whether queues should use the count cache
        :return:
        """
        url = "rest/servicedeskapi/admin/queues/cache-count"
        return self.put(url, headers=self.experimental_headers, data=bool(value))

    def set_should_queues_include_count_globally(self, value):
        """
        Set whether queues include an issue count, globally.

        The calling user must be an instance admin.

        :param value: bool, whether queues should include an issue count
        :return:
        """
        url = "rest/servicedeskapi/admin/queues/include-count"
        return self.put(url, headers=self.experimental_headers, data=bool(value))

    def set_should_queues_use_count_cache_on_project(self, project_key, value):
        """
        Set whether queues use the count cache for a project.

        The calling user must be an admin of the project.

        :param project_key: str
        :param value: bool, whether queues should use the count cache
        :return:
        """
        url = f"rest/servicedeskapi/admin/queues/{project_key}/cache-count"
        return self.put(url, headers=self.experimental_headers, data=bool(value))

    def set_should_queues_include_count_on_project(self, project_key, value):
        """
        Set whether queues include an issue count for a project.

        The calling user must be an admin of the project.

        :param project_key: str
        :param value: bool, whether queues should include an issue count
        :return:
        """
        url = f"rest/servicedeskapi/admin/queues/{project_key}/include-count"
        return self.put(url, headers=self.experimental_headers, data=bool(value))

    def get_plugins_info(self):
        """
        Provide plugins info
        :return a json of installed plugins
        """
        url = "rest/plugins/1.0/"
        return self.get(url, headers=self.no_check_headers, trailing=True)

    def get_plugin_info(self, plugin_key):
        """
        Provide plugin info
        :return a json of installed plugins
        """
        url = f"rest/plugins/1.0/{plugin_key}-key"
        return self.get(url, headers=self.no_check_headers, trailing=True)

    def get_plugin_license_info(self, plugin_key):
        """
        Provide plugin license info
        :return a json specific License query
        """
        url = f"rest/plugins/1.0/{plugin_key}-key/license"
        return self.get(url, headers=self.no_check_headers, trailing=True)

    def upload_plugin(self, plugin_path):
        """
        Provide plugin path for upload into Jira e.g. useful for auto deploy
        :param plugin_path:
        :return:
        """
        upm_token = self.request(
            method="GET",
            path="rest/plugins/1.0/",
            headers=self.no_check_headers,
            trailing=True,
        ).headers["upm-token"]
        url = f"rest/plugins/1.0/?token={upm_token}"
        with open(plugin_path, "rb") as plugin_file:
            files = {"plugin": plugin_file}
            return self.post(url, files=files, headers=self.no_check_headers)

    def delete_plugin(self, plugin_key):
        """
        Delete plugin
        :param plugin_key:
        :return:
        """
        url = f"rest/plugins/1.0/{plugin_key}-key"
        return self.delete(url)

    def check_plugin_manager_status(self):
        url = "rest/plugins/latest/safe-mode"
        return self.request(method="GET", path=url, headers=self.safe_mode_headers)

    def update_plugin_license(self, plugin_key, raw_license):
        """
        Update license for plugin
        :param plugin_key:
        :param raw_license:
        :return:
        """
        app_headers = {
            "X-Atlassian-Token": "no-check",
            "Content-Type": "application/vnd.atl.plugins+json",
        }
        url = f"rest/plugins/1.0/{plugin_key}-key/license"
        data = {"rawLicense": raw_license}
        return self.put(url, data=data, headers=app_headers)

    def create_request_type(
        self,
        service_desk_id,
        request_type_id,
        request_name,
        request_description,
        request_help_text,
    ):
        """
        Creating a request type
        :param request_type_id:
        :param request_help_text:
        :param service_desk_id: str
        :param request_name: str
        :param request_description: str
        """
        log.info("Creating request type")
        data = {
            "issueTypeId": request_type_id,
            "name": request_name,
            "description": request_description,
            "helpText": request_help_text,
        }

        url = f"rest/servicedeskapi/servicedesk/{service_desk_id}/requesttype"
        return self.post(url, headers=self.experimental_headers, data=data)

    def update_request_type(
        self,
        service_desk_id,
        request_type_id,
        request_name=None,
        request_description=None,
        request_help_text=None,
    ):
        """
        Update an existing request type.

        Only the provided fields are changed. The calling user must be an admin
        of the service desk project.

        :param service_desk_id: str
        :param request_type_id: str
        :param request_name: str, the new request type name
        :param request_description: str, the new request type description
        :param request_help_text: str, the new request type help text
        :return: the updated request type
        """
        log.info("Updating request type")
        data = {"requestTypeId": request_type_id}
        if request_name is not None:
            data["name"] = request_name
        if request_description is not None:
            data["description"] = request_description
        if request_help_text is not None:
            data["helpText"] = request_help_text

        url = f"rest/servicedeskapi/servicedesk/{service_desk_id}/requesttype"
        return self.put(url, headers=self.experimental_headers, data=data)

    def delete_request_type(self, service_desk_id, request_type_id):
        """
        Delete a request type from a service desk.

        The calling user must be an admin of the service desk project.

        :param service_desk_id: str
        :param request_type_id: str
        :return:
        """
        log.info("Deleting request type")
        url = f"rest/servicedeskapi/servicedesk/{service_desk_id}/requesttype/{request_type_id}"
        return self.delete(url, headers=self.experimental_headers)

    def get_request_type_permission(self, service_desk_id, request_type_id):
        """
        Get the permissions for a customer request type.

        :param service_desk_id: str
        :param request_type_id: str
        :return: the request type permissions
        """
        url = f"rest/servicedeskapi/servicedesk/{service_desk_id}/requesttype/{request_type_id}/permission"
        return self.get(url, headers=self.experimental_headers)

    def upsert_request_type_permission(self, service_desk_id, request_type_id, allowlist):
        """
        Upsert the permissions for a customer request type.

        This operation overwrites any existing permissions.

        :param service_desk_id: str
        :param request_type_id: str
        :param allowlist: list, entries of {"entityType": "USER" | "GROUP" | "ORGANIZATION",
            "entityId": str}; e.g. [{"entityType": "GROUP", "entityId": "jira-users"}]
        :return:
        """
        url = f"rest/servicedeskapi/servicedesk/{service_desk_id}/requesttype/{request_type_id}/permission"
        data = {"allowlist": allowlist}
        return self.put(url, headers=self.experimental_headers, data=data)

    def get_request_type_groups(self, service_desk_id, start=0, limit=50):
        """
        Get the request type groups of a service desk.

        :param service_desk_id: str
        :param start: int, index of the first request type group to return
        :param limit: int, maximum number of request type groups to return
        :return: a page of request type groups
        """
        url = f"rest/servicedeskapi/servicedesk/{service_desk_id}/requesttypegroup"
        params = {}
        if start is not None:
            params["start"] = int(start)
        if limit is not None:
            params["limit"] = int(limit)
        return self.get(url, headers=self.experimental_headers, params=params)

    def get_approval_comment_config(self, issue_id_or_key, approval_id):
        """
        Get the comment configuration for an approval.

        :param issue_id_or_key: str
        :param approval_id: str
        :return: the approval comment configuration
        """
        url = f"rest/servicedeskapi/request/{issue_id_or_key}/approval/{approval_id}/config"
        return self.get(url, headers=self.experimental_headers)

    def get_portals(self, start=0, limit=50):
        """
        Get the service desk portals visible to the authenticated user.

        :param start: int, index of the first portal to return
        :param limit: int, maximum number of portals to return
        :return: a page of portals
        """
        url = "rest/servicedeskapi/portals"
        params = {}
        if start is not None:
            params["start"] = int(start)
        if limit is not None:
            params["limit"] = int(limit)
        return self.get(url, headers=self.experimental_headers, params=params)

    def get_portal(self, portal_id):
        """
        Get a portal by ID.

        :param portal_id: str
        :return: the portal
        """
        url = f"rest/servicedeskapi/portals/{portal_id}"
        return self.get(url, headers=self.experimental_headers)

    def get_portal_by_project(self, project_key):
        """
        Get the portal configured for a project.

        :param project_key: str
        :return: the portal
        """
        url = f"rest/servicedeskapi/portals/project/{project_key}"
        return self.get(url, headers=self.experimental_headers)

    def preview_organization_cleanup(
        self,
        delete_detached_organizations=False,
        delete_organizations_with_inactive_users=False,
    ):
        """
        Preview the organizations that would be removed by an organization cleanup.

        :param delete_detached_organizations: bool, whether detached organizations are in scope
        :param delete_organizations_with_inactive_users: bool, whether organizations with
            only inactive users are in scope
        :return: the organizations that would be removed
        """
        url = "rest/servicedeskapi/organization/cleanup"
        params = {}
        if delete_detached_organizations:
            params["deleteDetachedOrganizations"] = "true"
        if delete_organizations_with_inactive_users:
            params["deleteOrganizationsWithInactiveUsers"] = "true"
        return self.get(url, headers=self.experimental_headers, params=params)

    def cleanup_organizations(
        self,
        delete_detached_organizations=False,
        delete_organizations_with_inactive_users=False,
    ):
        """
        Remove service desk organizations that are no longer in use.

        The calling user must be an instance admin.

        :param delete_detached_organizations: bool, whether detached organizations are removed
        :param delete_organizations_with_inactive_users: bool, whether organizations with
            only inactive users are removed
        :return:
        """
        url = "rest/servicedeskapi/organization/cleanup"
        params = {}
        if delete_detached_organizations:
            params["deleteDetachedOrganizations"] = "true"
        if delete_organizations_with_inactive_users:
            params["deleteOrganizationsWithInactiveUsers"] = "true"
        return self.delete(url, headers=self.experimental_headers, params=params)

    def raise_for_status(self, response):
        """
        Checks the response for an error status and raises an exception with the error message provided by the server
        :param response:
        :return:
        """
        if response.status_code == 401 and response.headers.get("Content-Type") != "application/json;charset=UTF-8":
            raise HTTPError("Unauthorized (401)", response=response)

        if 400 <= response.status_code < 600:
            error_msg = None
            try:
                j = response.json()
                if "errorMessage" in j:
                    error_msg = j["errorMessage"]
                elif "errorMessages" in j:
                    error_msg = ", ".join(j["errorMessages"] or [])
            except Exception as e:
                log.error(e)
                response.raise_for_status()
            else:
                if error_msg is None:
                    response.raise_for_status()
                raise HTTPError(error_msg, response=response)
