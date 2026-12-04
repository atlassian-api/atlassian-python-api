Portfolio / Advanced Roadmaps
=============================

The ``Portfolio`` client covers Portfolio for Jira / Advanced Roadmaps on
Jira Server and Data Center. On Jira Cloud use the plan methods of
``JiraCloud`` (``get_plans``, ``create_plan``, ``update_plan``, ...).

.. code-block:: python

    from atlassian import Portfolio

    portfolio = Portfolio(
        url="https://jira.example.com",
        username="admin",
        password="password",
    )

Plans, programs and non-working days
------------------------------------

These methods use the public ``rest/jpo-api/1.0`` API
(`reference <https://docs.atlassian.com/portfolio-for-jira-server/REST/2.13.0/jpo/>`_).

.. code-block:: python

    # List plans. The server returns one plan per page unless size is given.
    portfolio.get_plans(page=1, size=50)
    portfolio.get_plans(ids=[10, 11])
    portfolio.get_plans_count()
    portfolio.plans_exist([10, 11])
    portfolio.get_plan_by_id(10)

    # Create a plan from a template and return its id
    plan_id = portfolio.create_plan(
        "Project X",
        data={"planTeams": [3, 4], "timeZone": "Europe/London", "globalSprintLength": 14},
    )

    # Update a plan: start from the current plan to keep the other fields
    plan = portfolio.get_plan_by_id(plan_id)
    plan["excludedVersions"] = [10200]
    portfolio.update_plan(plan_id, plan)
    portfolio.delete_plan(plan_id)

    # Programs
    program_id = portfolio.create_program("Release train A", owner="jsmith", description="ART A")
    portfolio.get_programs(page=1, size=50)
    portfolio.get_programs_count()
    portfolio.get_program(program_id)
    portfolio.update_program(program_id, {"title": "Release train A2"})
    portfolio.delete_program(program_id)

    # Non-working days of a plan (start and end in epoch milliseconds)
    day_id = portfolio.create_non_working_day(plan_id, "Holiday", 1767225600000, 1767312000000)
    portfolio.get_plan_non_working_days(plan_id)
    portfolio.delete_non_working_day(day_id)

Plan details
------------

These methods use the ``rest/roadmap/1.0`` API of the plan given as
``plan_id`` when the client is created.

.. code-block:: python

    portfolio = Portfolio(plan_id=10, url="https://jira.example.com", username="admin", password="password")

    portfolio.get_plan()
    portfolio.get_teams()
    portfolio.get_stages()
    portfolio.get_streams()
    portfolio.get_themes()
    portfolio.get_config()
    portfolio.get_jql_issues("project = PRJ", limit=500)
