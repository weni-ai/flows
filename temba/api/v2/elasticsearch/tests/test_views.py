import json
import logging
import subprocess
import uuid
from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import ANY, patch
from urllib.parse import parse_qs, urlencode, urlparse

import pytz
import sentry_sdk
from elasticsearch import (
    ConnectionError,
    ConnectionTimeout,
    Elasticsearch,
    NotFoundError,
    SerializationError,
    TransportError,
)
from elasticsearch_dsl import Q, Search
from sentry_sdk.integrations.django import DjangoIntegration
from sentry_sdk.integrations.logging import LoggingIntegration
from weni.internal.models import Project

from django.conf import settings
from django.db import connection
from django.db.models.expressions import RawSQL
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from temba.api.v2.elasticsearch.serializers import (
    ES_MAX_RESULT_WINDOW,
    FALLBACK_LIST_SIZE,
    MAX_FIELDS_FILTER_KEYS,
    MAX_FILTERED_PAGE_SIZE,
    MAX_UUID_FILTER,
)
from temba.api.v2.elasticsearch.usecases import CONTACTS_INDEX
from temba.contacts.models import Contact, ContactField
from temba.tests import TembaNonAtomicTest, TembaTest

OIDC_BACKEND_FACTORY = "mozilla_django_oidc.contrib.drf.get_oidc_backend"
ELASTICSEARCH_CLIENT_CLASS = "temba.api.v2.elasticsearch.usecases.Elasticsearch"
INDEXER_TIMEOUT_SECONDS = 300
INDEX_STATE_SIZE = 1000


class TokenBackend:
    """
    Stands in for the OIDC provider, which is outside the test harness: maps a bearer token to a user the way the real
    backend does after asking the provider. Bearer parsing, the challenge and every permission stay real.
    """

    def __init__(self, users_by_token):
        self.users_by_token = users_by_token

    def get_or_create_user(self, access_token, id_token, payload):
        return self.users_by_token.get(access_token)


def fields_param(filters):
    return ("fields", json.dumps(filters))


def rebuild_contacts_index(test):
    """
    Runs the pinned rp-indexer against the database of this test and refreshes the index so the documents are visible
    """
    db = connection.settings_dict
    database_url = (
        f"postgres://{db['USER']}:{db['PASSWORD']}@{db['HOST'] or 'localhost'}:{db['PORT'] or 5432}/"
        f"{db['NAME']}?sslmode=disable"
    )
    result = subprocess.run(
        ["./rp-indexer", "-elastic-url", settings.ELASTICSEARCH_URL, "-db", database_url, "-rebuild"],
        capture_output=True,
        text=True,
        timeout=INDEXER_TIMEOUT_SECONDS,
    )
    output = (result.stdout + result.stderr).replace(database_url, "<database>")
    test.assertEqual(0, result.returncode, f"rp-indexer failed: {output[-2000:]}")

    client = Elasticsearch(settings.ELASTICSEARCH_URL)
    client.indices.refresh(index=CONTACTS_INDEX)
    return client


def index_state(client):
    client.indices.refresh(index=CONTACTS_INDEX)
    response = client.search(
        index=CONTACTS_INDEX, body={"query": {"match_all": {}}, "size": INDEX_STATE_SIZE, "version": True}
    )
    return sorted((hit["_id"], hit["_version"]) for hit in response["hits"]["hits"])


