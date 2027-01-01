Jira module
===========

Get issues from jql search result with all related fields
---------------------------------------------------------

.. code-block:: python

    jql_request = 'project = DEMO AND status NOT IN (Closed, Resolved) ORDER BY issuekey'
    issues = jira.jql(jql_request)
    print(issues)

    # Or if dealing with pagination
    issues = []
    isLast = False
    nextPageToken = None

    while not isLast:
        response = jira.enhanced_jql(jql_request, fields="id,summary" nextPageToken=nextPageToken, expand='names')
        issues.extend(response.get('issues'))
        isLast = response.get('isLast')
        if not isLast:
            nextPageToken = response.get('nextPageToken')

    # Check issues against JQL
    # Checks whether one or more issues would be returned by one or more JQL queries.
    jira.match_jql(issue_ids, jqls)

    # Maximum number of results a search request can return
    jira.get_search_limit_max_result_window()

    # Maximum number of aggregation buckets a search request can return
    jira.get_search_limit_max_aggregation_buckets()

    # Look up search errors for a JQL snippet (Jira Server/Data Center)
    jira.get_search_error_lookup(query=None)

Reindex Jira
------------

.. code-block:: python

    # Reindexing Jira
    jira.reindex()

    # Reindex status
    jira.reindex_status()

    # Reindex type
    jira.reindex_with_type(indexing_type="BACKGROUND_PREFERRED")
    """
    FOREGROUND - runs a lock/full reindexing
    BACKGROUND - runs a background reindexing.
                 If JIRA fails to finish the background reindexing, respond with 409 Conflict (error message).
    BACKGROUND_PREFERRED  - If possible do a background reindexing.
                            If it's not possible (due to an inconsistent index), do a foreground reindexing.
    """

    # Reindex progress (Jira returns 404 when no reindex is running)
    jira.get_reindex_progress()

    # Status of a reindex request
    jira.get_reindex_request(request_id)

    # Indexing summary for the node
    jira.get_index_summary()

Workflow transition rule configurations (Server/Data Center)
------------------------------------------------------------

Jira Server 8.13 and compatible Data Center releases expose transition-rule
configuration through the v2 REST route.  Use the explicit Server client; the
Cloud client has a separate implementation and authorization model.

.. code-block:: python

    from atlassian.jira import JiraServer

    jira = JiraServer("https://jira.example.com", token="personal-access-token")
    rules = jira.get_workflow_transition_rule_configurations(
        types=["postfunction", "validator"],
        workflow_names="Release workflow",
        draft=False,
    )

    for workflow in rules["values"]:
        print(workflow)

Bulk issue retrieval
--------------------

``bulk_issue`` follows Jira search pages by default, so long issue-key lists
are not silently limited by the server's configured page size.  Set
``fetch_all=False`` to receive only the first REST response.

.. code-block:: python

    result, invalid_keys = jira.bulk_issue(
        ["DEMO-1", "DEMO-2", "DEMO-3"],
        fields=["summary", "status"],
    )
    for issue in result["issues"]:
        print(issue["key"])

Manage Permissions
------------------

.. code-block:: python

    # Get permissions
    jira.permissions(permissions, project_id=None, project_key=None, issue_id=None, issue_key=None,)

    # Get all permissions
    jira.get_all_permissions()

Application properties
----------------------

.. code-block:: python

    # Get an application property
    jira.get_property(key=None, permission_level=None, key_filter=None)

    # Set an application property
    jira.set_property(property_id, value)

    # Returns the properties that are displayed on the "General Configuration > Advanced Settings" page.
    jira.get_advanced_settings()

Application roles
-----------------

.. code-block:: python

    # List every application role. Jira Server returns an ETag header that can
    # be supplied to the update call as ``if_match``.
    roles = jira.get_all_application_roles()

    # Retrieve an individual role.
    jira.get_application_role("jira-software")

    # Update only groups/defaultGroups. The role key/name cannot be changed.
    jira.update_application_roles(
        [{"key": "jira-software", "groups": ["jira-software-users"]}],
        if_match='"application-role-etag"',
    )

Manage users
------------

