# coding: utf8
"""Tests for Jira Modules"""

from io import BytesIO
from unittest import TestCase
from unittest.mock import patch, sentinel
from urllib.parse import parse_qs, urlsplit

from requests import HTTPError, Request, Response

from atlassian import jira
from atlassian.errors import ApiNotFoundError

from .mockup import mockup_server


class TestJira(TestCase):
    def setUp(self):
        self.jira = jira.Jira(f"{mockup_server()}/jira", username="username", password="password", cloud=True)

    def test_get_issue(self):
        """Can retrieve an Issue by ID"""
        resp = self.jira.issue("FOO-123")
        self.assertEqual(resp["key"], "FOO-123")

    @patch.object(jira.Jira, "get_issue")
    def test_scrap_regex_from_issue_returns_matches(self, mock_get_issue):
        mock_get_issue.return_value = {
            "fields": {
                "description": "See FOO-1",
                "comment": {"comments": [{"body": "and FOO-22"}]},
            }
        }

        self.assertEqual(self.jira.scrap_regex_from_issue("FOO-123", r"FOO-\d+"), ["FOO-1", "FOO-22"])

    @patch.object(jira.Jira, "get_issue")
    def test_scrap_regex_from_issue_scans_comments_when_there_is_no_description(self, mock_get_issue):
        mock_get_issue.return_value = {
            "fields": {
                "description": None,
                "comment": {"comments": [{"body": "fixed in FOO-22"}]},
            }
        }

        self.assertEqual(self.jira.scrap_regex_from_issue("FOO-123", r"FOO-\d+"), ["FOO-22"])

    @patch.object(jira.Jira, "get_issue")
    def test_scrap_regex_from_issue_missing_issue_raises_not_found(self, mock_get_issue):
        response = Response()
        response.status_code = 404
        mock_get_issue.side_effect = HTTPError(response=response)

        with self.assertLogs("atlassian.jira.jira_server", level="ERROR") as logs:
            with self.assertRaises(ApiNotFoundError):
                self.jira.scrap_regex_from_issue("FOO-404", r"FOO-\d+")

        self.assertIn("FOO-404", logs.output[0])

    @patch.object(jira.Jira, "get_issue")
    def test_scrap_regex_from_issue_does_not_hide_other_http_errors(self, mock_get_issue):
        response = Response()
        response.status_code = 500
        mock_get_issue.side_effect = HTTPError(response=response)

        with self.assertRaises(HTTPError):
            self.jira.scrap_regex_from_issue("FOO-123", r"FOO-\d+")

    def test_delete_version_passes_only_requested_replacements_in_query(self):
        for cloud in (False, True):
            client = jira.Jira(mockup_server(), cloud=cloud)
            for fixed, affected, expected in (
                (None, None, {}),
                ("12", None, {"moveFixIssuesTo": ["12"]}),
                (None, "13", {"moveAffectedIssuesTo": ["13"]}),
                ("12", "13", {"moveFixIssuesTo": ["12"], "moveAffectedIssuesTo": ["13"]}),
            ):
                with self.subTest(cloud=cloud, fixed=fixed, affected=affected):
                    response = Response()
                    response.status_code = 204
                    with patch.object(client.session, "request", return_value=response) as request:
                        client.delete_version("11", moved_fixed=fixed, move_affected=affected)

                    sent = request.call_args.kwargs
                    url = urlsplit(sent["url"])
                    self.assertEqual(sent["method"], "DELETE")
                    self.assertEqual(url.path, "/rest/api/2/version/11")
                    self.assertEqual(parse_qs(url.query, keep_blank_values=True), expected)
                    self.assertIsNone(sent["data"])
                    self.assertIsNone(sent["json"])

    def test_get_issue_remote_links_supports_json_list_responses(self):
        links = self.jira.get_issue_remote_links("FOO-123")
        self.assertEqual(links[0]["id"], 10001)
        self.assertEqual(links[0]["object"]["title"], "Example")

    @patch.object(jira.Jira, "get")
    def test_is_user_in_application(self, mock_get):
        """Asks for the application roles of the user and looks for the key."""
        mock_get.return_value = {
            "self": "https://jira.example.com/rest/api/2/user?username=admin",
            "name": "admin",
            "applicationRoles": {"size": 1, "items": [{"key": "jira-software", "name": "Jira Software"}]},
        }

        self.assertTrue(self.jira.is_user_in_application("admin", "jira-software"))
        self.assertFalse(self.jira.is_user_in_application("admin", "jira-servicedesk"))
        mock_get.assert_called_with("rest/api/2/user", params={"username": "admin", "expand": "applicationRoles"})

    @patch.object(jira.Jira, "get")
    def test_get_all_application_roles(self, mock_get):
        """Lists ApplicationRoles from the Server v2 resource."""
        self.jira.get_all_application_roles()

        mock_get.assert_called_once_with("rest/api/2/applicationrole")

    @patch.object(jira.Jira, "get")
    def test_get_application_role(self, mock_get):
        """Gets one ApplicationRole from the Server v2 resource."""
        self.jira.get_application_role("jira-software")

        mock_get.assert_called_once_with("rest/api/2/applicationrole/jira-software")

    @patch.object(jira.Jira, "put")
    def test_update_application_roles_uses_etag_when_provided(self, mock_put):
        roles = [{"key": "jira-software", "groups": ["jira-software-users"]}]

        self.jira.update_application_roles(roles, if_match='"role-version"')

        self.assertEqual(mock_put.call_args.args[0], "rest/api/2/applicationrole")
        self.assertEqual(
            mock_put.call_args.kwargs["data"], '[{"key": "jira-software", "groups": ["jira-software-users"]}]'
        )
        self.assertEqual(
            mock_put.call_args.kwargs["headers"],
            {"Content-Type": "application/json", "Accept": "application/json", "If-Match": '"role-version"'},
        )

    @patch.object(jira.Jira, "post")
    def test_add_attachment_object_with_filename(self, mock_post):
        """An in-memory attachment is uploaded under the given file name."""
        attachment = BytesIO(b"id,name\n1,foo\n")

        self.jira.add_attachment_object("FOO-123", attachment, filename="report.csv")

        self.assertEqual(mock_post.call_args.args[0], "rest/api/2/issue/FOO-123/attachments")
        files = mock_post.call_args.kwargs["files"]
        self.assertEqual(files, {"file": ("report.csv", attachment)})
        body = Request("POST", "https://jira.example.com", files=files).prepare().body
        self.assertIn(b'name="file"; filename="report.csv"', body)

    @patch.object(jira.Jira, "post")
    def test_add_attachment_object_without_filename(self, mock_post):
        """Without a file name the IO object is passed through unchanged."""
        attachment = BytesIO(b"content")

        self.jira.add_attachment_object("FOO-123", attachment)

        self.assertEqual(mock_post.call_args.kwargs["files"], {"file": attachment})

    def test_get_issue_not_found(self):
        """Receive HTTP Error when Issue does not exist"""
        with self.assertRaises(HTTPError):
            self.jira.issue("FOO-321")

    @patch.object(jira.Jira, "get")
    def test_get_custom_fields_uses_query_parameter_in_cloud(self, mock_get):
        self.jira.get_custom_fields(search="Customer tier")

        self.assertEqual(
            mock_get.call_args.kwargs["params"], {"query": "Customer tier", "startAt": 1, "maxResults": 50}
        )

    def test_user_get_websudo_requests(self):
        """Mock only the session, to check what is sent after the headers and the bodies are built."""
        client = jira.Jira("https://jira.example.com", username="admin", password="secret")
        page = Response()
        page.status_code = 200
        page._content = b'<meta id="atlassian-token" name="atlassian-token" content="TOKEN">\n'
        empty = Response()
        empty.status_code = 200
        empty._content = b""

        with patch.object(client._session, "request", side_effect=[page, empty]) as mock_request:
            client.user_get_websudo()

        get, post = (call.kwargs for call in mock_request.call_args_list)
        url = "https://jira.example.com/secure/admin/WebSudoAuthenticate.jspa"
        self.assertEqual((get["method"], get["url"]), ("GET", url))
        self.assertEqual(get["headers"]["X-Atlassian-Token"], "no-check")
        self.assertIsNone(get["data"])
        self.assertIsNone(get["json"])
        self.assertEqual((post["method"], post["url"]), ("POST", url))
        self.assertEqual(post["headers"]["X-Atlassian-Token"], "no-check")
        self.assertEqual(
            parse_qs(post["data"]),
            {"webSudoPassword": ["secret"], "webSudoIsPost": ["false"], "atl_token": ["TOKEN"]},
        )

    @patch.object(jira.Jira, "get")
    def test_get_all_fields_uses_v3_for_cloud(self, mock_get):
        self.jira.get_all_fields()

        mock_get.assert_called_once_with("rest/api/3/field")

    @patch.object(jira.Jira, "get")
    def test_enhanced_jql_uses_the_cloud_v3_endpoint(self, mock_get):
        self.jira.enhanced_jql(
            "created >= -30d ORDER BY created DESC",
            fields="summary,description",
            nextPageToken="next-token",
            expand="names",
        )

        mock_get.assert_called_once_with(
            "rest/api/3/search/jql",
            params={
                "jql": "created >= -30d ORDER BY created DESC",
                "fields": "summary,description",
                "nextPageToken": "next-token",
                "expand": "names",
            },
        )

    @patch.object(jira.Jira, "get")
    def test_jql_get_list_of_tickets_returns_no_more_than_limit_in_cloud(self, mock_get):
        # Jira caps the page size, so a limit above the cap is collected from several pages
        def page(first, token):
            return {"issues": [{"key": f"FOO-{n}"} for n in range(first, first + 100)], "nextPageToken": token}

        for method in (self.jira.enhanced_jql_get_list_of_tickets, self.jira.jql_get_list_of_tickets):
            mock_get.reset_mock()
            mock_get.side_effect = [page(1, "second"), page(101, "third")]

            issues = method("project = FOO", limit=150)

            self.assertEqual([issue["key"] for issue in issues], [f"FOO-{n}" for n in range(1, 151)])
            self.assertEqual(mock_get.call_count, 2)

    @patch.object(jira.Jira, "get")
    def test_enhanced_jql_get_list_of_tickets_keeps_all_issues_for_a_negative_limit(self, mock_get):
        mock_get.return_value = {"issues": [{"key": "FOO-1"}, {"key": "FOO-2"}]}

        self.assertEqual(len(self.jira.enhanced_jql_get_list_of_tickets("project = FOO", limit=-1)), 2)

    @patch.object(jira.Jira, "get")
    def test_enhanced_jql_get_list_of_tickets_accepts_a_numeric_string_as_limit(self, mock_get):
        mock_get.return_value = {"issues": [{"key": "FOO-1"}, {"key": "FOO-2"}]}

        self.assertEqual(len(self.jira.enhanced_jql_get_list_of_tickets("project = FOO", limit="1")), 1)

    @patch.object(jira.Jira, "request")
    def test_assign_project_permission_scheme_uses_v3_json_endpoint_in_cloud(self, mock_request):
        self.jira.advanced_mode = True
        mock_request.return_value = sentinel.response

        result = self.jira.assign_project_permission_scheme("DEMO", 10000)

        self.assertIs(result, sentinel.response)
        mock_request.assert_called_once_with("PUT", path="rest/api/3/project/DEMO/permissionscheme", json={"id": 10000})

    def test_get_epic_issues(self):
        resp = self.jira.epic_issues("BAR-22")
        self.assertIsInstance(resp["issues"], list)

    def test_get_epic_issues_not_found(self):
        with self.assertRaises(HTTPError):
            self.jira.epic_issues("BAR-11")

    def test_get_issue_comments(self):
        """Can retrieve issue comments"""
        resp = self.jira.issue_get_comments("FOO-123")
        self.assertEqual(len(resp["comments"]), 2)
        self.assertEqual(resp["total"], 2)

    def test_get_issue_comment(self):
        """Can retrieve issue comments"""
        resp = self.jira.issue_get_comment("FOO-123", 10000)
        self.assertEqual(resp["body"], "Some Text comment")
        self.assertEqual(resp["id"], "10000")

    def test_get_issue_comment_not_found(self):
        """Get comment on issue by id, but not found"""
        with self.assertRaises(HTTPError):
            self.jira.epic_issues("BAR-11")

    def test_pin_issue_comment(self):
        """Can pin a comment on an issue"""
        self.jira.issue_pin_comment("FOO-123", 10000)

    def test_unpin_issue_comment(self):
        """Can unpin a comment on an issue"""
        self.jira.issue_unpin_comment("FOO-123", 10000)

    def test_post_issue_with_invalid_request(self):
        """Post an issue but receive a 400 error response"""
        with self.assertRaises(HTTPError):
            self.jira.create_issue(fields={"issuetype": "foo", "summary": "summary", "project": "project"})

    def test_post_issue_expect_failed_authentication(self):
        """Post an issue but receive a 401 error response"""
        with self.assertRaises(HTTPError):
            self.jira.create_issue(fields={"issuetype": "fail", "summary": "authentication", "project": "project"})

    def test_get_issue_property_keys(self):
        """Can retrieve issue property keys"""
        resp = self.jira.get_issue_property_keys("FOO-123")
        self.assertEqual(resp["keys"][0]["key"], "Bar1")
        self.assertEqual(
            resp["keys"][0]["self"], "https://sample.atlassian.net/rest/api/2/issue/FOO-123/properties/Bar1"
        )

    def test_get_issue_property_keys_not_found(self):
        with self.assertRaises(HTTPError):
            self.jira.get_issue_property_keys("BAR-11")

    def test_set_issue_property_create(self):
        self.jira.set_issue_property("FOO-123", "Bar2New", data={"test.id": "123456", "test.mem": "250M"})

    def test_set_issue_property_update(self):
        self.jira.set_issue_property("FOO-123", "Bar1", data={"test.id": "123456", "test.mem": "250M"})

    def test_get_issue_property(self):
        resp = self.jira.get_issue_property("FOO-123", "Bar1")
        self.assertEqual(resp["value"]["test.id"], "123")
        self.assertEqual(resp["value"]["test.time"], "1m")

    def test_get_issue_property_not_found(self):
        with self.assertRaises(HTTPError):
            self.jira.get_issue_property("FOO-123", "NotFoundBar1")
        with self.assertRaises(HTTPError):
            self.jira.get_issue_property("FOONotFound-123", "NotFoundBar1")

    def test_delete_issue_property(self):
        self.jira.delete_issue_property("FOO-123", "Bar1")

    def test_delete_issue_property_not_found(self):
        with self.assertRaises(HTTPError):
            self.jira.get_issue_property("FOO-123", "NotFoundBar1")
        with self.assertRaises(HTTPError):
            self.jira.get_issue_property("FOONotFound-123", "NotFoundBar1")

    def test_post_issue_remotelink(self):
        """Create a new remote link"""
        resp = self.jira.create_or_update_issue_remote_links(
            "FOO-123",
            "https://confluence.atlassian-python.atlassian.net/display/Test",
            "Unused link text",
        )
        self.assertEqual(resp["id"], 10000)
        self.assertEqual(
            resp["self"], "https://atlassian-python.atlassian.net/rest/api/2/issue/FOO-123/remotelink/10000"
        )
        self.assertDictEqual(resp["application"], {})

    def test_post_issue_remotelink_confluence(self):
        """Create a new Confluence remote link"""
        resp = self.jira.create_or_update_issue_remote_links(
            "FOO-123",
            "https://confluence.atlassian-python.atlassian.net/display/Test",
            "Unused link text",
            global_id="appId=00000000-0000-0000-0000-000000000000&pageId=0",
            application={
                "type": "com.atlassian.confluence",
                "name": "Confluence",
            },
        )
        self.assertEqual(resp["id"], 10000)
        self.assertEqual(
            resp["self"], "https://atlassian-python.atlassian.net/rest/api/2/issue/FOO-123/remotelink/10000"
        )
        self.assertDictEqual(
            resp["application"],
            {
                "type": "com.atlassian.confluence",
                "name": "Confluence",
            },
        )


