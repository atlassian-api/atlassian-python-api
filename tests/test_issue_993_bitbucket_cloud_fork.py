import json
from unittest.mock import MagicMock, patch
from urllib.parse import urlsplit

from atlassian.bitbucket import Bitbucket
from atlassian.bitbucket.cloud.repositories import Repository

REPO_URL = "https://api.bitbucket.org/2.0/repositories/workspace/repository"


def _response(payload, status_code=200):
    return MagicMock(status_code=status_code, json=MagicMock(return_value=payload))


def _repository_payload(slug):
    return {"type": "repository", "name": slug, "links": {"self": {"href": f"{REPO_URL}-{slug}"}}}


def test_legacy_cloud_fork_repository_posts_to_forks():
    bitbucket = Bitbucket("https://api.bitbucket.org", cloud=True)
    with patch.object(bitbucket._session, "request", return_value=_response({"slug": "copy"}, 201)) as request:
        bitbucket.fork_repository("workspace", "repository", "copy")
    kwargs = request.call_args.kwargs
    assert kwargs["method"] == "POST"
    assert urlsplit(kwargs["url"]).path == "/2.0/repositories/workspace/repository/forks"
    assert json.loads(kwargs["data"]) == {"name": "copy"}


def test_legacy_cloud_fork_repository_new_project_sets_project():
    bitbucket = Bitbucket("https://api.bitbucket.org", cloud=True)
    with patch.object(bitbucket._session, "request", return_value=_response({}, 201)) as request:
        bitbucket.fork_repository_new_project("workspace", "repository", "NEW", "copy")
    kwargs = request.call_args.kwargs
    assert urlsplit(kwargs["url"]).path == "/2.0/repositories/workspace/repository/forks"
    assert json.loads(kwargs["data"]) == {"name": "copy", "project": {"key": "NEW"}}


def test_server_fork_repository_is_unchanged():
    bitbucket = Bitbucket("https://bitbucket.example.com")
    with patch.object(bitbucket, "post") as post:
        bitbucket.fork_repository_new_project("PRJ", "repo", "NEW", "copy")
    post.assert_called_once_with(
        "rest/api/1.0/projects/PRJ/repos/repo", data={"name": "copy", "project": {"key": "NEW"}}
    )


def test_repository_fork_returns_repository():
    repository = Repository(_repository_payload("source") | {"links": {"self": {"href": REPO_URL}}})
    with patch.object(
        repository._session, "request", return_value=_response(_repository_payload("my-fork"), 201)
    ) as request:
        fork = repository.fork(name="my-fork", workspace="other", project_key="PRJ", is_private=True)
    kwargs = request.call_args.kwargs
    assert kwargs["url"] == f"{REPO_URL}/forks"
    assert json.loads(kwargs["data"]) == {
        "name": "my-fork",
        "workspace": {"slug": "other"},
        "project": {"key": "PRJ"},
        "is_private": True,
    }
    assert isinstance(fork, Repository) and fork.name == "my-fork"


def test_repository_each_fork_follows_pages():
    repository = Repository(_repository_payload("source") | {"links": {"self": {"href": REPO_URL}}})
    pages = [
        _response({"values": [_repository_payload("a")], "next": f"{REPO_URL}/forks?page=2"}),
        _response({"values": [_repository_payload("b")]}),
    ]
    with patch.object(repository._session, "request", side_effect=pages) as request:
        names = [fork.name for fork in repository.each_fork(sort="-created_on")]
    assert names == ["a", "b"]
    assert request.call_args_list[0].kwargs["url"] == f"{REPO_URL}/forks?sort=-created_on"
