from unittest.mock import patch

import pytest

from atlassian import ServiceDesk


def _service_desk():
    return ServiceDesk("https://example.atlassian.net")


def test_create_customer_request_sends_form_adf_and_channel():
    service_desk = _service_desk()
    form = {"answers": {"1": {"text": "MacBook Pro"}, "2": {"choices": ["5"]}}}

    with patch.object(service_desk, "post", return_value={"issueKey": "HELP-1"}) as post:
        service_desk.create_customer_request(
            "10",
            "25",
            {"summary": "Laptop"},
            form=form,
            is_adf_request=False,
            channel="portal",
        )

    post.assert_called_once_with(
        "rest/servicedeskapi/request",
        json={
            "serviceDeskId": "10",
            "requestTypeId": "25",
            "requestFieldValues": {"summary": "Laptop"},
            "form": form,
            "isAdfRequest": False,
            "channel": "portal",
        },
        headers=service_desk.default_headers,
    )


def test_create_customer_request_allows_form_without_field_values():
    service_desk = _service_desk()
    form = {"answers": {"1": {"text": "Only form"}}}

    with patch.object(service_desk, "post") as post:
        service_desk.create_customer_request("10", "25", None, form=form)

    post.assert_called_once_with(
        "rest/servicedeskapi/request",
        json={"serviceDeskId": "10", "requestTypeId": "25", "form": form},
        headers=service_desk.default_headers,
    )


def test_create_customer_request_requires_field_values_without_form():
    with pytest.raises(TypeError, match="values_dict must be"):
        _service_desk().create_customer_request("10", "25", None)


def test_create_customer_request_decodes_json_string_field_values():
    service_desk = _service_desk()

    with patch.object(service_desk, "post") as post:
        service_desk.create_customer_request("10", "25", '{"summary": "From JSON", "description": "Details"}')

    assert post.call_args.kwargs["json"]["requestFieldValues"] == {
        "summary": "From JSON",
        "description": "Details",
    }