.. code-block:: python

    # Get myself
    jira.myself()

    # Get user
    jira.user(account_id)

    # Remove user
    jira.user_remove(username)

    # Deactivate user. Works from 8.3.0 release
    jira.user_deactivate(username)

    # Get web sudo cookies using normal http request
    jira.user_get_websudo()

    # Fuzzy search using emailAddress or displayName for Jira Cloud
    jira.user_find_by_user_string(query="a.user@example.com", start=0, limit=50, include_inactive_users=False)
    jira.user_find_by_user_string(query="a.user", start=0, limit=50, include_inactive_users=False)
    jira.user_find_by_user_string(query="a user")
    jira.user_find_by_user_string(account_id="a-users-account-id")
    # for DC edition
    jira.user_find_by_user_string(username="a.user")
    jira.user_find_by_user_string(username="a user")
    jira.user_find_by_user_string(username="a")

    # Get groups of a user. This API is only available for Jira Cloud platform.
    jira.get_user_groups(account_id)

    # Get a preference of the current user (Jira Server/Data Center)
    jira.get_my_preferences(key="timezone")

    # Set preferences of the current user
    jira.set_my_preferences(data={"key": "timezone", "value": "Europe/Berlin"})

    # Get the avatars of a user, by username or user key
    jira.get_user_avatars(username=None, key=None)

    # List all users with cursor-based pagination
    jira.get_user_list(cursor=None, max_results=100)

    # Get the password policy of the instance
    jira.get_password_policy()

Manage groups
-------------

.. code-block:: python

    # Create a group
    jira.create_group(name)

    # Delete a group
    # If you delete a group and content is restricted to that group, the content will be hidden from all users
    # To prevent this, use this parameter to specify a different group to transfer the restrictions
    # (comments and worklogs only) to
    jira.remove_group(name, swap_group=None)

    # Get all users from group
    jira.get_all_users_from_group(group, include_inactive_users=False, start=0, limit=50)

    # Add given user to a group
    jira.add_user_to_group(username=None, group_name=None, account_id=None)

    # Remove given user from a group
    jira.remove_user_from_group(username=None, group_name=None, account_id=None)

Manage projects
---------------

