from unittest.mock import patch

import pytest

from atlassian.bitbucket import Bitbucket, MergeStrategy


def _merge_body(bitbucket, **kwargs):
    with patch.object(bitbucket, "post", return_value={"state": "MERGED"}) as post:
        bitbucket.merge_pull_request("PRJ", "repo", 7, "msg", **kwargs)
    return post.call_args.kwargs["data"]


@pytest.mark.parametrize(
    "merge_strategy, strategy_id",
    [
        ("merge_commit", "no-ff"),
        ("squash", "squash"),
        ("fast_forward", "ff-only"),
        (MergeStrategy.SQUASH, "squash"),
    ],
)
def test_server_merge_sends_strategy_id(merge_strategy, strategy_id):
    bitbucket = Bitbucket("https://bitbucket.example.com")
    body = _merge_body(bitbucket, merge_strategy=merge_strategy, pr_version=3)
    assert body == {"message": "msg", "strategyId": strategy_id}


def test_server_merge_uses_repository_default_strategy():
    bitbucket = Bitbucket("https://bitbucket.example.com")
    assert _merge_body(bitbucket, pr_version=3) == {"message": "msg"}


@pytest.mark.parametrize("cloud", [False, True])
def test_merge_rejects_unknown_strategy(cloud):
    bitbucket = Bitbucket("https://bitbucket.example.com", cloud=cloud)
    with pytest.raises(ValueError):
        _merge_body(bitbucket, merge_strategy="octopus")


@pytest.mark.parametrize("kwargs, expected", [({}, "merge_commit"), ({"merge_strategy": "squash"}, "squash")])
def test_cloud_merge_sends_merge_strategy(kwargs, expected):
    bitbucket = Bitbucket("https://api.bitbucket.org", cloud=True)
    assert _merge_body(bitbucket, **kwargs) == {
        "type": "pullrequest",
        "message": "msg",
        "close_source_branch": False,
        "merge_strategy": expected,
    }
