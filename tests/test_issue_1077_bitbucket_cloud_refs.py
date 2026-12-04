from unittest.mock import MagicMock, patch

import pytest

from atlassian.bitbucket.cloud.repositories import Repository
from atlassian.bitbucket.cloud.repositories.refs import Branch, Tag

REPO_URL = "https://api.bitbucket.org/2.0/repositories/workspace/repository"


@pytest.fixture
def repository():
    return Repository({"type": "repository", "links": {"self": {"href": REPO_URL}}})


def _ref(ref_type, name, commit):
    return {
        "type": ref_type,
        "name": name,
        "target": {"hash": commit},
        "links": {"self": {"href": f"{REPO_URL}/refs/{ref_type}es/{name}"}},
    }


def test_refs_each_lists_branches_and_tags_across_pages(repository):
    pages = [
        MagicMock(
            status_code=200,
            json=MagicMock(return_value={"values": [_ref("branch", "main", "a1")], "next": f"{REPO_URL}/refs/?page=2"}),
        ),
        MagicMock(status_code=200, json=MagicMock(return_value={"values": [_ref("tag", "v1.0", "b2")]})),
    ]
    with patch.object(repository.refs._session, "request", side_effect=pages) as request:
        refs = list(repository.refs.each(sort="-target.date"))
    assert request.call_args_list[0].kwargs["url"] == f"{REPO_URL}/refs/?sort=-target.date"
    assert [(type(ref), ref.name, ref.hash) for ref in refs] == [(Branch, "main", "a1"), (Tag, "v1.0", "b2")]


@pytest.mark.parametrize(
    "call", [lambda refs: refs.get("main"), lambda refs: refs.exists("main"), lambda refs: refs.create("x", "a1")]
)
def test_refs_single_ref_operations_point_to_branches_and_tags(repository, call):
    with patch.object(repository.refs._session, "request") as request, pytest.raises(NotImplementedError):
        call(repository.refs)
    request.assert_not_called()