.. code-block:: python

    # Get all projects
    # Returns all projects which are visible for the currently logged in user.
    jira.projects(included_archived=None, expand=None)

    # Get all project alternative call
    # Returns all projects which are visible for the currently logged in user.
    jira.get_all_projects(included_archived=None, expand=None)

    # Get all projects only for Jira Cloud
    # Returns all projects which are visible for the currently logged in user.
    jira.projects_from_cloud(included_archived=None, expand=None)

    # Get one page of projects
    # Returns a paginated list of projects visible for the currently logged in user.
    # Use the url formatting to get a specific page as shown here:
    # url = f"{self.resource_url("project/search")}?startAt={start_at}&maxResults={max_results}"
    # Defaults to the first page, which returns a nextPage url when available.
    jira.projects_paginated(included_archived=None, expand=None, url=None)

    # Get all projects only for Jira Server
    # Returns all projects which are visible for the currently logged in user.
    jira.projects_from_server(included_archived=None, expand=None)

    # Get projects the user is allowed to see, for the project picker
    jira.get_projects_picker()

    # Delete project
    jira.delete_project(key)

    # Archive Project
    jira.archive_project(key)

    # Get project
    jira.project(key, expand=None)

    # Get project info
    jira.get_project(key, expand=None)

    # Get project components using project key
    jira.get_project_components(key)

    # Get a full representation of a the specified project's versions
    jira.get_project_versions(key, expand=None)

    # Returns all versions for the specified project. Results are paginated.
    # Results can be ordered by the following fields: sequence, name, startDate, releaseDate.
    # Results can be filtered by the following fields: query, status.
    jira.get_project_versions_paginated(key, start=None, limit=None, order_by=None, expand=None, query=None, status=None)

    # Add a version to a Jira Server/Data Center project
    jira.add_version(
        project_key=key,
        project_id=project_id,
        version={
            "name": "TestVersion",
            "description": "Just a test description",
            "released": False,
            "archived": False,
        },
    )

    # Jira Cloud requires the numeric project ID and uses REST v3
    jira.add_version(
        project_id=10000,
        version={"name": "TestVersion", "description": "Just a test description"},
    )

    # Update an existing version
    jira.update_version(version, name=None, description=None, is_archived=None, is_released=None, start_date=None, release_date=None)

    # Delete a version and move its fix and affected references to other
    # versions in the same project. Omitting either target clears those
    # references instead of moving them.
    jira.delete_version("10001", moved_fixed="10002", move_affected="10003")

    # Remote links of a version (Jira Server/Data Center)
    jira.get_version_remote_links(version_id)
    jira.get_version_remote_link(version_id, link_id)

    # Create a remote link for a version; obj is the application-specific link payload
    jira.create_version_remote_link(version_id, global_id, relationship, obj)

    # Delete a remote link of a version
    jira.delete_version_remote_link(version_id, link_id)

    # Get project leaders
    jira.project_leaders()

    # Get last project issuekey
    jira.get_project_issuekey_last(project)

    # Get all project issue keys.
    # JIRA Cloud API can return up to  100 results  in one API call.
    # If your project has more than 100 issues see following community discussion:
    # https://community.atlassian.com/t5/Jira-Software-questions/Is-there-a-limit-to-the-number-of-quot-items-quot-returned-from/qaq-p/1317195
    jira.get_project_issuekey_all(project)

    # Get project issues count
    jira.get_project_issues_count(project)

    # Get all project issues
    jira.get_all_project_issues(project, fields='*all', start=100, limit=500)

    # Get all assignable users for project
    jira.get_all_assignable_users_for_project(project_key, start=0, limit=50)

    # Update a project
    jira.update_project(project_key, data, expand='lead,description')

    # Get project permission scheme
    # Use 'expand' to get details (default is None)
    jira.get_project_permission_scheme(project_id_or_key, expand='permissions,user,group,projectRole,field,all')

    # Assign a permission scheme. On Jira Cloud this uses the v3 JSON endpoint;
    # the caller needs the Administer Jira global permission.
    jira.assign_project_permission_scheme(project_id_or_key, permission_scheme_id)

    # Get the issue security scheme for project.
    # Returned if the user has the administrator permission or if the scheme is used in a project in which the
    # user has the administrative permission.
    # Use only_levels=True for get the only levels entries
    jira.get_project_issue_security_scheme(project_id_or_key, only_levels=False)

    # Resource for associating notification schemes and projects.
    # Gets a notification scheme associated with the project.
    # Follow the documentation of /notificationscheme/{id} resource for all details about returned value.
    # Use 'expand' to get details (default is None)  possible values are notificationSchemeEvents,user,group,projectRole,field,all
    jira.get_priority_scheme_of_project(project_key_or_id, expand=None)

    # Returns a list of active users who have browse permission for a project that matches the search string for username.
    # Using " " string (space) for username gives All the active users who have browse permission for a project
    jira.get_users_with_browse_permission_to_a_project(username, issue_key=None, project_key=None, start=0, limit=100)

    # Returns active users that match the username search string and have ALL the given permissions
    # (comma separated keys, e.g. "BROWSE_PROJECTS,ASSIGNABLE_USER") for a project or an issue.
    # Uses rest/api/2/user/permission/search. On Jira Cloud use
    # JiraCloud.find_users_with_all_permissions(permissions=..., project_key=..., query=...)
    jira.get_user_with_permission_by_project("BROWSE_PROJECTS", username="john", project_key="ABC", start=0, limit=50)

    # Get existing custom fields or find by filter
    jira.get_custom_fields(search=None, start=1, limit=50):

    # Returns a full representation of a Custom Field Option that has the given id.
    option_id = 10001
    jira.get_custom_field_option(option_id)

    # Returns full list of Custom Field Options in a specified project.
    field_id = 10000
    project_id = 1234
    jira.get_custom_field_options(field_id, project_id, issue_type_id=None)

Manage issues
-------------

