import json
import logging
import threading
from contextlib import contextmanager
from datetime import datetime, timezone as tz
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

import requests

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import connections
from django.test import override_settings
from django.urls import reverse

from temba.campaigns.models import Campaign
from temba.channels.models import MERCADOLIVRE_CHANNEL_TYPE_CODE, Channel, ChannelAddressConflict
from temba.channels.types.mercadolivre import oauth
from temba.channels.types.mercadolivre.usecases import MERCADOLIVRE_CONTACT_FIELDS
from temba.contacts.models import URN, ContactField
from temba.orgs.models import Org
from temba.tests import TembaTest
from temba.tests.base import TembaNonAtomicTest
from temba.triggers.models import Trigger

SELLER_ID = "415458330"
OTHER_SELLER_ID = "415458331"
FIELD_KEYS = [key for key, label in MERCADOLIVRE_CONTACT_FIELDS]


def create_channel(org, user, address=SELLER_ID):
    return Channel.create(org, user, None, MERCADOLIVRE_CHANNEL_TYPE_CODE, name="Mercado Livre", address=address)


class MercadoLivreChannelUniquenessTest(TembaTest):
    def active_channels(self, address=SELLER_ID):
        return Channel.objects.filter(channel_type=MERCADOLIVRE_CHANNEL_TYPE_CODE, address=address, is_active=True)

    def test_first_channel_is_the_only_active_one_for_the_seller(self):
        channel = create_channel(self.org, self.admin)

        self.assertEqual(SELLER_ID, channel.address)
        self.assertEqual(["mercadolivre"], channel.schemes)
        self.assertEqual([channel], list(self.active_channels()))

    def test_duplicate_in_the_same_org_is_rejected(self):
        create_channel(self.org, self.admin)

        with self.assertRaises(ChannelAddressConflict) as ctx:
            create_channel(self.org, self.admin)

        self.assertEqual("address_conflict", ctx.exception.code)
        self.assertEqual(1, Channel.objects.filter(channel_type=MERCADOLIVRE_CHANNEL_TYPE_CODE).count())

    def test_duplicate_in_another_org_is_rejected_without_naming_the_holder(self):
        create_channel(self.org, self.admin)

        with self.assertRaises(ChannelAddressConflict) as ctx:
            create_channel(self.org2, self.admin2)

        self.assertEqual("address_conflict", ctx.exception.code)
        message = " ".join(ctx.exception.messages)
        for secret in (self.org.name, self.admin.username, self.admin.email, self.admin.first_name):
            if secret:
                self.assertNotIn(secret, message)
        self.assertEqual(1, Channel.objects.filter(channel_type=MERCADOLIVRE_CHANNEL_TYPE_CODE).count())

    def test_transaction_survives_a_rejected_duplicate(self):
        create_channel(self.org, self.admin)

        with self.assertRaises(ChannelAddressConflict):
            create_channel(self.org2, self.admin2)

        # the caller can keep using the connection after the conflict
        channel = create_channel(self.org2, self.admin2, OTHER_SELLER_ID)
        self.assertEqual(OTHER_SELLER_ID, channel.address)

    def test_same_seller_can_be_connected_again_after_release(self):
        first = create_channel(self.org, self.admin)
        first.release(self.admin)

        second = create_channel(self.org2, self.admin2)

        self.assertEqual([second], list(self.active_channels()))
        self.assertFalse(Channel.objects.get(id=first.id).is_active)

    def test_two_sellers_do_not_conflict(self):
        first = create_channel(self.org, self.admin, SELLER_ID)
        second = create_channel(self.org, self.admin, OTHER_SELLER_ID)

        self.assertEqual([first], list(self.active_channels(SELLER_ID)))
        self.assertEqual([second], list(self.active_channels(OTHER_SELLER_ID)))

    def test_rule_does_not_apply_to_other_channel_types(self):
        first = Channel.create(
            self.org, self.admin, None, "IG", name="Instagram", address="123", schemes=["instagram"]
        )
        second = Channel.create(
            self.org2, self.admin2, None, "IG", name="Instagram", address="123", schemes=["instagram"]
        )

        self.assertNotEqual(first.id, second.id)


