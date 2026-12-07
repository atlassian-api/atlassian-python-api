from unittest.mock import patch

from atlassian.bitbucket.cloud.repositories.pipelines import Pipeline, Pipelines
from atlassian.bitbucket.cloud.repositories.pullRequests import PullRequest


@patch.object(Pipelines, "post", return_value={"uuid": "{pipeline-uuid}", "type": "pipeline"})
def test_trigger_custom_pipeline_uses_commit_and_pattern(mock_post):
    pipelines = Pipelines("https://api.bitbucket.org/2.0/repositories/workspace/repository/pipelines")

    pipeline = pipelines.trigger(commit="a" * 40, pattern="style-check")

    mock_post.assert_called_once_with(
        None,
        trailing=True,
        data={
            "target": {
                "ref_type": "branch",
                "type": "pipeline_ref_target",
                "ref_name": "master",
                "commit": {"type": "commit", "hash": "a" * 40},
                "selector": {"type": "custom", "pattern": "style-check"},
            }
        },
    )
    assert pipeline.uuid == "{pipeline-uuid}"


@patch.object(Pipelines, "post", return_value={"uuid": "{pipeline-uuid}", "type": "pipeline"})
def test_trigger_uses_type_for_the_pipeline_selector(mock_post):
    pipelines = Pipelines("https://api.bitbucket.org/2.0/repositories/workspace/repository/pipelines")

    pipelines.trigger(type="tags", pattern="release-*")

    mock_post.assert_called_once_with(
        None,
        trailing=True,
        data={
            "target": {
                "ref_type": "branch",
                "type": "pipeline_ref_target",
                "ref_name": "master",
                "selector": {"type": "tags", "pattern": "release-*"},
            }
        },
    )


@patch.object(Pipelines, "_get_paged", return_value=iter([]))
def test_each_sends_pipeline_filters_as_query_parameters(mock_get_paged):
    pipelines = Pipelines("https://api.bitbucket.org/2.0/repositories/workspace/repository/pipelines")

    list(pipelines.each(sort="-created_on", ref_type="branch", ref_name="master", pattern="style-check"))

    mock_get_paged.assert_called_once_with(
        None,
        trailing=True,
        paging_workaround=True,
        params={
            "sort": "-created_on",
            "target.ref_type": "branch",
            "target.ref_name": "master",
            "target.selector.pattern": "style-check",
        },
    )


def test_pullrequest_returns_the_pull_request_that_triggered_the_pipeline():
    pullrequest_url = "https://api.bitbucket.org/2.0/repositories/workspace/repository/pullrequests/7"
    pipeline = Pipeline(
        "https://api.bitbucket.org/2.0/repositories/workspace/repository/pipelines/%7Bpipeline-uuid%7D",
        {
            "type": "pipeline",
            "uuid": "{pipeline-uuid}",
            "target": {
                "type": "pipeline_pullrequest_target",
                "pullrequest": {
                    "type": "pullrequest",
                    "id": 7,
                    "title": "Add a feature",
                    "draft": False,
                    "links": {"self": {"href": pullrequest_url}},
                },
            },
        },
    )

    pullrequest = pipeline.pullrequest

    assert isinstance(pullrequest, PullRequest)
    assert pullrequest.id == 7
    assert pullrequest.title == "Add a feature"
    assert pullrequest.url == pullrequest_url


def test_pullrequest_is_none_for_a_branch_pipeline():
    pipeline = Pipeline(
        "https://api.bitbucket.org/2.0/repositories/workspace/repository/pipelines/%7Bpipeline-uuid%7D",
        {
            "type": "pipeline",
            "uuid": "{pipeline-uuid}",
            "target": {"type": "pipeline_ref_target", "ref_type": "branch", "ref_name": "master"},
        },
    )

    assert pipeline.pullrequest is None
