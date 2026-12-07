# coding: utf8
import sys
from datetime import datetime, timedelta, timezone

import pytest
from requests import Response

from atlassian import Bitbucket
from atlassian.bitbucket import Cloud
from atlassian.bitbucket.cloud.common.users import AppUser, User
from atlassian.bitbucket.cloud.repositories import WorkspaceRepositories
from atlassian.bitbucket.cloud.repositories.commits import Commit as RepositoryCommit
from atlassian.bitbucket.cloud.repositories.downloads import Download
from atlassian.bitbucket.cloud.repositories.pipelines import Pipeline
from atlassian.bitbucket.cloud.repositories.refs import Branch, Tag
from atlassian.bitbucket.cloud.repositories.pullRequests import (
    Build,
    Comment,
    Commit,
    Participant,
    PullRequest,
    Task,
)

BITBUCKET = None
try:
    from .mockup import mockup_server

    BITBUCKET = Bitbucket(f"{mockup_server()}/bitbucket/cloud", username="username", password="password", cloud=True)
    CLOUD = Cloud(f"{mockup_server()}/bitbucket/cloud", username="username", password="password")
except ImportError:
    pass


def _datetimetostr(dtime):
    # convert datetime object to str because datetime.timezone is not available in py27
    # doesn't work on py27: datetime(2020, 12, 27, 14, 9, 14, 660262, tzinfo=timezone.utc)
    return dtime.strftime("%Y-%m-%d %H:%M:%S.%f")