class MercadoLivreAddressRaceTest(TembaNonAtomicTest):
    def setUp(self):
        super().setUp()
        self.setUpOrgs()

    def test_two_simultaneous_connections_for_one_seller_create_one_channel(self):
        org_ids = [self.org.id, self.org2.id]
        user_ids = [self.admin.id, self.admin2.id]
        results = [None, None]
        barrier = threading.Barrier(2)

        def worker(index):
            connections.close_all()
            try:
                barrier.wait(timeout=5)
                org = Org.objects.get(id=org_ids[index])
                user = User.objects.get(id=user_ids[index])
                results[index] = create_channel(org, user)
            except Exception as exc:  # pragma: no cover - asserted below
                results[index] = exc
            finally:
                connections.close_all()

        threads = [threading.Thread(target=worker, args=(index,)) for index in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(20)
            self.assertFalse(thread.is_alive())

        channels = list(Channel.objects.filter(channel_type=MERCADOLIVRE_CHANNEL_TYPE_CODE, address=SELLER_ID))
        self.assertEqual(1, len(channels))
        self.assertEqual(1, len([item for item in results if isinstance(item, Channel)]))
        failures = [item for item in results if isinstance(item, ChannelAddressConflict)]
        self.assertEqual(1, len(failures))
        self.assertEqual("address_conflict", failures[0].code)

        # the rejected attempt leaves no extra fields: each key exists once, in the org of the channel that won
        for key in FIELD_KEYS:
            self.assertEqual(1, ContactField.user_fields.filter(key=key, is_active=True).count())


class MercadoLivreContactFieldsTest(TembaTest):
    def active_fields(self, org, key=None):
        fields = ContactField.user_fields.active_for_org(org=org)
        return fields.filter(key=key) if key else fields.filter(key__in=FIELD_KEYS)

    def test_channel_creates_the_seven_text_fields(self):
        self.assertEqual(0, self.active_fields(self.org).count())

        create_channel(self.org, self.admin)

        fields = {field.key: field for field in self.active_fields(self.org)}
        self.assertEqual(
            ["ml_kind", "ml_buyer_id", "ml_nickname", "ml_pack_id", "ml_order_ids", "ml_item_id", "ml_question_id"],
            FIELD_KEYS,
        )
        self.assertEqual(set(FIELD_KEYS), set(fields))
        for field in fields.values():
            self.assertEqual(ContactField.TYPE_TEXT, field.value_type)

    def test_existing_field_is_reused_unchanged(self):
        existing = ContactField.get_or_create(
            self.org, self.admin, "ml_pack_id", label="Pack Number", value_type=ContactField.TYPE_NUMBER
        )

        create_channel(self.org, self.admin)

        existing.refresh_from_db()
        self.assertEqual("Pack Number", existing.label)
        self.assertEqual(ContactField.TYPE_NUMBER, existing.value_type)
        self.assertEqual(1, self.active_fields(self.org, "ml_pack_id").count())
        self.assertEqual(7, self.active_fields(self.org).count())

    def test_second_channel_does_not_duplicate_the_fields(self):
        create_channel(self.org, self.admin, SELLER_ID)
        ids = set(self.active_fields(self.org).values_list("id", flat=True))

        create_channel(self.org, self.admin, OTHER_SELLER_ID)

        self.assertEqual(7, self.active_fields(self.org).count())
        self.assertEqual(ids, set(self.active_fields(self.org).values_list("id", flat=True)))

    def test_other_orgs_are_not_touched(self):
        create_channel(self.org, self.admin)

        self.assertEqual(0, self.active_fields(self.org2).count())

    def test_org_at_its_field_limit_keeps_the_channel_and_skips_the_fields(self):
        # room for three of the seven fields
        self.org.limits = {Org.LIMIT_FIELDS: ContactField.user_fields.count_active_for_org(org=self.org) + 3}
        self.org.save(update_fields=("limits",))

        with self.assertLogs("temba.channels.types.mercadolivre.usecases", level="WARNING") as logs:
            with patch("temba.channels.types.mercadolivre.usecases.capture_message") as mock_capture:
                channel = create_channel(self.org, self.admin)

        self.assertTrue(Channel.objects.get(id=channel.id).is_active)
        self.assertEqual(3, self.active_fields(self.org).count())

        # the warning carries the opaque org id and nothing else about the org or the seller
        self.assertEqual(1, len(logs.output))
        self.assertIn(str(self.org.id), logs.output[0])
        self.assertNotIn(self.org.name, logs.output[0])
        self.assertNotIn(SELLER_ID, logs.output[0])
        mock_capture.assert_called_once()
        self.assertNotIn(self.org.name, mock_capture.call_args[0][0])
        self.assertEqual("warning", mock_capture.call_args[1]["level"])

    def test_release_keeps_the_fields_and_their_values(self):
        channel = create_channel(self.org, self.admin)
        contact = self.create_contact("Buyer", urns=["mercadolivre:162981404"])
        self.set_contact_field(contact, "ml_pack_id", "2000000089077943")

        channel.release(self.admin)

        self.assertEqual(7, self.active_fields(self.org).count())
        contact.refresh_from_db()
        self.assertEqual(
            "2000000089077943", contact.get_field_value(ContactField.user_fields.get(org=self.org, key="ml_pack_id"))
        )


class MercadoLivreTypeTest(TembaTest):
    def test_type_attributes_match_the_contract(self):
        channel_type = Channel.get_type_from_code("ML")

        self.assertEqual("ML", channel_type.code)
        self.assertEqual("Mercado Livre", channel_type.name)
        self.assertEqual("mercadolivre", channel_type.slug)
        self.assertEqual([URN.MERCADOLIVRE_SCHEME], channel_type.schemes)
        self.assertEqual("mercadolivre", URN.MERCADOLIVRE_SCHEME)
        self.assertEqual(r"^ml/receive", channel_type.courier_url)
        self.assertEqual(350, channel_type.max_length)
        self.assertTrue(channel_type.attachment_support)
        self.assertEqual(channel_type.Category.SOCIAL_MEDIA, channel_type.category)
        self.assertFalse(channel_type.show_config_page)
        self.assertTrue(channel_type.has_claim_view())
        self.assertEqual(["claim", "start", "callback"], [pattern.name for pattern in channel_type.get_urls()])

    def test_numeric_address_creates_a_channel_with_the_scheme(self):
        channel = create_channel(self.org, self.admin)

        self.assertEqual("ML", channel.channel_type)
        self.assertEqual(SELLER_ID, channel.address)
        self.assertEqual(["mercadolivre"], channel.schemes)
        self.assertEqual({}, channel.config)

    def test_invalid_addresses_are_rejected_and_create_no_channel(self):
        for address in ("", "   ", None, 415458330, "abc", "41545 8330", "4154-58330", "+415458330", "4" * 256):
            with self.subTest(address=address):
                with self.assertRaises(ValidationError):
                    create_channel(self.org, self.admin, address)

        self.assertEqual(0, Channel.objects.filter(channel_type="ML").count())
        self.assertEqual(0, ContactField.user_fields.filter(key__in=FIELD_KEYS).count())

    def test_address_is_stripped_and_longest_valid_address_is_accepted(self):
        channel = create_channel(self.org, self.admin, f" {SELLER_ID}\n")
        self.assertEqual(SELLER_ID, channel.address)

        channel = create_channel(self.org, self.admin, "4" * 255)
        self.assertEqual("4" * 255, channel.address)

    def test_whitespace_around_the_address_is_the_same_seller(self):
        create_channel(self.org, self.admin, SELLER_ID)

        with self.assertRaises(ChannelAddressConflict):
            create_channel(self.org2, self.admin2, f"  {SELLER_ID} ")

    def test_other_types_keep_their_address(self):
        channel = Channel.create(
            self.org, self.admin, None, "IG", name="Instagram", address=" 019283 ", schemes=["instagram"]
        )

        self.assertEqual(" 019283 ", channel.address)

    def test_claim_page_and_channel_list_work_without_the_application_settings(self):
        create_channel(self.org, self.admin)
        self.login(self.admin)

        response = self.client.get(reverse("channels.channel_claim"))
        self.assertEqual(200, response.status_code)
        self.assertNotContains(response, reverse("channels.types.mercadolivre.claim"))

        response = self.client.get(reverse("channels.channel_list"), follow=True)
        self.assertEqual(200, response.status_code)

    def test_channel_works_in_an_org_without_flows_triggers_or_campaigns(self):
        self.assertEqual(0, self.org.flows.count())
        self.assertEqual(0, Trigger.objects.filter(org=self.org).count())
        self.assertEqual(0, Campaign.objects.filter(org=self.org).count())

        channel = create_channel(self.org, self.admin)

        self.assertTrue(channel.is_active)
        self.assertEqual(7, ContactField.user_fields.filter(org=self.org, key__in=FIELD_KEYS).count())


# ----------------------------------------------------------------------------------------------------------------------
# the OAuth connection (RP-03). Mercado Livre is always mocked, and no test calls the real service
# ----------------------------------------------------------------------------------------------------------------------

CLIENT_ID = "ml-client-id"
CLIENT_SECRET = "ml-client-secret-value"
REDIRECT_URI = "https://flows.example.com/channels/types/mercadolivre/callback"
ACCESS_TOKEN = "APP_USR-access-token-value"
REFRESH_TOKEN = "TG-refresh-token-value"
AUTH_CODE = "TG-authorization-code-value"
NICKNAME = "SELLER_X"
EXPIRES_IN = 21600
NOW = datetime(2026, 12, 4, 12, 0, tzinfo=tz.utc)

ml_app = override_settings(
    APP_MERCADOLIVRE_CLIENT_ID=CLIENT_ID,
    APP_MERCADOLIVRE_CLIENT_SECRET=CLIENT_SECRET,
    APP_MERCADOLIVRE_REDIRECT_URI=REDIRECT_URI,
)


class _Response:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self.payload = payload

    def json(self):
        return self.payload


class _NotJson:
    def __init__(self, status_code=200):
        self.status_code = status_code

    def json(self):
        raise ValueError("not json")


def token_response(**changes):
    payload = {
        "access_token": ACCESS_TOKEN,
        "refresh_token": REFRESH_TOKEN,
        "expires_in": EXPIRES_IN,
        "user_id": int(SELLER_ID),
        "token_type": "Bearer",
        "scope": "offline_access read write",
    }
    payload.update(changes)
    return _Response(200, {key: value for key, value in payload.items() if value is not None})


def account_response(**changes):
    payload = {"id": int(SELLER_ID), "nickname": NICKNAME, "site_id": "MLB"}
    payload.update(changes)
    return _Response(200, {key: value for key, value in payload.items() if value is not None})


@contextmanager
def capture_logs():
    """
    Collects every log message of the process, to prove that none of them carries a secret.
    """

    messages = []

    class Handler(logging.Handler):
        def emit(self, record):
            messages.append(record.getMessage())

    handler = Handler()
    root = logging.getLogger()
    previous = root.level
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    try:
        yield messages
    finally:
        root.removeHandler(handler)
        root.setLevel(previous)


def attempt_count():
    return len(cache.keys(f"{oauth.ATTEMPT_KEY_PREFIX}*"))


class MercadoLivreOAuthMixin:
    """
    Mocks the two calls to Mercado Livre and gives helpers for the start and the return of the connection.
    """

    def setUp(self):
        super().setUp()

        self.ml = SimpleNamespace(
            post=MagicMock(return_value=token_response()),
            get=MagicMock(return_value=account_response()),
            RequestException=requests.RequestException,
        )
        patcher = patch.object(oauth, "requests", self.ml)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.claim_url = reverse("channels.types.mercadolivre.claim")
        self.start_url = reverse("channels.types.mercadolivre.start")
        self.callback_url = reverse("channels.types.mercadolivre.callback")

    def ml_channels(self):
        return Channel.objects.filter(channel_type=MERCADOLIVRE_CHANNEL_TYPE_CODE, is_active=True)

    def begin(self, user=None):
        self.login(user or self.admin)
        response = self.client.post(self.start_url)
        self.assertEqual(302, response.status_code)
        return parse_qs(urlparse(response.url).query)["state"][0]

    def finish(self, state, follow=False, **params):
        query = {"state": state, "code": AUTH_CODE}
        query.update(params)
        return self.client.get(
            self.callback_url, {key: value for key, value in query.items() if value is not None}, follow=follow
        )

    def connect(self, user=None):
        """
        The full flow of a seller administrator, returns the new channel.
        """

        response = self.finish(self.begin(user))
        self.assertEqual(302, response.status_code)
        return self.ml_channels().get(address=SELLER_ID)

    def shown_messages(self, response):
        return [str(message) for message in response.context["messages"]]

    def assertFailure(self, response, code):
        """
        The user is back at the claim page with exactly the one message of the failure, and nothing was created.
        """

        self.assertEqual(self.claim_url, response.redirect_chain[-1][0])
        self.assertEqual([str(oauth.FAILURE_MESSAGES[code])], self.shown_messages(response))
        self.assertEqual(0, self.ml_channels().count())


@ml_app
class MercadoLivreOAuthStartTest(MercadoLivreOAuthMixin, TembaTest):
    def test_claim_page_offers_the_connection_with_the_administrator_notice(self):
        self.login(self.admin)

        response = self.client.get(reverse("channels.channel_claim"))
        self.assertContains(response, self.claim_url)

        response = self.client.get(self.claim_url)
        self.assertEqual(200, response.status_code)
        self.assertContains(response, "must be the administrator of the seller account")
        self.assertContains(response, self.start_url)
        self.assertContains(response, "csrfmiddlewaretoken")

    def test_start_redirects_to_mercadolivre_with_a_pkce_challenge_and_no_secret(self):
        self.login(self.admin)

        response = self.client.post(self.start_url)

        self.assertEqual(302, response.status_code)
        self.assertTrue(response.url.startswith(oauth.AUTHORIZE_URL + "?"))
        query = parse_qs(urlparse(response.url).query)
        self.assertEqual(
            {
                "response_type",
                "client_id",
                "redirect_uri",
                "state",
                "code_challenge",
                "code_challenge_method",
                "scope",
            },
            set(query),
        )
        self.assertEqual(["code"], query["response_type"])
        self.assertEqual([CLIENT_ID], query["client_id"])
        self.assertEqual([REDIRECT_URI], query["redirect_uri"])
        self.assertEqual(["S256"], query["code_challenge_method"])
        self.assertEqual(["offline_access read write"], query["scope"])

        attempt = cache.get(oauth.attempt_key(query["state"][0]))
        self.assertEqual(
            {"org_id": self.org.id, "user_id": self.admin.id, "code_verifier": attempt["code_verifier"]}, attempt
        )
        self.assertEqual(oauth.code_challenge_for(attempt["code_verifier"]), query["code_challenge"][0])
        self.assertNotIn(attempt["code_verifier"], response.url)
        self.assertNotIn(CLIENT_SECRET, response.url)
        self.assertEqual(0, self.ml.post.call_count + self.ml.get.call_count)

    def test_start_by_get_is_not_allowed(self):
        self.login(self.admin)

        response = self.client.get(self.start_url)

        self.assertEqual(405, response.status_code)
        self.assertNotIn("Location", response)

    def test_each_start_has_its_own_state_and_the_attempt_has_a_lifetime(self):
        with patch("temba.channels.types.mercadolivre.oauth.cache.set", wraps=cache.set) as cache_set:
            first = self.begin()
            second = self.begin()

        self.assertNotEqual(first, second)
        self.assertEqual(900, oauth.ATTEMPT_LIFETIME_SECONDS)
        # other parts of the request, such as the session, also use the cache with their own lifetime
        attempt_calls = [call for call in cache_set.call_args_list if call[0][0].startswith(oauth.ATTEMPT_KEY_PREFIX)]
        self.assertEqual(2, len(attempt_calls))
        for call in attempt_calls:
            self.assertEqual(oauth.ATTEMPT_LIFETIME_SECONDS, call[0][2])


@ml_app
class MercadoLivreOAuthConnectTest(MercadoLivreOAuthMixin, TembaTest):
    def test_full_flow_creates_the_channel_with_the_grant(self):
        state = self.begin()
        verifier = cache.get(oauth.attempt_key(state))["code_verifier"]

        with patch.object(oauth, "timezone", SimpleNamespace(now=lambda: NOW)):
            response = self.finish(state)

        channel = self.ml_channels().get()
        self.assertEqual(reverse("channels.channel_read", args=[channel.uuid]), response.url)
        self.assertEqual(self.org, channel.org)
        self.assertEqual(SELLER_ID, channel.address)
        self.assertEqual(NICKNAME, channel.name)
        self.assertEqual(["mercadolivre"], channel.schemes)
        self.assertEqual(
            {
                "access_token": ACCESS_TOKEN,
                "refresh_token": REFRESH_TOKEN,
                "expires_at": "2026-12-04T18:00:00+00:00",
                "oauth_provider": "mercadolivre",
                "oauth_status": "active",
                "post_sale_enabled": True,
                "pre_sale_enabled": False,
            },
            channel.config,
        )
        self.assertNotIn(CLIENT_SECRET, json.dumps(channel.config))
        self.assertNotIn(CLIENT_ID, json.dumps(channel.config))
        self.assertEqual(7, ContactField.user_fields.filter(org=self.org, key__in=FIELD_KEYS).count())

        # one token call
        self.assertEqual(1, self.ml.post.call_count)
        args, kwargs = self.ml.post.call_args
        self.assertEqual((oauth.TOKEN_URL,), args)
        self.assertEqual(
            {
                "grant_type": "authorization_code",
                "client_id": CLIENT_ID,
                "client_secret": CLIENT_SECRET,
                "code": AUTH_CODE,
                "redirect_uri": REDIRECT_URI,
                "code_verifier": verifier,
            },
            kwargs["data"],
        )
        self.assertEqual(10, kwargs["timeout"])

        # one account call, with the new access token
        self.assertEqual(1, self.ml.get.call_count)
        args, kwargs = self.ml.get.call_args
        self.assertEqual((oauth.ACCOUNT_URL,), args)
        self.assertEqual(f"Bearer {ACCESS_TOKEN}", kwargs["headers"]["Authorization"])
        self.assertEqual(10, kwargs["timeout"])

    def test_the_channel_page_after_the_flow_shows_no_token(self):
        channel = self.connect()

        response = self.client.get(reverse("channels.channel_read", args=[channel.uuid]))

        self.assertEqual(200, response.status_code)
        for secret in (ACCESS_TOKEN, REFRESH_TOKEN, CLIENT_SECRET):
            self.assertNotContains(response, secret)

    def test_the_seller_id_comes_from_mercadolivre_as_text(self):
        self.ml.post.return_value = token_response(user_id=SELLER_ID)

        self.assertEqual(SELLER_ID, self.connect().address)

    def test_no_nickname_gives_the_seller_id_as_name(self):
        for nickname in (None, "", "   ", 12):
            with self.subTest(nickname=nickname):
                self.ml.get.return_value = account_response(nickname=nickname)

                channel = self.connect()

                self.assertEqual(SELLER_ID, channel.name)
                channel.release(self.admin)

    def test_a_long_nickname_is_cut_to_the_name_limit(self):
        self.ml.get.return_value = account_response(nickname="N" * 200)

        channel = self.connect()

        self.assertEqual("N" * 128, channel.name)

    def test_a_nickname_is_stripped(self):
        self.ml.get.return_value = account_response(nickname="  SELLER_X  ")

        self.assertEqual("SELLER_X", self.connect().name)


@ml_app
class MercadoLivreOAuthStateTest(MercadoLivreOAuthMixin, TembaTest):
    def assertRejected(self, response):
        self.assertFailure(response, oauth.FAILURE_STATE_INVALID)
        self.assertEqual(0, self.ml.post.call_count + self.ml.get.call_count)

    def test_a_replayed_state_is_rejected(self):
        state = self.begin()

        self.assertEqual(302, self.finish(state).status_code)
        self.assertEqual(1, self.ml_channels().count())
        calls = self.ml.post.call_count + self.ml.get.call_count

        response = self.finish(state, follow=True)

        self.assertEqual(self.claim_url, response.redirect_chain[-1][0])
        self.assertEqual([str(oauth.FAILURE_MESSAGES[oauth.FAILURE_STATE_INVALID])], self.shown_messages(response))
        self.assertEqual(calls, self.ml.post.call_count + self.ml.get.call_count)
        self.assertEqual(1, self.ml_channels().count())

    def test_an_expired_state_is_rejected(self):
        state = self.begin()
        cache.delete(oauth.attempt_key(state))

        self.assertRejected(self.finish(state, follow=True))

    def test_unknown_missing_and_oversized_states_are_rejected(self):
        self.login(self.admin)

        for state in ("never-issued", "", None, "x" * 500):
            with self.subTest(state=state):
                self.assertRejected(self.finish(state, follow=True))

    def test_a_missing_code_is_rejected_without_a_call_and_takes_the_attempt(self):
        state = self.begin()

        self.assertRejected(self.finish(state, code=None, follow=True))

        self.assertRejected(self.finish(state, follow=True))

    def test_a_return_by_another_user_is_rejected_and_the_owner_can_still_finish(self):
        state = self.begin(self.admin)

        self.login(self.editor)
        self.assertRejected(self.finish(state, follow=True))
        self.assertIsNotNone(cache.get(oauth.attempt_key(state)))

        self.login(self.admin)
        self.assertEqual(302, self.finish(state).status_code)
        self.assertEqual(1, self.ml_channels().count())

    def test_a_return_for_another_org_is_rejected_and_keeps_the_attempt(self):
        state = self.begin(self.admin)

        with self.assertRaises(oauth.ConnectionFailure) as ctx:
            oauth.take_attempt(state, self.org2, self.admin)

        self.assertEqual(oauth.FAILURE_STATE_INVALID, ctx.exception.code)
        self.assertIsNotNone(cache.get(oauth.attempt_key(state)))
        self.assertEqual(0, self.ml.post.call_count)

    def test_a_signed_out_return_goes_to_sign_in_and_the_same_user_completes_it(self):
        state = self.begin(self.admin)
        self.client.logout()

        response = self.finish(state)

        self.assertEqual(302, response.status_code)
        self.assertNotEqual(0, len(response.url))
        self.assertIn("login", response.url)
        self.assertEqual(0, self.ml.post.call_count)

        return_url = f"{self.callback_url}?state={state}&code={AUTH_CODE}"

        # another user who signs in is a foreign return, and the attempt stays for its owner
        self.login(self.editor)
        response = self.client.get(return_url, follow=True)
        self.assertEqual([str(oauth.FAILURE_MESSAGES[oauth.FAILURE_STATE_INVALID])], self.shown_messages(response))
        self.assertEqual(0, self.ml_channels().count())

        self.login(self.admin)
        response = self.client.get(return_url)
        self.assertEqual(302, response.status_code)
        self.assertEqual(1, self.ml_channels().count())


@ml_app
class MercadoLivreOAuthPkceTest(MercadoLivreOAuthMixin, TembaTest):
    def test_the_challenge_of_the_start_is_the_s256_of_the_verifier_of_the_exchange(self):
        self.login(self.admin)
        response = self.client.post(self.start_url)
        query = parse_qs(urlparse(response.url).query)

        self.finish(query["state"][0])

        verifier = self.ml.post.call_args[1]["data"]["code_verifier"]
        self.assertEqual(oauth.code_challenge_for(verifier), query["code_challenge"][0])
        self.assertTrue(43 <= len(verifier) <= 128)

    def test_the_verifier_reaches_only_the_token_call(self):
        state = self.begin()
        verifier = cache.get(oauth.attempt_key(state))["code_verifier"]

        response = self.finish(state, follow=True)

        self.assertEqual(verifier, self.ml.post.call_args[1]["data"]["code_verifier"])
        self.assertNotIn(verifier, str(self.ml.get.call_args))
        self.assertNotIn(verifier, response.redirect_chain[-1][0])
        self.assertNotContains(response, verifier)
        self.assertNotIn(verifier, json.dumps(self.ml_channels().get().config))

    def test_the_verifier_is_not_stored_after_the_return(self):
        state = self.begin()

        self.finish(state)

        self.assertIsNone(cache.get(oauth.attempt_key(state)))


@ml_app
class MercadoLivreOAuthErrorReturnTest(MercadoLivreOAuthMixin, TembaTest):
    def assertNoCall(self):
        self.assertEqual(0, self.ml.post.call_count + self.ml.get.call_count)
        self.assertEqual(0, ContactField.user_fields.filter(key__in=FIELD_KEYS).count())

    def test_a_cancelled_authorization_goes_back_with_the_not_completed_message(self):
        state = self.begin()

        response = self.finish(state, code=None, error="access_denied", follow=True)

        self.assertFailure(response, oauth.FAILURE_ACCESS_DENIED)
        self.assertNoCall()

    def test_a_collaborator_gets_the_message_that_asks_for_the_administrator(self):
        state = self.begin()

        response = self.finish(state, code=None, error="invalid_operator_user_id", follow=True)

        self.assertFailure(response, oauth.FAILURE_INVALID_OPERATOR)
        self.assertContains(response, "administrator account of the Mercado Livre seller")
        self.assertNoCall()

    def test_an_unknown_error_gets_the_generic_message_without_the_provider_text(self):
        state = self.begin()

        with capture_logs() as logs:
            response = self.finish(
                state, code=None, error="server_error", follow=True, error_description="secret text"
            )

        self.assertFailure(response, oauth.FAILURE_PROVIDER_ERROR)
        self.assertNotContains(response, "server_error")
        self.assertNotContains(response, "secret text")
        self.assertTrue(any("error=server_error" in message for message in logs))
        self.assertNoCall()

    def test_a_hostile_error_value_never_reaches_the_page_or_the_log(self):
        state = self.begin()
        hostile = "bad\n<script>alert(1)</script>" + "e" * 500

        with capture_logs() as logs:
            response = self.finish(state, code=None, error=hostile, follow=True)

        self.assertFailure(response, oauth.FAILURE_PROVIDER_ERROR)
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertTrue(any("error=unknown" in message for message in logs))
        for message in logs:
            self.assertNotIn("<script>", message)
            self.assertNotIn("\n", message)

    def test_the_attempt_is_consumed_by_an_error_return(self):
        state = self.begin()

        self.finish(state, code=None, error="access_denied", follow=True)
        response = self.finish(state, follow=True)

        self.assertFailure(response, oauth.FAILURE_STATE_INVALID)
        self.assertNoCall()

    def test_an_error_return_with_a_foreign_state_does_not_take_the_attempt(self):
        state = self.begin(self.admin)

        self.login(self.editor)
        response = self.finish(state, code=None, error="access_denied", follow=True)

        self.assertFailure(response, oauth.FAILURE_STATE_INVALID)
        self.assertIsNotNone(cache.get(oauth.attempt_key(state)))

    def test_safe_error_code(self):
        self.assertEqual("access_denied", oauth.safe_error_code("access_denied"))
        self.assertEqual("500", oauth.safe_error_code(500))
        self.assertEqual("unknown", oauth.safe_error_code("a b"))
        self.assertEqual("unknown", oauth.safe_error_code("x" * 81))
        self.assertEqual("unknown", oauth.safe_error_code(None))


@ml_app
class MercadoLivreOAuthExchangeFailureTest(MercadoLivreOAuthMixin, TembaTest):
    def run_failure(self, post_result):
        """
        Runs one connection where the token call ends this way. Returns the response and the Sentry mock.
        """

        if isinstance(post_result, Exception):
            self.ml.post.side_effect = post_result
        else:
            self.ml.post.side_effect = None
            self.ml.post.return_value = post_result
        self.ml.get.reset_mock()

        state = self.begin()
        with patch.object(oauth, "sentry_sdk") as sentry:
            response = self.finish(state, follow=True)

        # the attempt is consumed whatever happened
        self.assertIsNone(cache.get(oauth.attempt_key(state)))
        self.assertEqual(0, self.ml.get.call_count)
        self.assertEqual(0, ContactField.user_fields.filter(key__in=FIELD_KEYS).count())
        return response, sentry

    def test_a_failed_token_call_gives_the_generic_message_and_one_report(self):
        failures = {
            "timeout": requests.Timeout("slow"),
            "connection": requests.ConnectionError("down"),
            "bad request": _Response(400, {"error": "invalid_grant"}),
            "server error": _Response(500, {}),
            "not json": _NotJson(),
            "not an object": _Response(200, ["a"]),
        }
        for key in ("access_token", "refresh_token", "expires_in", "user_id"):
            failures[f"no {key}"] = token_response(**{key: None})
        failures["empty access token"] = token_response(access_token="")
        failures["text lifetime"] = token_response(expires_in="21600")
        failures["zero lifetime"] = token_response(expires_in=0)
        failures["boolean lifetime"] = token_response(expires_in=True)

        for name, result in failures.items():
            with self.subTest(name):
                response, sentry = self.run_failure(result)

                self.assertFailure(response, oauth.FAILURE_EXCHANGE_FAILED)
                self.assertEqual(1, sentry.capture_message.call_count)

    def test_a_collaborator_in_the_token_answer_asks_for_the_administrator_and_is_not_reported(self):
        response, sentry = self.run_failure(_Response(400, {"error": "invalid_operator_user_id"}))

        self.assertFailure(response, oauth.FAILURE_INVALID_OPERATOR)
        self.assertEqual(0, sentry.capture_message.call_count)

    def test_a_timeout_is_a_failed_connection_and_not_a_server_error(self):
        response, sentry = self.run_failure(requests.Timeout())

        self.assertEqual(200, response.status_code)
        self.assertEqual(1, self.ml.post.call_count)
        self.assertEqual(10, self.ml.post.call_args[1]["timeout"])

    def test_the_token_call_is_not_retried(self):
        self.run_failure(_Response(500, {}))

        self.assertEqual(1, self.ml.post.call_count)

    def test_the_report_carries_only_opaque_identifiers(self):
        self.ml.post.return_value = _Response(400, {"error": "invalid_grant"})
        state = self.begin()

        with patch.object(oauth, "sentry_sdk") as sentry:
            self.client.get(self.callback_url, {"state": state, "code": AUTH_CODE}, HTTP_X_REQUEST_ID="req-1")

        scope = sentry.push_scope.return_value.__enter__.return_value
        tags = {call[0][0]: call[0][1] for call in scope.set_tag.call_args_list}
        self.assertEqual(
            {
                "org_id": self.org.id,
                "user_id": self.admin.id,
                "ml_error": "invalid_grant",
                "account_id": str(self.org.proj_uuid),
                "correlation_id": "req-1",
            },
            tags,
        )
        sentry.capture_message.assert_called_once_with("mercadolivre connection failed")


@ml_app
class MercadoLivreOAuthSellerCheckTest(MercadoLivreOAuthMixin, TembaTest):
    def run_failure(self, account_result):
        if isinstance(account_result, Exception):
            self.ml.get.side_effect = account_result
        else:
            self.ml.get.side_effect = None
            self.ml.get.return_value = account_result

        state = self.begin()
        with patch.object(oauth, "sentry_sdk") as sentry:
            response = self.finish(state, follow=True)

        self.assertIsNone(cache.get(oauth.attempt_key(state)))
        self.assertEqual(0, ContactField.user_fields.filter(key__in=FIELD_KEYS).count())
        return response, sentry

    def test_a_seller_that_mercadolivre_does_not_confirm_is_refused_and_reported(self):
        failures = {
            "other id": account_response(id=int(OTHER_SELLER_ID)),
            "no id": account_response(id=None),
            "unauthorized": _Response(401, {"message": "invalid token"}),
            "server error": _Response(500, {}),
            "not json": _NotJson(),
            "not an object": _Response(200, "text"),
            "timeout": requests.Timeout("slow"),
            "connection": requests.ConnectionError("down"),
        }

        for name, result in failures.items():
            with self.subTest(name):
                response, sentry = self.run_failure(result)

                self.assertFailure(response, oauth.FAILURE_SELLER_MISMATCH)
                self.assertEqual(1, sentry.capture_message.call_count)

    def test_the_id_of_the_account_call_may_be_text(self):
        self.ml.get.return_value = account_response(id=SELLER_ID)

        self.assertEqual(SELLER_ID, self.connect().address)

    def test_a_token_user_id_that_is_not_a_number_creates_no_channel(self):
        self.ml.post.return_value = token_response(user_id="abc")
        self.ml.get.return_value = account_response(id="abc")

        state = self.begin()
        with patch.object(oauth, "sentry_sdk") as sentry:
            response = self.finish(state, follow=True)

        self.assertFailure(response, oauth.FAILURE_CHANNEL_INVALID)
        self.assertEqual(1, sentry.capture_message.call_count)


@ml_app
class MercadoLivreOAuthConflictTest(MercadoLivreOAuthMixin, TembaTest):
    def attempt_second_connection(self):
        state = self.begin()
        with patch.object(oauth, "sentry_sdk") as sentry:
            response = self.finish(state, follow=True)
        self.assertEqual(self.claim_url, response.redirect_chain[-1][0])
        self.assertEqual([str(oauth.FAILURE_MESSAGES[oauth.FAILURE_ALREADY_CONNECTED])], self.shown_messages(response))
        self.assertEqual(0, sentry.capture_message.call_count)
        return response

    def test_the_same_seller_in_the_same_org_is_already_connected(self):
        self.connect()

        self.attempt_second_connection()

        self.assertEqual(1, self.ml_channels().count())

    def test_the_same_seller_in_another_org_is_already_connected_and_the_holder_is_not_named(self):
        create_channel(self.org2, self.admin2)

        response = self.attempt_second_connection()

        self.assertEqual(1, self.ml_channels().count())
        text = " ".join(self.shown_messages(response))
        for private in (self.org2.name, self.admin2.username, self.admin2.email, self.admin2.first_name):
            if private:
                self.assertNotIn(private, text)

    def test_the_seller_can_be_connected_again_after_the_channel_is_released(self):
        self.connect().release(self.admin)

        channel = self.connect()

        self.assertTrue(channel.is_active)
        self.assertEqual(1, self.ml_channels().count())

    def test_a_failure_in_the_activation_leaves_no_active_channel_and_logs_no_text_of_it(self):
        state = self.begin()

        with patch(
            "temba.channels.types.mercadolivre.type.ensure_mercadolivre_contact_fields",
            side_effect=RuntimeError(f"boom {ACCESS_TOKEN}"),
        ), patch.object(oauth, "sentry_sdk") as sentry, capture_logs() as logs:
            response = self.finish(state, follow=True)

        self.assertFailure(response, oauth.FAILURE_CHANNEL_INVALID)
        self.assertEqual(1, sentry.capture_message.call_count)
        self.assertIsNone(cache.get(oauth.attempt_key(state)))
        for channel in Channel.objects.filter(channel_type=MERCADOLIVRE_CHANNEL_TYPE_CODE):
            self.assertNotIn("access_token", channel.config)
            self.assertNotIn("refresh_token", channel.config)
        self.assertTrue(any("error=RuntimeError" in message for message in logs))
        self.assertFalse(any(ACCESS_TOKEN in message for message in logs))


@ml_app
class MercadoLivreOAuthPrivacyTest(MercadoLivreOAuthMixin, TembaTest):
    SECRETS = (ACCESS_TOKEN, REFRESH_TOKEN, CLIENT_SECRET, AUTH_CODE)

    def test_no_surface_of_the_channel_returns_the_grant(self):
        channel = self.connect()

        urls = [
            reverse("channels.channel_read", args=[channel.uuid]),
            reverse("channels.channel_list"),
            reverse("api.v2.channels") + ".json",
        ]
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url, follow=True)

                self.assertEqual(200, response.status_code)
                for secret in self.SECRETS:
                    self.assertNotContains(response, secret)

    @patch("temba.api.v2.internals.channels.views.InternalChannelView.authentication_classes", [])
    @patch("temba.api.v2.internals.channels.views.InternalChannelView.permission_classes", [])
    def test_the_internal_channel_endpoint_does_not_return_the_grant(self):
        self.connect()

        response = self.client.get(f"/api/v2/internals/channels-by-project?project_uuid={self.org.proj_uuid}")

        self.assertEqual(200, response.status_code)
        self.assertEqual(1, len([item for item in response.json()["results"] if item["channel_type"] == "ML"]))
        for secret in self.SECRETS:
            self.assertNotIn(secret, response.content.decode())

    def test_logs_and_reports_of_a_success_and_a_failure_carry_no_secret(self):
        with capture_logs() as logs, patch.object(oauth, "sentry_sdk") as sentry:
            state = self.begin()
            verifier = cache.get(oauth.attempt_key(state))["code_verifier"]
            self.finish(state)

            self.ml.post.return_value = _Response(500, {})
            self.ml.get.reset_mock()
            self.client.get(self.callback_url, {"state": self.begin(), "code": AUTH_CODE})

        self.assertEqual(1, sentry.capture_message.call_count)
        everything = " ".join(logs) + str(sentry.mock_calls)
        for private in (*self.SECRETS, verifier, NICKNAME, SELLER_ID):
            self.assertNotIn(private, everything)
        self.assertIn(f"org_id={self.org.id}", everything)
        self.assertIn(f"user_id={self.admin.id}", everything)
        self.assertIn("error=500", everything)