class ContactsElasticTestMixin:
    """
    Two projects with separate memberships and fields, and a controlled identity provider
    """

    PRECISE_SCORE = "0.1234567890123456789"

    def setUpProjects(self):
        self.other_admin = self.create_user("OtherAdmin")
        self.other_project = Project.objects.create(
            name="Other Project",
            timezone=pytz.timezone("Africa/Kigali"),
            brand=settings.DEFAULT_BRAND,
            created_by=self.other_admin,
            modified_by=self.other_admin,
        )
        self.other_org = self.other_project.org
        self.other_org.initialize(topup_size=1000)
        self.other_org.administrators.add(self.other_admin)

        self.tokens = {
            "member-token": self.admin,
            "viewer-token": self.user,
            "outsider-token": self.non_org_user,
            "other-admin-token": self.other_admin,
            "staff-token": self.superuser,
        }
        oidc_backend = patch(OIDC_BACKEND_FACTORY, return_value=TokenBackend(self.tokens))
        oidc_backend.start()
        self.addCleanup(oidc_backend.stop)

        self.scope = ("project_uuid", str(self.project.project_uuid))
        self.other_scope = ("project_uuid", str(self.other_project.project_uuid))

    def create_fixture(self):
        """
        Field values are written the way mailroom writes them, except the stored empty string, which mailroom never
        writes but a direct JSONB write can
        """
        self.opt_in = self.create_field("marketing_opt_in", "Marketing Opt In")
        self.city = self.create_field("city", "City")
        self.score = self.create_field("score", "Score", value_type=ContactField.TYPE_NUMBER)
        self.joined = self.create_field("joined_on", "Joined On", value_type=ContactField.TYPE_DATETIME)
        self.retired = self.create_field("retired", "Retired")
        self.other_opt_in = self.create_field("marketing_opt_in", "Marketing Opt In", org=self.other_org)

        def create(name, urn, **fields):
            return self.create_contact(name, urns=[urn], fields=fields)

        self.c_false = create(
            "Ana Optout",
            "tel:+250788000001",
            marketing_opt_in="false",
            city="Kigali",
            score="12.50",
            joined_on="2024-01-02T03:04:05Z",
            retired="yes",
        )
        self.c_title = create("Bia Optout", "tel:+250788000002", marketing_opt_in="False")
        self.c_upper = create("Caio Optout", "tel:+250788000003", marketing_opt_in="FALSE")
        self.c_spaced = create("Duda Optout", "tel:+250788000004", marketing_opt_in=" false ")
        self.c_true = create("Edu Optout", "tel:+250788000005", marketing_opt_in="true")
        self.c_no = create("Fabi Optout", "tel:+250788000006", marketing_opt_in="no")
        self.c_zero = create("Gui Optout", "tel:+250788000007", marketing_opt_in="0")
        self.c_n = create("Hugo Optout", "tel:+250788000008", marketing_opt_in="n")
        self.c_empty = create("Iara Optout", "tel:+250788000009")
        self.c_absent = create("Joao Optout", "tel:+250788000010")
        self.c_decoy = create("Kiko Optout", "tel:+250788000011", marketing_opt_in="true", city="false")
        self.c_whatsapp = create("Lia Optout", "whatsapp:558481204567")
        self.c_other = self.create_contact(
            "Mia Optout",
            urns=["tel:+250788000099"],
            fields={"marketing_opt_in": "false"},
            org=self.other_org,
            user=self.other_admin,
        )

        self.write_field_json(self.c_empty, self.opt_in, {"text": ""})
        self.write_field_json(self.c_upper, self.score, {"text": "0.1", "number": 0.1})
        # Set an exact JSON number as a database writer can, without rounding it in the Python encoder.
        score_json = f'{{"{self.score.uuid}":{{"number":{self.PRECISE_SCORE}}}}}'
        Contact.objects.filter(id=self.c_title.id).update(fields=RawSQL("fields || CAST(%s AS jsonb)", [score_json]))

        self.retired.is_active = False
        self.retired.save(update_fields=("is_active",))

        self.false_contacts = [self.c_false, self.c_title, self.c_upper, self.c_spaced]

    def write_field_json(self, contact, field, value):
        contact.refresh_from_db()
        fields = contact.fields or {}
        fields[str(field.uuid)] = value
        Contact.objects.filter(id=contact.id).update(fields=fields)
        contact.refresh_from_db()

    def expected_fields(self, contact):
        """
        The fields object contacts.json returns for this contact
        """
        contact.refresh_from_db()
        return {
            field.key: contact.get_field_serialized(field)
            for field in ContactField.user_fields.active_for_org(contact.org)
        }

    def get_contacts(self, *params, token="member-token", suffix=".json", **headers):
        url = reverse("api.v2.contacts_elastic") + suffix
        if params:
            url += "?" + urlencode(params)
        if token:
            headers["HTTP_AUTHORIZATION"] = f"Bearer {token}"
        return self.client.get(url, **headers)

    def persisted_state(self):
        return (
            list(
                Contact.objects.order_by("id").values_list(
                    "id", "org_id", "name", "fields", "is_active", "modified_on"
                )
            ),
            list(ContactField.all_fields.order_by("id").values_list("id", "org_id", "key", "value_type", "is_active")),
        )


class ContactsElasticAuthorizationTest(ContactsElasticTestMixin, TembaTest):
    def setUp(self):
        super().setUp()
        self.setUpProjects()

        es_client = patch(ELASTICSEARCH_CLIENT_CLASS)
        self.es_client_class = es_client.start()
        self.addCleanup(es_client.stop)

    def test_harness_resolves_both_projects(self):
        self.assertEqual(self.org, self.project.org)
        self.assertTrue(self.other_org.has_user(self.other_admin))
        self.assertFalse(self.other_org.has_user(self.admin))

    def test_member_gets_200_on_both_url_spellings(self):
        self.create_contact("Ana", urns=["tel:+250788000001"])

        for suffix in (".json", ".json/"):
            for token in ("member-token", "viewer-token"):
                with self.subTest(suffix=suffix, token=token):
                    response = self.get_contacts(self.scope, token=token, suffix=suffix)

                    self.assertEqual(200, response.status_code)
                    self.assertIsInstance(response.json(), list)
                    self.assertEqual(["Ana"], [c["name"] for c in response.json()])

        self.es_client_class.assert_not_called()

    def test_refusals_leave_state_unchanged_and_skip_search(self):
        self.create_contact("Ana", urns=["tel:+250788000001"], fields={"marketing_opt_in": "false"})
        before = self.persisted_state()
        search = fields_param({"marketing_opt_in": "false"})

        cases = (
            ("no credentials", None, [self.scope, search], 401),
            ("unknown token", "forged-token", [self.scope, search], 401),
            ("non-member", "outsider-token", [self.scope, search], 403),
            ("member of another org", "other-admin-token", [self.scope, search], 403),
            ("project of another org", "member-token", [self.other_scope, search], 403),
            ("unknown project", "member-token", [("project_uuid", str(uuid.uuid4())), search], 403),
            ("malformed project", "member-token", [("project_uuid", "not-a-uuid"), search], 403),
            ("blank project", "member-token", [("project_uuid", " "), search], 403),
            ("missing project", "member-token", [search], 403),
            ("missing project on fallback", "member-token", [], 403),
            ("conflicting project alias", "member-token", [self.scope, ("project", str(uuid.uuid4())), search], 403),
            ("repeated project", "member-token", [self.scope, self.other_scope, search], 403),
            ("staff without membership", "staff-token", [self.scope, search], 403),
        )
        for label, token, params, status in cases:
            for suffix in (".json", ".json/"):
                with self.subTest(label, suffix=suffix):
                    response = self.get_contacts(*params, token=token, suffix=suffix)

                    self.assertEqual(status, response.status_code)
                    self.assertNotIn("results", response.json())
                    if status == 401:
                        self.assertEqual('Bearer realm="api"', response["WWW-Authenticate"])

        self.assertEqual(before, self.persisted_state())
        self.es_client_class.assert_not_called()

    def test_authorized_member_cannot_use_other_verbs(self):
        before = self.persisted_state()
        url = reverse("api.v2.contacts_elastic") + ".json?" + urlencode([self.scope])
        auth = {"HTTP_AUTHORIZATION": "Bearer member-token"}

        for method in ("POST", "PUT", "PATCH", "DELETE"):
            with self.subTest(method=method):
                response = self.client.generic(
                    method, url, data=json.dumps({"name": "Created"}), content_type="application/json", **auth
                )
                self.assertEqual(405, response.status_code)
                self.assertEqual("GET, HEAD, OPTIONS", response["Allow"])

        self.assertEqual(before, self.persisted_state())
        self.es_client_class.assert_not_called()

    def test_malformed_authorization_header_is_unauthenticated(self):
        for header in ("   ", "Bearer ÿ"):
            with self.subTest(header=header):
                response = self.get_contacts(self.scope, ("name", "Ana"), token=None, HTTP_AUTHORIZATION=header)
                self.assertEqual(401, response.status_code)
                self.assertEqual('Bearer realm="api"', response["WWW-Authenticate"])

        self.es_client_class.assert_not_called()