@pytest.mark.skipif(sys.version_info < (3, 4), reason="requires python3.4")
class TestBasic:
    @pytest.mark.parametrize(
        "timestamp, expected",
        [
            ("2025-09-18T21:26:38+00:00", datetime(2025, 9, 18, 21, 26, 38, tzinfo=timezone.utc)),
            (
                "2025-09-18T21:26:38.123456+00:00",
                datetime(2025, 9, 18, 21, 26, 38, 123456, tzinfo=timezone.utc),
            ),
            ("2025-09-18T21:26:38Z", datetime(2025, 9, 18, 21, 26, 38, tzinfo=timezone.utc)),
        ],
    )
    def test_commit_date_parses_iso8601_timestamps(self, timestamp, expected):
        commit = RepositoryCommit({"type": "commit", "date": timestamp}, **CLOUD._new_session_args)

        assert commit.date == expected

    @pytest.mark.parametrize(
        "timestamp, expected",
        [
            (
                "2026-08-15T23:19:42.71295178+00:00",
                datetime(2026, 8, 15, 23, 19, 42, 712951, tzinfo=timezone.utc),
            ),
            (
                "2026-08-15T23:19:42.7+05:30",
                datetime(2026, 8, 15, 23, 19, 42, 700000, tzinfo=timezone(timedelta(hours=5, minutes=30))),
            ),
            (
                "2024-04-10T20:16:48.914706353Z",
                datetime(2024, 4, 10, 20, 16, 48, 914706, tzinfo=timezone.utc),
            ),
        ],
    )
    def test_pipeline_time_normalizes_variable_fractional_seconds(self, timestamp, expected):
        pipeline = Pipeline(
            "https://api.bitbucket.org/2.0/repositories/workspace/repository/pipelines/{pipeline}",
            {"type": "pipeline", "completed_on": timestamp},
            **CLOUD._new_session_args,
        )

        assert pipeline.completed_on == expected

    def test_each_workspace_uses_user_workspaces_endpoint(self, monkeypatch):
        workspaces = CLOUD.workspaces
        workspace = object()
        calls = []

        def get_paged(url, params=None, absolute=False):
            calls.append((url, params, absolute))
            return iter([{"workspace": {"slug": "TestWorkspace1"}}])

        monkeypatch.setattr(workspaces, "_get_paged", get_paged)
        monkeypatch.setattr(workspaces, "get", lambda slug: workspace)

        assert list(workspaces.each()) == [workspace]
        assert calls == [(f"{workspaces.url.rsplit('/', 1)[0]}/user/workspaces", {}, True)]

    def test_each_workspace_supports_administrator_filter(self, monkeypatch):
        workspaces = CLOUD.workspaces
        calls = []

        def get_paged(url, params=None, absolute=False):
            calls.append((url, params, absolute))
            return iter([])

        monkeypatch.setattr(workspaces, "_get_paged", get_paged)

        assert list(workspaces.each(administrator=True)) == []
        assert calls == [(f"{workspaces.url.rsplit('/', 1)[0]}/user/workspaces", {"administrator": True}, True)]

    def test_exists_workspace(self):
        assert CLOUD.workspaces.exists("TestWorkspace1"), "Exists workspace"

    def test_not_exists_workspace(self):
        assert not CLOUD.workspaces.exists("TestWorkspace1xxx"), "Not exists workspace"

    def test_not_exists_project(self):
        assert not CLOUD.workspaces.get("TestWorkspace1").projects.exists("pr1"), "Not exists repository"

    def test_exists_repository(self):
        assert CLOUD.workspaces.get("TestWorkspace1").repositories.exists("testrepository1"), "Exists repository"

    def test_exists_branch(self):
        repository = CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1")
        assert repository.branches.exists("master"), "Exists branch"

    def test_not_exists_branch(self):
        repository = CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1")
        assert not repository.branches.exists("masterxxx"), "Not exists branch"

    @pytest.mark.parametrize("refs_name, ref_type, ref_class", [("branches", "branch", Branch), ("tags", "tag", Tag)])
    def test_repository_refs_each_uses_paged_ref_data(self, monkeypatch, refs_name, ref_type, ref_class):
        repository = CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1")
        refs = getattr(repository, refs_name)
        ref_data = {
            "type": ref_type,
            "name": "fix#123",
            "target": {"type": "commit", "hash": "1fbd047cd99a"},
        }

        monkeypatch.setattr(refs, "_get_paged", lambda *args, **kwargs: iter([ref_data]))

        def fail_get(*args, **kwargs):
            raise AssertionError("repository refs should not be fetched again by name")

        monkeypatch.setattr("atlassian.bitbucket.base.BitbucketBase.get", fail_get)

        ref = list(refs.each())[0]

        assert isinstance(ref, ref_class)
        assert ref.name == "fix#123"
        assert ref.hash == "1fbd047cd99a"

    @pytest.mark.parametrize(
        "author, user_class",
        [
            (
                {
                    "type": "author",
                    "raw": "User01 <user01@example.com>",
                    "user": {"type": "user", "display_name": "User01DisplayName"},
                },
                User,
            ),
            (
                {
                    "type": "author",
                    "raw": "Bitbucket Pipelines <pipelines@example.com>",
                    "user": {"type": "app_user", "display_name": "Bitbucket Pipelines"},
                },
                AppUser,
            ),
            ({"type": "author", "raw": "CI Bot <ci@example.com>"}, None),
        ],
        ids=["user", "app_user", "unlinked"],
    )
    @pytest.mark.parametrize(
        "make_object",
        [
            lambda author: RepositoryCommit(
                {"type": "commit", "hash": "1fbd047cd99a", "author": author}, **CLOUD._new_session_args
            ),
            lambda author: Branch(
                {
                    "type": "branch",
                    "name": "main",
                    "target": {"type": "commit", "hash": "1fbd047cd99a", "author": author},
                },
                **CLOUD._new_session_args,
            ),
            lambda author: Tag(
                {"type": "tag", "name": "v1.0", "tagger": author, "target": {"type": "commit", "hash": "1fbd047cd99a"}},
                **CLOUD._new_session_args,
            ),
        ],
        ids=["commit", "branch", "tag"],
    )
    def test_commit_branch_tag_author(self, make_object, author, user_class):
        result = make_object(author).author

        if user_class is None:
            assert result is None
        else:
            assert isinstance(result, user_class)
            assert result.display_name == author["user"]["display_name"]

    def test_repository_commits_each_uses_paged_commit_data(self, monkeypatch):
        repository = CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1")
        commits = repository.commits
        commit_data = {
            "type": "commit",
            "hash": "1fbd047cd99a",
            "message": "src created online with Bitbucket",
        }

        monkeypatch.setattr(commits, "_get_paged", lambda *args, **kwargs: iter([commit_data]))

        def fail_get(*args, **kwargs):
            raise AssertionError("repository commits should not be fetched again by hash")

        monkeypatch.setattr("atlassian.bitbucket.base.BitbucketBase.get", fail_get)

        commit = list(commits.each())[0]

        assert isinstance(commit, Commit)
        assert commit.hash == "1fbd047cd99a"
        assert commit.message == "src created online with Bitbucket"

    def test_repository_commits_each_forwards_supported_filters(self, monkeypatch):
        repository = CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1")
        calls = []

        def get_paged(*args, **kwargs):
            calls.append((args, kwargs))
            return iter([])

        monkeypatch.setattr(repository.commits, "_get_paged", get_paged)

        list(repository.commits.each(include="main", exclude="release", path="src/app.py"))

        assert calls == [
            (
                (None,),
                {
                    "trailing": True,
                    "params": {"include": "main", "exclude": "release", "path": "src/app.py"},
                },
            )
        ]

    def test_repository_variable_get_by_key_returns_uuid_object(self, monkeypatch):
        repository = CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1")
        variable = repository.repository_variables
        item = type("Variable", (), {"key": "qww", "uuid": "{variable-uuid}"})()

        monkeypatch.setattr(variable, "each", lambda **kwargs: iter([item]))

        result = variable.get_by_key("qww")

        assert result.uuid == "{variable-uuid}"

    def test_repository_variable_update_by_key_uses_lookup_uuid(self, monkeypatch):
        repository = CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1")
        variable = repository.repository_variables
        item = type("Variable", (), {})()
        monkeypatch.setattr(variable, "get_by_key", lambda key: item)
        monkeypatch.setattr(item, "update", lambda **kwargs: kwargs, raising=False)

        assert variable.update_by_key("qww", "new", secured=True) == {"value": "new", "secured": True}

    def test_not_exists_repository(self):
        assert not CLOUD.workspaces.get("TestWorkspace1").repositories.exists(
            "testrepository1xxx"
        ), "Not exists repository"

    def test_create_repositories(self):
        result = CLOUD.workspaces.get("TestWorkspace1").repositories.create("TestRepositoryCreated")
        assert result.description == "Test newly created repository", "Result of repositories [create(...)]"
        result = CLOUD.workspaces.get("TestWorkspace1").repositories.create(
            "TestRepositoryCreated", "TEST1", fork_policy=WorkspaceRepositories.ALLOW_FORKS
        )
        assert result.fork_policy == "allow_forks", "Result of repositories [create(...)] with project and fork policy"

    def test_get_repositories(self):
        result = [x["name"] for x in BITBUCKET.get_repositories("TestWorkspace1")]
        assert result == ["testrepository1", "testrepository2"], "Result of [get_repositories(...)]"

    def test_get_pipelines(self):
        result = [x["uuid"] for x in BITBUCKET.get_pipelines("TestWorkspace1", "testrepository1")]
        assert result == ["{PipelineUuid}"], "Result of [get_pipelines(...)]"

    def test_trigger_pipeline(self):
        result = BITBUCKET.trigger_pipeline("TestWorkspace1", "testrepository1")
        assert result["uuid"] == "{PipelineUuid}", "Result of [trigger_pipeline(...)]"

    def test_get_pipeline(self):
        result = BITBUCKET.get_pipeline("TestWorkspace1", "testrepository1", "{PipelineUuid}")
        assert result["state"]["name"] == "COMPLETED", "Result of [get_pipeline(...)]"
        result = (
            CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1").pipelines.get("{PipelineUuid}")
        )
        assert result.get_data("state")["name"] == "COMPLETED", "Pipeline state"
        assert result.completed_on is None, "Pipeline completed time"

    def test_stop_pipeline(self):
        result = BITBUCKET.stop_pipeline("TestWorkspace1", "testrepository1", "{PipelineUuid}")
        assert result == {}, "Result of [stop_pipeline(...)]"

    def test_get_pipeline_steps(self):
        result = [
            x["uuid"] for x in BITBUCKET.get_pipeline_steps("TestWorkspace1", "testrepository1", "{PipelineUuid}")
        ]
        assert result == ["{PipelineStep1Uuid}", "{PipelineStep2Uuid}"], "Result of [get_pipeline_steps(...)]"

    def test_get_pipeline_step(self):
        result = BITBUCKET.get_pipeline_step(
            "TestWorkspace1", "testrepository1", "{PipelineUuid}", "{PipelineStep1Uuid}"
        )
        assert result["uuid"] == "{PipelineStep1Uuid}", "Result of [get_pipeline_step(...)]"

    def test_get_pipeline_step_log_1(self):
        """Test Not Found"""
        result = BITBUCKET.get_pipeline_step_log(
            "TestWorkspace1", "testrepository1", "{PipelineUuid}", "{PipelineStep1Uuid}"
        )
        assert result is None, "Result of step1 [get_pipeline_step_log(...)]"

    def test_get_pipeline_step_log_2(self):
        result = BITBUCKET.get_pipeline_step_log(
            "TestWorkspace1", "testrepository1", "{PipelineUuid}", "{PipelineStep2Uuid}"
        )
        assert result == b"Log content", "Result of step2 [get_pipeline_step_log(...)]"

    def test_get_issues(self):
        result = [x["title"] for x in BITBUCKET.get_issues("TestWorkspace1", "testrepository1")]
        assert result == ["First issue", "Second issue"], "Result of [get_issues(...)]"

    def test_create_issue(self):
        result = BITBUCKET.create_issue("TestWorkspace1", "testrepository1", "Title", "Description", "bug", "minor")[
            "content"
        ]["raw"]
        assert result == "Description", "Result of [create_issue(...)]"

    def test_get_issue(self):
        result = BITBUCKET.get_issue("TestWorkspace1", "testrepository1", 3)["kind"]
        assert result == "bug", "Result of [get_issue(...)]"

    def test_update_issue(self):
        result = BITBUCKET.update_issue("TestWorkspace1", "testrepository1", 3, kind="enhancement")["kind"]
        assert result == "enhancement", "Result of [update_issue(...)]"

    def test_delete_issue(self):
        result = BITBUCKET.delete_issue("TestWorkspace1", "testrepository1", 3)["title"]
        assert result == "Title deleted issue", "Result of [get_issue(...)]"

    def test_get_branch_restrictions(self):
        result = [x["kind"] for x in BITBUCKET.get_branch_restrictions("TestWorkspace1", "testrepository1")]
        assert result == [
            "delete",
            "force",
            "delete",
            "restrict_merges",
            "push",
        ], "Result of [get_branch_restrictions(...)]"

    def test_update_branch_restriction(self):
        result = BITBUCKET.update_branch_restriction("TestWorkspace1", "testrepository1", 17203842, branch="master")[
            "pattern"
        ]
        assert result == "master", "Result of [update_branch_restrictions(...)]"

    def test_delete_branch_restriction(self):
        result = BITBUCKET.delete_branch_restriction("TestWorkspace1", "testrepository1", 17203842)["pattern"]
        assert result == "deleted_branch", "Result of [update_branch_restrictions(...)]"

    def test_each_user_permissions(self):
        repository = CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1")
        result = [(p.user.nickname, p.permission) for p in repository.user_permissions.each()]
        assert result == [("Colin Cameron", "write")], "Result of [user_permissions.each()]"

    def test_get_user_permission(self):
        repository = CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1")
        permission = repository.user_permissions.get("557058:ba8948b2-49da-43a9-9e8b-e7249b8e324a")
        assert permission.permission == "write", "Result of [user_permissions.get(...)]"
        assert permission.user.account_id == "557058:ba8948b2-49da-43a9-9e8b-e7249b8e324a"

    def test_grant_user_permission(self):
        repository = CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1")
        permission = repository.user_permissions.grant("557058:ba8948b2-49da-43a9-9e8b-e7249b8e324a", "admin")
        assert permission.permission == "admin", "Result of [user_permissions.grant(...)]"

    def test_grant_user_permission_rejects_invalid_level(self):
        repository = CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1")
        with pytest.raises(ValueError, match="Invalid permission"):
            repository.user_permissions.grant("557058:ba8948b2-49da-43a9-9e8b-e7249b8e324a", "PROJECT_WRITE")

    def test_revoke_user_permission(self):
        repository = CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1")
        assert repository.user_permissions.revoke("557058:ba8948b2-49da-43a9-9e8b-e7249b8e324a") == {}

    def test_grant_group_permission(self):
        repository = CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1")
        permission = repository.group_permissions.grant("developers", "write")
        assert permission.permission == "write", "Result of [group_permissions.grant(...)]"

    def test_revoke_group_permission(self):
        repository = CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1")
        assert repository.group_permissions.revoke("developers") == {}

    def test_user_permission_update_and_delete(self):
        repository = CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1")
        permission = repository.user_permissions.get("557058:ba8948b2-49da-43a9-9e8b-e7249b8e324a")
        assert permission.url.endswith("/permissions-config/users/557058:ba8948b2-49da-43a9-9e8b-e7249b8e324a")
        assert permission.update("admin").permission == "admin", "Result of [UserPermission.update(...)]"
        assert permission.delete() == {}, "Result of [UserPermission.delete()]"

    def test_group_permission_update_and_delete(self):
        repository = CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1")
        permission = list(repository.group_permissions.each())[0]
        assert permission.url.endswith("/permissions-config/groups/developers")
        assert permission.update("write").permission == "write", "Result of [GroupPermission.update(...)]"
        assert permission.delete() == {}, "Result of [GroupPermission.delete()]"

    def test_legacy_repo_grant_user_permissions_cloud(self):
        result = BITBUCKET.repo_grant_user_permissions(
            "TestWorkspace1",
            "testrepository1",
            "557058:ba8948b2-49da-43a9-9e8b-e7249b8e324a",
            "admin",
        )
        assert result["permission"] == "admin", "Result of [repo_grant_user_permissions(...)]"

    def test_legacy_repo_remove_user_permissions_cloud(self):
        result = BITBUCKET.repo_remove_user_permissions(
            "TestWorkspace1",
            "testrepository1",
            "557058:ba8948b2-49da-43a9-9e8b-e7249b8e324a",
        )
        assert result == {}, "Result of [repo_remove_user_permissions(...)]"

    def test_get_default_reviewers(self):
        result = [x["display_name"] for x in BITBUCKET.get_default_reviewers("TestWorkspace1", "testrepository1")]
        assert result == ["DefaultReviewer1"], "Result of [get_default_reviewers(...)]"

    def test_is_default_reviewer(self):
        result = BITBUCKET.is_default_reviewer("TestWorkspace1", "testrepository1", "DefaultReviewerNo")
        assert result is False, "Result of [is_default_reviewer(...)]"
        result = BITBUCKET.is_default_reviewer("TestWorkspace1", "testrepository1", "DefaultReviewer1Uuid")
        assert result is True, "Result of [is_default_reviewer(...)]"

    def test_delete_default_reviewer(self):
        result = BITBUCKET.delete_default_reviewer("TestWorkspace1", "testrepository1", "DefaultReviewer1Uuid")[
            "account_id"
        ]
        assert result == "DefaultReviewer1AccountId", "Result of [delete_default_reviewer(...)]"

    @pytest.mark.parametrize(
        "user, user_class",
        [
            ({"type": "user", "display_name": "User01DisplayName"}, User),
            ({"type": "app_user", "display_name": "Bitbucket Pipelines"}, AppUser),
        ],
    )
    def test_download_user(self, user, user_class):
        download = Download(
            "https://api.bitbucket.org/2.0/repositories/workspace/repository/downloads/artifact.tar.gz",
            {"type": "download", "name": "artifact.tar.gz", "user": user},
            **CLOUD._new_session_args,
        )

        assert isinstance(download.user, user_class)
        assert download.user.display_name == user["display_name"]

    @pytest.mark.parametrize("content", [b"\x1f\x8b\x08\x00\xff\xfe", b'{"version": 42}'])
    def test_download_get_content_returns_bytes(self, monkeypatch, content):
        download = Download(
            "https://api.bitbucket.org/2.0/repositories/workspace/repository/downloads/artifact",
            {"type": "download", "name": "artifact"},
            **CLOUD._new_session_args,
        )
        response = Response()
        response.status_code = 200
        response._content = content
        monkeypatch.setattr(download, "request", lambda *args, **kwargs: response)

        assert download.get_content() == content