.. code-block:: python

    # Get issue by key
    jira.issue(key)

    # Get issue field value
    jira.issue_field_value(key, field)

    # Update issue field
    fields = {'summary': 'New summary'}
    jira.update_issue_field(key, fields, notify_users=True)

    # Bulk update issue field
    jira.bulk_update_issue_field(key_list, fields="*all")

    # Append value to issue field
    field = "customfield_10000"
    value = {"name": "username"}
    jira.issue_field_value_append(issue_id_or_key, field, value, notify_users=True)

    # Check issue exists
    jira.issue_exists(issue_key)

    # Check issue deleted
    jira.issue_deleted(issue_key)

    # Update issue fields and history metadata
    issue_key="PROJECT-123",
    fields={"summary": "Updated summary", "priority": {"id": "2"}},
    update={
        "labels": [{"add": "triaged"}, {"remove": "blocker"}],
        "timetracking": [{"edit": {"originalEstimate": "2d", "remainingEstimate": "1d"}}]
    },
    history_metadata={
        "activityDescription": "Updated via API",
        "actor": {"id": "user123", "type": "application-user"},
        "type": "custom-update"
    },
    properties=[
        {"key": "customKey1", "value": "Custom Value 1"}
    ]
    jira.issue_update(issue_key: str, fields: Union[str, dict], update: dict = None, history_metadata: dict = None, properties: list = None, notify_users: bool = True)

    # Assign issue to user
    jira.assign_issue(issue_key, account_id)

    # Create issue
    jira.issue_create(fields)

    # A non-empty issuekey means update only. Jira can return 404 for an
    # inaccessible issue, so a failed update never creates a replacement.
    # The input dictionary is unchanged. Omit issuekey to create an issue.
    jira.issue_create_or_update({"issuekey": "FOO-1", "summary": "New title"})
    jira.issue_create_or_update({"project": {"key": "FOO"}, "issuetype": {"name": "Task"}, "summary": "New task"})

    # Get issue transitions
    jira.get_issue_transitions(issue_key)

    # Get issue status change log
    jira.get_issue_status_changelog(issue_key)

    # Get status ID from name
    jira.get_status_id_from_name(status_name)

    # Get transition id to status name (matches target status, then transition name;
    # case-insensitive, surrounding whitespace ignored). Returns None if nothing matches
    jira.get_transition_id_to_status_name(issue_key, status_name)

    # Transition issue
    jira.issue_transition(issue_key, status)

    # Set issue status (status_name may be the target status or the transition name);
    # raises ValueError if no available transition matches
    jira.set_issue_status(issue_key, status_name, fields=None)

    # Set issue status by transition_id
    jira.set_issue_status_by_transition_id(issue_key, transition_id)

    # Get issue status
    jira.get_issue_status(issue_key)

    # Get Issue Link
    jira.get_issue_link(link_id)

    # Get Issue Edit Meta
    jira.issue_editmeta(issue_key)

    # Get the subtasks of an issue
    jira.get_subtasks(issue_id_or_key)

    # Creates an issue or a sub-task from a JSON representation
    jira.create_issue(fields, update_history=None, history=None)
    example:
                fields = dict(summary='Into The Night',
                              project = dict(key='APA'),
                              issuetype = dict(name='Story')
                              )
                update = dict(issuelinks={
                    "add": {
                        "type": {
                            "name": "Child-Issue"
                            },
                        "inwardIssue": {
                            "key": "ISSUE-KEY"
                            }
                        }
                    }
                )
                jira.create_issue(fields=fields, update=update)

    # Get issue create meta, deprecated on Cloud and from Jira 9.0
    jira.issue_createmeta(project, expand="projects.issuetypes.fields")

    # Get create metadata issue types for a project
    jira.issue_createmeta_issuetypes(project, start=None, limit=None)

    # Get create field metadata for a project and issue type id
    jira.issue_createmeta_fieldtypes(project, issue_type_id, start=None, limit=None)

    # Create Issue Link
    data = {
            "type": {"name": "Duplicate" },
            "inwardIssue": { "key": "HSP-1"},
            "outwardIssue": {"key": "MKY-1"},
            "comment": { "body": "Linked related issue!",
                         "visibility": { "type": "group", "value": "jira-software-users" }
            }
    }
    jira.create_issue_link(data)

    # Remove Issue Link
    jira.remove_issue_link(link_id)

    # Create or Update Issue Remote Links
    jira.create_or_update_issue_remote_links(issue_key, link_url, title, global_id=None, relationship=None, icon_url=None, icon_title=None, status_resolved=False)

    # Get Issue Remote Link by link ID
    jira.get_issue_remote_link_by_id(issue_key, link_id)

    # Update Issue Remote Link by link ID
    jira.update_issue_remote_link_by_id(issue_key, link_id, url, title, global_id=None, relationship=None)

    # Delete Issue Remote Links
    jira.delete_issue_remote_link_by_id(issue_key, link_id)

    # Export Issues to csv
    jira.csv(jql, all_fields=False)

    # Add watcher to an issue
    jira.issue_add_watcher(issue_key, user)

    # Remove watcher from an issue
    jira.issue_delete_watcher(issue_key, user)

    # Get watchers for an issue
    jira.issue_get_watchers(issue_key)

    # Archive an issue
    jira.issue_archive(issue_id_or_key)

    # Restore an issue
    jira.issue_restore(issue_id_or_key)

    # Add Comments
    jira.issue_add_comment(issue_id_or_key, "This is a sample comment string.")

    # Add a comment and pin it to the top of the issue (Data Center with pinned comments)
    jira.issue_add_comment(issue_id_or_key, "Read this first", pin=True)

    # Pin or unpin an existing comment (Data Center; Jira Cloud has no REST endpoint for this)
    jira.issue_pin_comment(issue_id_or_key, comment_id)
    jira.issue_unpin_comment(issue_id_or_key, comment_id)

    # Get all pinned comments on an issue (Data Center)
    jira.get_pinned_comments(issue_id_or_key)

    # Edit Comments
    jira.issue_edit_comment(issue_key, comment_id, comment, visibility=None, notify_users=True)

    # Issue Comments
    jira.issue_get_comments(issue_id_or_key)

    # Get issue comment by id
    jira.issue_get_comment(issue_id_or_key, comment_id)

    # Get comments over all issues by ids
    jira.issues_get_comments_by_id(comment_id, [comment_id...])

    # Newest comments by a user across issues (Jira Server/Data Center), newest first.
    # user=None means the current user; days filters issue update time, not comment time;
    # text is a case-insensitive regex on the comment body.
    jira.recent_comments(user=None, days=90, limit=10, text=None, project=None)

    # Get change history for an issue
    # On Jira Server/Data Center start/limit are applied to the returned histories;
    # advanced_mode=True returns the raw requests.Response
    jira.get_issue_changelog(issue_key, start=None, limit=None, advanced_mode=None)

    # Get property keys from an issue
    jira.get_issue_property_keys(issue_key)

    # Set issue property
    data = { "Foo": "Bar" }
    jira.set_issue_property(issue_key, property_key, data)

    # Get issue property
    jira.get_issue_property(issue_key, property_key)

    # Delete issue property
    jira.delete_issue_property(issue_key, property_key)

    # Get one page of worklogs for an issue (startAt, maxResults, total, worklogs)
    # started_after/started_before are UNIX timestamps in milliseconds (Jira Cloud)
    jira.issue_get_worklog(issue_key, start=None, limit=None, started_after=None, started_before=None)

    # Get all worklogs for an issue, following the pages
    jira.issue_get_all_worklogs(issue_key, started_after=None, started_before=None)

    # Find changed worklogs across issues. Pass Unix milliseconds, not
    # seconds. The integer or numeric string is sent unchanged, including 0.
    jira.get_updated_worklogs(since=1700000000123, expand="properties")
    jira.get_deleted_worklogs(since=1700000000123)

    # Create a new worklog entry for an issue
    # started is a date string in the format %Y-%m-%dT%H:%M:%S.000+0000%z
    jira.issue_worklog(issue_key, started, time_in_sec)

    # Development information (commits, branches, pull requests, builds) of an issue.
    # Uses the internal dev-status API of the Jira UI; a key is resolved to the numeric issue id.
    jira.get_issue_dev_status_summary(issue_key)
    # application_type: stash (Bitbucket Server/DC), bitbucket, github, githube, gitlab, ...
    # data_type: repository (commits, default), pullrequest, branch, build
    jira.get_issue_dev_status_detail(issue_key, application_type, data_type="repository")

    # Example: list the commits linked to an issue from Bitbucket Server/Data Center
    detail = jira.get_issue_dev_status_detail(issue_key, "stash", data_type="repository")
    for instance in detail["detail"]:
        for repository in instance["repositories"]:
            for commit in repository["commits"]:
                print(repository["name"], commit["displayId"], commit["message"])

    # Scrap regex matches from issue description and comments:
    jira.scrap_regex_from_issue(issue_key, regex)

    # Get a list that contains the tree structure of the root issue, with all subtasks and inward linked issues.
    # (!) Function only returns child issues from the same Jira instance or from an instance to which the API key has access.
    # :param issue_key: Jira issue key
    # :param tree: list to store the tree structure for recursion. Do not change it.
    # :param depth: current depth of the tree for recursion. Do not change it.
    # :return: list of dictionaries containing the tree structure. Dictionary element contains a key (parent issue) and value (child issue).
    jira.get_issue_tree_recursive(issue_key, tree=[], depth=0)

    # Returns full information about visible fields that can be autocompleted in JQL.
    jira.get_autocomplete_data()

    # Returns auto complete suggestions for JQL search.
    field_name = "Custom Field"
    jira.get_autocomplete_suggestion(field_name, field_value=None, predicate_name=None, predicate_value=None)

