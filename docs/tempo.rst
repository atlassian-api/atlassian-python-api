Tempo API
=========

The Tempo API client provides access to both Tempo Cloud and Tempo Server APIs
within Atlassian instances.

Overview
--------

This implementation provides two main client types:

- **TempoCloud**: For Tempo Cloud instances (hosted by Atlassian)
- **TempoServer**: For Tempo Server instances (self-hosted)

The Tempo Cloud client is based on the official OpenAPI specification,
while the Tempo Server client provides access to various server-side API
modules.

Installation
------------

The Tempo clients are included with the main atlassian-python-api package:

.. code-block:: python

    from atlassian import TempoCloud, TempoServer

Tempo Cloud
-----------

The Tempo Cloud client provides access to Tempo's cloud-based time tracking
and project management capabilities.

Basic Usage
-----------
Initialize the Tempo Cloud client against the public Tempo API v4 base:

.. code-block:: python

    tempo = TempoCloud(
        url="https://api.tempo.io/4",
        token="your-tempo-api-token",
    )

The client defaults to the public v4 base ``url="https://api.tempo.io/4"``;
the retired ``rest/tempo-timesheets/4`` root is no longer used. Method paths
such as ``worklogs`` are joined to ``url``, so a custom ``url`` (for example
a regional base, see below) must include the ``/4`` suffix.

Authentication
--------------

Tempo Cloud uses API tokens for authentication. Generate a token from your
Tempo Cloud settings:

1. Go to your Tempo Cloud instance
2. Navigate to **Settings** → **Integrations** → **API Keys**
3. Create a new API key
4. Use the generated token in your client initialization

API Endpoints
-------------

The Tempo Cloud client provides access to the following endpoints.

Account Management
------------------

.. code-block:: python

    # Get all accounts
    accounts = tempo.get_accounts()

    # Get specific account
    account = tempo.get_account(account_id)

    # Create new account
    new_account = tempo.create_account({
        "name": "Client Project",
        "key": "CLIENT",
        "status": "ACTIVE"
    })

    # Update account
    updated_account = tempo.update_account(account_id, {
        "name": "Updated Project Name"
    })

    # Delete account
    tempo.delete_account(account_id)

Worklog Management
------------------
.. code-block:: python

    # Get all worklogs
    worklogs = tempo.get_worklogs()

    # Get specific worklog
    worklog = tempo.get_worklog(worklog_id)

    # Create new worklog
    new_worklog = tempo.create_worklog({
        "issueKey": "PROJ-123",
        "timeSpentSeconds": 3600,  # 1 hour
        "dateCreated": "2024-01-15",
        "description": "Development work"
    })

    # Update worklog
    updated_worklog = tempo.update_worklog(worklog_id, {
        "timeSpentSeconds": 7200  # 2 hours
    })

    # Delete worklog
    tempo.delete_worklog(worklog_id)

Schedule and User Management
----------------------------
The schedule and user helpers (``get_schedules``, ``get_schedule``,
``create_schedule``, ``update_schedule``, ``delete_schedule``, ``get_users``,
``get_user``, ``get_user_schedule`` and ``get_user_worklogs``) are deprecated
since 5.0.7: Tempo API v4 has no ``/4/schedules`` or ``/4/users`` routes. Use
the v4 routes named in the deprecation messages instead:

.. code-block:: python

    # User schedule (replaces get_user_schedule)
    user_schedule = tempo.get("user-schedule")

    # Worklogs of one user (replaces get_user_worklogs)
    user_worklogs = tempo.get(f"worklogs/user/{account_id}")

Team Management
---------------
.. code-block:: python

    # Get all teams
    teams = tempo.get_teams()

    # Get specific team
    team = tempo.get_team(team_id)

    # Create new team
    new_team = tempo.create_team({
        "name": "Development Team",
        "description": "Software development team"
    })

    # Update team
    updated_team = tempo.update_team(team_id, {
        "name": "Updated Team Name"
    })

    # Delete team
    tempo.delete_team(team_id)

    # Get team members
    team_members = tempo.get_team_members(team_id)

``add_team_member`` and ``remove_team_member`` are deprecated since 5.0.7;
manage memberships through the v4 ``team-memberships`` route instead:

.. code-block:: python

    # Team memberships (replaces add_team_member/remove_team_member)
    memberships = tempo.get("team-memberships")

Project Management
------------------
.. code-block:: python

    # Get all projects
    projects = tempo.get_projects()

    # Get specific project
    project = tempo.get_project(project_id)

    # Get project worklogs (replaces deprecated get_project_worklogs)
    project_worklogs = tempo.get(f"worklogs/project/{project_id}")