@pytest.mark.skipif(sys.version_info < (3, 4), reason="requires python3.4")
class TestPullRequests:
    @pytest.fixture(scope="module")
    def tc1(self):
        return CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1").pullrequests.get(1)

    @pytest.fixture(scope="module")
    def tc2(self):
        return CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1").pullrequests

    @pytest.fixture(scope="module")
    def tc3(self):
        return CLOUD.workspaces.get("TestWorkspace1").repositories.get("testrepository1").pullrequests.get(1).commits

    def test_id(self, tc1):
        assert tc1.id == 1

    def test_title(self, tc1):
        assert tc1.title == "PRTitle"

    def test_description(self, tc1):
        assert tc1.description == "PRDescription"

    def test_is_declined(self, tc1):
        assert not tc1.is_declined

    def test_is_merged(self, tc1):
        assert not tc1.is_merged

    def test_is_open(self, tc1):
        assert tc1.is_open

    def test_is_superseded(self, tc1):
        assert not tc1.is_superseded

    def test_created_on(self, tc1):
        assert _datetimetostr(tc1.created_on) == _datetimetostr(datetime(2020, 3, 19, 12, 0, 3, 494356))

    def test_updated_on(self, tc1):
        assert _datetimetostr(tc1.updated_on) == _datetimetostr(datetime(2020, 12, 27, 14, 9, 14, 660262))

    def test_close_source_branch(self, tc1):
        assert tc1.close_source_branch

    def test_source_branch(self, tc1):
        assert tc1.source_branch == "feature/test-branch"

    def test_destination_branch(self, tc1):
        assert tc1.destination_branch == "master"

    def test_comment_count(self, tc1):
        assert tc1.comment_count == 5

    def test_task_count(self, tc1):
        assert tc1.task_count == 0

    def test_declined_reason(self, tc1):
        assert not tc1.declined_reason

    def test_author(self, tc1):
        assert isinstance(tc1.author, User)
        assert tc1.author.display_name == "User03DisplayName"
        assert tc1.author.uuid == "{User03UUID}"
        assert tc1.author.account_id == "User03AccountID"
        assert tc1.author.nickname == "User03Nickname"
        assert tc1.author.avatar == "users/%7BUser03UUID%7D.png"

    def test_participants(self, tc1):
        participants = list(tc1.participants())
        assert len(participants) == 5

        p1 = participants[1]
        assert isinstance(p1, Participant)
        assert isinstance(p1.user, User)
        print(p1)
        assert p1.user.display_name == "User03DisplayName"
        assert p1.user.uuid == "{User03UUID}"
        assert p1.user.account_id == "User03AccountID"
        assert p1.user.nickname == "User03Nickname"
        assert p1.user.avatar == "users/%7BUser03UUID%7D.png"
        assert p1.avatar == "users/%7BUser03UUID%7D.png"

        assert _datetimetostr(p1.participated_on) == _datetimetostr(datetime(2020, 7, 9, 7, 0, 54, 416331))
        assert p1.is_participant
        assert not p1.is_reviewer
        assert not p1.has_approved
        assert not p1.has_changes_requested

        p2 = participants[2]
        assert p2.has_approved
        assert p2.is_reviewer
        assert not p2.is_participant
        assert not p2.has_changes_requested

        p3 = participants[3]
        assert not p3.has_approved
        assert p3.is_reviewer
        assert not p3.is_participant
        assert p3.has_changes_requested

    def test_reviewers(self, tc1):
        reviewers = list(tc1.reviewers())
        assert len(reviewers) == 3
        assert isinstance(reviewers[0], User)

    def test_commits(self, tc1):
        pr_commits = list(tc1.commits)
        assert len(pr_commits) == 1
        commit_1 = pr_commits[0]
        assert isinstance(commit_1, Commit)
        assert commit_1.message == "src created online with Bitbucket"

    def test_comment(self, tc1):
        msg = "hello world"
        com = tc1.comment(msg)
        assert com["type"] == "pullrequest_comment"
        assert com["content"]["raw"] == msg
        assert com["pullrequest"]["id"] == 1
        assert not com["deleted"]

    def test_comments(self, tc1):
        comments = list(tc1.comments())
        assert len(comments) == 2
        c1, c2 = comments
        assert isinstance(c1, Comment)
        assert isinstance(c2, Comment)
        assert c1.raw == "Test comment 1"
        assert isinstance(c1.user, User)
        assert c1.user.display_name == "User04DisplayName"
        assert c2.html == "<p>Test comment 2</p>"

    def test_add_task(self, tc1):
        msg = "ToDo 1"
        task = tc1.add_task(msg)
        assert isinstance(task, Task)
        assert task.id == 123456
        assert task.description == msg
        assert not task.is_resolved

        with pytest.raises(ValueError):
            tc1.add_task(None)

    def test_update_task(self, tc1):
        task = [t for t in tc1.tasks() if t.id == 123456][0]
        task = task.update("ToDo 10")
        assert task.description == "ToDo 10"

        with pytest.raises(ValueError):
            task.update(None)

    def test_delete_task(self, tc1):
        task = [t for t in tc1.tasks() if t.id == 123456][0]
        assert task.delete() is None

    def test_tasks(self, tc1):
        tasks = list(tc1.tasks())
        assert len(tasks) == 2
        t1, t2 = tasks
        assert isinstance(t1, Task)
        assert isinstance(t2, Task)
        assert t2.id == 123456
        assert t1.id == 234567
        assert not t2.is_resolved
        assert t1.is_resolved
        assert isinstance(t2.creator, User)
        assert isinstance(t1.resolved_by, User)
        assert t2.resolved_by is None
        assert t2.resolved_on is None
        assert t2.description == "ToDo 1"
        assert _datetimetostr(t1.resolved_on) == _datetimetostr(datetime(2021, 10, 19, 20, 28, 47, 493275))
        assert _datetimetostr(t2.created_on) == _datetimetostr(datetime(2021, 10, 19, 20, 20, 49, 288763))

    def test_approve(self, tc1):
        ap = tc1.approve()
        assert ap["approved"]
        assert ap["state"] == "approved"

    def test_unapprove(self, tc1):
        assert tc1.unapprove() is None

    def test_request_changes(self, tc1):
        rc = tc1.request_changes()
        assert rc["approved"] is False
        assert rc["state"] == Participant.CHANGES_REQUESTED

    def test_unrequest_changes(self, tc1):
        assert tc1.unrequest_changes() is None

    def test_decline(self, tc1):
        decline = tc1.decline()
        assert decline["type"] == "pullrequest"
        assert decline["state"] == PullRequest.STATE_DECLINED
        assert decline["merge_commit"] is None
        assert decline["closed_by"]["uuid"] == "{User04UUID}"

    def test_merge(self, tc1):
        merge = tc1.merge()
        assert merge["type"] == "pullrequest"
        assert merge["state"] == PullRequest.STATE_MERGED
        assert merge["closed_by"]["uuid"] == "{User04UUID}"
        assert merge["merge_commit"]["hash"] == "36bb9607a8c9e0c6222342486e3393ae154b46c0"

    @pytest.mark.parametrize("merge_strategy", ["squash_fast_forward", "rebase_fast_forward", "rebase_merge"])
    def test_merge_accepts_merge_strategy(self, tc1, monkeypatch, merge_strategy):
        posts = []
        monkeypatch.setattr(tc1, "post", lambda path, data: posts.append((path, data)))

        tc1.merge(merge_strategy=merge_strategy)

        assert posts == [("merge", {"close_source_branch": True, "merge_strategy": merge_strategy})]

    def test_merge_keeps_source_branch_when_close_source_branch_is_false(self, tc1, monkeypatch):
        assert tc1.close_source_branch is True
        posts = []
        monkeypatch.setattr(tc1, "post", lambda path, data: posts.append((path, data)))

        tc1.merge(close_source_branch=False)

        assert posts == [("merge", {"close_source_branch": False, "merge_strategy": None})]

    def test_each(self, tc2):
        prs = list(tc2.each())
        assert len(prs) == 2
        assert isinstance(prs[0], PullRequest)
        assert prs[0].id == 1
        assert prs[1].id == 25
        assert len(list(prs[1].participants())) == 5

    def test_create(self, tc2):
        reviewers = ["{User04UUID}", "{User02UUID}", "{User01UUID}"]
        pr = tc2.create(
            title="PRTitle",
            source_branch="feature/test-branch",
            destination_branch="master",
            description="PRDescription",
            close_source_branch=True,
            reviewers=reviewers,
        )
        assert pr.id == 1
        assert len(list(pr.reviewers())) == 3

    def test_builds(self, tc1):
        builds = list(tc1.builds())
        assert len(builds) == 1

        build = builds[0]
        assert isinstance(build, Build)
        assert build.successful
        assert build.name == "Build #5"
        assert build.description == "This commit looks good."
        assert build.key == "12345"
        assert _datetimetostr(build.created_on) == _datetimetostr(datetime(2021, 1, 22, 14, 47, 16, 366063))
        assert build.commit == "1fbd047cd99a"
        assert build.refname == "feature/abranch"
        assert build.website == "http://urltothebui.ld/5"