class ContactsElasticFallbackTest(ContactsElasticTestMixin, TembaTest):
    def setUp(self):
        super().setUp()
        self.setUpProjects()
        self.create_fixture()

        es_client = patch(ELASTICSEARCH_CLIENT_CLASS)
        self.es_client_class = es_client.start()
        self.addCleanup(es_client.stop)

    def test_fallback_listing_carries_fields(self):
        no_urns = self.create_contact("Nobody Optout", fields={"marketing_opt_in": "false"})
        Contact.objects.filter(id=self.c_no.id).update(is_active=False)

        recent_first = [
            no_urns,
            self.c_no,
            self.c_false,
            self.c_upper,
            self.c_spaced,
            self.c_title,
            self.c_empty,
            self.c_absent,
            self.c_decoy,
            self.c_whatsapp,
            self.c_true,
            self.c_zero,
            self.c_n,
        ]
        now = timezone.now()
        for position, contact in enumerate(recent_first):
            Contact.objects.filter(id=contact.id).update(modified_on=now - timedelta(minutes=position))
        Contact.objects.filter(id=self.c_other.id).update(modified_on=now + timedelta(minutes=1))

        for params in ([self.scope], [self.scope, ("name", ""), ("page_size", "100")]):
            with self.subTest(params=params):
                response = self.get_contacts(*params)

                self.assertEqual(200, response.status_code)
                body = response.json()
                self.assertIsInstance(body, list)
                self.assertEqual(FALLBACK_LIST_SIZE, len(body))
                self.assertIsNone(body[0])
                self.assertEqual(
                    [str(c.uuid) for c in recent_first[1:FALLBACK_LIST_SIZE]], [item["uuid"] for item in body[1:]]
                )

                items = {item["uuid"]: item for item in body[1:]}
                self.assertEqual({}, items[str(self.c_no.uuid)]["fields"])
                for contact in recent_first[2:FALLBACK_LIST_SIZE]:
                    self.assertEqual(self.expected_fields(contact), items[str(contact.uuid)]["fields"])

                false_item = items[str(self.c_false.uuid)]
                self.assertEqual(
                    {"marketing_opt_in": "false", "city": "Kigali", "score": "12.5", "joined_on": ANY},
                    false_item["fields"],
                )
                self.assertEqual("FALSE", items[str(self.c_upper.uuid)]["fields"]["marketing_opt_in"])
                self.assertEqual("0.1", items[str(self.c_upper.uuid)]["fields"]["score"])
                self.assertEqual(" false ", items[str(self.c_spaced.uuid)]["fields"]["marketing_opt_in"])
                self.assertEqual("", items[str(self.c_empty.uuid)]["fields"]["marketing_opt_in"])
                self.assertIsNone(items[str(self.c_absent.uuid)]["fields"]["marketing_opt_in"])
                self.assertEqual(
                    {"id", "uuid", "name", "org_id", "urns", "groups", "created_on", "modified_on", "last_seen_on"},
                    set(false_item) - {"fields"},
                )

        self.es_client_class.assert_not_called()