class MercadoLivreOAuthAvailabilityTest(MercadoLivreOAuthMixin, TembaTest):
    def test_the_type_is_listed_only_with_the_three_settings(self):
        self.login(self.admin)
        start_calls = self.ml.post.call_count

        for name in ("APP_MERCADOLIVRE_CLIENT_ID", "APP_MERCADOLIVRE_CLIENT_SECRET", "APP_MERCADOLIVRE_REDIRECT_URI"):
            with self.subTest(empty=name), ml_app, override_settings(**{name: ""}):
                attempts = attempt_count()

                response = self.client.get(reverse("channels.channel_claim"))
                self.assertNotContains(response, self.claim_url)

                response = self.client.get(self.claim_url)
                self.assertEqual(200, response.status_code)
                self.assertContains(response, "not available in this environment")
                self.assertNotContains(response, self.start_url)

                response = self.client.post(self.start_url, follow=True)
                self.assertEqual(self.claim_url, response.redirect_chain[-1][0])
                self.assertEqual(
                    [str(oauth.FAILURE_MESSAGES[oauth.FAILURE_NOT_CONFIGURED])], self.shown_messages(response)
                )
                self.assertEqual(attempts, attempt_count())

        with ml_app:
            response = self.client.get(reverse("channels.channel_claim"))
            self.assertContains(response, self.claim_url)

        self.assertEqual(start_calls, self.ml.post.call_count)

    def test_without_the_settings_the_option_is_hidden_in_the_all_channels_page(self):
        self.login(self.admin)

        response = self.client.get(reverse("channels.channel_claim_all"))

        self.assertNotContains(response, self.claim_url)

    def test_a_return_without_the_settings_is_a_failed_connection(self):
        with ml_app:
            state = self.begin()

        response = self.finish(state, follow=True)

        self.assertFailure(response, oauth.FAILURE_NOT_CONFIGURED)
        self.assertEqual(0, self.ml.post.call_count)


