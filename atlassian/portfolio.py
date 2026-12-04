# coding=utf-8
import logging

from .rest_client import AtlassianRestAPI

log = logging.getLogger(__name__)


class Portfolio(AtlassianRestAPI):
    """Portfolio for Jira / Advanced Roadmaps (Server and Data Center).

    ``plan_id`` is used by the plan-scoped ``rest/roadmap/1.0`` methods
    (``get_plan``, ``get_teams``, ...). The methods for the public
    ``rest/jpo-api/1.0`` API (plans, programs, non-working days) take ids as
    arguments, so ``plan_id`` may be omitted when only those are used.
    """

    jpo_api_root = "rest/jpo-api/1.0"

    def __init__(self, plan_id=None, *args, **kwargs):
        self.plan_id = plan_id
        super(Portfolio, self).__init__(*args, **kwargs)

    def get_epic(self, epic):
        key = [x.get("link", None) for x in epic.get("links", [])]
        estimates = self.get_estimates_dict(epic["estimates"])
        estimates.update(Total=sum(estimates.values()))
        team_id = epic.get("teamId", None)
        return {
            "title": epic.get("title", None),
            "team": self.get_team_name(team_id) if team_id else None,
            "description": epic.get("description", None),
            "issuekey": key[0] if key else None,
            "estimates": estimates,
        }

    def get_plan(self):
        url = f"rest/roadmap/1.0/plans/{self.plan_id}.json"
        return self.get(url)

    def get_stages(self):
        url = f"rest/roadmap/1.0/plans/{self.plan_id}/stages.json"
        return self.get(url)

    def get_teams(self):
        url = f"rest/roadmap/1.0/plans/{self.plan_id}/teams.json"
        return self.get(url)

    def get_team_name(self, team_id):
        all_teams = self.get_teams()["collection"]
        titles = [team["title"] for team in all_teams if team["id"] == str(team_id)]
        if not titles:
            raise ValueError(f"No team found with id {team_id}")
        return titles[0]

    def get_config(self):
        url = f"rest/roadmap/1.0/plans/{self.plan_id}/config.json"
        return self.get(url)

    def get_persons(self):
        url = f"rest/roadmap/1.0/plans/{self.plan_id}/persons.json"
        return self.get(url)

    def get_streams(self):
        url = f"rest/roadmap/1.0/plans/{self.plan_id}/streams.json"
        return self.get(url)

    def get_releases(self):
        return self.get_streams()

    def get_themes(self):
        url = f"rest/roadmap/1.0/plans/{self.plan_id}/themes.json"
        return self.get(url)

    def get_state(self):
        url = f"rest/roadmap/1.0/scheduling/{self.plan_id}/state.json"
        return self.get(url)

    def get_filter(self, limit=500):
        url = f"rest/roadmap/1.0/plans/{self.plan_id}/workitems/filter.json"
        return self.post(url, data={"limit": limit})

    def get_filters(self, query_string):
        url = "rest/roadmap/1.0/system/filters.json"
        return self.get(url, params={"queryString": query_string})

    def get_dependencies(self, workitem_id, plan_version):
        url = f"rest/roadmap/1.0/workitems/{workitem_id}/dependencies.json?planVersion={plan_version}"
        return self.get(url)

    def get_stage_name(self, stage_id):
        all_stages = self.get_stages()["collection"]
        titles = [stage["title"] for stage in all_stages if stage["id"] == str(stage_id)]
        if not titles:
            raise ValueError(f"No stage found with id {stage_id}")
        return titles[0]

    def get_estimates_dict(self, estimates):
        return {self.get_stage_name(stage["targetId"]): stage["value"] for stage in estimates["stages"]}

    def import_workitem(self, data):
        url = f"rest/roadmap/1.0/plans/bulk/{self.plan_id}/workitems.json"
        return self.post(url, data=data)

    def get_jql_issues(
        self,
        jql,
        limit=500,
        exclude_linked=True,
        estimation_method="estimates",
        epic_fetch_enabled=True,
        load_story_points=True,
    ):
        url = "rest/roadmap/1.0/system/import.json"
        data = {
            "planId": str(self.plan_id),
            "query": jql,
            "excludeLinked": exclude_linked,
            "epicFetchEnabled": epic_fetch_enabled,
            "maxResults": limit,
            "estimationMethod": estimation_method,
            "loadStoryPoints": load_story_points,
        }
        response = self.post(url, data=data)
        try:
            return response["data"]["items"]
        except (KeyError, TypeError) as error:
            raise ValueError(f"Unexpected response from Portfolio import endpoint: {response!r}") from error

    # Public API: rest/jpo-api/1.0
    # https://docs.atlassian.com/portfolio-for-jira-server/REST/2.13.0/jpo/

    def _jpo_url(self, *parts):
        return "/".join([self.jpo_api_root, *(str(part) for part in parts)])

    def _jpo_list(self, entity, page=None, size=None, ids=None):
        params = {}
        if ids is not None:
            params["ids"] = list(ids)
        if page is not None:
            params["page"] = page
        if size is not None:
            params["size"] = size
        return self.get(self._jpo_url(entity), params=params)

    def get_plans(self, page=None, size=None, ids=None):
        """
        Return plans, either one page of them or the plans with the given ids.
        The server defaults are ``page=1`` and ``size=1``, so pass ``size`` to list more.
        :param page: page number, starting at 1
        :param size: page size
        :param ids: list of plan ids to return instead of a page
        :return: list of PlanDTO
        """
        return self._jpo_list("plan", page=page, size=size, ids=ids)

    def get_plans_count(self):
        """Return the total number of plans."""
        return self.get(self._jpo_url("plan", "count"))

    def plans_exist(self, ids):
        """
        Check which of the given plan ids exist.
        :param ids: list of plan ids
        """
        return self.post(self._jpo_url("plan", "exists"), data=list(ids))

    def get_plan_by_id(self, plan_id):
        """Return the PlanDTO of a plan."""
        return self.get(self._jpo_url("plan", plan_id))

    def create_plan(self, title, data=None):
        """
        Create a plan and return its id.
        :param title: plan title
        :param data: OPTIONAL: other PlanDTO fields, e.g. ``planTeams``, ``excludedVersions``,
            ``timeZone``, ``globalSprintLength``, ``hoursPerDay``, ``weekdayConfiguration``,
            ``defaultTeamWeeklyCapacity``, ``globalDefaultVelocity``
        :return: the new plan id
        """
        return self.post(self._jpo_url("plan"), data={**(data or {}), "title": title})

    def update_plan(self, plan_id, data):
        """
        Update a plan.
        :param plan_id: plan id
        :param data: PlanDTO fields to set. Start from ``get_plan_by_id(plan_id)``
            to keep the fields you do not change.
        """
        return self.post(self._jpo_url("plan", plan_id), data={**data, "id": plan_id})

    def delete_plan(self, plan_id):
        """Delete a plan."""
        return self.delete(self._jpo_url("plan", plan_id))

    def get_programs(self, page=None, size=None, ids=None):
        """
        Return programs, either one page of them or the programs with the given ids.
        :param page: page number, starting at 1
        :param size: page size
        :param ids: list of program ids to return instead of a page
        :return: list of ProgramDTO
        """
        return self._jpo_list("program", page=page, size=size, ids=ids)

    def get_programs_count(self):
        """Return the total number of programs."""
        return self.get(self._jpo_url("program", "count"))

    def get_program(self, program_id):
        """Return the ProgramDTO of a program."""
        return self.get(self._jpo_url("program", program_id))

    def create_program(self, title, owner=None, description=None):
        """
        Create a program and return its id.
        :param title: program title
        :param owner: OPTIONAL: owner user key
        :param description: OPTIONAL: description
        :return: the new program id
        """
        data = {"title": title}
        if owner is not None:
            data["owner"] = owner
        if description is not None:
            data["description"] = description
        return self.post(self._jpo_url("program"), data=data)

    def update_program(self, program_id, data):
        """
        Update a program.
        :param program_id: program id
        :param data: ProgramDTO fields: ``title``, ``owner``, ``description``
        """
        return self.post(self._jpo_url("program", program_id), data={**data, "id": program_id})

    def delete_program(self, program_id):
        """Delete a program."""
        return self.delete(self._jpo_url("program", program_id))

    def get_plan_non_working_days(self, plan_id=None):
        """
        Return the non-working days of a plan.
        :param plan_id: OPTIONAL: plan id, defaults to the client's ``plan_id``
        """
        plan_id = self.plan_id if plan_id is None else plan_id
        if plan_id is None:
            raise ValueError("plan_id is required")
        return self.get(self._jpo_url("nonworkingday", "plan", plan_id))

    def create_non_working_day(self, plan_id, title, start, end):
        """
        Add a non-working period to a plan and return its id.
        :param plan_id: plan id
        :param title: title of the period
        :param start: start, epoch milliseconds
        :param end: end, epoch milliseconds
        """
        data = {"planId": plan_id, "title": title, "start": start, "end": end}
        return self.post(self._jpo_url("nonworkingday"), data=data)

    def delete_non_working_day(self, non_working_day_id):
        """Delete a non-working period."""
        return self.delete(self._jpo_url("nonworkingday", non_working_day_id))