class ContactsElasticValidationTest(ContactsElasticTestMixin, TembaTest):
    def setUp(self):
        super().setUp()
        self.setUpProjects()
        self.create_fixture()

        es_client = patch(ELASTICSEARCH_CLIENT_CLASS)
        self.es_client_class = es_client.start()
        self.addCleanup(es_client.stop)
        self.es_client_class.return_value.search.return_value = {
            "timed_out": False,
            "_shards": {"total": 1, "successful": 1, "skipped": 0, "failed": 0},
            "hits": {"total": {"value": 0, "relation": "eq"}, "hits": []},
        }

    def assertRejected(self, params, message):
        self.es_client_class.reset_mock()
        with self.assertNoLogs("temba.api.v2.elasticsearch", level="DEBUG"):
            response = self.get_contacts(self.scope, *params)

        self.assertEqual(400, response.status_code, params)
        self.assertEqual({"error": message}, response.json())
        self.es_client_class.assert_not_called()

    def assertAccepted(self, params):
        self.es_client_class.reset_mock()
        response = self.get_contacts(self.scope, *params)

        self.assertEqual(200, response.status_code, response.content)
        self.es_client_class.return_value.search.assert_called_once()

    def test_invalid_filter_inputs_return_400_without_search(self):
        before = self.persisted_state()
        some_uuids = [str(uuid.UUID(int=index + 1)) for index in range(MAX_UUID_FILTER + 1)]
        opt_out = fields_param({"marketing_opt_in": "false"})
        keys = {f"key_{index}": "value" for index in range(MAX_FIELDS_FILTER_KEYS + 1)}
        pagination = "Invalid pagination parameters"
        last_page = ES_MAX_RESULT_WINDOW // MAX_FILTERED_PAGE_SIZE

        self.assertRejected([("uuid", "not-a-uuid")], "uuid must be a valid UUID")
        self.assertRejected([("uuid", "")], "uuid must be a valid UUID")
        self.assertRejected(
            [("uuid", value) for value in some_uuids], f"uuid accepts at most {MAX_UUID_FILTER} distinct values"
        )
        self.assertAccepted([("uuid", value) for value in some_uuids[:MAX_UUID_FILTER]])

        self.assertRejected([("fields", "")], "fields must be a JSON object")
        self.assertRejected([("fields", "{")], "fields must be a JSON object")
        self.assertRejected([("fields", "[" * 2000 + "]" * 2000)], "fields must be a JSON object")
        self.assertRejected(
            [fields_param({"marketing_opt_in": "\ud800"})], "fields values must be valid Unicode strings"
        )
        self.assertRejected([fields_param(["marketing_opt_in"])], "fields must be a JSON object")
        self.assertRejected([("fields", "{}")], f"fields must have between 1 and {MAX_FIELDS_FILTER_KEYS} keys")
        self.assertRejected([fields_param(keys)], f"fields must have between 1 and {MAX_FIELDS_FILTER_KEYS} keys")
        for value in (0, True, None, "", " "):
            self.assertRejected([fields_param({"marketing_opt_in": value})], "fields values must be non-empty strings")

        self.assertRejected(
            [opt_out, ("page_size", str(MAX_FILTERED_PAGE_SIZE + 1))],
            f"page_size must be at most {MAX_FILTERED_PAGE_SIZE} when filtering by uuid or fields",
        )
        self.assertAccepted([opt_out, ("page_size", str(MAX_FILTERED_PAGE_SIZE))])
        self.assertRejected(
            [("uuid", some_uuids[0]), ("page_size", str(MAX_FILTERED_PAGE_SIZE)), ("page_number", str(last_page + 1))],
            f"page_number * page_size must be at most {ES_MAX_RESULT_WINDOW} when filtering by uuid or fields",
        )
        self.assertAccepted(
            [("uuid", some_uuids[0]), ("page_size", str(MAX_FILTERED_PAGE_SIZE)), ("page_number", str(last_page))]
        )
        self.assertRejected([opt_out, ("page_number", "0")], pagination)
        self.assertRejected([("uuid", some_uuids[0]), ("page_size", "abc")], pagination)
        self.assertRejected([("name", "Ana"), ("page_number", "-1")], pagination)

        self.assertEqual(before, self.persisted_state())

    def test_ten_field_keys_are_accepted(self):
        definitions = [self.create_field(f"key_{index}", f"Key {index}") for index in range(MAX_FIELDS_FILTER_KEYS)]

        self.assertAccepted([fields_param({field.key: "value" for field in definitions})])

    def test_filtered_result_window_does_not_link_to_rejected_pages(self):
        response_data = self.es_client_class.return_value.search.return_value
        response_data["hits"]["total"] = {"value": ES_MAX_RESULT_WINDOW, "relation": "gte"}
        opt_out = fields_param({"marketing_opt_in": "false"})
        for size in (3, MAX_FILTERED_PAGE_SIZE):
            last = ES_MAX_RESULT_WINDOW // size
            with self.subTest(size=size):
                penultimate = self.get_contacts(self.scope, opt_out, ("page_size", size), ("page_number", last - 1))
                self.assertEqual(200, penultimate.status_code)
                last_url = penultimate.json()["next"]
                self.assertIsNotNone(last_url)
                final = self.client.get(last_url, HTTP_AUTHORIZATION="Bearer member-token")
                self.assertEqual(200, final.status_code)
                self.assertEqual(last, final.json()["pagination"]["total_pages"])
                self.assertIsNone(final.json()["next"])
                self.assertNotIn("next", final.json()["pagination"]["links"])
                self.assertRejected(
                    [opt_out, ("page_size", size), ("page_number", last + 1)],
                    f"page_number * page_size must be at most {ES_MAX_RESULT_WINDOW} when filtering by uuid or fields",
                )

    def test_unknown_fields_key_returns_empty_200(self):
        empty_page = {
            "results": [],
            "next": None,
            "pagination": {"page_number": 1, "page_size": 10, "total_pages": 0, "links": {}},
        }
        for filters in (
            {"never_created": "false"},
            {"retired": "yes"},
            {"name": "Ana Optout"},
            {"marketing_opt_in": "false", "never_created": "false"},
        ):
            with self.subTest(filters=filters):
                response = self.get_contacts(self.scope, fields_param(filters))

                self.assertEqual(200, response.status_code)
                self.assertEqual(empty_page, response.json())

        self.es_client_class.assert_not_called()