@ml_app
class MercadoLivreOAuthPermissionTest(MercadoLivreOAuthMixin, TembaTest):
    def test_a_viewer_is_denied_on_both_endpoints_and_no_attempt_is_created(self):
        self.login(self.user)
        attempts = attempt_count()

        response = self.client.post(self.start_url)
        self.assertNotIn(oauth.AUTHORIZE_URL, response.get("Location", ""))
        self.assertNotEqual(200, response.status_code)

        response = self.client.get(self.callback_url, {"state": "x", "code": AUTH_CODE})
        self.assertNotEqual(200, response.status_code)
        self.assertNotIn(self.claim_url, response.get("Location", ""))

        self.assertEqual(attempts, attempt_count())
        self.assertEqual(0, self.ml.post.call_count)

    def test_a_signed_out_client_is_sent_to_sign_in_and_no_attempt_is_created(self):
        attempts = attempt_count()

        for response in (
            self.client.post(self.start_url),
            self.client.get(self.callback_url, {"state": "x", "code": AUTH_CODE}),
        ):
            self.assertEqual(302, response.status_code)
            self.assertIn("login", response.url)

        self.assertEqual(attempts, attempt_count())

    def test_an_editor_and_an_administrator_can_connect(self):
        channel = self.connect(self.editor)
        self.assertEqual(self.editor, channel.created_by)
        channel.release(self.editor)

        channel = self.connect(self.admin)
        self.assertEqual(self.admin, channel.created_by)


