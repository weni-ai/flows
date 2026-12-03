import json
from unittest.mock import patch

from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APIClient
from weni.internal.models import TicketerQueue

from django.contrib.auth.models import User

from temba.api.v2.internals.tickets.serializers import UpdateTicketerSerializer, redact_ticketer_config
from temba.api.v2.validators import LambdaURLValidator
from temba.mailroom.client import MailroomException
from temba.tests import TembaTest
from temba.tickets.models import Ticket, Ticketer


class TicketerSerializerHelpersTest(TembaTest):
    def test_redact_ticketer_config_masks_secrets_only(self):
        config = {"base_url": "https://example.com", "api_token": "secret", "webhook_secret": "hook"}
        redacted = redact_ticketer_config(config)
        self.assertEqual(redacted["api_token"], "***")
        self.assertEqual(redacted["webhook_secret"], "***")
        self.assertEqual(redacted["base_url"], "https://example.com")
        self.assertEqual(config["api_token"], "secret")

    def test_redact_ticketer_config_masks_extended_keys_without_mutating_input(self):
        config = {
            "oauth_token": "o",
            "secret": "s",
            "push_token": "p",
            "auth_token": "a",
            "admin_auth_token": "aa",
            "api_key": "k",
            "project_auth": "pa",
            "empty_secret": "",
            "base_url": "https://example.com",
        }
        original = dict(config)
        redacted = redact_ticketer_config(config)
        for key in (
            "oauth_token",
            "secret",
            "push_token",
            "auth_token",
            "admin_auth_token",
            "api_key",
            "project_auth",
        ):
            self.assertEqual(redacted[key], "***", key)
        self.assertEqual(redacted["base_url"], "https://example.com")
        self.assertEqual(config, original)

    def test_redact_ticketer_config_non_dict_returns_empty(self):
        self.assertEqual(redact_ticketer_config(None), {})
        self.assertEqual(redact_ticketer_config("api_token"), {})
        self.assertEqual(redact_ticketer_config(["api_token"]), {})

    def test_update_serializer_replaces_name_and_config(self):
        ticketer = Ticketer.create(self.org, self.admin, "generic", "Old", {"api_token": "old"})
        serializer = UpdateTicketerSerializer(
            data={
                "user": self.admin.email,
                "org": str(self.org.proj_uuid),
                "name": "New",
                "ticketer_type": "generic",
                "config": {"base_url": "https://n.example", "api_token": "new"},
            }
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        updated = serializer.update(ticketer, serializer.validated_data)
        updated.refresh_from_db()
        self.assertEqual(updated.name, "New")
        self.assertEqual(updated.config["api_token"], "new")
        self.assertEqual(updated.modified_by, self.admin)

    def test_update_serializer_rejects_type_change(self):
        ticketer = Ticketer.create(self.org, self.admin, "generic", "Name", {})
        serializer = UpdateTicketerSerializer(
            instance=ticketer,
            data={
                "user": self.admin.email,
                "org": str(self.org.proj_uuid),
                "name": "Name",
                "ticketer_type": "mailgun",
                "config": {"base_url": "https://n.example"},
            },
        )
        self.assertFalse(serializer.is_valid())
        self.assertIn("ticketer_type", serializer.errors)

    def test_update_serializer_omitted_type_unchanged_for_non_generic(self):
        ticketer = Ticketer.create(self.org, self.admin, "mailgun", "MG", {})
        serializer = UpdateTicketerSerializer(
            instance=ticketer,
            data={
                "user": self.admin.email,
                "org": str(self.org.proj_uuid),
                "name": "MG Updated",
                "config": {"base_url": "https://n.example"},
            },
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        updated = serializer.update(ticketer, serializer.validated_data)
        updated.refresh_from_db()
        self.assertEqual(updated.ticketer_type, "mailgun")


class TicketAssigneeViewTest(TembaTest):
    @patch("temba.api.v2.internals.tickets.views.TicketAssigneeView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.TicketAssigneeView.permission_classes", [])
    def test_request_without_body(self):
        url = "/api/v2/internals/ticket_assignee"
        response = self.client.post(url)

        self.assertEqual(response.status_code, 400)

    @patch("temba.api.v2.internals.tickets.views.TicketAssigneeView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.TicketAssigneeView.permission_classes", [])
    def test_request_with_invalid_email(self):
        url = "/api/v2/internals/ticket_assignee"
        body = {"email": "user_email@", "uuid": "bca00a03-20fa-4cc0-8920-885371241b55"}
        response = self.client.post(url, data=body)

        self.assertEqual(response.status_code, 400)

    @patch("temba.api.v2.internals.tickets.views.TicketAssigneeView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.TicketAssigneeView.permission_classes", [])
    def test_request_with_invalid_uuid(self):
        url = "/api/v2/internals/ticket_assignee"
        body = {"email": "user_email@email.com", "uuid": "bca00a03-20fa-4cc0-8920-885371241b55"}
        response = self.client.post(url, data=body)

        self.assertEqual(response.status_code, 404)

    @patch("temba.api.v2.internals.tickets.views.TicketAssigneeView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.TicketAssigneeView.permission_classes", [])
    def test_request_success(self):
        ticketer = Ticketer.create(self.org, self.user, "WWC", "Email (junior@email.com)", {})
        contact = self.create_contact("Junior", urns=["whatsapp:5561912345678"])

        ticket = Ticket.objects.create(
            org=self.org,
            ticketer=ticketer,
            contact=contact,
            topic=self.org.default_ticket_topic,
            body="Where are my cookies?",
            status="O",
        )
        url = "/api/v2/internals/ticket_assignee"
        body = {"email": "user_email@email.com", "uuid": ticket.uuid}
        response = self.client.post(url, data=body)

        self.assertEqual(response.status_code, 200)

        ticket.refresh_from_db()
        self.assertEqual(ticket.assignee.email, "user_email@email.com")


class CreateTicketerViewTest(TembaTest):
    def setUp(self):
        super().setUp()
        self.url = "/api/v2/internals/ticketer"
        self.config = {
            "base_url": "https://example.com",
            "api_token": "api-token-123",
            "webhook_secret": "webhook-secret-123",
            "skip_webhook_hmac": "true",
            "project_uuid": str(self.org.proj_uuid),
            "project_name": "org support",
        }

    def valid_body(self):
        return {
            "user": self.admin.email,
            "org": str(self.org.proj_uuid),
            "name": "Generic Ticketer",
            "ticketer_type": "generic",
            "config": json.dumps(self.config),
        }

    def authenticated_client(self, user=None):
        client = APIClient()
        client.force_authenticate(user=user or self.admin)
        return client

    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.permission_classes", [])
    def test_create_ticketer_success(self):
        response = self.authenticated_client().post(self.url, data=self.valid_body())

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["name"], "Generic Ticketer")
        self.assertEqual(response.data["ticketer_type"], "generic")
        self.assertEqual(response.data["config"], self.config)

        ticketer = Ticketer.objects.get(uuid=response.data["uuid"])
        self.assertEqual(ticketer.org, self.org)
        self.assertEqual(ticketer.created_by, self.admin)
        self.assertEqual(ticketer.config, self.config)

    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.permission_classes", [])
    def test_create_ticketer_defaults_type_to_generic(self):
        body = self.valid_body()
        del body["ticketer_type"]

        response = self.authenticated_client().post(self.url, data=body)

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["ticketer_type"], "generic")

    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.permission_classes", [])
    def test_create_ticketer_without_body(self):
        response = self.client.post(self.url)

        self.assertEqual(response.status_code, 400)

    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.permission_classes", [])
    def test_create_ticketer_with_invalid_project(self):
        body = self.valid_body()
        body["org"] = "91b45788-8beb-48dd-8355-64aab570e0c9"

        response = self.client.post(self.url, data=body)

        self.assertEqual(response.status_code, 400)
        self.assertIn("org", response.data)

    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.permission_classes", [])
    def test_create_ticketer_with_unknown_user(self):
        body = self.valid_body()
        body["user"] = "unknown@email.com"

        response = self.client.post(self.url, data=body)

        self.assertEqual(response.status_code, 400)
        self.assertIn("user", response.data)

    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.permission_classes", [])
    def test_create_ticketer_without_config(self):
        body = self.valid_body()
        del body["config"]

        response = self.authenticated_client().post(self.url, data=body)

        self.assertEqual(response.status_code, 400)
        self.assertIn("config", response.data)

    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.permission_classes", [])
    def test_create_ticketer_user_mismatch(self):
        other_user = User.objects.create_user(username="otheruser", email="other@example.com", password="secret")
        body = self.valid_body()
        body["user"] = other_user.email

        response = self.authenticated_client().post(self.url, data=body)

        self.assertEqual(response.status_code, 403)
        self.assertIn("permission", response.data)

    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.permission_classes", [])
    def test_create_ticketer_with_matching_user(self):
        body = self.valid_body()

        response = self.authenticated_client().post(self.url, data=body)

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["name"], "Generic Ticketer")

    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.permission_classes", [])
    def test_create_ticketer_without_connect_permission(self):
        body = self.valid_body()
        body["user"] = self.editor.email

        response = self.authenticated_client(self.editor).post(self.url, data=body)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["permission"], ["User lacks tickets.ticketer_connect on this org"])
        self.assertFalse(Ticketer.objects.filter(name="Generic Ticketer").exists())

    def list_params(self):
        return {"org": str(self.org.proj_uuid), "user": self.admin.email}

    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.permission_classes", [])
    def test_list_ticketers_newest_first_without_config(self):
        older = Ticketer.create(self.org, self.admin, "generic", "Older", self.config)
        newer = Ticketer.create(self.org, self.admin, "generic", "Newer", self.config)

        response = self.authenticated_client().get(self.url, self.list_params())

        self.assertEqual(response.status_code, 200)
        results = response.data["results"]
        self.assertEqual([r["uuid"] for r in results], [str(newer.uuid), str(older.uuid)])
        for result in results:
            self.assertNotIn("config", result)
            self.assertEqual(set(result.keys()), {"uuid", "name", "ticketer_type", "created_on"})

    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.permission_classes", [])
    def test_list_ticketers_empty(self):
        response = self.authenticated_client().get(self.url, self.list_params())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"results": []})

    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.permission_classes", [])
    def test_list_ticketers_excludes_inactive_and_other_orgs(self):
        active = Ticketer.create(self.org, self.admin, "generic", "Active", self.config)
        inactive = Ticketer.create(self.org, self.admin, "generic", "Inactive", self.config)
        inactive.is_active = False
        inactive.save(update_fields=("is_active",))
        Ticketer.create(self.org2, self.admin, "generic", "Other org", self.config)

        response = self.authenticated_client().get(self.url, self.list_params())

        self.assertEqual([r["uuid"] for r in response.data["results"]], [str(active.uuid)])

    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.CreateTicketerView.permission_classes", [])
    def test_list_ticketers_requires_org(self):
        response = self.authenticated_client().get(self.url, {"user": self.admin.email})

        self.assertEqual(response.status_code, 400)
        self.assertIn("org", response.data)