@contextmanager
def capture_production_sentry():
    """
    A Sentry client configured as production (Django and logging integrations, default PII, frame variables) whose
    events are collected here instead of being sent
    """
    events = []
    client = sentry_sdk.Client(
        dsn="https://key@sentry.example.invalid/1",
        integrations=[DjangoIntegration(), LoggingIntegration()],
        send_default_pii=True,
        include_local_variables=True,
        before_send=lambda event, hint: events.append(event) or None,
    )
    with sentry_sdk.Hub(client):
        yield events


def search_response(timed_out=False, failed_shards=0):
    return {
        "timed_out": timed_out,
        "_shards": {"total": 2, "successful": 2 - failed_shards, "skipped": 0, "failed": failed_shards},
        "hits": {"total": {"value": 1, "relation": "eq"}, "hits": [{"_id": "1", "_source": {"uuid": "partial"}}]},
    }


class ContactsElasticFailureTest(ContactsElasticTestMixin, TembaTest):
    SECRET_DETAIL = "es-internal.example:9200 secret-transport-detail"

    def setUp(self):
        super().setUp()
        self.setUpProjects()
        self.create_fixture()

    def search_with_client(self, search_effect=None, search_result=None, *params, **headers):
        with patch(ELASTICSEARCH_CLIENT_CLASS) as es_client_class:
            es_client_class.return_value.search.side_effect = search_effect
            es_client_class.return_value.search.return_value = search_result
            response = self.get_contacts(self.scope, *params, **headers)
        return response, es_client_class

    def search_unavailable(self, search_effect=None, search_result=None, *params):
        with self.assertLogs("temba.api.v2.elasticsearch", level="DEBUG") as captured:
            response, es_client_class = self.search_with_client(search_effect, search_result, *params)

        self.assertEqual(1, len(captured.records))
        self.assertUnavailable(response)
        return response, es_client_class

    def assertUnavailable(self, response):
        self.assertEqual(503, response.status_code)
        self.assertEqual({"error": "Contact search is unavailable"}, response.json())
        self.assertNotIn(b"secret", response.content)
        self.assertNotIn(b"Traceback", response.content)
        uuid.UUID(response["X-Request-ID"])

    def test_elasticsearch_failure_returns_503(self):
        params = [("uuid", str(self.c_false.uuid)), fields_param({"marketing_opt_in": "false"})]
        errors = (
            ConnectionError("N/A", self.SECRET_DETAIL, Exception(self.SECRET_DETAIL)),
            ConnectionTimeout("TIMEOUT", self.SECRET_DETAIL, Exception(self.SECRET_DETAIL)),
            TransportError(500, self.SECRET_DETAIL, {"error": self.SECRET_DETAIL}),
            NotFoundError(404, "index_not_found_exception", {"error": self.SECRET_DETAIL}),
            SerializationError(self.SECRET_DETAIL),
        )
        for error in errors:
            with self.subTest(error=type(error).__name__):
                response, es_client_class = self.search_unavailable(error, None, *params)

                es_client_class.return_value.search.assert_called_once()

        for incomplete in (search_response(timed_out=True), search_response(failed_shards=1)):
            with self.subTest(incomplete=incomplete):
                response, _ = self.search_unavailable(None, incomplete, *params)

                self.assertNotIn(b"partial", response.content)

        healthy, _ = self.search_with_client(None, search_response(), *params)
        self.assertEqual(200, healthy.status_code)

    @override_settings(ELASTICSEARCH_URL="http://localhost:1")
    def test_unreachable_elasticsearch_returns_503(self):
        with self.assertNoLogs("elasticsearch", level="DEBUG"), self.assertLogs(
            "temba.api.v2.elasticsearch", level="DEBUG"
        ) as captured:
            response = self.get_contacts(self.scope, ("name", "Ana"))

        self.assertUnavailable(response)
        self.assertEqual("ConnectionError", captured.records[0].exception_class)

    def test_503_log_is_opaque(self):
        caller_id = uuid.uuid4()
        cases = (
            ("valid caller id", {"HTTP_X_REQUEST_ID": str(caller_id).upper()}, str(caller_id)),
            ("invalid caller id", {"HTTP_X_REQUEST_ID": "req-123"}, None),
            ("absent caller id", {}, None),
        )
        params = [
            ("name", "Secretname"),
            ("number", "250788000001"),
            ("uuid", str(self.c_false.uuid)),
            ("uuid", str(self.c_title.uuid)),
            fields_param({"marketing_opt_in": "secret-optout-value", "city": "secret-city"}),
            ("page_size", "7"),
        ]
        forbidden = (
            "marketing_opt_in",
            "secret",
            "Secretname",
            "250788000001",
            str(self.c_false.uuid),
            str(self.c_title.uuid),
            self.c_false.name,
            "member-token",
            "fields=",
            self.admin.email,
            self.admin.username,
            "req-123",
            "Traceback",
        )

        for label, headers, expected_id in cases:
            with self.subTest(label):
                error = ConnectionTimeout("TIMEOUT", self.SECRET_DETAIL, Exception(self.SECRET_DETAIL))
                with patch.object(
                    logging.getLogger("django.request"), "disabled", False
                ), capture_production_sentry() as events:
                    with self.assertNoLogs("django.request", level="ERROR"), self.assertLogs(
                        "temba.api.v2.elasticsearch", level="DEBUG"
                    ) as captured:
                        response, _ = self.search_with_client(error, None, *params, **headers)

                self.assertUnavailable(response)
                correlation_id = response["X-Request-ID"]
                if expected_id:
                    self.assertEqual(expected_id, correlation_id)
                else:
                    self.assertEqual(correlation_id, str(uuid.UUID(correlation_id)))

                self.assertEqual(1, len(captured.records))
                record = captured.records[0]
                self.assertEqual(logging.ERROR, record.levelno)
                self.assertFalse(record.exc_info)
                expected_context = {
                    "org_id": self.org.id,
                    "org_uuid": str(self.org.uuid),
                    "project_uuid": str(self.project.project_uuid),
                    "user_id": self.admin.id,
                    "correlation_id": correlation_id,
                    "path": "/api/v2/contacts_elastic.json",
                    "uuid_count": 2,
                    "fields_key_count": 2,
                    "has_name": True,
                    "has_number": True,
                    "page_number": 1,
                    "page_size": 7,
                    "exception_class": "ConnectionTimeout",
                }
                self.assertEqual(expected_context, {key: getattr(record, key) for key in expected_context})

                self.assertEqual(1, len(events))
                event = events[0]
                self.assertEqual(
                    {
                        "org_id": str(self.org.id),
                        "org_uuid": str(self.org.uuid),
                        "project_uuid": str(self.project.project_uuid),
                        "user_id": str(self.admin.id),
                        "correlation_id": correlation_id,
                    },
                    {key: event["tags"][key] for key in expected_context if key in event["tags"]},
                )
                self.assertEqual({"id": str(self.admin.id)}, event["user"])
                self.assertEqual(
                    {key: value for key, value in expected_context.items() if key not in event["tags"]},
                    event["extra"],
                )
                self.assertEqual(8, len(event["extra"]))
                for absent in ("request", "breadcrumbs", "exception", "contexts", "threads"):
                    self.assertNotIn(absent, event)

                for text in (repr(event), record.getMessage(), repr(record.__dict__)):
                    for value in forbidden:
                        self.assertNotIn(value, text)

    def test_unrelated_errors_are_not_reported_as_unavailable(self):
        with patch("temba.api.v2.elasticsearch.views.SearchContactsElasticUseCase.execute") as execute:
            execute.side_effect = RuntimeError("bug")
            with self.assertRaises(RuntimeError):
                self.get_contacts(self.scope, ("name", "Ana"))


