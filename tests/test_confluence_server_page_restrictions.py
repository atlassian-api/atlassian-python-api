# coding=utf-8
"""Page restrictions over JSON-RPC when the page is restricted for viewing only or for editing only."""

import unittest
from unittest.mock import patch

from atlassian.confluence.server import Server
from atlassian.errors import JsonRPCRestrictionsError


def _entry(kind, user):
    return {"type": kind, "userName": user, "groupName": None}


class TestPageRestrictions(unittest.TestCase):
    def setUp(self):
        self.confluence = Server("https://confluence.example.com")
        self.sent = {}

    def _with_restrictions(self, **permissions):
        sets = [{"type": kind, "contentPermissions": entries} for kind, entries in permissions.items()]

        def post(url, data=None, **kwargs):
            if data["method"] == "getContentPermissionSets":
                return {"result": sets}
            _, kind, entries = data["params"]
            self.sent[kind] = [entry["userName"] for entry in entries]
            return {"result": True}

        for name, mock in (("post", post), ("get_page_by_id", lambda **kwargs: {"title": "Page"})):
            patcher = patch.object(self.confluence, name, side_effect=mock)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_missing_type_has_no_users(self):
        self._with_restrictions(Edit=[_entry("Edit", "ada")])

        self.assertEqual(self.confluence.get_users_from_restricts_in_page_by_type("1", "View"), [])

    def test_no_restrictions_still_raises(self):
        self._with_restrictions()

        with self.assertRaises(JsonRPCRestrictionsError):
            self.confluence.get_users_from_restricts_in_page_by_type("1", "View")

    def test_add_view_to_a_page_restricted_for_editing(self):
        self._with_restrictions(Edit=[_entry("Edit", "ada")])

        self.confluence.add_user_in_restricted_page("bob", "1", "View")

        self.assertEqual(self.sent, {"View": ["bob"]})

    def test_add_edit_does_not_start_to_restrict_viewing(self):
        self._with_restrictions(Edit=[_entry("Edit", "ada")])

        self.confluence.add_user_in_restricted_page("bob", "1", "Edit")

        self.assertEqual(self.sent, {"Edit": ["ada", "bob"]})

    def test_add_edit_also_allows_viewing(self):
        self._with_restrictions(View=[_entry("View", "ada")], Edit=[_entry("Edit", "ada")])

        self.confluence.add_user_in_restricted_page("bob", "1", "Edit")

        self.assertEqual(self.sent, {"View": ["ada", "bob"], "Edit": ["ada", "bob"]})

    def test_add_edit_does_not_repeat_a_viewer(self):
        self._with_restrictions(View=[_entry("View", "bob")])

        self.confluence.add_user_in_restricted_page("bob", "1", "Edit")

        self.assertEqual(self.sent, {"Edit": ["bob"]})

    def test_remove_from_a_page_restricted_for_editing(self):
        self._with_restrictions(Edit=[_entry("Edit", "ada"), _entry("Edit", "bob")])

        self.confluence.remove_user_from_restricted_page("bob", "1")

        self.assertEqual(self.sent, {"Edit": ["ada"]})

    def test_remove_from_both_types(self):
        self._with_restrictions(View=[_entry("View", "bob"), _entry("View", "ada")], Edit=[_entry("Edit", "bob")])

        self.confluence.remove_user_from_restricted_page("bob", "1")

        self.assertEqual(self.sent, {"View": ["ada"], "Edit": []})

    def test_remove_an_unknown_user_raises(self):
        self._with_restrictions(Edit=[_entry("Edit", "ada")])

        with self.assertRaises(JsonRPCRestrictionsError):
            self.confluence.remove_user_from_restricted_page("bob", "1")
