from django.contrib.auth.models import AnonymousUser, Group
from django.test import TestCase
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.accounts.permissions import is_platform_operator


class PlatformOperatorTests(TestCase):
    def test_root_and_admin_group_are_operators(self):
        root = User.objects.create_user(email="root@example.com", password="x")
        root.is_superuser = True
        root.save()
        admin = User.objects.create_user(email="admin@example.com", password="x")
        admin.groups.add(Group.objects.create(name="Admin"))
        member = User.objects.create_user(email="user@example.com", password="x")
        member.groups.add(Group.objects.create(name="User"))

        self.assertTrue(is_platform_operator(root))
        self.assertTrue(is_platform_operator(admin))
        self.assertFalse(is_platform_operator(member))
        self.assertFalse(is_platform_operator(AnonymousUser()))

    def test_inactive_user_is_not_an_operator(self):
        root = User.objects.create_user(email="root@example.com", password="x")
        root.is_superuser = True
        root.is_active = False
        root.save()
        self.assertFalse(is_platform_operator(root))

    def test_current_user_endpoint_reports_the_flag(self):
        user = User.objects.create_user(email="user@example.com", password="x")
        client = APIClient()
        client.force_authenticate(user=user)

        self.assertIs(client.get("/api/v1/identity/auth/me/").json()["is_platform_operator"], False)
        user.groups.add(Group.objects.create(name="Admin"))
        self.assertIs(client.get("/api/v1/identity/auth/me/").json()["is_platform_operator"], True)