Dates, times and time zones
---------------------------

Jira returns date-time fields (``created``, ``updated``, ``resolutiondate``,
worklog ``started``, custom date-time fields, ...) as ISO-8601 strings with the
offset of the Jira instance (Server/Data Center) or of the site default time
zone (Cloud), e.g. ``2024-07-08T10:15:30.000+0300``. The time zone in the
user's profile is applied only to the user interface and to the display
strings of ``expand="renderedFields"``; the library returns the values
unchanged.

The value is the correct point in time, so it can be converted to the user's
time zone, which ``myself()`` returns as an IANA name such as
``Europe/Berlin``:

.. code-block:: python

    from datetime import datetime
    from zoneinfo import ZoneInfo

    user_tz = ZoneInfo(jira.myself()["timeZone"])

    def to_user_tz(value):
        # Jira omits the milliseconds in some fields
        for fmt in ("%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z"):
            try:
                return datetime.strptime(value, fmt).astimezone(user_tz)
            except ValueError:
                pass
        raise ValueError(f"Not a Jira date-time: {value!r}")

    issue = jira.issue("ABC-1", fields="created,updated")
    print(to_user_tz(issue["fields"]["created"]))

On Python 3.11 and later, ``datetime.fromisoformat(value)`` parses these values
as well. Date-only fields such as ``duedate`` (``2024-07-08``) have no time and
no time zone.

