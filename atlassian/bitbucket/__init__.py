# coding=utf-8
import logging
from enum import Enum
from itertools import islice
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from deprecated import deprecated
from requests import HTTPError

from atlassian.bitbucket.cloud import Cloud
from atlassian.errors import ApiConflictError, ApiNotFoundError, ApiValueError

from .base import BitbucketBase

log = logging.getLogger(__name__)


class MergeStrategy(Enum):
    """
    Merge strategies used by the merge_pull_request method.
    """

    MERGE_COMMIT = "merge_commit"
    SQUASH = "squash"
    FAST_FORWARD = "fast_forward"


# Server/Data Center has its own merge strategy ids
SERVER_MERGE_STRATEGY_IDS = {
    MergeStrategy.MERGE_COMMIT: "no-ff",
    MergeStrategy.SQUASH: "squash",
    MergeStrategy.FAST_FORWARD: "ff-only",
}


class Bitbucket(BitbucketBase):
    def __init__(self, url, *args, **kwargs):
        if "cloud" not in kwargs and ("bitbucket.org" in url):
            kwargs["cloud"] = True
        if "api_version" not in kwargs:
            kwargs["api_version"] = "2.0" if "cloud" in kwargs and kwargs["cloud"] else "1.0"
        if "cloud" in kwargs:
            kwargs["api_root"] = "" if "api.bitbucket.org" in url else "rest/api"

        super(Bitbucket, self).__init__(url, *args, **kwargs)

    def markup_preview(self, data):
        """
        Preview generated HTML for the given markdown content.
        Only authenticated users may call this resource.

        :param data:
        :return:
        """

        url = self.resource_url("markup/preview")
        return self.post(url, data=data)

    ################################################################################################
    # Administrative functions
    ################################################################################################

    def _url_admin(self, api_version=None):
        return self.resource_url("admin", api_version=api_version)

    def get_groups(self, group_filter=None, limit=25, start=0):
        """
        Get list of bitbucket groups.
        Use 'group_filter' for get specific group or get all group if necessary.

        :param group_filter: str - groupname
        :param limit: int - paginated limit to retrieve
        :param start: int - paginated point to start retrieving
        :return: The collection as JSON with all relevant information about the group
        """
        url = self.resource_url("groups", api_version="1.0")
        params = {}
        if group_filter:
            params["filter"] = group_filter
        if limit:
            params["limit"] = limit
        if start:
            params["start"] = start
        return self._get_paged(url, params=params)

    def group_members(self, group, start=0, limit=None):
        """
        Get group of members

        :param group: The group name to query
        :param start:
        :param limit:
        :return: A list of group members
        """

        url = f"{self._url_admin()}/groups/more-members"
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        if group:
            params["context"] = group
        return self._get_paged(url, params=params)

    def all_project_administrators(self):
        """
        Get the list of project administrators

        :return: A generator object containing a map with the project_key, project_name and project_administrators
        """
        for project in self.project_list():
            log.info("Processing project: %s - %s", project.get("key"), project.get("name"))
            yield {
                "project_key": project.get("key"),
                "project_name": project.get("name"),
                "project_administrators": [
                    {"email": x["emailAddress"], "name": x["displayName"]}
                    for x in self.project_users_with_administrator_permissions(project["key"])
                ],
            }

    def reindex(self):
        """
        Rebuild the bundled Elasticsearch indexes for Bitbucket Server

        :return:
        """
        url = self.resource_url("sync", api_root="rest/indexing", api_version="latest")
        return self.post(url)

    def check_reindexing_status(self):
        """
        Check reindexing status

        :return:
        """
        url = self.resource_url("status", api_root="rest/indexing", api_version="latest")
        return self.get(url)

    def get_cluster_info(self):
        """Get system information for the Bitbucket Data Center cluster.

        This administrative endpoint is available on Bitbucket Server/Data
        Center only and requires the appropriate administrator permission.
        """
        if self.cloud:
            raise NotImplementedError("Cluster information is only available on Bitbucket Server/Data Center")
        url = self.resource_url("admin/cluster", api_version="latest")
        return self.get(url)

    def get_users(self, user_filter=None, limit=25, start=0):
        """
        Get list of bitbucket users.
        Use 'user_filter' for get specific users or get all users if necessary.

        :param user_filter: str - username, displayname or email
        :param limit: int - paginated limit to retrieve
        :param start: int - paginated point to start retreiving
        :return: The collection as JSON with all relevant information about the licensed user
        """
        url = self.resource_url("users", api_version="1.0")
        params = {}
        if user_filter:
            params["filter"] = user_filter
        if limit:
            params["limit"] = limit
        if start:
            params["start"] = start
        return self.get(url, params=params)

    def get_users_info(self, user_filter=None, start=0, limit=25):
        """
        The authenticated user must have the LICENSED_USER permission to call this resource.

        :param user_filter: if specified only users with usernames, display name or email addresses
            containing the supplied string will be returned
        :param limit:
        :param start:
        :return:
        """
        url = f"{self._url_admin(api_version='1.0')}/users"
        params = {}
        if limit:
            params["limit"] = limit
        if start:
            params["start"] = start
        if user_filter:
            params["filter"] = user_filter
        return self._get_paged(url, params=params)

    def get_current_license(self):
        """
        Retrieves details about the current license, as well as the current status of the system with
        regard to the installed license. The status includes the current number of users applied
        toward the license limit, as well as any status messages about the license (warnings about expiry
        or user counts exceeding license limits).
        The authenticated user must have ADMIN permission. Unauthenticated users, and non-administrators,
        are not permitted to access license details.

        :return:
        """
        url = f"{self._url_admin()}/license"
        return self.get(url)

    def _url_mail_server(self):
        return f"{self._url_admin()}/mail-server"

    def get_mail_configuration(self):
        """
        Retrieves the current mail configuration.
        The authenticated user must have the SYS_ADMIN permission to call this resource.

        :return:
        """
        url = self._url_mail_server()
        return self.get(url)

    def _url_mail_server_sender_address(self):
        return f"{self._url_mail_server()}/sender-address"

    def get_mail_sender_address(self):
        """
        Retrieves the server email address

        :return:
        """
        url = self._url_mail_server_sender_address()
        return self.get(url)

    def remove_mail_sender_address(self):
        """
        Clears the server email address.
        The authenticated user must have the ADMIN permission to call this resource.

        :return:
        """
        url = self._url_mail_server_sender_address()
        return self.delete(url)

    def get_ssh_settings(self):
        """
        Retrieve ssh settings for user

        :return:
        """
        url = self.resource_url("settings", api_root="rest/ssh")
        return self.get(url)

    def health_check(self):
        """
        Get health status
        https://confluence.atlassian.com/jirakb/how-to-retrieve-health-check-results-using-rest-api-867195158.html

        :return:
        """
        # check as Troubleshooting & Support Tools Plugin
        response = self.get("rest/troubleshooting/1.0/check/")
        if not response:
            # check as support tools
            response = self.get("rest/supportHealthCheck/1.0/check/")
        return response

    def get_associated_build_statuses(self, commit):
        """
        To get the build statuses associated with a commit.
        :commit: str- commit id
        :return:
        """
        url = self.resource_url(
            f"commits/{commit}",
            api_root="rest/build-status",
        )
        return self.get(url)

    def _url_announcement_banner(self):
        return f"{self._url_admin()}/banner"

    def get_announcement_banner(self):
        """
        Gets the announcement banner, if one exists and is available to the user

        :return:
        """
        url = self._url_announcement_banner()
        return self.get(url)

    def set_announcement_banner(self, body):
        """
        Sets the announcement banner with the provided JSON.
        Only users authenticated as Admins may call this resource

        :param body:
            ::

                {
                    "id": "https://docs.atlassian.com/jira/REST/schema/rest-announcement-banner#",
                    "title": "Rest Announcement Banner",
                    "type": "object"
                }

        :return:
        """
        url = self._url_announcement_banner()
        return self.put(url, data=body)

    def delete_announcement_banner(self):
        """
        Gets the announcement banner, if one exists and is available to the user

        :return:
        """
        url = self._url_announcement_banner()
        return self.delete(url)

    def upload_plugin(self, plugin_path):
        """
        Provide plugin path for upload into BitBucket e.g. useful for auto deploy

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
        files = {"plugin": open(plugin_path, "rb")}
        return self.post(url, files=files, headers=self.no_check_headers)

    ################################################################################################
    # Hook scripts (Bitbucket Data Center 8+)
    ################################################################################################
    def _url_hook_scripts(self):
        return self.resource_url("hook-scripts", api_version="latest")

    def create_hook_script(self, content: bytes, name: str, hook_type: str, description: Optional[str] = None):
        """Register a global hook script on Bitbucket Data Center.

        ``hook_type`` must be ``PRE`` or ``POST``. The caller must be a system
        administrator, and Bitbucket Data Center 8.18+ requires hook scripts to
        be explicitly enabled with ``feature.hook.scripts=true``.

        The API expects a multipart form. ``content`` is the executable script
        bytes; no temporary file is created by the client.
        """
        if hook_type not in ("PRE", "POST"):
            raise ValueError("hook_type must be 'PRE' or 'POST'")

        files: Dict[str, Any] = {
            "content": ("hook-script", content, "application/octet-stream"),
            "name": (None, name),
            "type": (None, hook_type),
        }
        if description is not None:
            files["description"] = (None, description)
        return self.post(self._url_hook_scripts(), files=files, headers=self.no_check_headers)

    def configure_project_hook_script(self, project_key: str, script_id: int, trigger_ids: Optional[List[str]] = None):
        """Configure a registered hook script for every repository in a project.

        Requires project administrator permission. ``trigger_ids`` controls the
        hook triggers to which the script is bound.
        """
        url = f"{self._url_project(project_key, api_version='latest')}/hook-scripts/{script_id}"
        return self.put(url, data={"triggerIds": trigger_ids or []})

    def configure_repo_hook_script(
        self, project_key: str, repository_slug: str, script_id: int, trigger_ids: Optional[List[str]] = None
    ):
        """Configure a registered hook script for a repository.

        Requires repository administrator permission. ``trigger_ids`` controls
        the hook triggers to which the script is bound.
        """
        url = f"{self._url_repo(project_key, repository_slug, api_version='latest')}/hook-scripts/{script_id}"
        return self.put(url, data={"triggerIds": trigger_ids or []})

    def get_project_hook_scripts(self, project_key: str, start: int = 0, limit: Optional[int] = None):
        """Yield hook-script configurations for a project."""
        params: Dict[str, int] = {"start": start}
        if limit is not None:
            params["limit"] = limit
        url = f"{self._url_project(project_key, api_version='latest')}/hook-scripts"
        return self._get_paged(url, params=params)

    def get_repo_hook_scripts(
        self, project_key: str, repository_slug: str, start: int = 0, limit: Optional[int] = None
    ):
        """Yield hook-script configurations for a repository."""
        params: Dict[str, int] = {"start": start}
        if limit is not None:
            params["limit"] = limit
        url = f"{self._url_repo(project_key, repository_slug, api_version='latest')}/hook-scripts"
        return self._get_paged(url, params=params)

    def delete_project_hook_script(self, project_key: str, script_id: int):
        """Remove a hook-script configuration from a project."""
        url = f"{self._url_project(project_key, api_version='latest')}/hook-scripts/{script_id}"
        return self.delete(url)

    def delete_repo_hook_script(self, project_key: str, repository_slug: str, script_id: int):
        """Remove a hook-script configuration from a repository."""
        url = f"{self._url_repo(project_key, repository_slug, api_version='latest')}/hook-scripts/{script_id}"
        return self.delete(url)

    def get_hook_script(self, script_id: int):
        """Return the registered global hook script with ``script_id``.

        The result only contains the script metadata; use
        ``get_hook_script_content()`` to fetch the script body.
        """
        return self.get(f"{self._url_hook_scripts()}/{script_id}")

    def get_hook_script_content(self, script_id: int):
        """Return the raw body of the registered global hook script.

        ``not_json_response`` is used because the endpoint returns the
        executable script as plain text rather than a JSON payload.
        """
        return self.get(
            f"{self._url_hook_scripts()}/{script_id}/content",
            not_json_response=True,
        )

    def update_hook_script(
        self, script_id: int, content: bytes, name: str, hook_type: str, description: Optional[str] = None
    ):
        """Update a registered global hook script on Bitbucket Data Center.

        ``hook_type`` must be ``PRE`` or ``POST``. Like ``create_hook_script``,
        the API expects a multipart form; ``content`` is the executable script
        bytes.
        """
        if hook_type not in ("PRE", "POST"):
            raise ValueError("hook_type must be 'PRE' or 'POST'")

        files: Dict[str, Any] = {
            "content": ("hook-script", content, "application/octet-stream"),
            "name": (None, name),
            "type": (None, hook_type),
        }
        if description is not None:
            files["description"] = (None, description)
        return self.put(f"{self._url_hook_scripts()}/{script_id}", files=files, headers=self.no_check_headers)

    def delete_hook_script(self, script_id: int):
        """Delete the registered global hook script with ``script_id``."""
        return self.delete(f"{self._url_hook_scripts()}/{script_id}")

    def get_categories(self, project_key, repository_slug=None):
        """
        Get a list of categories assigned to a project or repository.

        :param project_key: The project key as shown in URL.
        :param repository_slug: The repository as shown in URL (optional).
        :return: If 'repository_slug', returns the list with categories of the repository,
            otherwise, returns the list with the categories of the project 'project_key'
        """
        url = f"project/{project_key}"
        if repository_slug:
            url = f"{url}/repository/{repository_slug}"
        url = self.resource_url(url, api_root="rest/categories", api_version="latest")
        data = self.get(url)
        return data.get("result").get("categories")

    ################################################################################################
    # Functions related to projects
    ################################################################################################

    def _url_projects(self, api_root=None, api_version=None):
        return self.resource_url("projects", api_root, api_version)

    def project_list(self, start=0, limit=None):
        """
        Provide the project list

        :return: A list of projects
        """
        url = self._url_projects()
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        return self._get_paged(url, params=params)

    def create_project(self, key, name, description=""):
        """
        Create project

        :param key: The project key
        :param name: The project name
        :param description: The project description

        :return: The value of the post request.
        """
        url = self._url_projects()
        data = {"key": key, "name": name, "description": description}
        return self.post(url, data=data)

    ################################################################################################
    # Functions related to a specific project
    ################################################################################################

    def _url_project(self, project_key, api_root=None, api_version=None):
        return f"{self._url_projects(api_root, api_version)}/{project_key}"

    def project(self, key):
        """
        Provide project info

        :param key: The project key
        :return:
        """
        url = self._url_project(key)
        return self.get(url) or {}

    def project_exists(self, project_key):
        """
        Check if project with the provided project key exists and available.

        :param project_key: Key of the project where to check for repository.
        :return: False is requested repository doesn't exist in the project or not accessible to the requestor
        """
        exists = False
        try:
            self.project(project_key)
            exists = True
        except HTTPError as e:
            if e.response.status_code == 404:
                pass
            else:
                raise
        return exists

    def update_project(self, key, **params):
        """
        Update project

        :param key: The project key
        :return: The value of the put request.
        """
        url = self._url_project(key)
        return self.put(url, data=params)

    def _url_project_avatar(self, project_key):
        return f"{self._url_project(project_key)}/avatar.png"

    def project_summary(self, key):
        """
        Get a project summary

        :param key: The project key

        :return: Map with the project information
        """
        return {
            "key": key,
            "data": self.project(key),
            "users": self.project_users(key),
            "groups": self.project_groups(key),
            "avatar": self.project_avatar(key),
        }

    def project_avatar(self, key, content_type="image/png"):
        """
        Get project avatar

        :param key: The project key
        :param content_type: The content type to get

        :return: Value of get request
        """
        url = self._url_project_avatar(key)
        headers = dict(self.default_headers)
        headers["Accept"] = content_type
        headers["X-Atlassian-Token"] = "no-check"

        return self.get(url, not_json_response=True, headers=headers)

    def set_project_avatar(self, key, icon, content_type="image/png"):
        """
        Set project avatar

        :param key: The Project key
        :param icon: The icon file
        :param content_type: The content type of icon

        :return: Value of post request
        """
        url = self._url_project_avatar(key)
        headers = {"X-Atlassian-Token": "no-check"}
        files = {"avatar": ("avatar.png", icon, content_type)}
        return self.post(url, files=files, headers=headers)

    def project_keys(self, key, start=0, limit=None, filter_str=None):
        """
        Get SSH access keys added to the project

        :param start:
        :param limit:
        :param key: The project key
        :param filter_str:  OPTIONAL: users filter string
        :return: The list of SSH access keys
        """
        url = f"{self._url_project(key, api_root='rest/keys')}/ssh"
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        if filter_str:
            params["filter"] = filter_str
        return self._get_paged(url, params=params)

    def _url_project_users(self, project_key):
        return f"{self._url_project(project_key)}/permissions/users"

    def project_users(self, key, start=0, limit=None, filter_str=None):
        """
        Get users with permission in project

        :param key: The project key
        :param filter_str:  OPTIONAL: users filter string
        :param start:
        :param limit:
        :return: The list of project users
        """
        url = self._url_project_users(key)
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        if filter_str:
            params["filter"] = filter_str
        return self._get_paged(url, params=params)

    def project_users_with_administrator_permissions(self, key):
        """
        Get project administrators for project

        :param key: The project key
        :return: List of project administrators
        """
        project_administrators = [
            user["user"] for user in self.project_users(key) if user["permission"] == "PROJECT_ADMIN"
        ]
        for group in self.project_groups_with_administrator_permissions(key):
            for user in self.group_members(group):
                project_administrators.append(user)
        return project_administrators

    def project_grant_user_permissions(self, project_key, username, permission):
        """
        Grant the specified project permission to a specific user

        :param project_key: The project key
        :param username: username to be granted
        :param permission: the project permissions available are 'PROJECT_ADMIN', 'PROJECT_WRITE' and 'PROJECT_READ'
        :return:
        """
        url = self._url_project_users(project_key)
        params = {"permission": permission, "name": username}
        return self.put(url, params=params)

    def project_remove_user_permissions(self, project_key, username):
        """
        Revoke all permissions for the specified project for a user.
        The authenticated user must have PROJECT_ADMIN permission for
        the specified project or a higher global permission to call this resource.
        In addition, a user may not revoke their own project permissions if they do not have a higher global permission.

        :param project_key: The project key
        :param username: username to be granted
        :return:
        """
        url = self._url_project_users(project_key)
        params = {"name": username}
        return self.delete(url, params=params)

    def _url_project_groups(self, project_key):
        return f"{self._url_project(project_key)}/permissions/groups"

    def project_groups(self, key, start=0, limit=None, filter_str=None):
        """
        Get Project Groups

        :param limit:
        :param limit:
        :param start:
        :param key: The project key
        :param filter_str: OPTIONAL: group filter string
        :return:
        """
        url = self._url_project_groups(key)
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        if filter_str:
            params["filter"] = filter_str
        return self._get_paged(url, params=params)

    def project_grant_group_permissions(self, project_key, group_name, permission):
        """
        Grant the specified project permission to a specific group

        :param project_key: The project key
        :param group_name: group to be granted
        :param permission: the project permissions available are 'PROJECT_ADMIN', 'PROJECT_WRITE' and 'PROJECT_READ'
        :return:
        """
        url = self._url_project_groups(project_key)
        params = {"permission": permission, "name": group_name}
        return self.put(url, params=params)

    def project_remove_group_permissions(self, project_key, groupname):
        """
        Revoke all permissions for the specified project for a group.
        The authenticated user must have PROJECT_ADMIN permission for the specified project
        or a higher global permission to call this resource.
        In addition, a user may not revoke a group's permissions
        if it will reduce their own permission level.

        :param project_key: The project key
        :param groupname: group to be granted
        :return:
        """
        url = self._url_project_groups(project_key)
        params = {"name": groupname}
        return self.delete(url, params=params)

    def project_default_permissions(self, project_key, permission):
        """
        Check if the specified permission is the default permission for a given project

        :param project_key: The project key
        :param permission: the project permissions available are 'PROJECT_ADMIN', 'PROJECT_WRITE' and 'PROJECT_READ'
        :return:
        """
        url = f"{self._url_project(project_key)}/permissions/{permission}/all"
        return self.get(url)

    def project_grant_default_permissions(self, project_key, permission):
        """
        Grant the specified project permission to all users for a given project

        :param project_key: The project key
        :param permission: the project permissions available are 'PROJECT_ADMIN', 'PROJECT_WRITE' and 'PROJECT_READ'
        :return:
        """
        url = f"{self._url_project(project_key)}/permissions/{permission}/all"
        return self.post(url, params={"allow": True})

    def project_remove_default_permissions(self, project_key, permission):
        """
        Revoke the specified project permission for all users for a given project

        :param project_key: The project key
        :param permission: the project permissions available are 'PROJECT_ADMIN', 'PROJECT_WRITE' and 'PROJECT_READ'
        :return:
        """
        url = f"{self._url_project(project_key)}/permissions/{permission}/all"
        return self.post(url, params={"allow": False})

    def _url_project_repo_hook_settings(self, project_key):
        return f"{self._url_project(project_key)}/settings/hooks"

    def all_project_repo_hook_settings(self, project_key, start=0, limit=None, filter_type=None):
        """
        Get all repository hooks for a given project

        :param project_key: The project key
        :param start:
        :param limit: OPTIONAL: The limit of the number of changes to return, this may be restricted by
                fixed system limits. Default by built-in method: None
        :param filter_type: OPTIONAL: PRE_RECEIVE|POST_RECEIVE if present,
                                    controls how repository hooks should be filtered.
        :return:
        """
        url = self._url_project_repo_hook_settings(project_key)
        params = {}
        if filter_type:
            params["type"] = filter_type
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        return self._get_paged(url, params)

    def get_project_repo_hook_settings(self, project_key, hook_key):
        """
        Get a repository hook from a given project

        :param project_key: The project key
        :param hook_key: The repository hook key
        :return:
        """
        url = f"{self._url_project_repo_hook_settings(project_key)}/{hook_key}"
        return self.get(url)

    def enable_project_repo_hook_settings(self, project_key, hook_key):
        """
        Enable a repository hook for a given project

        :param project_key: The project key
        :param hook_key: The repository hook key
        :return:
        """
        url = f"{self._url_project_repo_hook_settings(project_key)}/{hook_key}/enabled"
        return self.put(url)

    def disable_project_repo_hook_settings(self, project_key, hook_key):
        """
        Disable a repository hook for a given project

        :param project_key: The project key
        :param hook_key: The repository hook key
        :return:
        """
        url = f"{self._url_project_repo_hook_settings(project_key)}/{hook_key}/enabled"
        return self.delete(url)

    def _url_project_conditions(self, project_key):
        return "{}/conditions".format(
            self._url_project(
                project_key,
                api_root="rest/default-reviewers",
                api_version="1.0",
            )
        )

    def get_project_conditions(self, project_key):
        """
        Request type: GET
        Return a page of defaults conditions with reviewers list that have been configured for this project.
        For further information visit:

            https://docs.atlassian.com/bitbucket-server/rest/5.16.0/bitbucket-default-reviewers-rest.html#idm52264904368

        :projectKey: str
        :return:
        """
        url = self._url_project_conditions(project_key)
        return self.get(url) or {}

    def _url_project_condition(self, project_key, id_condition=None):
        url = "{}/condition".format(
            self._url_project(
                project_key,
                api_root="rest/default-reviewers",
                api_version="1.0",
            )
        )
        if id_condition is not None:
            url += f"/{id_condition}"
        return url

    def get_project_condition(self, project_key, id_condition):
        """
        Request type: GET
        Return a specific condition with reviewers list that has been configured for this project.
        For further information visit:

            https://docs.atlassian.com/bitbucket-server/rest/5.16.0/bitbucket-default-reviewers-rest.html#idm52264901504

        :projectKey: str - project key involved
        :idCondition: int - condition id involved
        :return:
        """
        url = self._url_project_condition(project_key, id_condition)
        return self.get(url) or {}

    def create_project_condition(self, project_key, condition):
        """
        Request type: POST
        Create a new condition for this project.
        For further information visit:

            https://docs.atlassian.com/bitbucket-server/rest/5.16.0/bitbucket-default-reviewers-rest.html#idm52264893584

        :projectKey: str- project key involved
        :data: condition: dictionary object
        :example condition:
            ::

                '{"sourceMatcher":
                    {"id":"any",
                    "type":{"id":"ANY_REF"}},
                    "targetMatcher":{"id":"refs/heads/master","type":{"id":"BRANCH"}},
                    "reviewers":[{"id": 12}],"requiredApprovals":"0"
                }'

        :return:
        """
        url = self._url_project_condition(project_key)
        return self.post(url, data=condition) or {}

    def update_project_condition(self, project_key, condition, id_condition):
        """
        Request type: PUT
        Update a new condition for this project.
        For further information visit:

            https://docs.atlassian.com/bitbucket-server/rest/5.16.0/bitbucket-default-reviewers-rest.html#idm52264927632

        :projectKey: str- project key involved
        :idCondition: int - condition id involved
        :data: condition: dictionary object
        :example condition:
            ::

                '{"sourceMatcher":
                    {"id":"any",
                    "type":{"id":"ANY_REF"}},
                    "targetMatcher":{"id":"refs/heads/master","type":{"id":"BRANCH"}},
                    "reviewers":[{"id": 12}],"requiredApprovals":"0"
                }'

        :return:
        """
        url = self._url_project_condition(project_key, id_condition)
        return self.put(url, data=condition) or {}

    def delete_project_condition(self, project_key, id_condition):
        """
        Delete a specific condition for this repository slug inside project.
        For further information visit:

            https://docs.atlassian.com/bitbucket-server/rest/5.16.0/bitbucket-default-reviewers-rest.html#idm52264896304

        Request type: DELETE

        :projectKey: str- project key involved
        :idCondition: int - condition id involved
        :return:
        """
        url = self._url_project_condition(project_key, id_condition)
        return self.delete(url) or {}

    def _url_project_audit_log(self, project_key):
        if self.cloud:
            raise Exception("Not supported in Bitbucket Cloud")

        return f"{self._url_project(project_key, api_root='rest/audit')}/events"

    def get_project_audit_log(self, project_key, start=0, limit=None):
        """
        Get the audit log of the project

        :param start:
        :param limit:
        :param project_key: The project key
        :return: List of events of the audit log
        """
        url = self._url_project_audit_log(project_key)
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        return self._get_paged(url, params=params)

    def _url_repos(self, project_key, api_root=None, api_version=None):
        """Return the repository collection URL for a project or personal owner.

        Bitbucket Server/Data Center addresses personal repositories through a
        user-centric route. Pass the owner's user slug with a leading ``~``
        (for example, ``~alice``) wherever a ``project_key`` is accepted by a
        repository method. Project repositories continue to use the existing
        ``projects/{projectKey}/repos`` route.
        """
        if not self.cloud and str(project_key).startswith("~"):
            return self.resource_url(f"users/{project_key}/repos", api_root, api_version)
        return f"{self._url_project(project_key, api_root, api_version)}/repos"

    def repo_list(self, project_key, start=0, limit=25):
        """
        Get repositories list from project

        :param project_key: The project key
        :param start:
        :param limit:
        :return:
        """
        url = self._url_repos(project_key)
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        return self._get_paged(url, params=params)

    def repo_all_list(self, project_key):
        """
        Get all repositories list from project

        :param project_key:
        :return:
        """
        return self.repo_list(project_key, limit=None)

    def create_repo(self, project_key, repository_slug, forkable=False, is_private=True):
        """Create a new repository.

        Requires an existing project in which this repository will be created. The only parameters which will be used
        are name and scmId.

        The authenticated user must have PROJECT_ADMIN permission for the context project to call this resource.

        :param project_key: The project matching the projectKey supplied in the resource path as shown in URL.
        :type project_key: str
        :param repository_slug: Name of repository to create (i.e. "My repo").
        :param forkable: Set the repository to be forkable or not.
        :type forkable: bool
        :param is_private: Set the repository to be private or not.
        :type is_private: bool
        :return:
            201 - application/json (repository)
            400 - application/json (errors)
            401 - application/json (errors)
            409 - application/json (errors)
        :rtype: requests.Response
        """
        url = self._url_repos(project_key)
        data = {
            "name": repository_slug,
            "scmId": "git",
            "forkable": forkable,
            "is_private": is_private,
        }
        return self.post(url, data=data)

    ################################################################################################
    # Functions related to a specific repository
    ################################################################################################

    def _url_repo(self, project_key, repo, api_root=None, api_version=None):
        return f"{self._url_repos(project_key, api_root, api_version)}/{repo}"

    def reindex_repo(self, project_key, repository_slug):
        """
        Reindex repo

        :param project_key:
        :param repository_slug:
        :return:
        """
        url = "{urlRepo}/sync".format(
            urlRepo=self._url_repo(
                project_key,
                repository_slug,
                api_root="rest/indexing",
                api_version="1.0",
            )
        )
        return self.post(url)

    def _url_repo_watch(self, project_key, repository_slug):
        return f"{self._url_repo(project_key, repository_slug)}/watch"

    def watch_repo(self, project_key, repository_slug):
        """
        Make the authenticated user watch the repository.
        The authenticated user must have REPO_READ permission for the repository to call this resource.

        :param project_key:
        :param repository_slug:
        :return:
        """
        return self.post(self._url_repo_watch(project_key, repository_slug))

    def unwatch_repo(self, project_key, repository_slug):
        """
        Make the authenticated user stop watching the repository.
        The authenticated user must have REPO_READ permission for the repository to call this resource.

        :param project_key:
        :param repository_slug:
        :return:
        """
        return self.delete(self._url_repo_watch(project_key, repository_slug))

    def reindex_repo_dev_panel(self, project_key, repository_slug):
        """
        Reindex all the Jira issues related to this repository_slug, including branches and pull requests.
        This automatically happens as part of an upgrade, and calling this manually should only be required
        if something unforeseen happens and the index becomes out of sync.
        The authenticated user must have REPO_ADMIN permission for the specified repository to call this resource.

        :param project_key:
        :param repository_slug:
        :return:
        """
        url = f"{self._url_repo(project_key, repository_slug, api_root='rest/jira-dev')}/reindex"
        return self.post(url)

    def get_repo(self, project_key, repository_slug):
        """
        Get a specific repository from a project. This operates based on slug not name which may
        be confusing to some users.

        :param project_key: Key of the project you wish to look in.
        :param repository_slug: url-compatible repository identifier
        :return: Dictionary of request response
        """
        url = self._url_repo(project_key, repository_slug)
        return self.get(url)

    def get_repo_readme(self, project_key, repository_slug, at=None, markup_format=None):
        """
        Retrieve the README content for a repository.

        :param project_key: Key of the project
        :param repository_slug: url-compatible repository identifier
        :param at: OPTIONAL: ref (branch/tag) to read the README from
        :param markup_format: OPTIONAL: markup render format (e.g. ``markdown``)
        """
        url = f"{self._url_repo(project_key, repository_slug)}/readme"
        params = {k: v for k, v in {"at": at, "markupFormat": markup_format}.items() if v is not None}
        return self.get(url, params=params or None)

    def get_repo_related(self, project_key, repository_slug):
        """
        Retrieve repositories related to the given repository.

        :param project_key: Key of the project
        :param repository_slug: url-compatible repository identifier
        """
        url = f"{self._url_repo(project_key, repository_slug)}/related"
        return self.get(url)

    def get_repo_forks(self, project_key, repository_slug, start=0, limit=25):
        """
        Retrieve forks of the given repository.

        :param project_key: Key of the project
        :param repository_slug: url-compatible repository identifier
        """
        url = f"{self._url_repo(project_key, repository_slug)}/forks"
        params = {"start": start, "limit": limit}
        return self.get(url, params=params)

    def get_repo_license(self, project_key, repository_slug, at=None):
        """
        Retrieve the LICENSE content of a repository.

        :param project_key: Key of the project
        :param repository_slug: url-compatible repository identifier
        :param at: OPTIONAL: ref to read the LICENSE from
        """
        url = f"{self._url_repo(project_key, repository_slug)}/license"
        params = {"at": at} if at else None
        return self.get(url, params=params)

    def get_repo_contributing(self, project_key, repository_slug, at=None):
        """
        Retrieve the CONTRIBUTING content of a repository.

        :param project_key: Key of the project
        :param repository_slug: url-compatible repository identifier
        :param at: OPTIONAL: ref to read the file from
        """
        url = f"{self._url_repo(project_key, repository_slug)}/contributing"
        params = {"at": at} if at else None
        return self.get(url, params=params)

    def get_repo_participants(self, project_key, repository_slug, start=0, limit=25):
        """
        Retrieve the participants (users with activity) of a repository.

        :param project_key: Key of the project
        :param repository_slug: url-compatible repository identifier
        """
        url = f"{self._url_repo(project_key, repository_slug)}/participants"
        params = {"start": start, "limit": limit}
        return self.get(url, params=params)

    def repo_exists(self, project_key, repository_slug):
        """
        Check if given combination of project and repository exists and available.

        :param project_key: Key of the project where to check for repository.
        :param repository_slug: url-compatible repository identifier to look for.
        :return: False is requested repository doesn't exist in the project or not accessible to the requestor
        """
        exists = False
        try:
            self.get_repo(project_key, repository_slug)
            exists = True
        except HTTPError as e:
            if e.response.status_code == 404:
                pass
            else:
                raise
        return exists

    def branch_exists(self, project_key, repository_slug, branch):
        """
        Check if the given branch exists in the repository.

        On Bitbucket Server this queries the paged branch list with a
        ``filterText`` prefix match, because the 1.0 API has no single-branch
        endpoint. On Bitbucket Cloud this fetches the single branch resource.

        :param project_key: Key of the project the repository belongs to.
        :param repository_slug: url-compatible repository identifier to look for.
        :param branch: name of the branch to look for.
        :return: False if the branch does not exist or is not accessible to the requestor
        """
        if self.cloud:
            return self._cloud_branch_exists(project_key, repository_slug, branch)
        # The 1.0 API has no single-branch endpoint, so filter the paged list
        # and rely on boostMatches to put the exact match first.
        for b in self.get_branches(
            project_key,
            repository_slug,
            filter=branch,
            limit=1,
            details=False,
            order_by=None,
            boost_matches=True,
        ):
            return b.get("displayId") == branch
        return False

    def _cloud_branch_exists(self, workspace, repository_slug, branch):
        url = self.resource_url(
            f"repositories/{workspace}/{repository_slug}/refs/branches/{quote(str(branch), safe='')}"
        )
        exists = False
        try:
            self.get(url)
            exists = True
        except HTTPError as e:
            if e.response.status_code == 404:
                pass
            else:
                raise
        return exists

    def update_repo(self, project_key, repository_slug, **params):
        """
        Update a repository in a project. This operates based on slug not name which may
        be confusing to some users.

        :param project_key: Key of the project you wish to look in.
        :param repository_slug: url-compatible repository identifier
        :return: The value of the put request.
        """
        url = self._url_repo(project_key, repository_slug)
        return self.put(url, data=params)

    def get_repo_forkable(self, project_key, repository_slug):
        """Return whether a Bitbucket Server/Data Center repository is forkable.

        :param project_key: Project key, or a ``~user`` personal repository owner.
        :param repository_slug: URL-compatible repository identifier.
        :return: The repository's ``forkable`` flag, or ``None`` when omitted
            by an older Bitbucket version.
        """
        return (self.get_repo(project_key, repository_slug) or {}).get("forkable")

    def set_repo_forkable(self, project_key, repository_slug, forkable):
        """Enable or disable forking for a Server/Data Center repository.

        The caller requires repository administration permission. This uses the
        repository ``PUT`` endpoint and preserves the behavior of
        :meth:`update_repo` for all other repository fields.

        :param project_key: Project key, or a ``~user`` personal repository owner.
        :param repository_slug: URL-compatible repository identifier.
        :param forkable: ``True`` to allow forks or ``False`` to prohibit them.
        :return: Updated repository representation.
        """
        if not isinstance(forkable, bool):
            raise TypeError("forkable must be a boolean")
        return self.update_repo(project_key, repository_slug, forkable=forkable)

    def enable_repo_forking(self, project_key, repository_slug):
        """Enable forking for a Server/Data Center repository."""
        return self.set_repo_forkable(project_key, repository_slug, True)

    def disable_repo_forking(self, project_key, repository_slug):
        """Disable forking for a Server/Data Center repository."""
        return self.set_repo_forkable(project_key, repository_slug, False)

    def delete_repo(self, project_key, repository_slug):
        """
        Delete a specific repository from a project. This operates based on slug not name which may
        be confusing to some users.

        :param project_key: Key of the project you wish to look in.
        :param repository_slug: url-compatible repository identifier
        :return: Dictionary of request response
        """
        url = self._url_repo(project_key, repository_slug)
        return self.delete(url)

    def fork_repository(self, project_key, repository_slug, new_repository_slug):
        """
        Forks a repository within the same project.
        On Bitbucket Cloud (``cloud=True``) ``project_key`` is the workspace and the fork is
        created in that workspace.

        :param project_key:
        :param repository_slug:
        :param new_repository_slug:
        :return:
        """
        if self.cloud:
            return self._fork_cloud_repository(project_key, repository_slug, new_repository_slug)
        url = self._url_repo(project_key, repository_slug)
        body = {}
        if new_repository_slug is not None:
            body["name"] = new_repository_slug
            body["project"] = {"key": project_key}
        return self.post(url, data=body)

    def fork_repository_new_project(
        self,
        project_key,
        repository_slug,
        new_project_key,
        new_repository_slug,
    ):
        """
        Forks a repository to a separate project.
        On Bitbucket Cloud (``cloud=True``) ``project_key`` is the workspace and ``new_project_key``
        is the key of a project in that workspace.

        :param project_key: Origin Project Key
        :param repository_slug: Origin repository slug
        :param new_project_key: Project Key of target project
        :param new_repository_slug: Target Repository slug
        :return:
        """
        if self.cloud:
            return self._fork_cloud_repository(project_key, repository_slug, new_repository_slug, new_project_key)
        url = self._url_repo(project_key, repository_slug)
        body = {}
        if new_repository_slug is not None and new_project_key is not None:
            body["name"] = new_repository_slug
            body["project"] = {"key": new_project_key}
        return self.post(url, data=body)

    def _fork_cloud_repository(self, workspace, repository_slug, new_repository_slug, new_project_key=None):
        url = self.resource_url(f"repositories/{workspace}/{repository_slug}/forks")
        body = {}
        if new_repository_slug is not None:
            body["name"] = new_repository_slug
        if new_project_key is not None:
            body["project"] = {"key": new_project_key}
        return self.post(url, data=body)

    def repo_keys(self, project_key, repo_key, start=0, limit=None, filter_str=None):
        """
        Get SSH access keys added to the repository

        :param start:
        :param limit:
        :param project_key: The project key
        :param repo_key: The repository key
        :param filter_str:  OPTIONAL: users filter string
        :return:
        """
        url = f"{self._url_repo(project_key, repo_key, api_root='rest/keys')}/ssh"
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        if filter_str:
            params["filter"] = filter_str
        return self._get_paged(url, params=params)

    def _url_repo_users(self, project_key, repo):
        return f"{self._url_repo(project_key, repo)}/permissions/users"

    def repo_users(self, project_key, repo_key, start=0, limit=None, filter_str=None):
        """
        Get users with permission in repository

        :param start:
        :param limit:
        :param project_key: The project key
        :param repo_key: The repository key
        :param filter_str:  OPTIONAL: Users filter string
        :return:
        """
        url = self._url_repo_users(project_key, repo_key)
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        if filter_str:
            params["filter"] = filter_str
        return self._get_paged(url, params=params)

    def repo_grant_user_permissions(self, project_key, repo_key, username, permission):
        """
        Grant the specified repository permission to a specific user

        :param project_key: The project key (or workspace slug on Bitbucket Cloud)
        :param repo_key: The repository key (slug)
        :param username: On Bitbucket Server the username, on Bitbucket Cloud the
                         account UUID (``{account UUID}``) or Atlassian Account ID
        :param permission: On Bitbucket Server 'REPO_ADMIN', 'REPO_WRITE' or 'REPO_READ',
                           on Bitbucket Cloud 'admin', 'write' or 'read'
        :return:
        """
        if self.cloud:
            url = self.resource_url(
                f"repositories/{project_key}/{repo_key}/permissions-config/users/{quote(str(username), safe=':')}",
                api_root="",
            )
            return self.put(url, data={"permission": permission})
        url = self._url_repo_users(project_key, repo_key)
        params = {"permission": permission, "name": username}
        return self.put(url, params=params)

    def repo_remove_user_permissions(self, project_key, repo_key, username):
        """
        Revoke all permissions for the specified repository for a user.
        The authenticated user must have REPO_ADMIN permission for the specified repository
        or a higher project or global permission to call this resource.
        In addition, a user may not revoke their own repository permissions
        if they do not have a higher project or global permission.

        :param project_key: The project key (or workspace slug on Bitbucket Cloud)
        :param repo_key: The repository key (slug)
        :param username: On Bitbucket Server the username, on Bitbucket Cloud the
                         account UUID (``{account UUID}``) or Atlassian Account ID
        :return:
        """
        if self.cloud:
            url = self.resource_url(
                f"repositories/{project_key}/{repo_key}/permissions-config/users/{quote(str(username), safe=':')}",
                api_root="",
            )
            return self.delete(url)
        url = self._url_repo_users(project_key, repo_key)
        params = {"name": username}
        return self.delete(url, params=params)

    def _url_repo_groups(self, project_key, repo):
        return f"{self._url_repo(project_key, repo)}/permissions/groups"

    def repo_groups(self, project_key, repo_key, start=0, limit=None, filter_str=None):
        """
        Get repository Groups

        :param start:
        :param limit:
        :param project_key: The project key
        :param repo_key: The repository key
        :param filter_str: OPTIONAL: group filter string
        :return:
        """
        url = self._url_repo_groups(project_key, repo_key)
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        if filter_str:
            params["filter"] = filter_str
        return self._get_paged(url, params=params)

    def project_groups_with_administrator_permissions(self, key):
        """
        Get groups with admin permissions

        :param key:
        :return:
        """
        return [group["group"]["name"] for group in self.project_groups(key) if group["permission"] == "PROJECT_ADMIN"]

    def repo_users_with_administrator_permissions(self, project_key, repo_key):
        """
        Get repository administrators for repository

        :param project_key: The project key
        :param repo_key: The repository key
        :return: List of repo administrators
        """
        repo_administrators = []
        for user in self.repo_users(project_key, repo_key):
            if user["permission"] == "REPO_ADMIN":
                repo_administrators.append(user["user"])
        for group in self.repo_groups_with_administrator_permissions(project_key, repo_key):
            for user in self.group_members(group):
                repo_administrators.append(user)
        for user in self.project_users_with_administrator_permissions(project_key):
            repo_administrators.append(user)
        # We convert to a set to ensure uniqueness then back to a list for later useability
        return list({user["id"]: user for user in repo_administrators}.values())

    def repo_groups_with_administrator_permissions(self, project_key, repo_key):
        """
        Get groups with admin permissions

        :param project_key:
        :param repo_key:
        :return:
        """
        repo_group_administrators = []
        for group in self.repo_groups(project_key, repo_key):
            if group["permission"] == "REPO_ADMIN":
                repo_group_administrators.append(group["group"]["name"])
        for group in self.project_groups_with_administrator_permissions(project_key):
            repo_group_administrators.append(group)
        # We convert to a set to ensure uniqueness, then back to a list for later useability
        return list(set(repo_group_administrators))

    def repo_grant_group_permissions(self, project_key, repo_key, groupname, permission):
        """
        Grant the specified repository permission to a specific group
        Promote or demote a group's permission level for the specified repository. Available repository permissions are:

            REPO_READ
            REPO_WRITE
            REPO_ADMIN

        See the Bitbucket Server documentation for a detailed explanation of what each permission entails.
        The authenticated user must have REPO_ADMIN permission for the specified repository or a higher project
        or global permission to call this resource.
        In addition, a user may not demote a group's permission level
        if their own permission level would be reduced as a result.

        :param project_key: The project key (or workspace slug on Bitbucket Cloud)
        :param repo_key: The repository key (slug)
        :param groupname: group to be granted (group slug on Bitbucket Cloud)
        :param permission: On Bitbucket Server 'REPO_ADMIN', 'REPO_WRITE' or 'REPO_READ',
                           on Bitbucket Cloud 'admin', 'write' or 'read'
        :return:
        """
        if self.cloud:
            url = self.resource_url(
                f"repositories/{project_key}/{repo_key}/permissions-config/groups/{quote(str(groupname), safe='')}",
                api_root="",
            )
            return self.put(url, data={"permission": permission})
        url = self._url_repo_groups(project_key, repo_key)
        params = {"permission": permission, "name": groupname}
        return self.put(url, params=params)

    def repo_remove_group_permissions(self, project_key, repo_key, groupname, permission):
        """
        Revoke all permissions for the specified repository for a group.
        The authenticated user must have REPO_ADMIN permission for the specified repository
        or a higher project or global permission to call this resource.
        In addition, a user may not revoke a group's permissions if it will reduce their own permission level.

        :param project_key: The project key (or workspace slug on Bitbucket Cloud)
        :param repo_key: The repository key (slug)
        :param groupname: group to be granted (group slug on Bitbucket Cloud)
        :param permission: the repository permissions available are 'REPO_ADMIN', 'REPO_WRITE' and 'REPO_READ'
        :return:
        """
        if self.cloud:
            url = self.resource_url(
                f"repositories/{project_key}/{repo_key}/permissions-config/groups/{quote(str(groupname), safe='')}",
                api_root="",
            )
            return self.delete(url)
        url = self._url_repo_groups(project_key, repo_key)
        params = {"name": groupname}
        if permission:
            params["permission"] = permission
        return self.delete(url, params=params)

    def _url_repo_labels(self, project_key, repository_slug):
        if self.cloud:
            raise Exception("Not supported in Bitbucket Cloud")

        return f"{self._url_repo(project_key, repository_slug)}/labels"

    def get_repo_labels(self, project_key, repository_slug):
        """
        Get labels for a specific repository from a project. This operates based on slug not name which may
        be confusing to some users. (BitBucket Server only)

        :param project_key: Key of the project you wish to look in.
        :param repository_slug: url-compatible repository identifier
        :return: Dictionary of request response
        """
        url = self._url_repo_labels(project_key, repository_slug)
        return self.get(url)

    def set_repo_label(self, project_key, repository_slug, label_name):
        """
        Sets a label on a repository. (BitBucket Server only)
        The authenticated user must have REPO_ADMIN permission for the specified repository to call this resource.

        :param project_key: Key of the project you wish to look in.
        :param repository_slug: url-compatible repository identifier
        :param label_name: label name to apply
        :return:
        """
        url = self._url_repo_labels(project_key, repository_slug)
        data = {"name": label_name}
        return self.post(url, data=data)

    def _url_repo_audit_log(self, project_key, repository_slug):
        if self.cloud:
            raise Exception("Not supported in Bitbucket Cloud")

        return f"{self._url_repo(project_key, repository_slug, api_root='rest/audit')}/events"

    def get_repo_audit_log(self, project_key, repository_slug, start=0, limit=None):
        """
        Get the audit log of the repository

        :param start:
        :param limit:
        :param project_key: Key of the project you wish to look in.
        :param repository_slug: url-compatible repository identifier
        :return: List of events of the audit log
        """
        url = self._url_repo_audit_log(project_key, repository_slug)
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        return self._get_paged(url, params=params)

    def _url_repo_branches(self, project_key, repository_slug, api_root=None):
        return f"{self._url_repo(project_key, repository_slug, api_root=api_root)}/branches"

    def get_branches(
        self,
        project_key,
        repository_slug,
        base=None,
        filter=None,
        start=0,
        limit=None,
        details=True,
        order_by="MODIFICATION",
        boost_matches=False,
    ):
        """
        Retrieve the branches matching the supplied filterText param.
        The authenticated user must have REPO_READ permission for the specified repository to call this resource.

        On Bitbucket Cloud (``cloud=True``) ``project_key`` is the workspace and the branches come from
        ``repositories/{workspace}/{repo_slug}/refs/branches`` in the Cloud format (``name``, ``target``, ...).
        There ``filter`` matches branch names containing the text, ``limit`` is the page size, and
        ``start``, ``details`` and ``boost_matches`` do not apply; ``base`` is not supported.

        :param start:
        :param project_key:
        :param repository_slug:
        :param base: base branch/tag to compare each branch to (for the metadata providers that uses that information)
        :param filter:
        :param limit: OPTIONAL: The limit of the number of branches to return, this may be restricted by
                    fixed system limits. Default by built-in method: None
        :param details: whether to retrieve plugin-provided metadata about each branch
        :param order_by: OPTIONAL: ordering of refs either ALPHABETICAL (by name) or MODIFICATION (last updated)
        :param boost_matches: Controls whether exact and prefix matches will be boosted to the top
        :return:
        """
        if self.cloud:
            return self._get_cloud_branches(project_key, repository_slug, base, filter, limit, order_by)
        url = self._url_repo_branches(project_key, repository_slug)
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        if filter:
            params["filterText"] = filter
        if base:
            params["base"] = base
        if order_by:
            params["orderBy"] = order_by
        params["details"] = details
        params["boostMatches"] = boost_matches
        return self._get_paged(url, params=params)

    def _get_cloud_branches(self, workspace, repository_slug, base, filter, limit, order_by):
        if base:
            raise ValueError("base is not supported in Bitbucket Cloud")
        params = {}
        if filter:
            params["q"] = 'name ~ "{}"'.format(filter.replace("\\", "\\\\").replace('"', '\\"'))
        if order_by:
            params["sort"] = {"MODIFICATION": "-target.date", "ALPHABETICAL": "name"}.get(order_by.upper(), order_by)
        if limit:
            # Bitbucket Cloud rejects page sizes above 100.
            params["pagelen"] = min(limit, 100)
        url = self.resource_url(f"repositories/{workspace}/{repository_slug}/refs/branches")
        return self._get_paged(url, params=params)

    def _url_repo_default_branche(self, project_key, repository_slug):
        return f"{self._url_repo_branches(project_key, repository_slug)}/default"

    def get_default_branch(self, project_key, repository_slug):
        """
        Get the default branch of the repository.
        The authenticated user must have REPO_READ permission for the specified repository to call this resource.

        :param project_key: The project key
        :param repository_slug: The repository key
        :return:
        """
        url = self._url_repo_default_branche(project_key, repository_slug)
        return self.get(url)

    def get_build_capabilities(self, **kwargs):
        """
        Retrieve the capabilities of the build integration (keys used by build status objects).
        """
        url = self.resource_url("build/capabilities")
        return self.get(url, **kwargs)

    def get_deployment_capabilities(self, **kwargs):
        """
        Retrieve the capabilities of the deployment integration (keys used by deployment objects).
        """
        url = self.resource_url("deployment/capabilities")
        return self.get(url, **kwargs)

    def get_labels(self, start=0, limit=25, **kwargs):
        """
        Retrieve a page of labels defined for the instance.

        :param start: OPTIONAL: pagination start
        :param limit: OPTIONAL: pagination limit
        """
        url = self.resource_url("labels")
        params = {k: v for k, v in {"start": start, "limit": limit}.items() if v is not None}
        return self.get(url, params=params, **kwargs)

    def get_label(self, label_name, start=0, limit=25, **kwargs):
        """
        Retrieve a single label by name.

        :param label_name: the label name
        """
        url = self.resource_url("labels/{label_name}".format(label_name=label_name))
        params = {k: v for k, v in {"start": start, "limit": limit}.items() if v is not None}
        return self.get(url, params=params, **kwargs)

    def get_label_usage(self, label_name, start=0, limit=25, **kwargs):
        """
        Retrieve the repositories and pull requests labeled with the given label.

        :param label_name: the label name
        """
        url = self.resource_url("labels/{label_name}/labeled".format(label_name=label_name))
        params = {k: v for k, v in {"start": start, "limit": limit}.items() if v is not None}
        return self.get(url, params=params, **kwargs)

    def get_recent_repositories(self, start=0, limit=25, **kwargs):
        """
        Retrieve the most recently viewed repositories of the current user.
        """
        url = self.resource_url("profile/recent/repos")
        params = {k: v for k, v in {"start": start, "limit": limit}.items() if v is not None}
        return self.get(url, params=params, **kwargs)

    def get_application_properties(self, **kwargs):
        """
        Retrieve the application properties (version, build number) of the instance.
        """
        url = self.resource_url("application-properties")
        return self.get(url, **kwargs)

    def set_default_branch(self, project_key, repository_slug, ref_branch_name):
        """
        Update the default branch of a repository.
        The authenticated user must have REPO_ADMIN permission for the specified repository to call this resource.

        :param project_key: The project key
        :param repository_slug: The repository key (slug)
        :param ref_branch_name: ref name like refs/heads/master
        :return:
        """
        url = self._url_repo_default_branche(project_key, repository_slug)
        data = {"id": ref_branch_name}
        return self.put(url, data=data)

    def create_branch(self, project_key, repository_slug, name, start_point, message=""):
        """Creates a branch using the information provided in the request.

        The authenticated user must have REPO_WRITE permission for the context repository to call this resource.

        On Bitbucket Cloud (``cloud=True``) ``project_key`` is the workspace, ``start_point`` must be
        a commit hash (preferably the full hash) and ``message`` is not supported.

        :param project_key: The project matching the projectKey supplied in the resource path as shown in URL.
        :type project_key: str
        :param repository_slug: Name of repository where branch is created (i.e. "my_repo").
        :param name: Name of branch to create (i.e. "my_branch").
        :type name: str
        :param start_point: Name of branch to branch from (commit hash on Bitbucket Cloud).
        :type start_point: str
        :param message: Branch message (Server/Data Center only).
        :type message: str
        :return:
            200 - application/json (repository)
            401 - application/json (errors)
            404 - application/json (errors)
        :rtype: requests.Response
        """
        if self.cloud:
            url = self.resource_url(f"repositories/{project_key}/{repository_slug}/refs/branches")
            return self.post(url, data={"name": name, "target": {"hash": start_point}})
        url = self._url_repo_branches(project_key, repository_slug)
        data = {"name": name, "startPoint": start_point, "message": message}
        return self.post(url, data=data)

    def delete_branch(self, project_key, repository_slug, name, end_point=None):
        """
        Delete branch from related repo

        :param self:
        :param project_key:
        :param repository_slug:
        :param name:
        :param end_point:
        :return:
        """
        url = self._url_repo_branches(project_key, repository_slug, api_root="rest/branch-utils")
        data = {"name": str(name)}
        if end_point:
            data["endPoint"] = end_point
        return self.delete(url, data=data)

    def _url_repo_tags(self, project_key, repository_slug, api_root=None):
        if self.cloud:
            return f"{self._url_repo(project_key, repository_slug, api_root=api_root)}/refs/tags"
        else:
            return f"{self._url_repo(project_key, repository_slug, api_root=api_root)}/tags"

    def get_tags(
        self,
        project_key,
        repository_slug,
        filter="",
        limit=1000,
        order_by=None,
        start=0,
    ):
        """
        Retrieve the tags matching the supplied filterText param.
        The authenticated user must have REPO_READ permission for the context repository to call this resource.

        :param project_key:
        :param repository_slug:
        :param filter:
        :param start:
        :param limit: OPTIONAL: The limit of the number of tags to return, this may be restricted by
                fixed system limits. Default by built-in method: 1000
        :param order_by: OPTIONAL: ordering of refs either ALPHABETICAL (by name) or MODIFICATION (last updated)
        :return:
        """
        url = self._url_repo_tags(project_key, repository_slug)
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        if filter:
            params["filterText"] = filter
        if order_by:
            params["orderBy"] = order_by
        return self._get_paged(url, params=params)

    def get_project_tags(self, project_key, repository_slug, tag_name=None):
        """
        Retrieve a tag in the specified repository.
        The authenticated user must have REPO_READ permission for the context repository to call this resource.
        Search uri is api/1.0/projects/{projectKey}/repos/{repositorySlug}/tags/{name:.*}

        :param project_key:
        :param repository_slug:
        :param tag_name: OPTIONAL:
        :return:
        """
        url = self._url_repo_tags(project_key, repository_slug)
        if tag_name is not None:
            return self.get(f"{url}/{tag_name}")

        return self._get_paged(url)

    def set_tag(
        self,
        project_key,
        repository_slug,
        tag_name,
        commit_revision,
        description=None,
    ):
        """
        Creates a tag using the information provided in the {@link RestCreateTagRequest request}
        The authenticated user must have REPO_WRITE permission for the context repository to call this resource.

        :param project_key:
        :param repository_slug:
        :param tag_name:
        :param commit_revision: commit hash
        :param description: OPTIONAL:
        :return:
        """
        url = self._url_repo_tags(project_key, repository_slug)
        body = {
            "name": tag_name,
            "startPoint": commit_revision,
        }
        if description is not None:
            body["message"] = description

        return self.post(url, data=body)

    def delete_tag(self, project_key, repository_slug, tag_name):
        """
        Creates a tag using the information provided in the {@link RestCreateTagRequest request}
        The authenticated user must have REPO_WRITE permission for the context repository to call this resource.

        :param project_key:
        :param repository_slug:
        :param tag_name:
        :return:
        """
        url = f"{self._url_repo_tags(project_key, repository_slug, api_root='rest/git')}/{tag_name}"
        return self.delete(url)

    def _url_repo_hook_settings(self, project_key, repository_slug):
        return f"{self._url_repo(project_key, repository_slug)}/settings/hooks"

    def all_repo_hook_settings(
        self,
        project_key,
        repository_slug,
        start=0,
        limit=None,
        filter_type=None,
    ):
        """
        Get all repository hooks for a given repo

        :param project_key: The project key
        :param repository_slug: The repository key
        :param start:
        :param limit: OPTIONAL: The limit of the number of changes to return, this may be restricted by
                fixed system limits. Default by built-in method: None
        :param filter_type: OPTIONAL: PRE_RECEIVE|POST_RECEIVE if present,
                                    controls how repository hooks should be filtered.
        :return:
        """
        url = self._url_repo_hook_settings(project_key, repository_slug)
        params = {}
        if filter_type:
            params["type"] = filter_type
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        return self._get_paged(url, params)

    def get_repo_hook_settings(self, project_key, repository_slug, hook_key):
        """
        Get a repository hook from a given repo

        :param project_key: The project key
        :param repository_slug: The repository key
        :param hook_key: The repository hook key
        :return:
        """
        url = f"{self._url_repo_hook_settings(project_key, repository_slug)}/{hook_key}"
        return self.get(url)

    def enable_repo_hook_settings(self, project_key, repository_slug, hook_key):
        """
        Enable a repository hook for a given repo

        :param project_key: The project key
        :param repository_slug: The repository key
        :param hook_key: The repository hook key
        :return:
        """
        url = f"{self._url_repo_hook_settings(project_key, repository_slug)}/{hook_key}/enabled"
        return self.put(url)

    def disable_repo_hook_settings(self, project_key, repository_slug, hook_key):
        """
        Disable a repository hook for a given repo

        :param project_key: The project key
        :param repository_slug: The repository key
        :param hook_key: The repository hook key
        :return:
        """
        url = f"{self._url_repo_hook_settings(project_key, repository_slug)}/{hook_key}/enabled"
        return self.delete(url)

    def _url_webhooks(self, project_key, repository_slug):
        if repository_slug is None:
            return f"{self._url_project(project_key)}/webhooks"
        return f"{self._url_repo(project_key, repository_slug)}/webhooks"

    def get_webhooks(
        self,
        project_key,
        repository_slug=None,
        event=None,
        statistics=False,
    ):
        """
        Get webhooks. Project-level webhooks are returned when repository_slug is None
        (Bitbucket Data Center 8.8+).

        :param project_key:
        :param repository_slug: OPTIONAL: None addresses the project-level webhooks
        :param event: OPTIONAL: defaults to None
        :param statistics: OPTIONAL: defaults to False
        :return:
        """
        url = self._url_webhooks(project_key, repository_slug)
        params = {}
        if event:
            params["event"] = event
        if statistics:
            params["statistics"] = statistics
        return self._get_paged(url, params=params)

    def create_webhook(
        self,
        project_key,
        repository_slug,
        name,
        events,
        webhook_url,
        active,
        secret=None,
    ):
        """Creates a webhook using the information provided in the request.
        A project-level webhook is created when repository_slug is None (Bitbucket Data Center 8.8+).

        The authenticated user must have REPO_ADMIN permission for the context repository, or PROJECT_ADMIN for the project, to call this resource.

        :param project_key: The project matching the projectKey supplied in the resource path as shown in URL.
        :param repository_slug: OPTIONAL: None creates a project-level webhook
        :param name: Name of webhook to create.
        :param events: List of event. (i.e. ["repo:refs_changed", "pr:merged", "pr:opened"])
        :param webhook_url:
        :param active:
        :param secret: The string is used to verify data integrity between Bitbucket and your endpoint.
        :return:
        """
        url = self._url_webhooks(project_key, repository_slug)
        body = {
            "name": name,
            "events": events,
            "url": webhook_url,
            "active": active,
        }
        if secret:
            body["configuration"] = {"secret": secret}
        return self.post(url, data=body)

    def _url_webhook(self, project_key, repository_slug, webhook_id):
        return f"{self._url_webhooks(project_key, repository_slug)}/{webhook_id}"

    def get_webhook(self, project_key, repository_slug, webhook_id):
        """
        Retrieve a webhook. Pass None as repository_slug to address a project-level webhook
        (Bitbucket Data Center 8.8+).

        :param project_key:
        :param repository_slug: OPTIONAL: None addresses the project-level webhooks
        :param webhook_id: the ID of the webhook
        :return:
        """
        url = self._url_webhook(project_key, repository_slug, webhook_id)
        return self.get(url)

    def update_webhook(self, project_key, repository_slug, webhook_id, **params):
        """
        Update a webhook. Pass None as repository_slug to address a project-level webhook
        (Bitbucket Data Center 8.8+).

        :param project_key:
        :param repository_slug: OPTIONAL: None addresses the project-level webhooks
        :param webhook_id: the ID of the webhook
        :return:
        """
        url = self._url_webhook(project_key, repository_slug, webhook_id)
        return self.put(url, data=params)

    def delete_webhook(self, project_key, repository_slug, webhook_id):
        """
        Delete a webhook. Pass None as repository_slug to address a project-level webhook
        (Bitbucket Data Center 8.8+).

        :param project_key:
        :param repository_slug: OPTIONAL: None addresses the project-level webhooks
        :param webhook_id: the ID of the webhook
        :return:
        """
        url = self._url_webhook(project_key, repository_slug, webhook_id)
        return self.delete(url)

    def _url_pull_request_settings(self, project_key, repository_slug):
        return f"{self._url_repo(project_key, repository_slug)}/settings/pull-requests"

    def get_pull_request_settings(self, project_key, repository_slug):
        """
        Get pull request settings.

        :param project_key:
        :param repository_slug:
        :return:
        """
        url = self._url_pull_request_settings(project_key, repository_slug)
        return self.get(url)

    def set_pull_request_settings(self, project_key, repository_slug, data):
        """
        Set pull request settings.

        :param project_key:
        :param repository_slug:
        :param data: json body
        :return:
        """
        url = self._url_pull_request_settings(project_key, repository_slug)
        return self.post(url, data=data)

    def _url_pull_requests(self, project_key, repository_slug):
        if self.cloud:
            return self.resource_url(f"repositories/{project_key}/{repository_slug}/pullrequests")
        else:
            return f"{self._url_repo(project_key, repository_slug)}/pull-requests"

    def get_pull_requests(
        self, project_key, repository_slug, state="OPEN", order="newest", limit=100, start=0, at=None, filter_text=None
    ):
        """
        Get pull requests

        :param project_key:
        :param repository_slug:
        :param state:
        :param order: OPTIONAL: defaults to NEWEST the order to return pull requests in, either OLDEST
                                (as in: "oldest first") or NEWEST.
        :param limit:
        :param start:
        :param at:
        :param filter_text: (optional) If specified, only pull requests where the title or description
                            contains the supplied string will be returned.
        :return:
        """
        url = self._url_pull_requests(project_key, repository_slug)
        params = {}
        if state:
            params["state"] = state
        if limit:
            params["limit"] = limit
        if start:
            params["start"] = start
        if order:
            params["order"] = order
        if at:
            params["at"] = at
        if filter_text:
            params["filterText"] = filter_text
        return self._get_paged(url, params=params)

    def get_required_reviewers_for_pull_request(
        self, source_project, source_repo, dest_project, dest_repo, source_branch, dest_branch
    ):
        """
        Get required reviewers for PR creation

        :param source_project: the project that the PR source is from
        :param source_repo: the repository that the PR source is from
        :param source_branch: the branch name of the PR
        :param dest_project: the project that the PR destination is from
        :param dest_repo: the repository that the PR destination is from
        :param dest_branch: where the PR is being merged into
        :return:
        """
        url = "{}/reviewers".format(
            self._url_repo(
                dest_project,
                dest_repo,
                api_root="rest/default-reviewers",
                api_version="1.0",
            )
        )
        source_repo_id = self.get_repo(source_project, source_repo)["id"]
        dest_repo_id = self.get_repo(dest_project, dest_repo)["id"]
        params = {
            "sourceRepoId": source_repo_id,
            "sourceRefId": source_branch,
            "targetRepoId": dest_repo_id,
            "targetRefId": dest_branch,
        }
        return self.get(url, params=params)

    def open_pull_request(
        self,
        source_project,
        source_repo,
        dest_project,
        dest_repo,
        source_branch,
        destination_branch,
        title,
        description,
        reviewers=None,
        include_required_reviewers=False,
    ):
        """
        Create a new pull request between two branches.
        The branches may be in the same repository_slug, or different ones.
        When using different repositories, they must still be in the same {@link Repository#getHierarchyId() hierarchy}.
        The authenticated user must have REPO_READ permission for the "from" and "to"repositories to call this resource.

        :param source_project: the project that the PR source is from
        :param source_repo: the repository that the PR source is from
        :param dest_project: the project that the PR destination is from
        :param dest_repo: the repository that the PR destination is from
        :param source_branch: the branch name of the PR
        :param destination_branch: where the PR is being merged into
        :param title: the title of the PR
        :param description: the description of what the PR does
        :param reviewers: the list of reviewers or a single reviewer of the PR
        :param include_required_reviewers: OPTIONAL defaults to False, include required reviewers for the PR
        :return:
        """
        body = {
            "title": title,
            "description": description,
            "fromRef": {
                "id": source_branch,
                "repository": {
                    "slug": source_repo,
                    "name": source_repo,
                    "project": {"key": source_project},
                },
            },
            "toRef": {
                "id": destination_branch,
                "repository": {
                    "slug": dest_repo,
                    "name": dest_repo,
                    "project": {"key": dest_project},
                },
            },
            "reviewers": [],
        }

        def add_reviewer(reviewer_name):
            entry = {"user": {"name": reviewer_name}}
            body["reviewers"].append(entry)

        if not self.cloud and include_required_reviewers:
            required_reviewers = self.get_required_reviewers_for_pull_request(
                source_project, source_repo, dest_project, dest_repo, source_branch, destination_branch
            )
            for required_reviewer in required_reviewers:
                add_reviewer(required_reviewer["name"])

        if reviewers is not None:
            if isinstance(reviewers, str):
                add_reviewer(reviewers)
            elif isinstance(reviewers, list):
                for reviewer in reviewers:
                    add_reviewer(reviewer)

        return self.create_pull_request(dest_project, dest_repo, body)

    def create_pull_request(self, project_key, repository_slug, data):
        """
        :param project_key:
        :param repository_slug:
        :param data: json body
        :return:
        """
        url = self._url_pull_requests(project_key, repository_slug)
        return self.post(url, data=data)

    def _url_pull_request(self, project_key, repository_slug, pull_request_id):
        return f"{self._url_pull_requests(project_key, repository_slug)}/{pull_request_id}"

    def get_pull_request(self, project_key, repository_slug, pull_request_id):
        """
        Retrieve a pull request.
        The authenticated user must have REPO_READ permission
        for the repository that this pull request targets to call this resource.

        :param project_key:
        :param repository_slug:
        :param pull_request_id: the ID of the pull request within the repository
        :return:
        """
        url = self._url_pull_request(project_key, repository_slug, pull_request_id)
        return self.get(url)

    @deprecated(version="1.15.1", reason="Use get_pull_request()")
    def get_pullrequest(self, *args, **kwargs):
        """
        Deprecated name since 1.15.1. Let's use the get_pull_request()
        """

    def update_pull_request(self, project_key, repository_slug, pull_request_id, data):
        """
        Update a pull request.
        The authenticated user must have REPO_WRITE permission
        for the repository that this pull request targets to call this resource.

        :param project_key:
        :param repository_slug:
        :param pull_request_id: the ID of the pull request within the repository
        :param data: json body
        :return:
        """

        url = self._url_pull_request(project_key, repository_slug, pull_request_id)
        return self.put(url, data=data)

    def edit_pull_request(
        self,
        project_key,
        repository_slug,
        pull_request_id,
        title=None,
        description=None,
        reviewers=None,
        destination_branch=None,
        version=None,
    ):
        """
        Edit the title, description, reviewers or target branch of a pull request (Bitbucket Server/Data Center).
        Fields that are not given keep their current value; the pull request is fetched when needed.
        The authenticated user must have REPO_WRITE permission
        for the repository that this pull request targets to call this resource.

        :param project_key:
        :param repository_slug:
        :param pull_request_id: the ID of the pull request within the repository
        :param title: OPTIONAL: the new title
        :param description: OPTIONAL: the new description
        :param reviewers: OPTIONAL: a user name or a list of user names replacing the current reviewers
        :param destination_branch: OPTIONAL: the new target branch, e.g. "develop" or "refs/heads/develop"
        :param version: OPTIONAL: the version of the pull request the edit is based on.
                        Defaults to the current version; the update fails with a conflict if it is stale.
        :return:
        """
        current = None
        if version is None or title is None or description is None or reviewers is None:
            current = self.get_pull_request(project_key, repository_slug, pull_request_id)

        body = {
            "version": current["version"] if version is None else version,
            "title": current["title"] if title is None else title,
        }

        if description is not None:
            body["description"] = description
        elif "description" in current:
            body["description"] = current["description"]

        if reviewers is None:
            reviewer_names = [reviewer["user"]["name"] for reviewer in current.get("reviewers", [])]
        elif isinstance(reviewers, str):
            reviewer_names = [reviewers]
        else:
            reviewer_names = reviewers
        body["reviewers"] = [{"user": {"name": name}} for name in reviewer_names]

        if destination_branch is not None:
            if not destination_branch.startswith("refs/"):
                destination_branch = f"refs/heads/{destination_branch}"
            body["toRef"] = {"id": destination_branch}

        return self.update_pull_request(project_key, repository_slug, pull_request_id, body)

    def delete_pull_request(
        self,
        project_key,
        repository_slug,
        pull_request_id,
        pull_request_version,
    ):
        """
        Delete a pull request.

        :param project_key: the project key
        :param repository_slug: the repository slug
        :param pull_request_id: the ID of the pull request within the repository
        :param pull_request_version: the version of the pull request
        :return:
        """
        url = self._url_pull_request(project_key, repository_slug, pull_request_id)
        data = {"version": pull_request_version}
        return self.delete(url, data=data)

    def get_pull_requests_activities(
        self,
        project_key,
        repository_slug,
        pull_request_id,
        start=0,
        limit=None,
    ):
        """
        Get pull requests activities

        :param limit:
        :param project_key:
        :param repository_slug:
        :param pull_request_id: the ID of the pull request within the repository
        :param start:
        :return:
        """
        if self.cloud:
            url = f"{self._url_pull_request(project_key, repository_slug, pull_request_id)}/activity"
        else:
            url = f"{self._url_pull_request(project_key, repository_slug, pull_request_id)}/activities"
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        return self._get_paged(url, params)

    def get_pull_requests_changes(
        self,
        project_key,
        repository_slug,
        pull_request_id,
        start=0,
        limit=None,
    ):
        """
        Get pull requests changes

        :param start:
        :param limit:
        :param project_key:
        :param repository_slug:
        :param pull_request_id: the ID of the pull request within the repository
        :return:
        """
        url = f"{self._url_pull_request(project_key, repository_slug, pull_request_id)}/changes"
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        return self._get_paged(url, params)

    def get_pull_requests_commits(
        self,
        project_key,
        repository_slug,
        pull_request_id,
        start=0,
        limit=None,
    ):
        """
        Get pull requests commits

        :param start:
        :param limit:
        :param project_key:
        :param repository_slug:
        :param pull_request_id: the ID of the pull request within the repository
        :start:
        :limit:
        :return:
        """
        url = f"{self._url_pull_request(project_key, repository_slug, pull_request_id)}/commits"
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        return self._get_paged(url, params)

    def _url_pull_request_participants(self, project_key, repository_slug, pull_request_id):
        return f"{self._url_pull_requests(project_key, repository_slug)}/{pull_request_id}/participants"

    def get_pull_requests_participants(
        self,
        project_key,
        repository_slug,
        pull_request_id,
        start=0,
        limit=None,
    ):
        """
        Get all participants of a pull request

        :param start:
        :param limit:
        :param project_key:
        :param repository_slug:
        :param pull_request_id:
        :return:
        """
        url = self._url_pull_request_participants(project_key, repository_slug, pull_request_id)
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        return self._get_paged(url, params)

    def assign_pull_request_participant_role(
        self, project_key: str, repository_slug: str, pull_request_id: int, role: str, user: str
    ) -> Optional[dict]:
        """
        Assign a role to a user for a pull request

        :param project_key: The project key
        :param repository_slug: The repository key
        :param pull_request_id: The pull request id
        :param role: The role to assign, currently it only accepts REVIEWER
        :param user: The user to assign the role to
        :return:
        """
        url = self._url_pull_request_participants(project_key, repository_slug, pull_request_id)
        data = {"role": role, "user": {"name": user}}
        return self.post(url, data=data)

    def get_dashboard_pull_requests(
        self,
        start=0,
        limit=None,
        closed_since=None,
        role=None,
        participant_status=None,
        state=None,
        order=None,
    ):
        """
        Get all pull requests where the current authenticated user is
        involved as either a reviewer, author or a participant

        :param start:
        :param limit:
        :param closed_since: OPTIONAL, defaults to returning pull
                             requests regardless of closed since date. Permits
                             returning only pull requests with a closed timestamp set more
                             recently that (now - closedSince). Units are in seconds. So
                             for example if closed since 86400 is set only pull requests
                             closed in the previous 24 hours will be returned.
        :param role: OPTIONAL, defaults to returning pull requests for
                     any role. If a role is supplied only pull requests where the
                     authenticated user is a participant in the given role will be
                     returned. Either REVIEWER, AUTHOR or PARTICIPANT.
        :param participant_status: OPTIONAL, defaults to returning
                                   pull requests with any participant status. A comma separated
                                   list of participant status. That is, one or more of
                                   UNAPPROVED, NEEDS_WORK, or APPROVED.
        :param state: OPTIONAL, defaults to returning pull requests in
                      any state. If a state is supplied only pull requests in the
                      specified state will be returned. Either OPEN, DECLINED or
                      MERGED. Omit this parameter to return pull request in any
                      state.

        :param order: OPTIONAL, defaults to NEWEST, the order to
                      return pull requests in, either OLDEST (as in: "oldest
                      first"), NEWEST, PARTICIPANT_STATUS, or CLOSED_DATE. Where
                      CLOSED_DATE is specified and the result set includes pull
                      requests that are not in the closed state, these pull requests
                      will appear first in the result set, followed by most recently
                      closed pull requests.
        :return:
        """
        if self.cloud:
            raise Exception("Not supported in Bitbucket Cloud")
        url = self.resource_url("dashboard/pull-requests")
        params = {}
        if start:
            params["start"] = start
        if limit is not None:
            params["limit"] = limit
        if closed_since is not None:
            params["closedSince"] = closed_since
        if role is not None:
            params["role"] = role
        if participant_status is not None:
            params["participantStatus"] = participant_status
        if state is not None:
            params["state"] = state
        if order is not None:
            params["order"] = order
        return self._get_paged(url, params=params)

    def change_reviewed_status(self, project_key, repository_slug, pull_request_id, status, user_slug):
        """
        Change the current user's status for a pull request.
        Implicitly adds the user as a participant if they are not already.
        If the current user is the author, this method will fail.

        :param project_key
        :param repository_slug:
        :param pull_request_id:
        :param status:
        :param user_slug:
        :return:
        """
        url = f"{self._url_pull_request_participants(project_key, repository_slug, pull_request_id)}/{user_slug}"
        approved = True if status == "APPROVED" else False
        data = {
            "user": {"name": user_slug},
            "approved": approved,
            "status": status,
        }
        return self.put(url, data)

    def _url_pull_request_comments(self, project_key, repository_slug, pull_request_id):
        url = f"{self._url_pull_request(project_key, repository_slug, pull_request_id)}/comments"
        return url

    def add_pull_request_comment(
        self,
        project_key,
        repository_slug,
        pull_request_id,
        text,
        parent_id=None,
    ):
        """
        Add comment into pull request.
        On Bitbucket Cloud (cloud=True) the comment is sent as {"content": {"raw": text}},
        on Server/Data Center as {"text": text}.

        :param project_key: the project key (the workspace on Bitbucket Cloud)
        :param repository_slug:
        :param pull_request_id: the ID of the pull request within the repository
        :param text: comment text (markdown on Bitbucket Cloud)
        :param parent_id: OPTIONAL: parent comment id to reply to

        :return:
        """
        url = self._url_pull_request_comments(project_key, repository_slug, pull_request_id)
        if self.cloud:
            body = {"content": {"raw": text}}
        else:
            body = {"text": text}
        if parent_id:
            body["parent"] = {"id": parent_id}
        return self.post(url, data=body)

    def add_pull_request_inline_comment(
        self,
        project_key,
        repository_slug,
        pull_request_id,
        text,
        path,
        from_hash,
        to_hash,
        src_path=None,
        line=None,
        line_type="CONTEXT",
        diff_type="RANGE",
        file_type=None,
        parent_id=None,
    ):
        """
        Add an inline comment on a specific line or file within a pull request.
        Supported on Bitbucket Server / Data Center REST API.
        See: https://developer.atlassian.com/server/bitbucket/rest/v900/api-group-pull-requests/

        :param project_key: The project key (e.g. "PRJ")
        :param repository_slug: The repository slug (e.g. "my-repo")
        :param pull_request_id: The pull request ID (int)
        :param text: The comment text
        :param path: The file path relative to the repo root (e.g. "src/main.py")
        :param from_hash: The source commit hash (the branch HEAD before the PR)
        :param to_hash: The target commit hash (the branch HEAD after the PR)
        :param src_path: The source file path (defaults to path if not provided)
        :param line: The line number to comment on (required for diffType=COMMIT)
        :param line_type: The line type for COMMIT diffs. One of: ADDED, REMOVED, CONTEXT
        :param diff_type: "RANGE" for whole-file comment, "COMMIT" for line-level comment
        :param file_type: "FROM" or "TO" — which side of the diff to comment on (COMMIT only)
        :param parent_id: Optional parent comment ID for threaded replies
        :return: The created comment object
        """
        url = self._url_pull_request_comments(project_key, repository_slug, pull_request_id)
        body = {"text": text}

        anchor = {
            "diffType": diff_type,
            "fromHash": from_hash,
            "toHash": to_hash,
            "path": path,
            "srcPath": src_path or path,
        }

        if diff_type == "COMMIT" and line is not None:
            anchor["line"] = line
            anchor["lineType"] = line_type
            if file_type:
                anchor["fileType"] = file_type

        body["anchor"] = anchor

        if parent_id:
            body["parent"] = {"id": parent_id}

        return self.post(url, data=body)

    def _url_pull_request_comment(self, project_key, repository_slug, pull_request_id, comment_id):
        url = f"{self._url_pull_request_comments(project_key, repository_slug, pull_request_id)}/{comment_id}"
        return url

    def get_pull_request_comment(self, project_key, repository_slug, pull_request_id, comment_id):
        """
        Retrieves a pull request comment.
        The authenticated user must have REPO_READ permission
        for the repository that this pull request targets to call this resource.

        :param project_key:
        :param repository_slug:
        :param pull_request_id: the ID of the pull request within the repository
        :param comment_id: the ID of the comment to retrieve
        :return:
        """
        url = self._url_pull_request_comment(project_key, repository_slug, pull_request_id, comment_id)
        return self.get(url)

    def update_pull_request_comment(
        self,
        project_key,
        repository_slug,
        pull_request_id,
        comment_id,
        comment,
        comment_version,
    ):
        """
        Update the text of a comment.
        Only the user who created a comment may update it.

        Note: the supplied JSON object must contain a version
        that must match the server's version of the comment
        or the update will fail.
        """
        url = self._url_pull_request_comment(project_key, repository_slug, pull_request_id, comment_id)
        data = {"version": comment_version, "text": comment}
        return self.put(url, data=data)

    @deprecated(version="2.4.2", reason="Use delete_pull_request_comment()")
    def delete_pull_reques_comment(
        self,
        project_key,
        repository_slug,
        pull_request_id,
        comment_id,
        comment_version,
    ):
        """
        Deprecated name since 2.4.2. Let's use the get_pull_request()
        """
        return self.delete_pull_request_comment(
            project_key,
            repository_slug,
            pull_request_id,
            comment_id,
            comment_version,
        )

    def delete_pull_request_comment(
        self,
        project_key,
        repository_slug,
        pull_request_id,
        comment_id,
        comment_version,
    ):
        """
        Delete a comment.
        Only the repository admin or user who created a comment may update it.

        Note: the supplied JSON object must contain a version
        that must match the server's version of the comment
        or delete will fail.
        """
        url = self._url_pull_request_comment(project_key, repository_slug, pull_request_id, comment_id)
        data = {"version": comment_version}
        return self.delete(url, params=data)

    def _url_pull_request_blocker_comments(self, project_key, repository_slug, pull_request_id) -> str:
        url = f"{self._url_pull_request(project_key, repository_slug, pull_request_id)}/blocker-comments"
        return url

    def add_pull_request_blocker_comment(
        self, project_key: str, repository_slug: str, pull_request_id: int, text: dict, severity: str
    ) -> dict:
        """
        Add a comment to a pull request that blocks the merge

        :param project_key: The project key
        :param repository_slug: The repository key
        :param pull_request_id: The pull request id
        :param text: The text of the comment
        :param severity: The severity of the comment
        :return:
        """
        url = self._url_pull_request_blocker_comments(project_key, repository_slug, pull_request_id)
        data = {"text": text, "severity": severity}
        return self.post(url, data=data)

    def search_pull_request_blocker_comment(
        self, project_key: str, repository_slug: str, pull_request_id: int
    ) -> Optional[dict]:
        """
        Get all comments that block the merge of a pull request

        :param project_key: The project key
        :param repository_slug: The repository key
        :param pull_request_id: The pull request id
        :return:
        """
        url = self._url_pull_request_blocker_comments(project_key, repository_slug, pull_request_id)
        return self.get(url)

    def add_pull_request_task(self, project_key, repository_slug, pull_request_id, text, parent_id=None):
        """
        Add a task to a pull request (Bitbucket Server / Data Center 7.2+).
        Since 7.2 a task is a comment with ``severity=BLOCKER``. Its text is markdown,
        so line breaks are kept, unlike tasks created with the legacy ``add_task``.

        :param project_key: The project key
        :param repository_slug: The repository slug
        :param pull_request_id: The pull request id
        :param text: The task text (markdown)
        :param parent_id: OPTIONAL: id of the comment to attach the task to
        :return: The created task (comment) object
        """
        if self.cloud:
            raise ValueError("add_pull_request_task is not supported in Bitbucket Cloud")
        url = self._url_pull_request_comments(project_key, repository_slug, pull_request_id)
        data = {"text": text, "severity": "BLOCKER"}
        if parent_id is not None:
            data["parent"] = {"id": parent_id}
        return self.post(url, data=data)

    def set_pull_request_task_state(self, project_key, repository_slug, pull_request_id, task_id, state, task_version):
        """
        Resolve or reopen a pull request task created by ``add_pull_request_task``.

        :param project_key: The project key
        :param repository_slug: The repository slug
        :param pull_request_id: The pull request id
        :param task_id: The task (comment) id
        :param state: ``RESOLVED`` or ``OPEN``
        :param task_version: The current version of the task (comment)
        :return: The updated task (comment) object
        """
        state = state.upper()
        if state not in ("OPEN", "RESOLVED"):
            raise ValueError("state must be 'OPEN' or 'RESOLVED'")
        url = self._url_pull_request_comment(project_key, repository_slug, pull_request_id, task_id)
        return self.put(url, data={"version": task_version, "state": state})

    def decline_pull_request(self, project_key, repository_slug, pr_id, pr_version):
        """
        Decline a pull request.
        The authenticated user must have REPO_READ permission for the repository
        that this pull request targets to call this resource.

        :param project_key: PROJECT
        :param repository_slug: my_shiny_repo
        :param pr_id: 2341
        :param pr_version: 12
        :return:
        """
        url = f"{self._url_pull_request(project_key, repository_slug, pr_id)}/decline"
        params = {}
        if not self.cloud:
            params["version"] = pr_version
        return self.post(url, params=params)

    def get_tasks(self, project_key, repository_slug, pull_request_id):
        """
        Get all tasks for the pull request

        :param project_key:
        :param repository_slug:
        :param pull_request_id: the ID of the pull request within the repository
        :return:
        """
        if self.cloud:
            raise Exception("Not supported in Bitbucket Cloud")
        url = f"{self._url_pull_request(project_key, repository_slug, pull_request_id)}/tasks"
        return self.get(url)

    def _url_tasks(self):
        if self.cloud:
            raise Exception("Not supported in Bitbucket Cloud")
        return self.resource_url("tasks")

    def add_task(self, anchor, text):
        """
        Add task to the comment using the legacy tasks API.
        The tasks API is deprecated since Bitbucket Server 7.2 and shows the text
        without line breaks. Use ``add_pull_request_task`` on 7.2 and later.

        :param anchor: ID of the comment,
        :param text: task text
        :return:
        """
        url = self._url_tasks()
        data = {"anchor": {"id": anchor, "type": "COMMENT"}, "text": text}
        return self.post(url, data=data)

    def _url_task(self, task_id):
        return f"{self._url_tasks()}/{task_id}"

    def get_task(self, task_id):
        """
        Get task information by ID

        :param task_id:
        :return:
        """
        url = self._url_task(task_id)
        return self.get(url)

    def delete_task(self, task_id):
        """
        Delete task by ID

        :param task_id:
        :return:
        """
        url = self._url_task(task_id)
        return self.delete(url)

    def update_task(self, task_id, text=None, state=None):
        """
        Update task by ID. It is possible to update state and/or text of the task

        :param task_id:
        :param text:
        :param state: OPEN, RESOLVED
        :return:
        """
        url = self._url_task(task_id)
        data = {"id": task_id}
        if text:
            data["text"] = text
        if state:
            data["state"] = state
        return self.put(url, data=data)

    def is_pull_request_can_be_merged(self, project_key, repository_slug, pr_id):
        """
        Test whether a pull request can be merged.
        A pull request may not be merged if:
        - there are conflicts that need to be manually resolved before merging; and/or
        - one or more merge checks have vetoed the merge.
        The authenticated user must have REPO_READ permission for the repository
        that this pull request targets to call this resource.

        :param project_key: PROJECT
        :param repository_slug: my_shiny_repo
        :param pr_id: 2341
        :return:
        """
        url = f"{self._url_pull_request(project_key, repository_slug, pr_id)}/merge"
        return self.get(url)

    def merge_pull_request(
        self,
        project_key,
        repository_slug,
        pr_id,
        merge_message,
        close_source_branch=False,
        merge_strategy=None,
        pr_version=None,
    ):
        """
        Merge pull request
        The authenticated user must have REPO_READ permission for the repository
        that this pull request targets to call this resource.

        :param project_key: PROJECT
        :param repository_slug: my_shiny_repo
        :param pr_id: 2341
        :param merge_message: "feat: add new file handler"
        :param pr_version: the current version of the pull request (Server/Data Center)
        :param close_source_branch: True to delete the source branch after the merge.
            Bitbucket Cloud does this as part of the merge. The Server/Data Center merge endpoint
            has no such option, so the branch is deleted with ``delete_branch`` once the merge
            succeeded, at the commit that was merged. When that fails, e.g. because the branch
            received new commits or the user cannot delete it, a warning is logged and the
            branch is kept; the merge itself has already happened.
        :param merge_strategy: "merge_commit", "squash", "fast_forward" or a ``MergeStrategy``.
            If None, Bitbucket Cloud creates a merge commit and Server/Data Center uses the default
            strategy of the repository, where the given strategy has to be enabled.
        :return: the merged pull request
        """
        url = f"{self._url_pull_request(project_key, repository_slug, pr_id)}/merge"
        params = {}
        if self.cloud:
            strategy = MergeStrategy.MERGE_COMMIT if merge_strategy is None else MergeStrategy(merge_strategy)
            data = {
                "type": "pullrequest",
                "message": merge_message,
                "close_source_branch": close_source_branch,
                "merge_strategy": strategy.value,
            }
        else:
            params["version"] = pr_version
            data = {"message": merge_message}
            if merge_strategy is not None:
                data["strategyId"] = SERVER_MERGE_STRATEGY_IDS[MergeStrategy(merge_strategy)]
        response = self.post(url, data=data, params=params)
        if close_source_branch and not self.cloud:
            merged = response.json() if self.advanced_mode else response
            source = merged["fromRef"]
            source_repository = source["repository"]
            try:
                self.delete_branch(
                    source_repository["project"]["key"],
                    source_repository["slug"],
                    source["id"],
                    end_point=source["latestCommit"],
                )
            except HTTPError as e:
                log.warning("Pull request %s was merged, but its source branch %s was kept: %s", pr_id, source["id"], e)
        return response

    def reopen_pull_request(self, project_key, repository_slug, pr_id, pr_version):
        """
        Re-open a declined pull request.
        The authenticated user must have REPO_READ permission for the repository
        that this pull request targets to call this resource.

        :param project_key: PROJECT
        :param repository_slug: my_shiny_repo
        :param pr_id: 2341
        :param pr_version: 12
        :return:
        """
        url = f"{self._url_pull_request(project_key, repository_slug, pr_id)}/reopen"
        params = {"version": pr_version}
        return self.post(url, params=params)

    def _url_inbox_pull_requests(self):
        return self.resource_url("inbox/pull-requests")

    def check_inbox_pull_requests_count(self):
        url = f"{self._url_inbox_pull_requests()}/count"
        return self.get(url)

    def check_inbox_pull_requests(self, start=0, limit=None, role=None):
        """
        Get pull request in your inbox

        :param start:
        :param limit:
        :param role:
        :return:
        """
        url = self._url_inbox_pull_requests()
        params = {"start": start}
        if limit:
            params["limit"] = limit
        if role:
            params["role"] = role
        return self._get_paged(url, params=params)

    def _url_repo_compare(self, project_key, repository_slug):
        url = f"{self._url_repo(project_key, repository_slug)}/compare"
        return url

    def get_diff(self, project_key, repository_slug, path, hash_oldest, hash_newest):
        """
        Gets a diff of the changes available in the {@code from} commit but not in the {@code to} commit.
        If either the {@code from} or {@code to} commit are not specified,
        they will be replaced by the default branch of their containing repository.

        :param project_key:
        :param repository_slug:
        :param path:
        :param hash_oldest: the source commit (can be a partial/full commit ID or qualified/unqualified ref name)
        :param hash_newest: the target commit (can be a partial/full commit ID or qualified/unqualified ref name)
        :return:
        """
        url = f"{self._url_repo_compare(project_key, repository_slug)}/diff/{path}"
        params = {}
        if hash_oldest:
            params["from"] = hash_oldest
        if hash_newest:
            params["to"] = hash_newest
        return (self.get(url, params=params) or {}).get("diffs")

    def _url_commits(self, project_key, repository_slug, api_root=None, api_version=None):
        return "{}/commits".format(
            self._url_repo(
                project_key,
                repository_slug,
                api_root=api_root,
                api_version=api_version,
            )
        )

    def get_commits(
        self,
        project_key,
        repository_slug,
        hash_oldest=None,
        hash_newest=None,
        follow_renames=False,
        ignore_missing=False,
        merges="include",
        with_counts=False,
        avatar_size=None,
        avatar_scheme=None,
        limit=None,
        until=None,
        since=None,
        path=None,
    ):
        """
        Get commit list from repo

        :param project_key:
        :param repository_slug:
        :param hash_oldest:
        :param hash_newest:
        :param merges: OPTIONAL: include|exclude|only if present, controls how merge commits should be filtered.
        :param follow_renames: OPTIONAL: if true, the commit history of the specified file will be followed past renames
        :param ignore_missing: OPTIONAL: true to ignore missing commits, false otherwise
        :param with_counts: OPTIONAL: optionally include the total number of commits and total number of unique authors
        :param avatar_size: OPTIONAL: if present the service adds avatar URLs for commit authors.
        :param avatar_scheme: OPTIONAL: the desired scheme for the avatar URL
        :param limit: OPTIONAL: The maximum number of commits to return in total (all pages included).
               It is also used as page size, which the server may cap. Default: None (all commits)
        :param until: OPTIONAL: The commit ID or ref (inclusively) to retrieve commits before
        :param since: OPTIONAL: The commit ID or ref (exclusively) to retrieve commits after
        :param path: OPTIONAL: An optional path to filter commits by
        :return: A generator-like iterator over the commits
        """
        url = self._url_commits(project_key, repository_slug)
        params = {"merges": merges}
        if hash_oldest:
            params["since"] = hash_oldest
        if hash_newest:
            params["until"] = hash_newest
        if follow_renames:
            params["followRenames"] = follow_renames
        if ignore_missing:
            params["ignoreMissing"] = ignore_missing
        if with_counts:
            params["withCounts"] = with_counts
        if avatar_size:
            params["avatarSize"] = avatar_size
        if avatar_scheme:
            params["avatarScheme"] = avatar_scheme
        if limit:
            params["limit"] = limit
        if self.cloud and (since or until):
            raise Exception("Not supported in Bitbucket Cloud")
        if since:
            params["since"] = since
        if until:
            params["until"] = until
        if path:
            params["path"] = path
        commits = self._get_paged(url, params=params)
        if limit:
            return islice(commits, limit)
        return commits

    def get_commit_changes(self, project_key, repository_slug, hash_newest=None, merges="include", commit_id=None):
        """
        Get commit list from repo

        :param project_key:
        :param repository_slug:
        :param hash_newest:
        :param merges: OPTIONAL: include|exclude|only if present, controls how merge commits should be filtered.
        :param commit_id:
        :return:
        """
        url = self._url_commit_c(project_key, repository_slug, commit_id=commit_id)
        params = {"merges": merges}
        if hash_newest:
            params["until"] = hash_newest
        return self.get(url, params=params)

    def get_commit_diff(
        self,
        project_key,
        repository_slug,
        commit_id,
        with_comments=True,
        context_lines=None,
        since=None,
        binary=None,
        **kwargs,
    ):
        """
        Get the diff of a commit.

        :param project_key: Key of the project
        :param repository_slug: url-compatible repository identifier
        :param commit_id: the commit id (SHA)
        :param with_comments: OPTIONAL: include inline comments in the diff
        :param context_lines: OPTIONAL: number of context lines
        :param since: OPTIONAL: base commit for the diff
        :param binary: OPTIONAL: include base64-encoded binary diffs
        """
        url = "{}/commits/{}/diff".format(self._url_repo(project_key, repository_slug), commit_id)
        params = {
            k: v
            for k, v in {
                "withComments": with_comments,
                "contextLines": context_lines,
                "since": since,
                "binary": binary,
            }.items()
            if v is not None
        }
        return self.get(url, params=params, **kwargs)

    def get_commit_comment_page(self, project_key, repository_slug, commit_id, path=None, start=0, limit=25, **kwargs):
        """
        Get the comments of a commit.

        :param project_key: Key of the project
        :param repository_slug: url-compatible repository identifier
        :param commit_id: the commit id (SHA)
        :param path: OPTIONAL: the file path the comment relates to
        """
        url = "{}/commits/{}/comments".format(self._url_repo(project_key, repository_slug), commit_id)
        params = {k: v for k, v in {"path": path, "start": start, "limit": limit}.items() if v is not None}
        return self.get(url, params=params, **kwargs)

    def _url_commit_c(self, project_key, repository_slug, api_root=None, api_version=None, commit_id=None):
        return "{}/commits/{}/changes".format(
            self._url_repo(
                project_key,
                repository_slug,
                api_root=api_root,
                api_version=api_version,
            ),
            commit_id,
        )

    def _url_commit(
        self,
        project_key,
        repository_slug,
        commit_id,
        api_root=None,
        api_version=None,
    ):
        return "{}/{}".format(
            self._url_commits(
                project_key,
                repository_slug,
                api_root=api_root,
                api_version=api_version,
            ),
            commit_id,
        )

    def get_commit_info(self, project_key, repository_slug, commit, path=None):
        """
        Retrieve a single commit identified by its ID>. In general, that ID is a SHA1.
        From 2.11, ref names like "refs/heads/master" are no longer accepted by this resource.
        The authenticated user must have REPO_READ permission for the specified repository to call this resource.

        :param project_key:
        :param repository_slug:
        :param commit: the commit ID to retrieve
        :param path: OPTIONAL an optional path to filter the commit by.
                        If supplied the details returned may not be for the specified commit.
                        Instead, starting from the specified commit, they will be the details for the first commit
                        affecting the specified path.
        :return:
        """

        url = self._url_commit(project_key, repository_slug, commit)
        params = {}
        if path:
            params["path"] = path
        return self.get(url, params=params)

    def _url_commit_pull_requests(self, project_key, repository_slug, commit_id):
        return f"{self._url_commit(project_key, repository_slug, commit_id)}/pull-requests"

    def get_pull_requests_contain_commit(self, project_key, repository_slug, commit):
        """Return all pull requests containing the commit, in server order."""
        url = self._url_commit_pull_requests(project_key, repository_slug, commit)
        return list(self._get_paged(url))

    def _url_commit_comments(self, project_key, repository_slug, commit_id):
        return f"{self._url_commit(project_key, repository_slug, commit_id)}/comments"

    def get_commit_comments(self, project_key, repository_slug, commit_id, start=0, limit=None):
        """
        Get the discussion comments of a commit.
        The authenticated user must have REPO_READ permission for the repository to call this resource.

        :param project_key:
        :param repository_slug:
        :param commit_id: the commit ID (SHA1)
        :param start:
        :param limit: OPTIONAL: The limit of the number of comments to return, this may be restricted by
                fixed system limits. Default by built-in method: None
        :return: A generator for the comment objects
        """
        url = self._url_commit_comments(project_key, repository_slug, commit_id)
        params = {}
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        return self._get_paged(url, params=params)

    def add_commit_comment(self, project_key, repository_slug, commit_id, text):
        """
        Add a discussion comment to a commit.
        The authenticated user must have REPO_READ permission for the repository to call this resource.

        :param project_key:
        :param repository_slug:
        :param commit_id: the commit ID (SHA1)
        :param text: the comment text
        :return: the created comment
        """
        url = self._url_commit_comments(project_key, repository_slug, commit_id)
        return self.post(url, data={"text": text})

    def get_changelog(
        self,
        project_key,
        repository_slug,
        ref_from,
        ref_to,
        start=0,
        limit=None,
    ):
        """
        Get change log between 2 refs

        :param start:
        :param project_key:
        :param repository_slug:
        :param ref_from:
        :param ref_to:
        :param limit: OPTIONAL: The limit of the number of changes to return, this may be restricted by
                fixed system limits. Default by built-in method: None
        :return:
        """
        url = f"{self._url_repo(project_key, repository_slug)}/compare/commits"
        params = {}
        if ref_from:
            params["from"] = ref_from
        if ref_to:
            params["to"] = ref_to
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        return self._get_paged(url, params=params)

    def _url_code_insights_annotations(self, project_key, repository_slug, commit_id, report_key):
        return "{}/reports/{}/annotations".format(
            self._url_commit(
                project_key,
                repository_slug,
                commit_id,
                api_root="rest/insights",
                api_version="1.0",
            ),
            report_key,
        )

    def add_code_insights_annotations_to_report(self, project_key, repository_slug, commit_id, report_key, annotations):
        """
        Adds annotations to an existing insight report.
        For further information visit:
        https://docs.atlassian.com/bitbucket-server/rest/6.6.1/bitbucket-code-insights-rest.html
        :project_key: str
        :repository_slug: str
        :commit_id: str
        :report_key: str
        :annotations: list
        """
        url = self._url_code_insights_annotations(project_key, repository_slug, commit_id, report_key)
        data = {"annotations": annotations}
        return self.post(url, data=data)

    def _url_code_insights_report(self, project_key, repository_slug, commit_id, report_key):
        return "{}/reports/{}".format(
            self._url_commit(
                project_key,
                repository_slug,
                commit_id,
                api_root="rest/insights",
                api_version="1.0",
            ),
            report_key,
        )

    def get_code_insights_report(self, project_key, repository_slug, commit_id, report_key):
        """
        Retrieve the specified code-insights report.
        :projectKey: str
        :repositorySlug: str
        :commit_id: str
        :report_key: str
        """
        url = self._url_code_insights_report(project_key, repository_slug, commit_id, report_key)
        return self.get(url)

    def delete_code_insights_report(self, project_key, repository_slug, commit_id, report_key):
        """
        Delete a report for the given commit. Also deletes any annotations associated with this report.
        :projectKey: str
        :repositorySlug: str
        :commit_id: str
        :report_key: str
        """
        url = self._url_code_insights_report(project_key, repository_slug, commit_id, report_key)
        return self.delete(url)

    def create_code_insights_report(
        self,
        project_key,
        repository_slug,
        commit_id,
        report_key,
        report_title,
        **report_params,
    ):
        """
        Create a new insight report, or replace the existing one
        if a report already exists for the given repository_slug, commit, and report key.
        A request to replace an existing report will be rejected
        if the authenticated user was not the creator of the specified report.
        For further information visit:
        https://docs.atlassian.com/bitbucket-server/rest/6.6.1/bitbucket-code-insights-rest.html
        :projectKey: str
        :repositorySlug: str
        :commitId: str
        :report_key: str
        :report_title: str
        :report_params:
        """
        url = self._url_code_insights_report(project_key, repository_slug, commit_id, report_key)
        data = {"title": report_title}
        data.update(report_params)
        return self.put(url, data=data)

    def get_file_list(
        self,
        project_key,
        repository_slug,
        sub_folder=None,
        query=None,
        start=0,
        limit=None,
    ):
        """
        Retrieve a page of files from particular directory of a repository.
        The search is done recursively, so all files from any subdirectory of the specified directory will be returned.
        The authenticated user must have REPO_READ permission for the specified repository to call this resource.

        :param start:
        :param project_key:
        :param repository_slug:
        :param sub_folder: a sub folder in the target repository to list the files from.
        :param query: the commit ID or ref (e.g. a branch or tag) to list the files at.
                      If not specified the default branch will be used instead.
        :param limit: OPTIONAL
        :return:
        """
        url = f"{self._url_repo(project_key, repository_slug)}/files"
        if sub_folder:
            url = f"{url}/{sub_folder.lstrip('/')}"
        params = {}
        if query:
            params["at"] = query
        if start:
            params["start"] = start
        if limit:
            params["limit"] = limit
        return self._get_paged(url, params=params)

    def get_content_of_file(self, project_key, repository_slug, filename, at=None, markup=None):
        """
        Retrieve the raw content for a file path at a specified revision.
        The authenticated user must have REPO_READ permission for the specified repository to call this resource.

        :param project_key:
        :param repository_slug:
        :param filename:
        :param at: OPTIONAL ref string
        :param markup: if present or "true", triggers the raw content to be markup-rendered and returned as HTML;
            otherwise, if not specified, or any value other than "true" the content is streamed without markup.
        :return: the file content as raw ``bytes``, exactly as stored (not base64-encoded).
            Use ``.decode("utf-8")`` to get the text of a text file.
        """
        url = f"{self._url_repo(project_key, repository_slug)}/raw/{filename}"
        params = {}
        if at is not None:
            params["at"] = at
        if markup is not None:
            params["markup"] = markup
        headers = self.form_token_headers
        return self.get(url, params=params, not_json_response=True, headers=headers)

    def browse(self, project_key, repository_slug, path="", at=None):
        """
        Browse a directory or a file of a repository, following all result pages.
        The authenticated user must have REPO_READ permission for the specified repository to call this resource.

        :param project_key:
        :param repository_slug:
        :param path: OPTIONAL: path inside the repository, the repository root by default
        :param at: OPTIONAL: the commit ID or ref (e.g. a branch or tag) to browse at.
                   If not specified the default branch will be used instead.
        :return: {"type": "DIRECTORY" | "FILE", "entries": [directory children], "lines": [file lines]}
        :raises ApiNotFoundError: if the path or the ref does not exist
        """
        url = self._url_file(project_key, repository_slug, path)
        params = {}
        if at is not None:
            params["at"] = at
        node_type = "FILE"
        entries = []
        lines = []
        while True:
            try:
                response = self.get(url, params=params) or {}
            except HTTPError as e:
                if e.response is not None and e.response.status_code == 404:
                    raise ApiNotFoundError(
                        f"Path '{path}' was not found in {project_key}/{repository_slug}"
                        + (f" at '{at}'" if at is not None else ""),
                        reason=e,
                    ) from e
                raise
            if "children" in response:
                node_type = "DIRECTORY"
                page = response["children"]
                entries.extend(page.get("values", []))
            else:
                page = response
                lines.extend(page.get("lines", []))
            if page.get("nextPageStart") is None:
                break
            params["start"] = page["nextPageStart"]
        return {"type": node_type, "entries": entries, "lines": lines}

    def get_file(self, project_key, repository_slug, path, at=None):
        """
        Get the text content of a file, joined from all its lines.
        Use get_content_of_file for the raw (e.g. binary) content.

        :param project_key:
        :param repository_slug:
        :param path: path of the file inside the repository
        :param at: OPTIONAL: the commit ID or ref (e.g. a branch or tag) to read the file at
        :return: str
        :raises ApiNotFoundError: if the path or the ref does not exist
        :raises ApiValueError: if the path is a directory
        """
        result = self.browse(project_key, repository_slug, path, at=at)
        if result["type"] == "DIRECTORY":
            raise ApiValueError(f"Path '{path}' in {project_key}/{repository_slug} is a directory, not a file")
        return "\n".join(line.get("text", "") for line in result["lines"])

    def _url_branches_permissions(self, project_key, permission_id=None, repository_slug=None):
        if repository_slug is None:
            base = self._url_project(
                project_key,
                api_root="rest/branch-permissions",
                api_version="2.0",
            )
        else:
            base = self._url_repo(
                project_key,
                repository_slug,
                api_root="rest/branch-permissions",
                api_version="2.0",
            )

        return f"{base}/restrictions/{'' if permission_id is None else str(permission_id)}"

    def get_branches_permissions(
        self,
        project_key,
        permission_id=None,
        repository_slug=None,
        start=0,
        limit=25,
    ):
        """
        Get one page of branch permissions of a repository, or of a project when repository_slug is None.
        Project branch permissions apply to every repository in the project.

        :param project_key:
        :param permission_id: OPTIONAL: id of a single restriction; None lists the restrictions
        :param repository_slug: OPTIONAL: None for the project-level branch permissions
        :param start:
        :param limit:
        :return:
        """
        url = self._url_branches_permissions(project_key, permission_id, repository_slug)
        params = {}
        if limit:
            params["limit"] = limit
        if start:
            params["start"] = start
        return self.get(url, params=params)

    @staticmethod
    def _branch_permission_exceptions(name, values):
        """
        Normalize an exception list of set_branches_permissions to a list.
        A bare string is rejected: it is a common mistake that the server would not accept as a list.
        """
        if values is None:
            return []
        if not isinstance(values, (list, tuple)):
            raise TypeError(
                f"{name} must be a list (or tuple), got {type(values).__name__}: {values!r}. "
                f"Use e.g. {name}=[{values!r}]"
            )
        return list(values)

    def set_branches_permissions(
        self,
        project_key,
        multiple_permissions=False,
        matcher_type=None,
        matcher_value=None,
        permission_type=None,
        repository_slug=None,
        except_users=None,
        except_groups=None,
        except_access_keys=None,
        start=0,
        limit=25,
    ):
        """
        Create a restriction for the supplied branch or set of branches to be applied to the given repository,
        or to every repository of the project when repository_slug is None (project branch permissions).
        Allows creating multiple restrictions at once.
        To use multiple restrictions you should format payload manually -
        see the bitbucket-branch-restrictions.py example.
        Reference: https://docs.atlassian.com/bitbucket-server/rest/6.8.0/bitbucket-ref-restriction-rest.html

        Example (prevent deletion of ``master`` for everyone except two users, a group and an access key)::

            bitbucket.set_branches_permissions(
                "PROJECT_KEY",
                matcher_type="branch",
                matcher_value="master",
                permission_type="no-deletes",
                repository_slug="repository_slug",
                except_users=["jsmith", "admin"],
                except_groups=["release-managers"],
                except_access_keys=[123],
            )

        :param project_key: The project key
        :param multiple_permissions: OPTIONAL: a list of restriction dicts sent as-is (bulk create).
                                     The matcher/permission/except_* arguments are ignored when it is given.
        :param matcher_type: The matcher type, e.g. "branch", "pattern", "model-branch" or "model-category"
        :param matcher_value: The matcher value, e.g. ``"master"`` or ``"refs/tags/**"``
        :param permission_type: The restriction type: "read-only", "no-deletes", "fast-forward-only"
                                or "pull-request-only"
        :param repository_slug: OPTIONAL: the repository slug; the restriction is created on the project if omitted
        :param except_users: OPTIONAL: list of user names (slugs) exempted from the restriction,
                             e.g. ["jsmith", "admin"]
        :param except_groups: OPTIONAL: list of group names exempted from the restriction,
                              e.g. ["stash-users", "release-managers"]
        :param except_access_keys: OPTIONAL: list of SSH access key ids (int) exempted from the restriction,
                                   e.g. [123, 456]
        :param start:
        :param limit:
        :raises TypeError: if one of except_users, except_groups or except_access_keys is not a list or tuple
        :return:
        """
        url = self._url_branches_permissions(project_key=project_key, repository_slug=repository_slug)
        except_users = self._branch_permission_exceptions("except_users", except_users)
        except_groups = self._branch_permission_exceptions("except_groups", except_groups)
        except_access_keys = self._branch_permission_exceptions("except_access_keys", except_access_keys)
        headers = self.default_headers
        if multiple_permissions:
            headers = self.bulk_headers
            restriction = multiple_permissions
        else:
            restriction = {
                "type": permission_type,
                "matcher": {
                    "id": matcher_value,
                    "displayId": matcher_value,
                    "type": {
                        "id": matcher_type.upper(),
                        "name": matcher_type.capitalize(),
                    },
                    "active": True,
                },
                "users": except_users,
                "groups": except_groups,
                "accessKeys": except_access_keys,
            }
        params = {"start": start, "limit": limit}
        return self.post(url, data=restriction, params=params, headers=headers)

    def delete_branch_permission(self, project_key, permission_id, repository_slug=None):
        """
        Deletes a restriction as specified by a restriction id.
        The authenticated user must have REPO_ADMIN permission or higher to call this resource.

        :param project_key:
        :param repository_slug: OPTIONAL: None for a project branch permission
        :param permission_id:
        :return:
        """
        url = self._url_branches_permissions(project_key, permission_id, repository_slug)
        return self.delete(url)

    def get_branch_permission(self, project_key, permission_id, repository_slug=None):
        """
        Returns a restriction as specified by a restriction id.
        The authenticated user must have REPO_ADMIN permission or higher to call this resource.

        :param project_key:
        :param repository_slug: OPTIONAL: None for a project branch permission
        :param permission_id:
        :return: the restriction
        """
        url = self._url_branches_permissions(project_key, permission_id, repository_slug)
        return self.get(url)

    def all_branches_permissions(self, project_key, permission_id=None, repository_slug=None):
        """
        Get all branch permissions of a repository, or of a project when repository_slug is None.

        :param project_key:
        :param permission_id: OPTIONAL: id of a single restriction; None lists every restriction
        :param repository_slug: OPTIONAL: None for the project branch permissions
        :return: generator over the restrictions, following all pages
        """
        url = self._url_branches_permissions(project_key, permission_id, repository_slug)
        return self._get_paged(url)

    def _url_branching_model(self, project_key, repository_slug):
        return "{}/branchmodel/configuration".format(
            self._url_repo(
                project_key,
                repository_slug,
                api_root="rest/branch-utils",
                api_version="1.0",
            )
        )

    def get_branching_model(self, project_key, repository_slug):
        """
        Get branching model

        :param project_key:
        :param repository_slug:
        :return:
        """
        url = self._url_branching_model(project_key, repository_slug)
        return self.get(url)

    def set_branching_model(self, project_key, repository_slug, data):
        """
        Set branching model

        :param project_key:
        :param repository_slug:
        :param data:
        :return:
        """
        url = self._url_branching_model(project_key, repository_slug)
        return self.put(url, data=data)

    def enable_branching_model(self, project_key, repository_slug):
        """
        Enable branching model by setting it with default configuration

        :param project_key:
        :param repository_slug:
        :return:
        """
        default_model_data = {
            "development": {"refId": None, "useDefault": True},
            "types": [
                {
                    "displayName": "Bugfix",
                    "enabled": True,
                    "id": "BUGFIX",
                    "prefix": "bugfix/",
                },
                {
                    "displayName": "Feature",
                    "enabled": True,
                    "id": "FEATURE",
                    "prefix": "feature/",
                },
                {
                    "displayName": "Hotfix",
                    "enabled": True,
                    "id": "HOTFIX",
                    "prefix": "hotfix/",
                },
                {
                    "displayName": "Release",
                    "enabled": True,
                    "id": "RELEASE",
                    "prefix": "release/",
                },
            ],
        }
        return self.set_branching_model(project_key, repository_slug, default_model_data)

    def disable_branching_model(self, project_key, repository_slug):
        """
        Disable branching model

        :param project_key:
        :param repository_slug:
        :return:
        """
        return self.delete(self._url_branching_model(project_key, repository_slug))

    def _url_file(self, project_key, repository_slug, filename):
        return f"{self._url_repo(project_key, repository_slug)}/browse/{quote(filename or '', safe='/')}"

    def _put_file(
        self,
        project_key,
        repository_slug,
        filename,
        content,
        message,
        branch,
        source_commit_id=None,
        source_branch=None,
    ):
        url = self._url_file(project_key, repository_slug, filename)
        data = {"content": content, "message": message, "branch": branch}
        if source_commit_id is not None:
            data["sourceCommitId"] = source_commit_id
        if source_branch is not None:
            data["sourceBranch"] = source_branch
        return self.put(url, files=data, headers={"Accept": "application/json"})

    def upload_file(self, project_key, repository_slug, content, message, branch, filename):
        """
        Upload new file for given branch.
        The commit author is the authenticated user, who must have an e-mail address.
        Project and repository HTTP access tokens have no user, so Bitbucket rejects the
        edit ("the author must have an e-mail address", or a 500 on some 7.x/8.x versions).
        Use a personal access token or user credentials. See BSERV-14425.

        :param project_key:
        :param repository_slug:
        :param content:
        :param message:
        :param branch:
        :param filename:
        :return:
        """
        return self._put_file(project_key, repository_slug, filename, content, message, branch)

    def update_file(
        self,
        project_key,
        repository_slug,
        content,
        message,
        branch,
        filename,
        source_commit_id,
    ):
        """
        Update existing file for given branch.
        The commit author is the authenticated user, who must have an e-mail address;
        project and repository HTTP access tokens cannot edit files (see upload_file).

        :param project_key:
        :param repository_slug:
        :param content:
        :param message:
        :param branch:
        :param filename:
        :param source_commit_id:
        :return:
        """
        return self._put_file(
            project_key,
            repository_slug,
            filename,
            content,
            message,
            branch,
            source_commit_id=source_commit_id,
        )

    def set_file(
        self,
        project_key,
        repository_slug,
        path,
        content,
        *,
        branch,
        message,
        source_commit_id=None,
        source_branch=None,
    ):
        """
        Create or update a file by committing its new content to a branch.
        The authenticated user must have REPO_WRITE permission for the specified repository to call this resource.
        The commit author is the authenticated user, who must have an e-mail address;
        project and repository HTTP access tokens cannot edit files (see upload_file).

        :param project_key:
        :param repository_slug:
        :param path: path of the file inside the repository
        :param content: the new content as str, bytes or a binary file-like object
        :param branch: the branch to commit to
        :param message: the commit message
        :param source_commit_id: OPTIONAL: the commit ID the edit is based on (required when updating a file)
        :param source_branch: OPTIONAL: the branch to start from when branch does not exist yet
        :return: the created commit
        :raises ApiConflictError: on 409, e.g. when source_commit_id is stale
        """
        try:
            return self._put_file(
                project_key,
                repository_slug,
                path,
                content,
                message,
                branch,
                source_commit_id=source_commit_id,
                source_branch=source_branch,
            )
        except HTTPError as e:
            if e.response is not None and e.response.status_code == 409:
                raise ApiConflictError(
                    f"Conflict committing '{path}' to branch '{branch}': the sourceCommitId "
                    f"'{source_commit_id}' is stale or the file already exists ({e})",
                    reason=e,
                ) from e
            raise

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def search_code(self, team, search_query, page=1, limit=10):
        """
        Search repositories for matching code
        :team: str
        :search_query: str
        """
        url = self.resource_url(f"teams/{team}/search/code")
        return self.get(
            url,
            params={"search_query": search_query, "page": page, "pagelen": limit},
        )

    def get_lfs_repo_status(self, project_key, repo):
        url = f"rest/git-lfs/admin/projects/{project_key}/repos/{repo}/enabled"
        return self.get(url)

    def set_lfs_repo_status(self, project_key, repo, enable=True):
        url = f"rest/git-lfs/admin/projects/{project_key}/repos/{repo}/enabled"
        if enable:
            return self.put(url)
        else:
            return self.delete(url)

    def _url_repo_conditions(self, project_key, repo_key):
        return "{}/conditions".format(
            self._url_repo(
                project_key,
                repo_key,
                api_root="rest/default-reviewers",
                api_version="1.0",
            )
        )

    def get_repo_conditions(self, project_key, repo_key):
        """
        Request type: GET
        Return a page of defaults conditions with reviewers list (type REPOSITORY or PROJECT)
        that have been configured for this repository slug inside project specified.
        For further information visit:

            https://docs.atlassian.com/bitbucket-server/rest/5.16.0/bitbucket-default-reviewers-rest.html#idm52264928992

        :projectKey: str- project key involved
        :repoKey: str - repo key involved
        :return:
        """
        url = self._url_repo_conditions(project_key, repo_key)
        return self.get(url) or {}

    def get_repo_project_conditions(self, project_key, repo_key):
        """
        Request type: GET
        Return a page of repository conditions (only type PROJECT) with reviewers list associated
        that have been configured for this repository slug inside project specified.
        For further information visit:

            https://docs.atlassian.com/bitbucket-server/rest/5.16.0/bitbucket-default-reviewers-rest.html#idm52264928992

        :projectKey: str- project key involved
        :repoKey: str - repo key involved
        :return:
        """
        response = self.get_repo_conditions(project_key, repo_key)
        return [condition for condition in response if condition["scope"]["type"] == "PROJECT"]

    def get_repo_repo_conditions(self, project_key, repo_key):
        """
        Request type: GET
        Return a page of repository conditions (only type REPOSITORY) with reviewers list associated
        that have been configured for this repository slug inside project specified.
        For further information visit:

            https://docs.atlassian.com/bitbucket-server/rest/5.16.0/bitbucket-default-reviewers-rest.html#idm52264928992

        :projectKey: str- project key involved
        :repoKey: str - repo key involved
        :return:
        """
        response = self.get_repo_conditions(project_key, repo_key)
        return [condition for condition in response if condition["scope"]["type"] == "REPOSITORY"]

    def _url_repo_condition(self, project_key, repo_key, id_condition=None):
        return "{}/condition/{}".format(
            self._url_repo(
                project_key,
                repo_key,
                api_root="rest/default-reviewers",
                api_version="1.0",
            ),
            "" if id_condition is None else str(id_condition),
        )

    def get_repo_condition(self, project_key, repo_key, id_condition):
        """
        Request type: GET
        Return a specific condition with reviewers list
        that have been configured for this repository slug inside project specified.
        For further information visit:

            https://docs.atlassian.com/bitbucket-server/rest/5.16.0/bitbucket-default-reviewers-rest.html#idm52264927632

        :projectKey: str- project key involved
        :repoKey: str - repo key involved
        :idCondition: int - condition id involved
        :return:
        """
        url = self._url_repo_condition(project_key, repo_key, id_condition)
        return self.get(url) or {}

    def create_repo_condition(self, project_key, repo_key, condition):
        """
        Request type: POST
        Create a new condition for this repository slug inside project specified.
        For further information visit:

            https://docs.atlassian.com/bitbucket-server/rest/5.16.0/bitbucket-default-reviewers-rest.html#idm52264908128

        :projectKey: str- project key involved
        :repoKey: str - repo key involved
        :data: condition: dictionary object
        :example condition:
            ::

                '{"sourceMatcher":
                    {"id":"any",
                    "type":{"id":"ANY_REF"}},
                    "targetMatcher":{"id":"refs/heads/master","type":{"id":"BRANCH"}},
                    "reviewers":[{"id": 12}],"requiredApprovals":"0"
                }'

        :return:
        """
        url = self._url_repo_condition(project_key, repo_key)
        return self.post(url, data=condition) or {}

    def update_repo_condition(self, project_key, repo_key, condition, id_condition):
        """
        Request type: PUT
        Update a specific condition for this repository slug inside project.
        For further information visit:

            https://docs.atlassian.com/bitbucket-server/rest/5.16.0/bitbucket-default-reviewers-rest.html#idm52264927632

        :projectKey: str- project key involved
        :repoKey: str - repo key involved
        :idCondition: int - condition id involved
        :data: condition: dictionary object
        :example condition:
            ::

                '{"sourceMatcher":
                    {"id":"any",
                    "type":{"id":"ANY_REF"}},
                    "targetMatcher":{"id":"refs/heads/master","type":{"id":"BRANCH"}},
                    "reviewers":[{"id": 12}],"requiredApprovals":"0"
                }'

        :return:
        """
        url = self._url_repo_condition(project_key, repo_key, id_condition)
        return self.put(url, data=condition) or {}

    def delete_repo_condition(self, project_key, repo_key, id_condition):
        """
        Delete a specific condition for this repository slug inside project.
        For further information visit:

            https://docs.atlassian.com/bitbucket-server/rest/5.16.0/bitbucket-default-reviewers-rest.html#idm8287339888

        Request type: DELETE

        :projectKey: str- project key involved
        :repoKey: str - repo key involved
        :idCondition: int - condition id involved
        :return:
        """
        url = self._url_repo_condition(project_key, repo_key, id_condition)
        return self.delete(url) or {}

    def download_repo_archive(
        self,
        project_key,
        repository_slug,
        dest_fd,
        at=None,
        filename=None,
        format=None,
        path=None,
        prefix=None,
        chunk_size=128,
    ):
        """
        Downloads a repository archive.
        Note that the data is written to the specified file-like object,
        rather than simply being returned.
        For further information visit:

           https://docs.atlassian.com/bitbucket-server/rest/7.13.0/bitbucket-rest.html#idp199

        :param project_key:
        :param repository_slug:
        :param dest_fd: a file-like object to which the archive will be written
        :param at: string: Optional, the commit to download an archive of; if not supplied,
                         an archive of the default branch is downloaded
        :param filename: string: Optional, a filename to include the "Content-Disposition" header
        :param format: string: Optional, the format to stream the archive in; must be one of: zip, tar, tar.gz or tgz.
                    If not specified, then the archive will be in zip format.
        :param path: string: Optional, path to include in the streamed archive
        :param prefix: string: Optional, a prefix to apply to all entries in the streamed archive;
                    if the supplied prefix does not end with a trailing /, one will be added automatically
        :param chunk_size: int: Optional, download chunk size. Defeault is 128
        :raises HTTPError: If Bitbucket answers with an error. Nothing is written to dest_fd then.
        """
        url = f"{self._url_repo(project_key, repository_slug)}/archive"
        params = {}
        if at is not None:
            params["at"] = at
        if filename is not None:
            params["filename"] = filename
        if format is not None:
            params["format"] = format
        if path is not None:
            params["path"] = path
        if prefix is not None:
            params["prefix"] = prefix
        headers = {"Accept": "*/*"}
        response = self.get(url, params=params, headers=headers, advanced_mode=True)
        # advanced_mode skips the status check, and an error body must not end up in dest_fd.
        self.raise_for_status(response)
        for chunk in response.iter_content(chunk_size=chunk_size):
            dest_fd.write(chunk)

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def get_repositories(self, workspace, role=None, query=None, sort=None):
        """
        Get all repositories in a workspace.

        :param workspace:
        :param role: Filters the result based on the authenticated user's role on each repository.
                      One of: member, contributor, admin, owner
        :param query: Query string to narrow down the response.
        :param sort: Field by which the results should be sorted.
        """
        return [
            r.data
            for r in Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.each(role=role, q=query, sort=sort)
        ]

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def get_pipelines(self, workspace, repository_slug, number=10, sort_by="-created_on"):
        """
        Get information about latest pipelines runs.

        :param workspace:
        :param repository_slug:
        :param sort_by:
        :param number: number of pipelines to fetch
        :param :sort_by: optional key to sort available pipelines for
        :return: List of pipeline data
        """
        values = []
        for p in (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .pipelines.each(sort=sort_by)
        ):
            values.append(p.data)
            if len(values) == number:
                break

        return values

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def trigger_pipeline(
        self,
        workspace,
        repository_slug,
        branch="master",
        revision=None,
        name=None,
    ):
        """
        Trigger a new pipeline. The following options are possible (1 and 2
        trigger the pipeline that the branch is associated with in the Pipelines
        configuration):
        1. Latest revision of a branch (specify ``branch``)
        2. Specific revision on a branch (additionally specify ``revision``)
        3. Specific pipeline (additionally specify ``name``)

        :return: the initiated pipeline; or error information
        """
        return (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .pipelines.trigger(branch=branch, commit=revision, pattern=name)
            .data
        )

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def get_pipeline(self, workspace, repository_slug, uuid):
        """
        Get information about the pipeline specified by ``uuid``.

        :param workspace:
        :param repository_slug:
        :param uuid: Pipeline identifier (with surrounding {}; NOT the build number)
        """
        return (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .pipelines.get(uuid)
            .data
        )

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def stop_pipeline(self, workspace, repository_slug, uuid):
        """
        Stop the pipeline specified by ``uuid``.

        :param workspace:
        :param repository_slug:
        :param uuid: Pipeline identifier (with surrounding {}; NOT the build number)

        See the documentation for the meaning of response status codes.
        """
        return (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .pipelines.get(uuid)
            .stop()
        )

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def get_pipeline_steps(self, workspace, repository_slug, uuid):
        """
        Get information about the steps of the pipeline specified by ``uuid``.

        :param workspace:
        :param repository_slug:
        :param uuid: Pipeline identifier (with surrounding {}; NOT the build number)
        """
        values = []
        for s in (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .pipelines.get(uuid)
            .steps()
        ):
            values.append(s.data)

        return values

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def get_pipeline_step(self, workspace, repository_slug, pipeline_uuid, step_uuid):
        """
        Get information about a step of a pipeline, specified by respective UUIDs.

        :param workspace:
        :param repository_slug:
        :param pipeline_uuid: Pipeline identifier (with surrounding {}; NOT the build number)
        :param step_uuid: Step identifier (with surrounding {})
        """
        return (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .pipelines.get(pipeline_uuid)
            .step(step_uuid)
            .data
        )

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def get_pipeline_step_log(self, workspace, repository_slug, pipeline_uuid, step_uuid):
        """
        Get log of a step of a pipeline, specified by respective UUIDs.

        :param workspace:
        :param repository_slug:
        :param pipeline_uuid: Pipeline identifier (with surrounding {}; NOT the build number)
        :param step_uuid: Step identifier (with surrounding {})
        :return: byte string log
        """
        return (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .pipelines.get(pipeline_uuid)
            .step(step_uuid)
            .log()
        )

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def create_issue(
        self,
        workspace,
        repository_slug,
        title,
        description="",
        kind="bug",
        priority="major",
    ):
        """
        Create a new issue in the issue tracker of the given repository.

        :param workspace:
        :param repository_slug:
        :param title:
        :param description:
        :param kind: one of: bug, enhancement, proposal, task
        :param priority: one of: trivial, minor, major, critical, blocker
        """
        return (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .issues.create(
                title=title,
                description=description,
                kind=kind,
                priority=priority,
            )
            .data
        )

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def get_issues(self, workspace, repository_slug, sort_by=None, query=None):
        """
        Get information about the issues tracked in the given repository. By
        default, the issues are sorted by ID in descending order.

        :param workspace:
        :param repository_slug:
        :param sort_by: optional key to sort available issues for
        :param query: optional query to filter available issues for. See
          https://developer.atlassian.com/bitbucket/api/2/reference/meta/filtering
          for an overview

        :return: List of issues (direct, i.e. without the 'values' key)
        """
        values = []
        for p in (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .issues.each(q=query, sort=sort_by)
        ):
            values.append(p.data)

        return values

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def get_issue(self, workspace, repository_slug, id):
        """
        Get the issue specified by ``id``.
        """
        return (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .issues.get(id)
            .data
        )

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def update_issue(self, workspace, repository_slug, id, **fields):
        """
        Update the ``fields`` of the issue specified by ``id``.
        Consult the official API documentation for valid fields.
        """
        return (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .issues.get(id)
            .update(**fields)
            .data
        )

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def delete_issue(self, workspace, repository_slug, id):
        """
        Delete the issue specified by ``id``.
        """
        return (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .issues.get(id)
            .delete()
        )

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def add_branch_restriction(
        self,
        workspace,
        repository_slug,
        kind,
        branch_match_kind="glob",
        branch_pattern="*",
        branch_type=None,
        users=None,
        groups=None,
        value=None,
    ):
        """
        Add a new branch restriction.

        :param workspace:
        :param repository_slug:
        :param value:
        :param kind: One of require_tasks_to_be_completed, force, restrict_merges,
                      enforce_merge_checks, require_approvals_to_merge, delete,
                      require_all_dependencies_merged, push, require_passing_builds_to_merge,
                      reset_pullrequest_approvals_on_change, require_default_reviewer_approvals_to_merge
        :param branch_match_kind: branching_model or glob, if branching_model use
                      param branch_type otherwise branch_pattern.
        :param branch_pattern: A glob specifying the branch this restriction should
                      apply to (supports * as wildcard).
        :param branch_type: The branch type specifies the branches this restriction
                      should apply to. One of: feature, bugfix, release, hotfix, development, production.
        :param users: List of user objects that are excluded from the restriction.
                        Minimal: {"username": "<username>"}
        :param groups: List of group objects that are excluded from the restriction.
                        Minimal: {"owner": {"username": "<teamname>"}, "slug": "<groupslug>"}
        """
        return (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .branch_restrictions.create(
                kind,
                branch_match_kind=branch_match_kind,
                branch_pattern=branch_pattern,
                branch_type=branch_type,
                users=users,
                groups=groups,
                value=value,
            )
            .data
        )

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def get_branch_restrictions(self, workspace, repository_slug, kind=None, pattern=None, number=10):
        """
        Get all branch permissions.
        """
        values = []
        for p in (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .branch_restrictions.each(kind=kind, pattern=pattern)
        ):
            values.append(p.data)
            if len(values) == number:
                break

        return values

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def update_branch_restriction(self, workspace, repository_slug, id, **fields):
        """
        Update an existing branch restriction identified by ``id``.
        Consult the official API documentation for valid fields.
        """
        return (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .branch_restrictions.get(id)
            .update(**fields)
            .data
        )

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def delete_branch_restriction(self, workspace, repository_slug, id):
        """
        Delete an existing branch restriction identified by ``id``.
        """
        return (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .branch_restrictions.get(id)
            .delete()
        )

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def add_default_reviewer(self, workspace, repository_slug, user):
        """
        Add user as default reviewer to the repository.
        Can safely be called multiple times with the same user, only adds once.

        :param workspace:
        :param repository_slug:
        :param user: The username or account UUID to add as default_reviewer.
        """
        return (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .default_reviewers.add(user)
            .data
        )

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def get_default_reviewers(self, workspace, repository_slug, number=10):
        """
        Get all default reviewers for the repository.
        """
        values = []
        for p in (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .default_reviewers.each()
        ):
            values.append(p.data)
            if len(values) == number:
                break

        return values

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def is_default_reviewer(self, workspace, repository_slug, user):
        """
        Check if the user is a default reviewer of the repository.

        :param workspace:
        :param repository_slug:
        :param user: The username or account UUID to check.
        :return: True if present, False if not.
        """
        if (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .default_reviewers.get(user)
            is None
        ):
            return False

        return True

    @deprecated(
        version="2.0.2",
        reason="Use atlassian.bitbucket.cloud instead of atlassian.bitbucket",
    )
    def delete_default_reviewer(self, workspace, repository_slug, user):
        """
        Remove user as default reviewer from the repository.

        :param repository_slug:
        :param workspace:
        :param user: The username or account UUID to delete as default reviewer.
        """
        return (
            Cloud(self.url, **self._new_session_args)
            .workspaces.get(workspace)
            .repositories.get(repository_slug)
            .default_reviewers.get(user)
            .delete()
        )
