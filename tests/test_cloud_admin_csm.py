"""Tests for CloudAdminUsers.update_profile."""

from unittest import TestCase
from unittest.mock import patch

from atlassian.cloud_admin import CloudAdminUsers


class TestCloudAdminUpdateProfile(TestCase):
    def setUp(self):
        self.admin = CloudAdminUsers("http://localhost", token="token")

    def test_update_profile(self):
        with patch.object(self.admin, "patch", return_value={}) as patched:
            self.admin.update_profile("account-id", {"name": "New Name"})
        patched.assert_called_once_with("users/account-id/manage/profile", data={"name": "New Name"})