class TestJiraAgileMethods(TestCase):
    """Route and verb coverage for the Jira Software 9.17.0 agile/1.0 API."""

    def setUp(self):
        self.jira = jira.Jira("https://example.atlassian.net")

    @patch.object(jira.Jira, "get")
    def test_get_epic(self, mock_get):
        self.jira.get_epic("BAR-1")
        mock_get.assert_called_once_with("rest/agile/1.0/epic/BAR-1")

    @patch.object(jira.Jira, "post")
    def test_update_partially_epic(self, mock_post):
        self.jira.update_partially_epic("BAR-1", {"name": "New name", "done": True})
        mock_post.assert_called_once_with("rest/agile/1.0/epic/BAR-1", data={"name": "New name", "done": True})

    @patch.object(jira.Jira, "get")
    def test_get_issues_in_epic(self, mock_get):
        self.jira.get_issues_in_epic("BAR-1", jql="order by rank", fields="summary", start=10)
        mock_get.assert_called_once_with(
            "rest/agile/1.0/epic/BAR-1/issue",
            params={"jql": "order by rank", "fields": "summary", "startAt": 10, "maxResults": 50},
        )

    @patch.object(jira.Jira, "post")
    def test_move_issues_to_epic(self, mock_post):
        self.jira.move_issues_to_epic("BAR-1", ["FOO-1", "FOO-2"])
        mock_post.assert_called_once_with("rest/agile/1.0/epic/BAR-1/issue", data={"issues": ["FOO-1", "FOO-2"]})

    @patch.object(jira.Jira, "put")
    def test_rank_epics(self, mock_put):
        self.jira.rank_epics("BAR-1", rank_before_epic="BAR-2", rank_custom_field_id=10000)
        mock_put.assert_called_once_with(
            "rest/agile/1.0/epic/BAR-1/rank",
            data={"rankBeforeEpic": "BAR-2", "rankCustomFieldId": 10000},
        )

    @patch.object(jira.Jira, "get")
    def test_get_issues_not_in_epic(self, mock_get):
        self.jira.get_issues_not_in_epic(jql="project = FOO")
        mock_get.assert_called_once_with(
            "rest/agile/1.0/epic/none/issue",
            params={"jql": "project = FOO", "fields": "*all", "maxResults": 50},
        )

    @patch.object(jira.Jira, "post")
    def test_remove_issues_from_epic(self, mock_post):
        self.jira.remove_issues_from_epic(["FOO-1", "FOO-2"])
        mock_post.assert_called_once_with("rest/agile/1.0/epic/none/issue", data={"issues": ["FOO-1", "FOO-2"]})

    @patch.object(jira.Jira, "get")
    def test_get_agile_issue(self, mock_get):
        self.jira.get_agile_issue("FOO-1", fields="summary", update_history=True)
        mock_get.assert_called_once_with(
            "rest/agile/1.0/issue/FOO-1", params={"fields": "summary", "updateHistory": True}
        )

    @patch.object(jira.Jira, "get")
    def test_get_issue_estimation(self, mock_get):
        self.jira.get_issue_estimation("FOO-1", board_id=42)
        mock_get.assert_called_once_with("rest/agile/1.0/issue/FOO-1/estimation", params={"boardId": 42})

    @patch.object(jira.Jira, "put")
    def test_set_issue_estimation(self, mock_put):
        self.jira.set_issue_estimation("FOO-1", board_id=42, value="5.0")
        mock_put.assert_called_once_with(
            "rest/agile/1.0/issue/FOO-1/estimation", params={"boardId": 42}, data={"value": "5.0"}
        )

    @patch.object(jira.Jira, "put")
    def test_update_sprint(self, mock_put):
        self.jira.update_sprint(99, {"name": "Sprint 2", "state": "active"})
        mock_put.assert_called_once_with("rest/agile/1.0/sprint/99", data={"name": "Sprint 2", "state": "active"})

    @patch.object(jira.Jira, "post")
    def test_swap_sprint(self, mock_post):
        self.jira.swap_sprint(99, sprint_to_swap_with=100)
        mock_post.assert_called_once_with("rest/agile/1.0/sprint/99/swap", data={"sprintToSwapWith": 100})

    @patch.object(jira.Jira, "put")
    def test_unmap_sprints(self, mock_put):
        self.jira.unmap_sprints([37, 42])
        mock_put.assert_called_once_with("rest/agile/1.0/sprint/unmap", data={"sprintIds": [37, 42]})

    @patch.object(jira.Jira, "put")
    def test_unmap_all_sprints(self, mock_put):
        self.jira.unmap_all_sprints()
        mock_put.assert_called_once_with("rest/agile/1.0/sprint/unmap-all")

    @patch.object(jira.Jira, "get")
    def test_get_sprint_properties(self, mock_get):
        self.jira.get_sprint_properties(99)
        mock_get.assert_called_once_with("rest/agile/1.0/sprint/99/properties")

    @patch.object(jira.Jira, "get")
    def test_get_sprint_property(self, mock_get):
        self.jira.get_sprint_property(99, "propertyKey1")
        mock_get.assert_called_once_with("rest/agile/1.0/sprint/99/properties/propertyKey1")

    @patch.object(jira.Jira, "put")
    def test_set_sprint_property(self, mock_put):
        self.jira.set_sprint_property(99, "propertyKey1", {"value": 1})
        mock_put.assert_called_once_with("rest/agile/1.0/sprint/99/properties/propertyKey1", data={"value": 1})

    @patch.object(jira.Jira, "delete")
    def test_delete_sprint_property(self, mock_delete):
        self.jira.delete_sprint_property(99, "propertyKey1")
        mock_delete.assert_called_once_with("rest/agile/1.0/sprint/99/properties/propertyKey1")