class ContactsElasticIndexTest(ContactsElasticTestMixin, TembaNonAtomicTest):
    """
    Requests against the real index, rebuilt by the pinned rp-indexer from the committed fixture
    """

    def setUp(self):
        super().setUp()
        self.setUpOrgs()
        self.setUpProjects()
        self.create_fixture()
        self.es = rebuild_contacts_index(self)

    def org_contacts(self):
        return [
            self.c_false,
            self.c_title,
            self.c_upper,
            self.c_spaced,
            self.c_true,
            self.c_no,
            self.c_zero,
            self.c_n,
            self.c_empty,
            self.c_absent,
            self.c_decoy,
            self.c_whatsapp,
        ]

    def test_search_results_carry_fields_by_key(self):
        response = self.get_contacts(self.scope, ("name", "Optout"), ("page_size", "50"))

        self.assertEqual(200, response.status_code)
        results = {item["uuid"]: item for item in response.json()["results"]}
        self.assertEqual({str(c.uuid) for c in self.org_contacts()}, set(results))
        self.assertNotIn(str(self.c_other.uuid), results)

        for contact in self.org_contacts():
            self.assertEqual(self.expected_fields(contact), results[str(contact.uuid)]["fields"])

        false_item = results[str(self.c_false.uuid)]
        self.assertEqual(
            {"marketing_opt_in": "false", "city": "Kigali", "score": "12.5", "joined_on": ANY}, false_item["fields"]
        )
        self.assertEqual(self.c_false.name, false_item["name"])
        self.assertEqual(self.org.id, false_item["org_id"])
        self.assertEqual([{"scheme": "tel", "path": "+250788000001"}], false_item["urns"])
        self.assertEqual("False", results[str(self.c_title.uuid)]["fields"]["marketing_opt_in"])
        self.assertEqual(self.PRECISE_SCORE, results[str(self.c_title.uuid)]["fields"]["score"])
        self.assertEqual("FALSE", results[str(self.c_upper.uuid)]["fields"]["marketing_opt_in"])
        self.assertEqual("0.1", results[str(self.c_upper.uuid)]["fields"]["score"])
        self.assertEqual(" false ", results[str(self.c_spaced.uuid)]["fields"]["marketing_opt_in"])
        self.assertEqual("", results[str(self.c_empty.uuid)]["fields"]["marketing_opt_in"])
        self.assertIsNone(results[str(self.c_absent.uuid)]["fields"]["marketing_opt_in"])

    def result_uuids(self, response):
        self.assertEqual(200, response.status_code, response.content)
        return [item["uuid"] for item in response.json()["results"]]

    def newest_first(self, contacts):
        return [str(c.uuid) for c in sorted(contacts, key=lambda c: c.id, reverse=True)]

    def test_uuid_filter(self):
        response = self.get_contacts(self.scope, ("uuid", str(self.c_false.uuid)), ("uuid", str(self.c_true.uuid)))
        self.assertEqual(self.newest_first([self.c_false, self.c_true]), self.result_uuids(response))
        self.assertEqual({"results", "next", "pagination"}, set(response.json()))
        self.assertEqual(2, response.json()["pagination"]["page_size"])

        upper = self.get_contacts(self.scope, ("uuid", str(self.c_false.uuid).upper()))
        self.assertEqual([str(self.c_false.uuid)], self.result_uuids(upper))

        repeated = self.get_contacts(
            self.scope,
            ("uuid", str(self.c_false.uuid)),
            ("uuid", str(self.c_false.uuid).upper()),
            ("uuid", str(self.c_false.uuid)),
        )
        self.assertEqual([str(self.c_false.uuid)], self.result_uuids(repeated))
        self.assertEqual(1, repeated.json()["pagination"]["page_size"])

        foreign = self.get_contacts(
            self.scope, ("uuid", str(self.c_other.uuid)), ("uuid", str(uuid.uuid4())), ("uuid", str(self.c_n.uuid))
        )
        self.assertEqual([str(self.c_n.uuid)], self.result_uuids(foreign))

        none_found = self.get_contacts(self.scope, ("uuid", str(self.c_other.uuid)))
        self.assertEqual(
            {
                "results": [],
                "next": None,
                "pagination": {"page_number": 1, "page_size": 1, "total_pages": 0, "links": {}},
            },
            none_found.json(),
        )

    def test_fields_filter_ignores_case(self):
        for value in ("false", " FALSE ", "False"):
            with self.subTest(value=value):
                response = self.get_contacts(self.scope, fields_param({"marketing_opt_in": value}))

                self.assertEqual(self.newest_first(self.false_contacts), self.result_uuids(response))
                stored = {item["uuid"]: item["fields"]["marketing_opt_in"] for item in response.json()["results"]}
                self.assertEqual(
                    {
                        str(self.c_false.uuid): "false",
                        str(self.c_title.uuid): "False",
                        str(self.c_upper.uuid): "FALSE",
                        str(self.c_spaced.uuid): " false ",
                    },
                    stored,
                )

        other = self.get_contacts(
            self.other_scope, fields_param({"marketing_opt_in": "false"}), token="other-admin-token"
        )
        self.assertEqual([str(self.c_other.uuid)], self.result_uuids(other))

    def test_uuid_and_fields_filters_intersect_within_org(self):
        batch = [self.c_false, self.c_upper, self.c_true, self.c_decoy, self.c_absent, self.c_empty, self.c_other]
        response = self.get_contacts(
            self.scope, *[("uuid", str(c.uuid)) for c in batch], fields_param({"marketing_opt_in": "false"})
        )
        self.assertEqual(self.newest_first([self.c_false, self.c_upper]), self.result_uuids(response))
        self.assertEqual(
            "false", response.json()["results"][-1]["fields"]["marketing_opt_in"], "fields keyed for the engine"
        )

        both_keys = self.get_contacts(self.scope, fields_param({"marketing_opt_in": "true", "city": "FALSE"}))
        self.assertEqual([str(self.c_decoy.uuid)], self.result_uuids(both_keys))

        wrong_row = self.get_contacts(self.scope, fields_param({"city": "true"}))
        self.assertEqual([], self.result_uuids(wrong_row))

        with_name = self.get_contacts(
            self.scope,
            ("name", "Ana"),
            ("uuid", str(self.c_false.uuid)),
            ("uuid", str(self.c_title.uuid)),
            fields_param({"marketing_opt_in": "false"}),
        )
        self.assertEqual([str(self.c_false.uuid)], self.result_uuids(with_name))

        with_number = self.get_contacts(
            self.scope, ("number", "250788000003"), fields_param({"marketing_opt_in": "false"})
        )
        self.assertEqual([str(self.c_upper.uuid)], self.result_uuids(with_number))

        unknown_with_known = self.get_contacts(
            self.scope, fields_param({"marketing_opt_in": "false", "never_created": "false"})
        )
        self.assertEqual([], self.result_uuids(unknown_with_known))

    def follow(self, url, **headers):
        response = self.client.get(url, HTTP_AUTHORIZATION="Bearer member-token", **headers)
        self.assertEqual(200, response.status_code, response.content)
        return response.json()

    def test_next_link_traversal(self):
        batch = self.false_contacts + [self.c_true, self.c_other]
        opt_out = {"marketing_opt_in": "false"}
        first = self.get_contacts(
            self.scope, *[("uuid", str(c.uuid)) for c in batch], fields_param(opt_out), ("page_size", "1")
        ).json()

        pages = [first]
        for _ in range(len(self.false_contacts) - 1):
            page = pages[-1]
            self.assertIsNotNone(page["next"])
            self.assertEqual(page["pagination"]["links"]["next"], page["next"])

            query = parse_qs(urlparse(page["next"]).query)
            self.assertEqual([str(c.uuid) for c in batch], query["uuid"])
            self.assertEqual([json.dumps(opt_out)], query["fields"])
            self.assertEqual([self.scope[1]], query["project_uuid"])
            self.assertTrue(page["next"].startswith("http://testserver/api/v2/contacts_elastic.json?"))

            pages.append(self.follow(page["next"]))

        self.assertEqual(4, len(pages))
        self.assertEqual(self.newest_first(self.false_contacts), [p["results"][0]["uuid"] for p in pages])
        self.assertEqual([4, 4, 4, 4], [p["pagination"]["total_pages"] for p in pages])
        self.assertNotIn("next", pages[-1]["pagination"]["links"])
        self.assertIsNone(pages[-1]["next"])

        previous = self.follow(pages[1]["pagination"]["links"]["previous"])
        self.assertEqual(first["results"], previous["results"])

        nobody = self.get_contacts(self.scope, fields_param({"marketing_opt_in": "nobody"})).json()
        self.assertEqual(
            {
                "results": [],
                "next": None,
                "pagination": {"page_number": 1, "page_size": 10, "total_pages": 0, "links": {}},
            },
            nobody,
        )

        one_page = self.get_contacts(self.scope, *[("uuid", str(c.uuid)) for c in batch]).json()
        self.assertEqual(len(batch) - 1, len(one_page["results"]))
        self.assertEqual(1, one_page["pagination"]["total_pages"])
        self.assertIsNone(one_page["next"])

    @override_settings(API_GATEWAY_PUBLIC_URL="https://gateway.example.test")
    def test_next_link_keeps_the_gateway_origin(self):
        gateway = {"HTTP_X_GATEWAY_PATH": "/flows/contacts-elastic"}
        response = self.get_contacts(
            self.scope, fields_param({"marketing_opt_in": "false"}), ("page_size", "3"), **gateway
        )

        body = response.json()
        self.assertTrue(body["next"].startswith("https://gateway.example.test/flows/contacts-elastic?"), body["next"])
        self.assertEqual(body["pagination"]["links"]["next"], body["next"])

        # the gateway forwards its public route to the service path, which is what the test client can reach
        service_url = reverse("api.v2.contacts_elastic") + ".json?" + urlparse(body["next"]).query
        last = self.follow(service_url, **gateway)
        self.assertIsNone(last["next"])
        self.assertTrue(last["pagination"]["links"]["previous"].startswith("https://gateway.example.test/flows/"))

    def test_legacy_requests_unchanged(self):
        legacy_query = Q(
            "bool",
            must=[Q("match", org_id=self.org.id), Q("match_phrase", name="Optout"), Q("exists", field="name")],
        )
        hits = Search(using=self.es, index=CONTACTS_INDEX).query(legacy_query)[0:50].execute()

        response = self.get_contacts(self.scope, ("name", "Optout"), ("page_size", "50"))
        body = response.json()
        self.assertEqual({"results", "next", "pagination"}, set(body))
        self.assertEqual({"page_number", "page_size", "total_pages", "links"}, set(body["pagination"]))
        self.assertEqual([hit.uuid for hit in hits], [item["uuid"] for item in body["results"]])
        for hit, item in zip(hits, body["results"]):
            self.assertEqual(
                {key: value for key, value in hit.to_dict().items() if key != "fields"},
                {key: value for key, value in item.items() if key != "fields"},
            )

        for number in ("84981204567", "558481204567", "+55 84 8120-4567"):
            with self.subTest(number=number):
                found = self.get_contacts(self.scope, ("number", number))
                self.assertIn(str(self.c_whatsapp.uuid), self.result_uuids(found))
                self.assertNotIn(str(self.c_false.uuid), self.result_uuids(found))

        unbounded = self.get_contacts(self.scope, ("name", "Optout"), ("page_size", "5000"))
        self.assertEqual(200, unbounded.status_code)
        self.assertEqual(5000, unbounded.json()["pagination"]["page_size"])

        second_page = self.get_contacts(self.scope, ("name", "Optout"), ("page_size", "5"), ("page_number", "2"))
        self.assertEqual([str(uuid.UUID(hit.uuid)) for hit in hits[5:10]], self.result_uuids(second_page))

        slash = self.get_contacts(self.scope, ("name", "Optout"), suffix=".json/")
        self.assertEqual(200, slash.status_code)
        self.assertEqual([hit.uuid for hit in hits[:10]], self.result_uuids(slash))

    def test_endpoint_is_read_only(self):
        persisted = self.persisted_state()
        indexed = index_state(self.es)
        self.assertEqual(13, len(indexed))
        opt_out = fields_param({"marketing_opt_in": "false"})

        self.assertEqual(200, self.get_contacts(self.scope, ("name", "Optout")).status_code)
        self.assertEqual(200, self.get_contacts(self.scope).status_code)
        self.assertEqual(200, self.get_contacts(self.scope, ("uuid", str(self.c_false.uuid)), opt_out).status_code)
        self.assertEqual(400, self.get_contacts(self.scope, ("uuid", "not-a-uuid")).status_code)
        self.assertEqual(403, self.get_contacts(self.scope, opt_out, token="outsider-token").status_code)
        self.assertEqual(401, self.get_contacts(self.scope, opt_out, token=None).status_code)
        with patch(ELASTICSEARCH_CLIENT_CLASS) as es_client_class, self.assertLogs("temba.api.v2.elasticsearch"):
            es_client_class.return_value.search.side_effect = ConnectionError("N/A", "down", Exception("down"))
            self.assertEqual(503, self.get_contacts(self.scope, opt_out).status_code)

        self.assertEqual(persisted, self.persisted_state())
        self.assertEqual(indexed, index_state(self.es))