Customer Management
-------------------
.. code-block:: python

    # Get all customers
    customers = tempo.get_customers()

    # Get specific customer
    customer = tempo.get_customer(customer_id)

    # Create new customer
    new_customer = tempo.create_customer({
        "name": "Acme Corporation",
        "description": "Enterprise software client"
    })

    # Update customer
    updated_customer = tempo.update_customer(customer_id, {
        "name": "Updated Customer Name"
    })

    # Delete customer
    tempo.delete_customer(customer_id)

Holidays
--------
``get_holidays``, ``get_holiday``, ``create_holiday``, ``update_holiday`` and
``delete_holiday`` are deprecated since 5.0.7: Tempo API v4 has no
``/4/holidays`` route. Holidays are read per holiday scheme:

.. code-block:: python

    # Holidays of a holiday scheme (replaces get_holidays)
    holidays = tempo.get(f"holiday-schemes/{scheme_id}/holidays")

Deprecated Methods
------------------
The following ``TempoCloud`` methods are deprecated since 5.0.7 because their
routes do not exist in Tempo API v4. They are kept for backwards compatibility
and emit a ``DeprecationWarning`` when called:

- Schedules: ``get_schedules``, ``get_schedule``, ``create_schedule``,
  ``update_schedule``, ``delete_schedule`` (no ``/4/schedules`` route)
- Users: ``get_users``, ``get_user`` (no ``/4/users`` route),
  ``get_user_schedule`` (use ``/4/user-schedule``),
  ``get_user_worklogs`` (use ``/4/worklogs/user/{accountId}``)
- Teams: ``add_team_member``, ``remove_team_member``
  (use ``/4/team-memberships``)
- Projects: ``get_project_worklogs``
  (use ``/4/worklogs/project/{projectId}``)
- Activities: ``get_activities``, ``get_activity``, ``create_activity``,
  ``update_activity``, ``delete_activity`` (no ``/4/activities`` route)
- Holidays: ``get_holidays``, ``get_holiday``, ``create_holiday``,
  ``update_holiday``, ``delete_holiday``
  (use ``/4/holiday-schemes/{id}/holidays``)
- Reports: ``generate_report`` (see ``/4/reports/costs-and-revenues``),
  ``get_report_status``, ``download_report`` (no v4 route)
- Utilities: ``get_metadata``, ``get_health`` (no v4 route)

Tempo Server
------------

The Tempo Server client provides access to various server-side API modules
for self-hosted Tempo instances.

Basic Usage
-----------
Initialize the base Tempo Server client:

.. code-block:: python

    tempo = TempoServer(
        url="https://your-tempo-server.com",
        token="your-tempo-api-token",
        cloud=False
    )

Specialized Client Classes
---------------------------
For specific functionality, use the specialized client classes:

Accounts API
------------
.. code-block:: python

    from atlassian.tempo import TempoServerAccounts

    accounts_client = TempoServerAccounts(
        url="https://your-tempo-server.com",
        token="your-tempo-api-token"
    )

    # Get all accounts
    accounts = accounts_client.get_accounts()

    # Create new account
    new_account = accounts_client.create_account({
        "name": "New Account",
        "key": "NEW"
    })

Teams API
---------
.. code-block:: python

    from atlassian.tempo import TempoServerTeams

    teams_client = TempoServerTeams(
        url="https://your-tempo-server.com",
        token="your-tempo-api-token"
    )

    # Get all teams
    teams = teams_client.get_teams()

    # Create new team
    new_team = teams_client.create_team({
        "name": "New Team",
        "description": "Team description"
    })

    # Add member to team
    teams_client.add_team_member(team_id, user_id)

Planner API
-----------
.. code-block:: python

    from atlassian.tempo import TempoServerPlanner

    planner_client = TempoServerPlanner(
        url="https://your-tempo-server.com",
        token="your-tempo-api-token"
    )

    # Get all plans
    plans = planner_client.get_plans()

    # Create new plan
    new_plan = planner_client.create_plan({
        "name": "New Plan",
        "description": "Plan description"
    })

    # Get plan assignments
    assignments = planner_client.get_plan_assignments(plan_id)

Budgets API
-----------
.. code-block:: python

    from atlassian.tempo import TempoServerBudgets

    budgets_client = TempoServerBudgets(
        url="https://your-tempo-server.com",
        token="your-tempo-api-token"
    )

    # Get all budgets
    budgets = budgets_client.get_budgets()

    # Create new budget
    new_budget = budgets_client.create_budget({
        "name": "New Budget",
        "amount": 10000
    })

    # Get budget allocations
    allocations = budgets_client.get_budget_allocations(budget_id)

Timesheets API
--------------
.. code-block:: python

    from atlassian.tempo import TempoServerTimesheets

    timesheets_client = TempoServerTimesheets(
        url="https://your-tempo-server.com",
        token="your-tempo-api-token"
    )

    # Get all timesheets
    timesheets = timesheets_client.get_timesheets()

    # Create new timesheet
    new_timesheet = timesheets_client.create_timesheet({
        "name": "New Timesheet",
        "userId": 1
    })

    # Submit timesheet for approval
    timesheets_client.submit_timesheet(timesheet_id)

    # Approve timesheet
    timesheets_client.approve_timesheet(timesheet_id)

    # Reject timesheet
    timesheets_client.reject_timesheet(timesheet_id, "Invalid entries")

