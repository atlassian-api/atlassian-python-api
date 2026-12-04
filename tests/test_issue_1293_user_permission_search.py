from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

from atlassian import Jira, JiraCloud


def _request(client, call):
    response = MagicMock(status_code=200, text="[]")
    response.json.return_value = []
    with patch.object(client._session, "request", return_value=response) as request:
        call(client)
    url = urlsplit(request.call_args.kwargs["url"])
    return url.path, {key: values[0] for key, values in parse_qs(url.query).items()}


def test_server_user_permission_search():
    path, query = _request(
        Jira("https://jira.example.com"),
        lambda jira: jira.get_user_with_permission_by_project(
            "BROWSE_PROJECTS,ASSIGNABLE_USER", username="john", project_key="ABC", start=50, limit=25
        ),
    )
    assert path == "/rest/api/2/user/permission/search"
    assert query == {
        "permissions": "BROWSE_PROJECTS,ASSIGNABLE_USER",
        "username": "john",
        "projectKey": "ABC",
        "startAt": "50",
        "maxResults": "25",
    }


def test_cloud_user_permission_search():
    path, query = _request(
        JiraCloud("https://example.atlassian.net"),
        lambda jira: jira.find_users_with_all_permissions(
            permissions="BROWSE_PROJECTS", project_key="ABC", query="john", start_at=0, max_results=50
        ),
    )
    assert path == "/rest/api/3/user/permission/search"
    assert query == {
        "permissions": "BROWSE_PROJECTS",
        "projectKey": "ABC",
        "query": "john",
        "startAt": "0",
        "maxResults": "50",
    }
