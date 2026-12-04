from unittest.mock import patch

import pytest

from atlassian.bitbucket.cloud.repositories.branchRestrictions import BranchRestriction, BranchRestrictions

URL = "https://api.bitbucket.org/2.0/repositories/workspace/repository/branch-restrictions"


def _restriction(id, kind, pattern="main", value=None, branch_match_kind="glob", branch_type=None):
    data = {
        "type": "branchrestriction",
        "id": id,
        "kind": kind,
        "pattern": pattern,
        "branch_match_kind": branch_match_kind,
        "links": {"self": {"href": f"{URL}/{id}"}},
    }
    if value is not None:
        data["value"] = value
    if branch_type is not None:
        data["branch_type"] = branch_type
    return data


@pytest.fixture
def restrictions():
    return BranchRestrictions(URL)


def test_set_merge_checks_creates_updates_removes_and_skips(restrictions):
    existing = {
        "require_approvals_to_merge": [
            _restriction(1, "require_approvals_to_merge", value=1),
            _restriction(2, "require_approvals_to_merge", pattern="develop", value=1),
        ],
        "require_tasks_to_be_completed": [_restriction(3, "require_tasks_to_be_completed")],
        "require_no_changes_requested": [],
    }

    def each(self, kind=None, **_):
        for data in existing[kind]:
            yield BranchRestriction(data)

    created = []

    def create(self, kind, **kwargs):
        created.append((kind, kwargs))
        return kind

    with (
        patch.object(BranchRestrictions, "each", each),
        patch.object(BranchRestrictions, "create", create),
        patch.object(
            BranchRestriction, "put", return_value=_restriction(1, "require_approvals_to_merge", value=2)
        ) as put,
        patch.object(BranchRestriction, "delete") as delete,
    ):
        result = restrictions.set_merge_checks(
            branch_pattern="main", approvals=2, no_changes_requested=True, tasks_completed=False
        )

    # approvals: the "main" restriction is updated, the "develop" one is left alone
    put.assert_called_once_with(None, data={"value": 2})
    assert result["require_approvals_to_merge"].id == "1"
    assert created == [
        (
            "require_no_changes_requested",
            {"branch_match_kind": "glob", "branch_pattern": "main", "branch_type": None, "value": None},
        )
    ]
    delete.assert_called_once_with()
    assert result["require_tasks_to_be_completed"] is None
    assert set(result) == {
        "require_approvals_to_merge",
        "require_no_changes_requested",
        "require_tasks_to_be_completed",
    }


def test_set_merge_checks_keeps_matching_count(restrictions):
    def each(self, kind=None, **_):
        yield BranchRestriction(_restriction(5, kind, value=1))

    with patch.object(BranchRestrictions, "each", each), patch.object(BranchRestriction, "put") as put:
        restrictions.set_merge_checks(branch_pattern="main", passing_builds=1)
    put.assert_not_called()


def test_set_merge_checks_branching_model_matches_branch_type(restrictions):
    def each(self, kind=None, **_):
        yield BranchRestriction(
            _restriction(6, kind, pattern="", branch_match_kind="branching_model", branch_type="feature")
        )

    with (
        patch.object(BranchRestrictions, "each", each),
        patch.object(BranchRestrictions, "create", return_value="created") as create,
    ):
        result = restrictions.set_merge_checks(
            branch_match_kind="branching_model", branch_type="release", auto_merge_when_builds_pass=True
        )
    create.assert_called_once_with(
        "allow_auto_merge_when_builds_pass",
        branch_match_kind="branching_model",
        branch_pattern="*",
        branch_type="release",
        value=None,
    )
    assert result == {"allow_auto_merge_when_builds_pass": "created"}


@pytest.mark.parametrize(
    "kwargs",
    [
        {"approvals": -1},
        {"approvals": "2"},
        {"tasks_completed": 1},
        {"branch_match_kind": "regex"},
        {"branch_match_kind": "branching_model"},
    ],
)
def test_set_merge_checks_rejects_invalid_arguments(restrictions, kwargs):
    with patch.object(BranchRestrictions, "each") as each, pytest.raises(ValueError):
        restrictions.set_merge_checks(**kwargs)
    each.assert_not_called()


def test_create_sends_value_for_counted_kind(restrictions):
    with patch.object(
        BranchRestrictions, "post", return_value=_restriction(7, "require_commits_behind", value=10)
    ) as post:
        restriction = restrictions.create("require_commits_behind", branch_pattern="main", value=10)
    post.assert_called_once_with(
        None, data={"kind": "require_commits_behind", "branch_match_kind": "glob", "pattern": "main", "value": 10}
    )
    assert restriction.value == 10