class TicketerItemViewTest(TembaTest):
    def setUp(self):
        super().setUp()
        self.url = "/api/v2/internals/ticketer"
        self.config = {
            "base_url": "https://example.com",
            "api_token": "api-token-123",
            "webhook_secret": "webhook-secret-123",
            "skip_webhook_hmac": "true",
            "project_uuid": str(self.org.proj_uuid),
            "project_name": "org support",
        }
        self.ticketer = Ticketer.create(self.org, self.admin, "generic", "Generic Ticketer", self.config)

    def authenticated_client(self, user=None):
        client = APIClient()
        client.force_authenticate(user=user or self.admin)
        return client

    def params(self, org=None):
        return {"org": str((org or self.org).proj_uuid), "user": self.admin.email}

    def item_url(self, ticketer=None):
        return f"{self.url}/{(ticketer or self.ticketer).uuid}"

    def delete_url(self, ticketer=None):
        params = self.params()
        return f"{self.item_url(ticketer)}?org={params['org']}&user={params['user']}"

    def put_body(self, **overrides):
        body = {
            "user": self.admin.email,
            "org": str(self.org.proj_uuid),
            "name": "Renamed Ticketer",
            "ticketer_type": "generic",
            "config": json.dumps({"base_url": "https://new.example.com", "api_token": "new-secret-token"}),
        }
        body.update(overrides)
        return body

    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.permission_classes", [])
    def test_get_ticketer_redacts_secrets(self):
        response = self.authenticated_client().get(self.item_url(), self.params())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["uuid"], str(self.ticketer.uuid))
        self.assertEqual(response.data["name"], "Generic Ticketer")
        self.assertEqual(response.data["config"]["api_token"], "***")
        self.assertEqual(response.data["config"]["webhook_secret"], "***")
        self.assertEqual(response.data["config"]["base_url"], "https://example.com")

        self.ticketer.refresh_from_db()
        self.assertEqual(self.ticketer.config["api_token"], "api-token-123")

    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.permission_classes", [])
    def test_get_ticketer_from_other_org_is_404(self):
        other = Ticketer.create(self.org2, self.admin, "generic", "Other", self.config)
        response = self.authenticated_client().get(self.item_url(other), self.params())

        self.assertEqual(response.status_code, 404)

    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.permission_classes", [])
    def test_get_ticketer_requires_org(self):
        response = self.authenticated_client().get(self.item_url(), {"user": self.admin.email})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["org"], ["This field is required."])

    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.permission_classes", [])
    def test_get_inactive_ticketer_is_404(self):
        self.ticketer.is_active = False
        self.ticketer.save(update_fields=("is_active",))

        response = self.authenticated_client().get(self.item_url(), self.params())

        self.assertEqual(response.status_code, 404)

    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.permission_classes", [])
    def test_put_ticketer_updates_name_and_config(self):
        response = self.authenticated_client().put(self.item_url(), data=self.put_body())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["uuid"], str(self.ticketer.uuid))
        self.assertEqual(response.data["name"], "Renamed Ticketer")
        self.assertEqual(response.data["config"]["api_token"], "new-secret-token")

        self.ticketer.refresh_from_db()
        self.assertEqual(self.ticketer.name, "Renamed Ticketer")
        self.assertEqual(self.ticketer.config["api_token"], "new-secret-token")
        self.assertEqual(self.ticketer.modified_by, self.admin)

    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.permission_classes", [])
    def test_put_ticketer_rejects_type_change(self):
        response = self.authenticated_client().put(self.item_url(), data=self.put_body(ticketer_type="mailgun"))

        self.assertEqual(response.status_code, 400)
        self.assertIn("ticketer_type", response.data)

        self.ticketer.refresh_from_db()
        self.assertEqual(self.ticketer.name, "Generic Ticketer")
        self.assertEqual(self.ticketer.ticketer_type, "generic")

    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.permission_classes", [])
    def test_put_unknown_ticketer_is_404(self):
        self.ticketer.is_active = False
        self.ticketer.save(update_fields=("is_active",))

        response = self.authenticated_client().put(self.item_url(), data=self.put_body())

        self.assertEqual(response.status_code, 404)

    @patch("temba.mailroom.client.MailroomClient.ticket_close")
    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.permission_classes", [])
    def test_delete_ticketer_closes_tickets_and_releases(self, mock_ticket_close):
        contact = self.create_contact("Bob", urns=["twitter:bobby"])
        ticket = Ticket.objects.create(
            org=self.org,
            ticketer=self.ticketer,
            contact=contact,
            topic=self.org.default_ticket_topic,
            body="Where are my cookies?",
            status="O",
        )

        response = self.authenticated_client().delete(self.delete_url())

        self.assertEqual(response.status_code, 204)
        self.ticketer.refresh_from_db()
        self.assertFalse(self.ticketer.is_active)
        mock_ticket_close.assert_called_once_with(self.org.id, self.admin.id, [ticket.id], force=True)

    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.permission_classes", [])
    def test_delete_internal_ticketer_is_400(self):
        internal = Ticketer.create(self.org, self.admin, "internal", "Internal", {})

        response = self.authenticated_client().delete(self.delete_url(internal))

        self.assertEqual(response.status_code, 400)
        self.assertIn("ticketer", response.data)
        internal.refresh_from_db()
        self.assertTrue(internal.is_active)

    @patch("temba.mailroom.client.MailroomClient.ticket_close")
    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.authentication_classes", [])
    @patch("temba.api.v2.internals.tickets.views.TicketerItemView.permission_classes", [])
    def test_delete_twice_second_is_404(self, mock_ticket_close):
        first = self.authenticated_client().delete(self.delete_url())
        second = self.authenticated_client().delete(self.delete_url())

        self.assertEqual(first.status_code, 204)
        self.assertEqual(second.status_code, 404)