Epic Issues
-------------

*Uses the Jira Agile API*

.. code-block:: python

    # Move issues to backlog
    jira.move_issues_to_backlog(issue_keys)

    # Add issues to backlog
    jira.add_issues_to_backlog(issue_keys)

    # Get agile board by filter id
    jira.get_agile_board_by_filter_id(filter_id)

    # Issues within an Epic (one page; page with start/limit, filter with jql)
    jira.epic_issues(epic_key, fields="*all", expand=None, start=0, limit=None, jql=None)

    # Returns all epics from the board, for the given board Id.
    # This only includes epics that the user has permission to view.
    # Note, if the user does not have permission to view the board, no epics will be returned at all.
    jira.get_epics(board_id, done=False, start=0, limit=50, )

    # Returns all issues that belong to an epic on the board,
    # for the given epic Id and the board Id.
    # This only includes issues that the user has permission to view.
    # Issues returned from this resource include Agile fields, like sprint, closedSprints, flagged, and epic.
    # By default, the returned issues are ordered by rank.
    jira.get_issues_for_epic(board_id, epic_id, jql="", validate_query="", fields="*all", expand="", start=0, limit=50, )

    # Get epic by ID or key
    jira.get_epic(epic_id_or_key)

    # Partially update an epic (fields not present are not updated)
    jira.update_partially_epic(epic_id_or_key, data={"name": "New name", "done": True})

    # Get all issues that belong to an epic, for a given epic ID or key
    jira.get_issues_in_epic(epic_id_or_key, jql="", validate_query="", fields="*all", expand="", start=0, limit=50)

    # Move issues to an epic (link them to the epic). This uses the Agile API, so it works even when
    # the "Epic Link" field is not on the edit screen, where update_issue_field() fails with
    # "Field ... cannot be set. It is not on the appropriate screen, or unknown."
    jira.move_issues_to_epic(epic_id_or_key, issues_list)

    # Update the rank of an epic
    jira.rank_epics(epic_id_or_key, rank_before_epic=None, rank_after_epic=None, rank_custom_field_id=None)

    # Get all issues that do not belong to any epic
    jira.get_issues_not_in_epic(jql="", validate_query="", fields="*all", expand="", start=0, limit=50)

    # Remove issues from any epic
    jira.remove_issues_from_epic(issues_list)

    # Get a single issue including Agile fields (sprint, closedSprints, flagged, epic)
    jira.get_agile_issue(issue_id_or_key, fields="*all", expand=None, update_history=False)

    # Get the estimation of an issue for a given board
    jira.get_issue_estimation(issue_id_or_key, board_id)

    # Set the estimation of an issue for a given board
    jira.set_issue_estimation(issue_id_or_key, board_id, value)

Manage Boards
-------------

