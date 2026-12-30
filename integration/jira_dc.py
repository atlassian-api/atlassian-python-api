"""Exercise persisted state in a new Jira Service Management Data Center instance."""

import pytest
from requests import HTTPError

from atlassian import AssetsDataCenter, Insight

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def project(jira):
    created = jira.create_project_from_raw_json(
        {
            "key": "REG",
            "name": "Regression",
            "projectTypeKey": "business",
            "projectTemplateKey": "com.atlassian.jira-core-project-templates:jira-core-project-management",
            "lead": jira.myself()["name"],
        }
    )
    return created["key"]


@pytest.fixture
def issue(jira, project):
    created = jira.issue_create(
        {"project": {"key": project}, "summary": "Original", "issuetype": {"name": "Task"}, "labels": ["keep"]}
    )
    return created["key"]


def test_edit_and_delete_issue(jira, issue):
    jira.issue_update(issue, fields={"summary": "Updated"}, update={"labels": [{"add": "new"}]})
    saved = jira.issue(issue, fields="summary,labels")["fields"]
    assert saved["summary"] == "Updated"
    assert set(saved["labels"]) == {"keep", "new"}

    jira.delete_issue(issue)
    with pytest.raises(HTTPError) as error:
        jira.issue(issue)
    assert error.value.response.status_code == 404


def test_edit_filter_preserves_omitted_description(jira):
    created = jira.create_filter("Release", "ORDER BY created DESC", description="Before")
    filter_id = created["id"]
    jira.edit_filter(filter_id, "Renamed")
    saved = jira.get_filter(filter_id)
    assert saved["name"] == "Renamed"
    assert saved["description"] == "Before"
    jira.edit_filter(filter_id, "Renamed", description="After")
    assert jira.get_filter(filter_id)["description"] == "After"


def test_worklog_lookup_excludes_other_entries(jira, issue):
    first = jira.issue_add_json_worklog(issue, {"timeSpentSeconds": 600})
    second = jira.issue_add_json_worklog(issue, {"timeSpentSeconds": 900})
    entries = jira.issue_get_all_worklogs(issue)
    assert {item["id"]: item["timeSpentSeconds"] for item in entries} == {first["id"]: 600, second["id"]: 900}
    selected = jira.get_worklogs([int(second["id"])])
    assert [entry["id"] for entry in selected] == [second["id"]]


@pytest.fixture(scope="module")
def equipment(jira, project):
    assets = AssetsDataCenter(jira.url, session=jira.session)
    schema = assets.post("rest/assets/1.0/objectschema/create", data={"name": "Inventory", "objectSchemaKey": "INV"})
    kind = assets.create_object_type(
        {"objectSchemaId": schema["id"], "iconId": assets.get_all_global_icons()[0]["id"], "name": "Laptop"}
    )
    label = next(attr["id"] for attr in assets.get_object_type_attributes(kind["id"]) if attr["label"])
    objects = [
        assets.create_object(kind["id"], [{"objectTypeAttributeId": label, "objectAttributeValues": [{"value": name}]}])
        for name in ("First", "Second")
    ]
    field = jira.create_custom_field("Equipment", "com.riadalabs.jira.plugins.insight:rlabs-customfield-object-multi")
    screen_name = f"{project}: Project Management Edit/View Issue Screen"
    screen_id = next(screen["id"] for screen in jira.get_all_screens() if screen["name"] == screen_name)
    jira.add_field(field["id"], screen_id, jira.get_screen_tabs(screen_id)[0]["id"])
    return field["id"], [obj["objectKey"] for obj in objects]


def test_append_assets_keeps_existing_equipment(jira, issue, equipment):
    field, (first, second) = equipment
    jira.issue_update(issue, fields={}, update={field: [{"set": [{"key": first}]}]})
    jira.issue_update(issue, fields={}, update={field: [{"add": [{"key": second}]}]})
    assert set(jira.issue_field_value(issue, field)) == {f"First ({first})", f"Second ({second})"}


@pytest.mark.parametrize(
    "options, expected",
    [({"add": True}, ["First", "Second"]), ({}, ["Second"])],
    ids=["add", "default"],
)
def test_update_issue_insight_field_when_already_set(jira, issue, equipment, options, expected):
    field, (first, second) = equipment
    names = {"First": f"First ({first})", "Second": f"Second ({second})"}
    jira.issue_update(issue, fields={}, update={field: [{"set": [{"key": first}]}]})
    assert jira.issue_field_value(issue, field) == [names["First"]]

    insight = Insight(jira.url, session=jira.session)
    insight.update_issue_insight_field(issue, field, [second], **options)
    assert sorted(jira.issue_field_value(issue, field)) == [names[name] for name in expected]
