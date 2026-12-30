# coding=utf-8
"""update_plugin_license must call the UPM license endpoint that get_plugin_license_info reads."""

import json
from urllib.parse import urlsplit

import pytest
from requests import Response

from atlassian import Bamboo, Crowd, Jira, ServiceDesk
from atlassian.confluence import ConfluenceServer


@pytest.mark.parametrize("client_class", [Bamboo, ConfluenceServer, Crowd, Jira, ServiceDesk])
def test_update_plugin_license_url(monkeypatch, client_class):
    client = client_class("https://example.com/app", username="username", password="password")
    sent = []

    def fake_request(**kwargs):
        sent.append(kwargs)
        response = Response()
        response.status_code = 200
        response._content = b"{}"
        return response

    monkeypatch.setattr(client._session, "request", fake_request)
    client.get_plugin_license_info("com.example.plugin")
    client.update_plugin_license("com.example.plugin", "AAAB")

    read, update = sent
    assert update["method"] == "PUT"
    assert urlsplit(update["url"]).path == "/app/rest/plugins/1.0/com.example.plugin-key/license"
    assert urlsplit(update["url"]).path == urlsplit(read["url"]).path.rstrip("/")
    assert json.loads(update["data"]) == {"rawLicense": "AAAB"}