.. code-block:: python

   # Board
    # Creates a new board. Board name, type and filter Id is required.
    jira.create_agile_board(name, type, filter_id, location=None)

    # Returns all boards.
    # This only includes boards that the user has permission to view.
    jira.get_all_agile_boards(board_name=None, project_key=None, board_type=None, start=0, limit=50)

    # Delete agile board by id
    jira.delete_agile_board(board_id)

    # Get agile board by id
    jira.get_agile_board(board_id)

    # Get issues for backlog
    jira.get_issues_for_board(board_id, start_at=0, max_results=50, jql=None,
                              validate_query=True, fields=None, expand=None,
                              override_screen_security=None, override_editable_flag=None)

    # Get issues for board
    jira.get_issues_for_board(board_id, jql, fields="*all", start=0, limit=None, expand=None)

    # Get agile board configuration by board id
    jira.get_agile_board_configuration(board_id)

    # Gets a list of all the board properties
    jira.get_agile_board_properties(board_id)

    # Sets the value of the specified board's property.
    jira.set_agile_board_property(board_id, property_key)

    # Get Agile board property
    jira.get_agile_board_property(board_id, property_key)

    # Delete Agile board property
    jira.delete_agile_board_property(board_id, property_key)

    # Get Agile board refined velocity
    jira.get_agile_board_refined_velocity(board_id)

    # Set Agile board refined velocity
    jira.set_agile_board_refined_velocity(board_id, refined_velocity)

Manage Sprints
--------------

.. code-block:: python

    # Get all sprints from board
    jira.get_all_sprints_from_board(board_id, state=None, start=0, limit=50)

    # Get all issues for sprint in board
    jira.get_all_issues_for_sprint_in_board(board_id, state=None, start=0, limit=50)

    # Get all versions for sprint in board
    jira.get_all_versions_from_board(board_id, released="true", start=0, limit=50)

    # Create sprint
    jira.create_sprint(sprint_name, origin_board_id,  start_datetime, end_datetime, goal)

    # Rename sprint
    jira.rename_sprint(sprint_id, name, start_date, end_date)

    # Add/Move Issues to sprint
    jira.add_issues_to_sprint(sprint_id, issues_list)

    # Fully update a sprint
    jira.update_sprint(sprint_id, data={"name": "Sprint 2"})

    # Partially update a sprint
    jira.update_partially_sprint(sprint_id, data={"name": "new name"})

    # Swap two sprints that are scheduled on the same board
    jira.swap_sprint(sprint_id, sprint_to_swap_with)

    # Unmap sprints from boards (experimental)
    jira.unmap_sprints(sprint_ids)

    # Unmap all sprints from boards (experimental)
    jira.unmap_all_sprints()

    # Get the keys of all sprint properties
    jira.get_sprint_properties(sprint_id)

    # Get a sprint property value
    jira.get_sprint_property(sprint_id, property_key)

    # Set a sprint property value
    jira.set_sprint_property(sprint_id, property_key, value)

    # Delete a sprint property
    jira.delete_sprint_property(sprint_id, property_key)


Manage dashboards
-----------------

.. code-block:: python

    # Get dashboard by ID
    jira.get_dashboard(dashboard_id)

Attachments actions
-------------------

.. code-block:: python

    # Add attachment to issue
    jira.add_attachment(issue_key, filename)

    # Add attachment (IO Object) to issue
    jira.add_attachment_object(issue_key, attachment)

    # Add an in-memory attachment (e.g. io.BytesIO) to issue with a file name
    jira.add_attachment_object(issue_key, attachment, filename="report.csv")

    # Gets the binary raw data of single attachment in bytes.
    jira.get_attachment_content(attachment_id)

    # Download attachments from the issue
    # For both methods, if path is None, current working directory is used.
    # zip file name is in following format: "<issue id>_attachments.zip"

    # This method downloads zip file compressed from Jira server side.
    # Best when total attachment size is less than 1 GB.
    # Returns a message indicating the result of the download operation.
    jira.download_issue_attachments(issue_key, path=None, overwrite=False)

    # This method downloads individual files and compresses zip file locally.
    # Best when total attachment size is greater than 1 GB.
    # Returns the file path of created zip file.
    jira.get_all_attachment_contents(issue_key, path=None, overwrite=False)

    # Get list of attachment names and ids from issue
    jira.get_attachments_ids_from_issue(issue_key)

Manage components
-----------------

