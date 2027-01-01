# coding=utf-8
from unittest.mock import patch

import pytest

from atlassian import Jira


@pytest.mark.parametrize(
    "actor_type, param",
    [
        ("user", "user"),
        ("group", "group"),
        ("atlassian-user-role-actor", "user"),
        ("atlassian-group-role-actor", "group"),
    ],
)
def test_delete_project_actors_sends_the_actor(actor_type, param):
    jira = Jira(url="https://jira.example.com", username="user", password="password")
    with patch.object(jira, "delete") as delete:
        jira.delete_project_actors("KEY", 10002, "bob", actor_type)

    delete.assert_called_once_with("rest/api/2/project/KEY/role/10002", params={param: "bob"})
