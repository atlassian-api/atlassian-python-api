"""Live clients only. Never import the HTTP fixtures in tests/ here."""

import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests
from bs4 import BeautifulSoup

from atlassian import Jira

LICENSES = "https://developer.atlassian.com/platform/marketplace/timebomb-licenses-for-testing-server-apps/"
ADMIN = "regressionadmin"


@pytest.fixture(scope="session", autouse=True)
def live_transport():
    if "tests.mockup" in sys.modules:
        pytest.fail("Run live tests separately from tests/: the unit suite replaces requests.Session.request")


def _test_license():
    response = requests.get(LICENSES, timeout=30)
    response.raise_for_status()
    page = BeautifulSoup(response.content, "html.parser")
    label = page.find("strong", string="10 user Jira Service Desk Data Center license, expires in 3 hours")
    block = label.parent.find_next_sibling() if label else None
    if not block or block.name != "pre" or not block.code:
        pytest.fail(f"Cannot find the public 3-hour Jira Service Desk host license at {LICENSES}")
    return "".join(block.code.get_text().split())


def _install(session, url, password, license_key):
    # /status can report FIRST_RUN while the wizard still redirects to a 503 startup page.
    # Retry only that initial GET, never the setup POSTs. Schema creation can take minutes.
    deadline = time.monotonic() + 420
    while True:
        page = session.get(url, timeout=420)
        if page.status_code != 503 or time.monotonic() >= deadline:
            break
        time.sleep(3)
    steps = [
        ("SetupApplicationProperties", {"title": "Regression", "mode": "private", "baseURL": url, "next": "Next"}),
        ("SetupLicense", {"setupLicenseKey": license_key}),
        (
            "SetupAdminAccount",
            {
                "username": ADMIN,
                "fullname": "Test Administrator",
                "email": "admin@example.invalid",
                "password": password,
                "confirm": password,
                "next": "Next",
            },
        ),
        ("SetupMailNotifications", {"noemail": "true", "analytics-enabled": "false", "finish": "Finish"}),
    ]
    for step, values in steps:
        page.raise_for_status()
        selector = "#setupLicenseForm" if step == "SetupLicense" else f'form[action="{step}.jspa"]'
        form = BeautifulSoup(page.content, "html.parser").select_one(selector)
        if not form:
            pytest.fail(f"Jira setup did not reach {step}; check the product version and test license")
        fields = {item["name"]: item.get("value", "") for item in form.select("input[type=hidden][name]")}
        page = session.post(
            f"{url}/secure/{step}.jspa",
            data={**fields, **values},
            timeout=420,
            allow_redirects=step != "SetupMailNotifications",
        )
    page.raise_for_status()
    status = session.get(f"{url}/status", timeout=30)
    status.raise_for_status()
    if status.json()["state"] != "RUNNING":
        pytest.fail("Jira did not finish setup")


@pytest.fixture(scope="session")
def jira():
    license_key = _test_license()
    project = "atlas-jira-" + secrets.token_hex(6)
    print(f"Starting Docker Compose project: {project}", flush=True)
    compose = ["docker", "compose", "-p", project, "-f", str(Path(__file__).with_name("compose.yml"))]
    env = dict(os.environ, JIRA_DB_PASSWORD=secrets.token_hex(24))
    password = secrets.token_urlsafe(27) + "7Aa!"
    try:
        subprocess.run([*compose, "up", "--wait", "--wait-timeout", "480"], env=env, check=True)
        address = subprocess.check_output([*compose, "port", "jira", "8080"], env=env, text=True).strip()
        if not address.startswith("127.0.0.1:"):
            pytest.fail("The Docker test instance must be bound to loopback")
        url = f"http://{address}"
        with requests.Session() as session:
            session.trust_env = False
            _install(session, url, password, license_key)
        # Do not reuse the wizard's authenticated cookies: exercise the library's login.
        with Jira(url, username=ADMIN, password=password) as client:
            client.session.trust_env = False
            assert client.myself()["name"] == ADMIN
            yield client
    finally:
        subprocess.run([*compose, "down", "--volumes", "--timeout", "5"], env=env, check=True)