.. code-block:: python

    # Get component
    jira.component(component_id)

    # Create component
    jira.create_component(component)

    # Update component
    jira.update_component(component, component_id)

    # Delete component
    jira.delete_component(component_id)

    # Get one page of the components of a project
    jira.get_components_paginated(project_id_or_key, start_at=0, max_results=50)

Issue types, priorities, statuses and resolutions
-------------------------------------------------

.. code-block:: python

    # Paginated lists (Jira Server/Data Center)
    jira.get_issue_types_paginated(start_at=0, max_results=50)
    jira.get_priorities_paginated(start_at=0, max_results=50)
    jira.get_statuses_paginated(start_at=0, max_results=50)
    jira.get_resolutions_paginated(start_at=0, max_results=50)

Email templates
---------------

.. code-block:: python

    # Download the email templates of the instance as a ZIP archive (bytes)
    with open("email-templates.zip", "wb") as f:
        f.write(jira.get_email_templates())

    # Get the email template types
    jira.get_email_template_types()

Upload Jira plugin
------------------

.. code-block:: python

    upload_plugin(plugin_path)

Issue link types
----------------
.. code-block:: python

    # Get Issue link types
    jira.get_issue_link_types():

    # Create Issue link types
    jira.create_issue_link_type(data):
    """Create a new issue link type.
        :param data:
                {
                    "name": "Duplicate",
                    "inward": "Duplicated by",
                    "outward": "Duplicates"
                }
    """

    # Get issue link type by id
    jira.get_issue_link_type(issue_link_type_id):

    # Delete issue link type
    jira.delete_issue_link_type(issue_link_type_id):

    # Update issue link type
    jira.update_issue_link_type(issue_link_type_id, data):

Issue security schemes
----------------------
.. code-block:: python

    # Get all security schemes.
    # Returned if the user has the administrator permission or if the scheme is used in a project in which the
    # user has the administrative permission.
    jira.get_issue_security_schemes()

    # Get issue security scheme.
    # Returned if the user has the administrator permission or if the scheme is used in a project in which the
    # user has the administrative permission.
    # Use only_levels=True for get the only levels entries
    jira.get_issue_security_scheme(scheme_id, only_levels=False)

Cluster methods (only for DC edition)
-------------------------------------
.. code-block:: python

    # Get all cluster nodes.
    jira.get_cluster_all_nodes()

    # Request current index from node (the request is processed asynchronously).
    jira.request_current_index_from_node(node_id)

    # Get cluster nodes where alive = True
    jira.get_cluster_alive_nodes()

    # Change the node's state to offline if the node is reporting as active, but is not alive
    jira.set_node_to_offline(node_id)

    #  Delete the node from the cluster if state of node is OFFLINE
    jira.delete_cluster_node(node_id)


Health checks methods (only for on-prem edition)
------------------------------------------------
.. code-block:: python

    # Get health status of Jira.
    jira.health_check()

    # Health check: Duplicate user accounts detail
    jira.duplicated_account_checks_detail()

    # Health check: Duplicate user accounts by flush
    jira.duplicated_account_checks_flush()

    # Health check: Duplicate user accounts count
    jira.duplicated_account_checks_count()

TEMPO
----------------------
.. code-block:: python

    # Find existing worklogs with the search parameters.
    # Look at the tempo docs for additional information:
    # https://www.tempo.io/server-api-documentation/timesheets#operation/searchWorklogs
    # NOTE: check if you are using correct types for the parameters!
    #     :param date_from: string From Date
    #     :param date_to: string To Date
    #     :param worker: Array of strings
    #     :param taskId: Array of integers
    #     :param taskKey: Array of strings
    #     :param projectId: Array of integers
    #     :param projectKey: Array of strings
    #     :param teamId: Array of integers
    #     :param roleId: Array of integers
    #     :param accountId: Array of integers
    #     :param accountKey: Array of strings
    #     :param filterId: Array of integers
    #     :param customerId: Array of integers
    #     :param categoryId: Array of integers
    #     :param categoryTypeId: Array of integers
    #     :param epicKey: Array of strings
    #     :param updatedFrom: string
    #     :param includeSubtasks: boolean
    #     :param pageNo: integer
    #     :param maxResults: integer
    #     :param offset: integer
    jira.tempo_4_timesheets_find_worklogs(date_from=None, date_to=None, **params)

    # :PRIVATE:
    # Get Tempo timesheet worklog by issue key or id.
    jira.tempo_timesheets_get_worklogs_by_issue(issue)