class OpenTicketTest(TembaTest):
    def setUp(self):
        super().setUp()
        self.joe = self.create_contact("Joe Blow", phone="123", fields={"age": "17", "gender": "male"})
        self.ticketer = Ticketer.create(
            self.org,
            self.admin,
            "wenichats",
            "Support Tickets",
            {"sector_uuid": "30df650c-f15a-4996-b825-2a35cdc941cc"},
        )

    def ticket_open_return_value(self):
        return {
            "body": '{"history_after": "2025-01-01 00:00:00"}',
            "external_id": "8ecb1e4a-b457-4645-a161-e2b02ddffa88",
            "ticketer": {
                "name": self.ticketer.name,
                "uuid": self.ticketer.uuid,
            },
            "topic": {
                "name": "General",
                "queue_uuid": self.org.default_ticket_topic.queue_uuid,
                "uuid": self.org.default_ticket_topic.uuid,
            },
            "uuid": "970b8069-50f5-4f6f-8f41-6b2d9f33d623",
        }

    @patch.object(LambdaURLValidator, "protected_resource")
    @patch("temba.mailroom.client.MailroomClient.ticket_open")
    def test_open_ticket(self, mock_ticket_open, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        mock_ticket_open.return_value = self.ticket_open_return_value()

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": self.org.proj_uuid,
            "ticketer": self.ticketer.uuid,
            "contact": self.joe.uuid,
            "assignee": "user_email@email.com",
            "topic": self.org.default_ticket_topic.uuid,
            "conversation_started_on": "2025-01-01 00:00:00",
        }
        response = self.client.post(url, data=body, content_type="application/json")

        mock_ticket_open.assert_called_once_with(
            self.org.id,
            self.joe.id,
            self.ticketer.id,
            self.org.default_ticket_topic.id,
            0,
            '{"history_after": "2025-01-01 00:00:00+02:00"}',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["uuid"], "970b8069-50f5-4f6f-8f41-6b2d9f33d623")
        self.assertEqual(response.data["topic"]["uuid"], self.org.default_ticket_topic.uuid)

    @patch.object(LambdaURLValidator, "protected_resource")
    @patch("temba.mailroom.client.MailroomClient.ticket_open")
    def test_open_ticket_without_assignee(self, mock_ticket_open, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        mock_ticket_open.return_value = self.ticket_open_return_value()

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": self.org.proj_uuid,
            "ticketer": self.ticketer.uuid,
            "contact": self.joe.uuid,
            "topic": self.org.default_ticket_topic.uuid,
            "conversation_started_on": "2025-01-01 00:00:00",
        }
        response = self.client.post(url, data=body, content_type="application/json")

        self.assertEqual(response.status_code, 200)

    @patch.object(LambdaURLValidator, "protected_resource")
    @patch("temba.mailroom.client.MailroomClient.ticket_open")
    def test_open_ticket_with_assignee_empty(self, mock_ticket_open, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        mock_ticket_open.return_value = self.ticket_open_return_value()

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": self.org.proj_uuid,
            "ticketer": self.ticketer.uuid,
            "contact": self.joe.uuid,
            "assignee": "",
            "topic": self.org.default_ticket_topic.uuid,
            "conversation_started_on": "2025-01-01 00:00:00",
        }
        response = self.client.post(url, data=body, content_type="application/json")

        self.assertEqual(response.status_code, 200)

    @patch.object(LambdaURLValidator, "protected_resource")
    @patch("temba.mailroom.client.MailroomClient.ticket_open")
    def test_open_ticket_with_urn(self, mock_ticket_open, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        mock_ticket_open.return_value = self.ticket_open_return_value()

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": self.org.proj_uuid,
            "ticketer": self.ticketer.uuid,
            "contact_urn": self.joe.urns.first().identity,
            "assignee": "user_email@email.com",
            "topic": self.org.default_ticket_topic.uuid,
            "conversation_started_on": "2025-01-01 00:00:00",
        }
        response = self.client.post(url, data=body, content_type="application/json")

        mock_ticket_open.assert_called_once_with(
            self.org.id,
            self.joe.id,
            self.ticketer.id,
            self.org.default_ticket_topic.id,
            0,
            '{"history_after": "2025-01-01 00:00:00+02:00"}',
        )

        self.assertEqual(response.status_code, 200)

    @patch.object(LambdaURLValidator, "protected_resource")
    def test_open_ticket_without_ticketer(self, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": self.org.proj_uuid,
            "contact": self.joe.uuid,
            "assignee": "user_email@email.com",
            "topic": self.org.default_ticket_topic.uuid,
            "conversation_started_on": "2025-01-01 00:00:00",
        }
        response = self.client.post(url, data=body, content_type="application/json")

        self.assertEqual(response.status_code, 400)

    @patch.object(LambdaURLValidator, "protected_resource")
    def test_open_ticket_not_found_ticketer(self, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": self.org.proj_uuid,
            "contact": self.joe.uuid,
            "ticketer": "77305cb6-4867-48f0-8d53-8d853e4ead1c",
            "assignee": "user_email@email.com",
            "topic": self.org.default_ticket_topic.uuid,
            "conversation_started_on": "2025-01-01 00:00:00",
        }
        response = self.client.post(url, data=body, content_type="application/json")

        self.assertEqual(response.status_code, 400)

    @patch.object(LambdaURLValidator, "protected_resource")
    def test_open_ticket_without_topic(self, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": self.org.proj_uuid,
            "ticketer": self.ticketer.uuid,
            "contact": self.joe.uuid,
            "assignee": "user_email@email.com",
            "conversation_started_on": "2025-01-01 00:00:00",
        }
        response = self.client.post(url, data=body, content_type="application/json")

        self.assertEqual(response.status_code, 400)

    @patch.object(LambdaURLValidator, "protected_resource")
    def test_open_ticket_not_found_topic(self, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": self.org.proj_uuid,
            "ticketer": self.ticketer.uuid,
            "contact": self.joe.uuid,
            "topic": "90ea2409-59d9-4cb6-b1ea-b92eabb373d0",
            "assignee": "user_email@email.com",
            "conversation_started_on": "2025-01-01 00:00:00",
        }
        response = self.client.post(url, data=body, content_type="application/json")

        self.assertEqual(response.status_code, 400)

    @patch.object(LambdaURLValidator, "protected_resource")
    @patch("temba.mailroom.client.MailroomClient.ticket_open")
    def test_open_ticket_invalid_topic(self, mock_ticket_open, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        error_response = {"error": "queue not found"}
        mock_ticket_open.side_effect = MailroomException("ticket_open", None, error_response)

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": self.org.proj_uuid,
            "ticketer": self.ticketer.uuid,
            "contact": self.joe.uuid,
            "assignee": "user_email@email.com",
            "topic": self.org.default_ticket_topic.uuid,
            "conversation_started_on": "2025-01-01 00:00:00",
        }
        response = self.client.post(url, data=body, content_type="application/json")

        mock_ticket_open.assert_called_once_with(
            self.org.id,
            self.joe.id,
            self.ticketer.id,
            self.org.default_ticket_topic.id,
            0,
            '{"history_after": "2025-01-01 00:00:00+02:00"}',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data, str(error_response))

    @patch.object(LambdaURLValidator, "protected_resource")
    @patch("temba.mailroom.client.MailroomClient.ticket_open")
    def test_open_ticket_with_assignee(self, mock_ticket_open, mock_protected_resource):
        self.user = User.objects.create_user(username="suppport", email="suppport@email.com")
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        mock_ticket_open.return_value = self.ticket_open_return_value()

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": self.org.proj_uuid,
            "ticketer": self.ticketer.uuid,
            "contact": self.joe.uuid,
            "assignee": self.user.email,
            "topic": self.org.default_ticket_topic.uuid,
            "conversation_started_on": "2025-01-01 00:00:00",
        }
        response = self.client.post(url, data=body, content_type="application/json")

        mock_ticket_open.assert_called_once_with(
            self.org.id,
            self.joe.id,
            self.ticketer.id,
            self.org.default_ticket_topic.id,
            self.user.id,
            '{"history_after": "2025-01-01 00:00:00+02:00"}',
        )

        self.assertEqual(response.status_code, 200)

    @patch.object(LambdaURLValidator, "protected_resource")
    def test_open_ticket_wrong_contact(self, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": self.org.proj_uuid,
            "ticketer": self.ticketer.uuid,
            "contact": "0f3e1b46-a58e-4246-8fae-52bfd3087850",
            "assignee": "user_email@email.com",
            "topic": self.org.default_ticket_topic.uuid,
            "conversation_started_on": "2025-01-01 00:00:00",
        }
        response = self.client.post(url, data=body, content_type="application/json")

        self.assertEqual(response.status_code, 400)

    @patch.object(LambdaURLValidator, "protected_resource")
    def test_open_ticket_wrong_urn(self, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": self.org.proj_uuid,
            "ticketer": self.ticketer.uuid,
            "contact_urn": "5582998765432",
            "assignee": "user_email@email.com",
            "topic": self.org.default_ticket_topic.uuid,
            "conversation_started_on": "2025-01-01 00:00:00",
        }
        response = self.client.post(url, data=body, content_type="application/json")

        self.assertEqual(response.status_code, 400)

    @patch.object(LambdaURLValidator, "protected_resource")
    def test_open_ticket_invalid_project(self, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": "30df650c-f15a-4996-b825-2a35cdc941cc",
            "ticketer": self.ticketer.uuid,
            "contact": self.joe.uuid,
            "topic": self.org.default_ticket_topic.uuid,
            "conversation_started_on": "2025-01-01 00:00:00",
        }
        response = self.client.post(url, data=body, content_type="application/json")

        self.assertEqual(response.status_code, 400)

    @patch.object(LambdaURLValidator, "protected_resource")
    @patch("temba.mailroom.client.MailroomClient.ticket_open")
    def test_open_ticket_returning_error(self, mock_ticket_open, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        error_response = {"error": '{"detail":"The contact already have an open room in the project"}'}

        mock_ticket_open.side_effect = MailroomException("ticket/open", {"org_id": self.org.id}, error_response)

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": self.org.proj_uuid,
            "ticketer": self.ticketer.uuid,
            "contact": self.joe.uuid,
            "assignee": "user_email@email.com",
            "topic": self.org.default_ticket_topic.uuid,
            "conversation_started_on": "2025-01-01 00:00:00",
        }
        response = self.client.post(url, data=body, content_type="application/json")

        mock_ticket_open.assert_called_once()

        self.assertEqual(response.status_code, 500)

        self.assertEqual(response.data, error_response)

    @patch.object(LambdaURLValidator, "protected_resource")
    @patch("temba.mailroom.client.MailroomClient.ticket_open")
    def test_open_ticket_with_protocol(self, mock_ticket_open, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        mock_ticket_open.return_value = self.ticket_open_return_value()

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": self.org.proj_uuid,
            "ticketer": self.ticketer.uuid,
            "contact": self.joe.uuid,
            "assignee": "user_email@email.com",
            "topic": self.org.default_ticket_topic.uuid,
            "conversation_started_on": "2025-01-01 00:00:00",
            "protocol": "whatsapp",
        }
        response = self.client.post(url, data=body, content_type="application/json")

        mock_ticket_open.assert_called_once_with(
            self.org.id,
            self.joe.id,
            self.ticketer.id,
            self.org.default_ticket_topic.id,
            0,
            '{"history_after": "2025-01-01 00:00:00+02:00", "protocol": "whatsapp"}',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["uuid"], "970b8069-50f5-4f6f-8f41-6b2d9f33d623")

    @patch.object(LambdaURLValidator, "protected_resource")
    @patch("temba.mailroom.client.MailroomClient.ticket_open")
    def test_open_ticket_with_empty_protocol(self, mock_ticket_open, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        mock_ticket_open.return_value = self.ticket_open_return_value()

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": self.org.proj_uuid,
            "ticketer": self.ticketer.uuid,
            "contact": self.joe.uuid,
            "assignee": "user_email@email.com",
            "topic": self.org.default_ticket_topic.uuid,
            "conversation_started_on": "2025-01-01 00:00:00",
            "protocol": "",
        }
        response = self.client.post(url, data=body, content_type="application/json")

        mock_ticket_open.assert_called_once_with(
            self.org.id,
            self.joe.id,
            self.ticketer.id,
            self.org.default_ticket_topic.id,
            0,
            '{"history_after": "2025-01-01 00:00:00+02:00"}',
        )

        self.assertEqual(response.status_code, 200)

    @patch.object(LambdaURLValidator, "protected_resource")
    def test_open_ticket_with_protocol_too_long(self, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        url = "/api/v2/internals/open_ticket"
        # Protocol with 65 characters (exceeds max_length=64)
        long_protocol = "a" * 65
        body = {
            "project": self.org.proj_uuid,
            "ticketer": self.ticketer.uuid,
            "contact": self.joe.uuid,
            "assignee": "user_email@email.com",
            "topic": self.org.default_ticket_topic.uuid,
            "conversation_started_on": "2025-01-01 00:00:00",
            "protocol": long_protocol,
        }
        response = self.client.post(url, data=body, content_type="application/json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("protocol", response.data)

    @patch.object(LambdaURLValidator, "protected_resource")
    @patch("temba.mailroom.client.MailroomClient.ticket_open")
    def test_open_ticket_with_null_protocol(self, mock_ticket_open, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        mock_ticket_open.return_value = self.ticket_open_return_value()

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": self.org.proj_uuid,
            "ticketer": self.ticketer.uuid,
            "contact": self.joe.uuid,
            "assignee": "user_email@email.com",
            "topic": self.org.default_ticket_topic.uuid,
            "conversation_started_on": "2025-01-01 00:00:00",
            "protocol": None,
        }
        response = self.client.post(url, data=body, content_type="application/json")

        mock_ticket_open.assert_called_once_with(
            self.org.id,
            self.joe.id,
            self.ticketer.id,
            self.org.default_ticket_topic.id,
            0,
            '{"history_after": "2025-01-01 00:00:00+02:00"}',
        )

        self.assertEqual(response.status_code, 200)

    @patch.object(LambdaURLValidator, "protected_resource")
    @patch("temba.mailroom.client.MailroomClient.ticket_open")
    def test_open_ticket_without_conversation_started_on(self, mock_ticket_open, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        mock_ticket_open.return_value = self.ticket_open_return_value()

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": self.org.proj_uuid,
            "ticketer": self.ticketer.uuid,
            "contact": self.joe.uuid,
            "topic": self.org.default_ticket_topic.uuid,
        }
        response = self.client.post(url, data=body, content_type="application/json")

        mock_ticket_open.assert_called_once_with(
            self.org.id,
            self.joe.id,
            self.ticketer.id,
            self.org.default_ticket_topic.id,
            0,
            "{}",
        )

        self.assertEqual(response.status_code, 200)

    @patch.object(LambdaURLValidator, "protected_resource")
    @patch("temba.mailroom.client.MailroomClient.ticket_open")
    def test_open_ticket_wenichats_without_topic(self, mock_ticket_open, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": self.org.proj_uuid,
            "ticketer": self.ticketer.uuid,
            "contact": self.joe.uuid,
        }
        response = self.client.post(url, data=body, content_type="application/json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("topic", response.data)
        mock_ticket_open.assert_not_called()

    @patch.object(LambdaURLValidator, "protected_resource")
    @patch("temba.mailroom.client.MailroomClient.ticket_open")
    def test_open_ticket_non_wenichats_without_topic(self, mock_ticket_open, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)
        mock_ticket_open.return_value = self.ticket_open_return_value()

        generic_ticketer = Ticketer.create(self.org, self.admin, "generic", "Generic Ticketer", {})

        url = "/api/v2/internals/open_ticket"
        body = {
            "project": self.org.proj_uuid,
            "ticketer": generic_ticketer.uuid,
            "contact": self.joe.uuid,
        }
        response = self.client.post(url, data=body, content_type="application/json")

        mock_ticket_open.assert_called_once_with(
            self.org.id,
            self.joe.id,
            generic_ticketer.id,
            self.org.default_ticket_topic.id,
            0,
            "{}",
        )
        self.assertEqual(response.status_code, 200)


class GetDepartmentsViewTest(TembaTest):
    @patch.object(LambdaURLValidator, "protected_resource")
    def test_get_departments(self, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        url = f"/api/v2/internals/get_departments?project={self.org.proj_uuid}"
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)

    @patch.object(LambdaURLValidator, "protected_resource")
    def test_get_departments_with_uuid(self, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)
        ticketer = Ticketer.create(
            self.org,
            self.admin,
            "wenichats",
            "Viewers Ticketer",
            {"sector_uuid": "bae31477-1a17-4302-9b1a-902f1b22fdce"},
        )

        queue = TicketerQueue.objects.create(
            created_by=self.user,
            modified_by=self.user,
            org=self.org,
            name="Fake Queue",
            queue_purpose="Conversations related to billing",
            ticketer=ticketer,
        )

        url = f"/api/v2/internals/get_departments?project={self.org.proj_uuid}&uuid={ticketer.uuid}"
        response = self.client.get(url)

        expected_data = {
            "ticketer_uuid": str(ticketer.uuid),
            "ticketer_name": ticketer.name,
            "type": str(ticketer.ticketer_type),
            "created_on": ticketer.created_on.isoformat().replace("+00:00", "Z"),
            "topics": [
                {
                    "topic_name": queue.name,
                    "topic_uuid": str(queue.uuid),
                    "topic_purpose": queue.queue_purpose,
                }
            ],
        }

        self.assertEqual(response.status_code, 200)

        response_results = [dict(item) for item in response.data.get("results", [])]

        self.assertIn(expected_data, response_results)

    @patch.object(LambdaURLValidator, "protected_resource")
    def test_get_departments_generic_ticketer_returns_default_topic(self, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        ticketer = Ticketer.create(
            self.org,
            self.admin,
            "generic",
            "External Generic",
            {"base_url": "https://example.com", "api_token": "token"},
        )

        topic_count = self.org.topics.count()
        queue_count = TicketerQueue.objects.filter(ticketer=ticketer).count()

        url = f"/api/v2/internals/get_departments?project={self.org.proj_uuid}&uuid={ticketer.uuid}"
        response = self.client.get(url)

        default_topic = self.org.default_ticket_topic
        self.assertNotEqual(str(default_topic.uuid), str(default_topic.queue_uuid))
        expected_data = {
            "ticketer_uuid": str(ticketer.uuid),
            "ticketer_name": ticketer.name,
            "type": "generic",
            "created_on": ticketer.created_on.isoformat().replace("+00:00", "Z"),
            "topics": [
                {
                    "topic_name": default_topic.name,
                    "topic_uuid": str(default_topic.uuid),
                    "topic_purpose": None,
                }
            ],
        }

        self.assertEqual(response.status_code, 200)
        response_results = [dict(item) for item in response.data.get("results", [])]
        self.assertIn(expected_data, response_results)
        self.assertEqual(self.org.topics.count(), topic_count)
        self.assertEqual(TicketerQueue.objects.filter(ticketer=ticketer).count(), queue_count)

    @patch.object(LambdaURLValidator, "protected_resource")
    def test_get_departments_generic_ticketer_with_active_queue_returns_only_queue(self, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        ticketer = Ticketer.create(
            self.org,
            self.admin,
            "generic",
            "Generic With Queue",
            {"base_url": "https://example.com", "api_token": "token"},
        )
        queue = TicketerQueue.objects.create(
            created_by=self.user,
            modified_by=self.user,
            org=self.org,
            name="Billing",
            queue_purpose="Billing conversations",
            ticketer=ticketer,
        )

        url = f"/api/v2/internals/get_departments?project={self.org.proj_uuid}&uuid={ticketer.uuid}"
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        result = self._department_for(response, ticketer)
        self.assertEqual(
            result["topics"],
            [
                {
                    "topic_name": queue.name,
                    "topic_uuid": str(queue.uuid),
                    "topic_purpose": queue.queue_purpose,
                }
            ],
        )
        self.assertNotIn(str(self.org.default_ticket_topic.uuid), [topic["topic_uuid"] for topic in result["topics"]])

    @patch.object(LambdaURLValidator, "protected_resource")
    def test_get_departments_non_generic_ticketer_without_queue_returns_empty_topics(self, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        ticketer = Ticketer.create(
            self.org,
            self.admin,
            "wenichats",
            "Chats Without Queue",
            {"sector_uuid": "bae31477-1a17-4302-9b1a-902f1b22fdce"},
        )

        url = f"/api/v2/internals/get_departments?project={self.org.proj_uuid}&uuid={ticketer.uuid}"
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        result = self._department_for(response, ticketer)
        self.assertEqual(result["topics"], [])

    @patch.object(LambdaURLValidator, "protected_resource")
    def test_get_departments_generic_ticketer_with_only_inactive_queue_returns_default_topic(
        self, mock_protected_resource
    ):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        ticketer = Ticketer.create(
            self.org,
            self.admin,
            "generic",
            "Generic Inactive Queue",
            {"base_url": "https://example.com", "api_token": "token"},
        )
        inactive_queue = TicketerQueue.objects.create(
            created_by=self.user,
            modified_by=self.user,
            org=self.org,
            name="Retired",
            queue_purpose="No longer used",
            ticketer=ticketer,
            is_active=False,
        )

        url = f"/api/v2/internals/get_departments?project={self.org.proj_uuid}&uuid={ticketer.uuid}"
        response = self.client.get(url)

        default_topic = self.org.default_ticket_topic
        self.assertEqual(response.status_code, 200)
        result = self._department_for(response, ticketer)
        self.assertEqual(
            result["topics"],
            [
                {
                    "topic_name": default_topic.name,
                    "topic_uuid": str(default_topic.uuid),
                    "topic_purpose": None,
                }
            ],
        )
        self.assertNotIn(str(inactive_queue.uuid), [topic["topic_uuid"] for topic in result["topics"]])

    @patch.object(LambdaURLValidator, "protected_resource")
    def test_get_departments_fills_wenichats_and_generic_ticketers_independently(self, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        chats = Ticketer.create(
            self.org,
            self.admin,
            "wenichats",
            "Chats With Queue",
            {"sector_uuid": "bae31477-1a17-4302-9b1a-902f1b22fdce"},
        )
        queue = TicketerQueue.objects.create(
            created_by=self.user,
            modified_by=self.user,
            org=self.org,
            name="Support",
            queue_purpose="Support conversations",
            ticketer=chats,
        )
        generic = Ticketer.create(
            self.org,
            self.admin,
            "generic",
            "Generic Beside Chats",
            {"base_url": "https://example.com", "api_token": "token"},
        )

        url = f"/api/v2/internals/get_departments?project={self.org.proj_uuid}"
        response = self.client.get(url)

        default_topic = self.org.default_ticket_topic
        self.assertEqual(response.status_code, 200)
        chats_result = self._department_for(response, chats)
        generic_result = self._department_for(response, generic)
        self.assertEqual(
            chats_result["topics"],
            [
                {
                    "topic_name": queue.name,
                    "topic_uuid": str(queue.uuid),
                    "topic_purpose": queue.queue_purpose,
                }
            ],
        )
        self.assertEqual(
            generic_result["topics"],
            [
                {
                    "topic_name": default_topic.name,
                    "topic_uuid": str(default_topic.uuid),
                    "topic_purpose": None,
                }
            ],
        )

    def _department_for(self, response, ticketer):
        results = [dict(item) for item in response.data.get("results", [])]
        return next(item for item in results if item["ticketer_uuid"] == str(ticketer.uuid))

    @patch.object(LambdaURLValidator, "protected_resource")
    def test_get_departments_without_project(self, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        url = "/api/v2/internals/get_departments"
        response = self.client.get(url)

        self.assertEqual(response.status_code, 404)

    @patch.object(LambdaURLValidator, "protected_resource")
    def test_get_departments_with_invalid_project(self, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        url = "/api/v2/internals/get_departments?project=91b45788-8beb-48dd-8355-64aab570e0c9"
        response = self.client.get(url)

        self.assertEqual(response.status_code, 404)


class GetQueuesViewTest(TembaTest):
    @patch.object(LambdaURLValidator, "protected_resource")
    def test_get_queues(self, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        url = f"/api/v2/internals/get_queues?project={self.org.proj_uuid}"
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)

    @patch.object(LambdaURLValidator, "protected_resource")
    def test_get_queues_without_project(self, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        url = "/api/v2/internals/get_queues"
        response = self.client.get(url)

        self.assertEqual(response.status_code, 404)

    @patch.object(LambdaURLValidator, "protected_resource")
    def test_get_queues_with_invalid_project(self, mock_protected_resource):
        mock_protected_resource.return_value = Response({"message": "Access granted!"}, status=status.HTTP_200_OK)

        url = "/api/v2/internals/get_queues?project=91b45788-8beb-48dd-8355-64aab570e0c9"
        response = self.client.get(url)

        self.assertEqual(response.status_code, 404)