@ml_app
class MercadoLivreOAuthReleaseTest(MercadoLivreOAuthMixin, TembaTest):
    def test_releasing_a_connected_channel_removes_the_tokens_and_calls_nothing(self):
        channel = self.connect()
        self.ml.post.reset_mock()
        self.ml.get.reset_mock()

        channel.release(self.admin)

        channel.refresh_from_db()
        self.assertFalse(channel.is_active)
        self.assertNotIn("access_token", channel.config)
        self.assertNotIn("refresh_token", channel.config)
        self.assertEqual("mercadolivre", channel.config["oauth_provider"])
        self.assertEqual("active", channel.config["oauth_status"])
        self.assertEqual(0, self.ml.post.call_count + self.ml.get.call_count)


@ml_app
class MercadoLivreOAuthRaceTest(MercadoLivreOAuthMixin, TembaNonAtomicTest):
    def setUp(self):
        super().setUp()
        self.setUpOrgs()

    def test_two_simultaneous_returns_with_one_state_reach_mercadolivre_once(self):
        org_id = self.org.id
        user_id = self.admin.id

        for index in range(5):
            seller_id = f"90000{index}"
            self.ml.post.reset_mock()
            self.ml.post.return_value = token_response(user_id=int(seller_id))
            self.ml.get.return_value = account_response(id=int(seller_id))
            state = oauth.start_attempt(self.org, self.admin).split("state=")[1].split("&")[0]

            results = [None, None]
            barrier = threading.Barrier(2)

            def worker(slot):
                connections.close_all()
                try:
                    barrier.wait(timeout=5)
                    org = Org.objects.get(id=org_id)
                    user = User.objects.get(id=user_id)
                    results[slot] = oauth.connect(org, user, state, AUTH_CODE)
                except Exception as exc:
                    results[slot] = exc
                finally:
                    connections.close_all()

            threads = [threading.Thread(target=worker, args=(slot,)) for slot in (0, 1)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(10)
                self.assertFalse(thread.is_alive())

            successes = [item for item in results if isinstance(item, Channel)]
            failures = [item for item in results if isinstance(item, oauth.ConnectionFailure)]
            self.assertEqual(1, len(successes), results)
            self.assertEqual(1, len(failures), results)
            self.assertEqual(oauth.FAILURE_STATE_INVALID, failures[0].code)
            self.assertEqual(1, self.ml.post.call_count)
            self.assertEqual(1, Channel.objects.filter(channel_type="ML", address=seller_id).count())