Servlet API
-----------
.. code-block:: python

    from atlassian.tempo import TempoServerServlet

    servlet_client = TempoServerServlet(
        url="https://your-tempo-server.com",
        token="your-tempo-api-token"
    )

    # Get all worklogs
    worklogs = servlet_client.get_worklogs()

    # Create new worklog
    new_worklog = servlet_client.create_worklog({
        "issueKey": "TEST-1",
        "timeSpentSeconds": 3600
    })

    # Get worklog attributes
    attributes = servlet_client.get_worklog_attributes(worklog_id)

    # Update worklog attributes
    servlet_client.update_worklog_attributes(worklog_id, {
        "attribute1": "value1"
    })

Events API
----------
.. code-block:: python

    from atlassian.tempo import TempoServerEvents

    events_client = TempoServerEvents(
        url="https://your-tempo-server.com",
        token="your-tempo-api-token"
    )

    # Get all events
    events = events_client.get_events()

    # Create new event
    new_event = events_client.create_event({
        "type": "worklog_created",
        "data": {"worklogId": 1}
    })

    # Get event subscriptions
    subscriptions = events_client.get_event_subscriptions()

    # Create event subscription
    new_subscription = events_client.create_event_subscription({
        "eventType": "worklog_created",
        "url": "https://webhook.url"
    })

API Configuration
-----------------
Both Cloud and Server clients support various configuration options:

.. code-block:: python

    tempo = TempoCloud(
        url="https://api.tempo.io/4",
        token="your-tempo-api-token",
        timeout=75,
        verify_ssl=True,
        proxies={"http": "http://proxy:8080"},
        backoff_and_retry=True,
        max_backoff_retries=1000
    )

Regional Endpoints
------------------
For Tempo Cloud, you can use regional v4 endpoints:

- **Europe**: ``https://api.eu.tempo.io/4``
- **Americas**: ``https://api.us.tempo.io/4``
- **Global**: ``https://api.tempo.io/4``

.. code-block:: python

    # For European clients
    tempo_eu = TempoCloud(
        url="https://api.eu.tempo.io/4",
        token="your-tempo-api-token"
    )

    # For American clients
    tempo_us = TempoCloud(
        url="https://api.us.tempo.io/4",
        token="your-tempo-api-token"
    )

Error Handling
--------------
Both clients include proper error handling for common HTTP status codes:

.. code-block:: python

    try:
        accounts = tempo.get_accounts()
    except Exception as e:
        if "401" in str(e):
            print("Authentication failed. Check your API token.")
        elif "403" in str(e):
            print("Access denied. Check your permissions.")
        elif "404" in str(e):
            print("Resource not found.")
        elif "429" in str(e):
            print("Rate limited. Wait before retrying.")
        else:
            print(f"Unexpected error: {e}")

Rate Limiting
-------------
Both Tempo Cloud and Server APIs have rate limiting. The clients automatically
handle retries for rate-limited requests (status code 429).

Examples
--------

See the `examples/tempo/` directory for complete working examples:

- `tempo_cloud_example.py` - Cloud API usage
- `tempo_server_example.py` - Server API usage
- `tempo_integration_example.py` - Combined usage

API Reference
-------------

For detailed API documentation, visit:

- **Tempo Cloud**: `Tempo Cloud API Documentation <https://apidocs.tempo.io/>`_
- **Tempo Server**: `Tempo Server API Documentation <https://www.tempo.io/server-api-documentation>`_

Class Reference
---------------

.. autoclass:: atlassian.tempo.TempoCloud
   :members:
   :undoc-members:
   :show-inheritance:

.. autoclass:: atlassian.tempo.TempoServer
   :members:
   :undoc-members:
   :show-inheritance:

.. autoclass:: atlassian.tempo.TempoServerAccounts
   :members:
   :undoc-members:
   :show-inheritance:

.. autoclass:: atlassian.tempo.TempoServerTeams
   :members:
   :undoc-members:
   :show-inheritance:

.. autoclass:: atlassian.tempo.TempoServerPlanner
   :members:
   :undoc-members:
   :show-inheritance:

.. autoclass:: atlassian.tempo.TempoServerBudgets
   :members:
   :undoc-members:
   :show-inheritance:

.. autoclass:: atlassian.tempo.TempoServerTimesheets
   :members:
   :undoc-members:
   :show-inheritance:

.. autoclass:: atlassian.tempo.TempoServerServlet
   :members:
   :undoc-members:
   :show-inheritance:

.. autoclass:: atlassian.tempo.TempoServerEvents
   :members:
   :undoc-members:
   :show-inheritance:
