"""Read-only checks against a developer's Confluence Cloud sandbox."""

import os
from urllib.parse import urlsplit

import pytest

from atlassian import ConfluenceV2

pytestmark = pytest.mark.integration
PAGE_TITLE = "AtlasRegressionPage"


@pytest.fixture(scope="module")
def confluence():
    required = ("CONFLUENCE_URL", "CONFLUENCE_USERNAME", "CONFLUENCE_API_TOKEN", "CONFLUENCE_SPACE_KEY")
    missing = [key for key in required if not os.environ.get(key)]
    if missing:
        pytest.fail("Missing sandbox settings: " + ", ".join(missing))
    url = urlsplit(os.environ["CONFLUENCE_URL"])
    if url.scheme != "https" or not url.hostname or not url.hostname.endswith(".atlassian.net"):
        pytest.fail("Use an HTTPS Confluence Cloud sandbox on *.atlassian.net")
    with ConfluenceV2(
        url=f"https://{url.hostname}",
        username=os.environ["CONFLUENCE_USERNAME"],
        password=os.environ["CONFLUENCE_API_TOKEN"],
        cloud=True,
    ) as client:
        yield client


@pytest.fixture(scope="module")
def space(confluence):
    return confluence.get_space_by_key(os.environ["CONFLUENCE_SPACE_KEY"])


def test_get_spaces(confluence, space):
    spaces = confluence.get_spaces(ids=[space["id"]])
    assert [item["key"] for item in spaces] == [os.environ["CONFLUENCE_SPACE_KEY"]]


def test_get_space_by_key(space):
    assert space["key"] == os.environ["CONFLUENCE_SPACE_KEY"]
    assert space["id"] and space["name"]


@pytest.fixture(scope="module")
def page_id(confluence, space):
    value = confluence.get_page_id(space["key"], PAGE_TITLE)
    assert value, f"Publish a sandbox page titled {PAGE_TITLE} before running these tests"
    return value


def test_get_space_content(confluence, space, page_id):
    results = confluence.get_space_content(space["id"], limit=2)
    assert any(item.get("content", {}).get("id") == page_id for item in results)


def test_search_content(confluence, space, page_id):
    results = confluence.search_content(PAGE_TITLE, type="page", space_id=space["id"])
    assert any(item["content"]["id"] == page_id for item in results)
