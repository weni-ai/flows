"""
Server side OAuth connection of a Mercado Livre seller (Authorization Code grant with PKCE S256).

The channel is created only after Mercado Livre has given the tokens and has confirmed the seller. Nothing in this
module writes a token, the client secret, the code or the verifier to a log or to a Sentry event.
"""

import base64
import hashlib
import logging
import re
import secrets
from datetime import timedelta
from urllib.parse import urlencode

import requests
import sentry_sdk

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from temba.channels.models import MERCADOLIVRE_CHANNEL_TYPE_CODE, Channel, ChannelAddressConflict

logger = logging.getLogger(__name__)

# the Brazil addresses, as the design document fixes them for the MVP
AUTHORIZE_URL = "https://auth.mercadolivre.com.br/authorization"
TOKEN_URL = "https://api.mercadolibre.com/oauth/token"
ACCOUNT_URL = "https://api.mercadolibre.com/users/me"
OAUTH_SCOPES = "offline_access read write"
CODE_CHALLENGE_METHOD = "S256"
GRANT_TYPE_AUTHORIZATION_CODE = "authorization_code"

# the attempt of one start. The second key is written by the first return, which makes the attempt single use
ATTEMPT_KEY_PREFIX = "mercadolivre-oauth-attempt:"
ATTEMPT_USED_SUFFIX = ":used"
ATTEMPT_LIFETIME_SECONDS = 900
STATE_MAX_LENGTH = 128
CALL_TIMEOUT_SECONDS = 10
CHANNEL_NAME_MAX_LENGTH = 128

# the channel config contract, read by Courier and by the refresh job (contracts/claim-and-config.md, version 1)
CONFIG_ACCESS_TOKEN = "access_token"
CONFIG_REFRESH_TOKEN = "refresh_token"
CONFIG_EXPIRES_AT = "expires_at"
CONFIG_OAUTH_PROVIDER = "oauth_provider"
CONFIG_OAUTH_STATUS = "oauth_status"
CONFIG_POST_SALE_ENABLED = "post_sale_enabled"
CONFIG_PRE_SALE_ENABLED = "pre_sale_enabled"
OAUTH_PROVIDER = "mercadolivre"
OAUTH_STATUS_ACTIVE = "active"

# error codes of Mercado Livre that this feature knows
PROVIDER_ERROR_ACCESS_DENIED = "access_denied"
PROVIDER_ERROR_INVALID_OPERATOR = "invalid_operator_user_id"

# failure codes
FAILURE_STATE_INVALID = "state_invalid"
FAILURE_ACCESS_DENIED = "access_denied"
FAILURE_INVALID_OPERATOR = "invalid_operator_user_id"
FAILURE_PROVIDER_ERROR = "provider_error"
FAILURE_EXCHANGE_FAILED = "exchange_failed"
FAILURE_SELLER_MISMATCH = "seller_mismatch"
FAILURE_ALREADY_CONNECTED = "already_connected"
FAILURE_CHANNEL_INVALID = "channel_invalid"
FAILURE_NOT_CONFIGURED = "not_configured"

# the failures that are unexpected, so they are also sent to Sentry. The others are user choices or user mistakes
REPORTED_FAILURES = frozenset({FAILURE_EXCHANGE_FAILED, FAILURE_SELLER_MISMATCH, FAILURE_CHANNEL_INVALID})

GENERIC_FAILURE_MESSAGE = _("Mercado Livre could not complete the connection. Try again.")

FAILURE_MESSAGES = {
    FAILURE_STATE_INVALID: _("Your Mercado Livre sign-in expired or is not valid. Start the connection again."),
    FAILURE_ACCESS_DENIED: _("The Mercado Livre connection was not completed. You can try again."),
    FAILURE_INVALID_OPERATOR: _(
        "Connect with the administrator account of the Mercado Livre seller. Collaborator accounts cannot connect it."
    ),
    FAILURE_PROVIDER_ERROR: GENERIC_FAILURE_MESSAGE,
    FAILURE_EXCHANGE_FAILED: GENERIC_FAILURE_MESSAGE,
    FAILURE_SELLER_MISMATCH: GENERIC_FAILURE_MESSAGE,
    FAILURE_ALREADY_CONNECTED: _("This Mercado Livre seller is already connected."),
    FAILURE_CHANNEL_INVALID: GENERIC_FAILURE_MESSAGE,
    FAILURE_NOT_CONFIGURED: _("Connecting Mercado Livre is not available in this environment."),
}

_SAFE_ERROR_CODE = re.compile(r"[A-Za-z0-9_.-]{1,80}")


class ConnectionFailure(Exception):
    """
    A failed connection. It carries only a failure code and a code that is safe to log, never a token or provider text.
    """

    def __init__(self, code, logged_code=None):
        super().__init__(code)
        self.code = code
        self.logged_code = logged_code or code
        self.report = code in REPORTED_FAILURES


def is_configured():
    """
    The option is offered, and the start endpoint redirects, only when the three settings of the application are set.
    """

    return bool(
        settings.APP_MERCADOLIVRE_CLIENT_ID
        and settings.APP_MERCADOLIVRE_CLIENT_SECRET
        and settings.APP_MERCADOLIVRE_REDIRECT_URI
    )


# ----------------------------------------------------------------------------------------------------------------------
# logging and reporting
# ----------------------------------------------------------------------------------------------------------------------


def safe_error_code(value):
    """
    Returns an error code from Mercado Livre only if it is short and plain, so that a hostile value cannot reach a log.
    """

    code = str(value or "")
    if _SAFE_ERROR_CODE.fullmatch(code):
        return code
    return "unknown"


def account_id_for(org):
    project_id = getattr(org, "proj_uuid", None)
    return str(project_id) if project_id else None


def correlation_id_for(request):
    return request.META.get("HTTP_X_REQUEST_ID") or request.META.get("HTTP_X_CORRELATION_ID") or None


def report_failure(failure, org, user, request):
    """
    Logs a failed connection with opaque identifiers and the safe error code, and reports the unexpected ones.
    """

    code = safe_error_code(failure.logged_code)
    log = logger.warning if failure.report else logger.info
    log("mercadolivre connection failed org_id=%s user_id=%s error=%s", org.id, user.id, code)

    if not failure.report:
        return

    account_id = account_id_for(org)
    correlation_id = correlation_id_for(request)
    with sentry_sdk.push_scope() as scope:
        scope.set_tag("org_id", org.id)
        scope.set_tag("user_id", user.id)
        scope.set_tag("ml_error", code)
        if account_id:
            scope.set_tag("account_id", account_id)
        if correlation_id:
            scope.set_tag("correlation_id", correlation_id)
        sentry_sdk.capture_message("mercadolivre connection failed")


# ----------------------------------------------------------------------------------------------------------------------
# the attempt
# ----------------------------------------------------------------------------------------------------------------------


def attempt_key(state):
    return f"{ATTEMPT_KEY_PREFIX}{state}"


def code_challenge_for(verifier):
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def start_attempt(org, user):
    """
    Creates the attempt and returns the address at Mercado Livre where the seller signs in. The verifier stays in the
    cache, the address carries only the challenge.
    """

    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)

    cache.set(
        attempt_key(state),
        {"org_id": org.id, "user_id": user.id, "code_verifier": verifier},
        ATTEMPT_LIFETIME_SECONDS,
    )

    query = urlencode(
        {
            "response_type": "code",
            "client_id": settings.APP_MERCADOLIVRE_CLIENT_ID,
            "redirect_uri": settings.APP_MERCADOLIVRE_REDIRECT_URI,
            "state": state,
            "code_challenge": code_challenge_for(verifier),
            "code_challenge_method": CODE_CHALLENGE_METHOD,
            "scope": OAUTH_SCOPES,
        }
    )
    return f"{AUTHORIZE_URL}?{query}"


def take_attempt(state, org, user):
    """
    Takes the attempt of this state exactly once and returns its verifier. An unknown, expired, used or foreign state
    raises. A foreign state does not take the attempt, so its owner can still finish it.
    """

    if not state or len(state) > STATE_MAX_LENGTH:
        raise ConnectionFailure(FAILURE_STATE_INVALID)

    key = attempt_key(state)
    attempt = cache.get(key)
    if attempt is None or attempt["org_id"] != org.id or attempt["user_id"] != user.id:
        raise ConnectionFailure(FAILURE_STATE_INVALID)

    # add writes only when the key is absent, and it is atomic, so only one of two simultaneous returns gets True
    if not cache.add(f"{key}{ATTEMPT_USED_SUFFIX}", 1, ATTEMPT_LIFETIME_SECONDS):
        raise ConnectionFailure(FAILURE_STATE_INVALID)

    cache.delete(key)
    return attempt["code_verifier"]


# ----------------------------------------------------------------------------------------------------------------------
# calls to Mercado Livre
# ----------------------------------------------------------------------------------------------------------------------


def _json_body(response):
    try:
        body = response.json()
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


def _is_text(value):
    return isinstance(value, str) and bool(value)


def exchange_code(code, verifier):
    """
    Exchanges the code for the tokens. There is no retry, because the code can be used only once at Mercado Livre.
    """

    try:
        response = requests.post(
            TOKEN_URL,
            data={
                "grant_type": GRANT_TYPE_AUTHORIZATION_CODE,
                "client_id": settings.APP_MERCADOLIVRE_CLIENT_ID,
                "client_secret": settings.APP_MERCADOLIVRE_CLIENT_SECRET,
                "code": code,
                "redirect_uri": settings.APP_MERCADOLIVRE_REDIRECT_URI,
                "code_verifier": verifier,
            },
            headers={"accept": "application/json"},
            timeout=CALL_TIMEOUT_SECONDS,
        )
    except requests.RequestException:
        raise ConnectionFailure(FAILURE_EXCHANGE_FAILED, logged_code="transport") from None

    body = _json_body(response)
    if body is None:
        raise ConnectionFailure(FAILURE_EXCHANGE_FAILED, logged_code="bad_body")

    error = body.get("error")
    if error == PROVIDER_ERROR_INVALID_OPERATOR:
        raise ConnectionFailure(FAILURE_INVALID_OPERATOR)

    if response.status_code != 200:
        raise ConnectionFailure(FAILURE_EXCHANGE_FAILED, logged_code=safe_error_code(error or response.status_code))

    expires_in = body.get("expires_in")
    seller_id = body.get("user_id")
    if (
        not _is_text(body.get("access_token"))
        or not _is_text(body.get("refresh_token"))
        or isinstance(expires_in, bool)
        or not isinstance(expires_in, int)
        or expires_in <= 0
        or isinstance(seller_id, bool)
        or not isinstance(seller_id, (int, str))
        or not str(seller_id)
    ):
        raise ConnectionFailure(FAILURE_EXCHANGE_FAILED, logged_code="bad_answer")

    return {
        CONFIG_ACCESS_TOKEN: body["access_token"],
        CONFIG_REFRESH_TOKEN: body["refresh_token"],
        CONFIG_EXPIRES_AT: (timezone.now() + timedelta(seconds=expires_in)).isoformat(),
        "seller_id": str(seller_id),
    }


def confirm_seller(access_token, seller_id):
    """
    Confirms the seller with Mercado Livre and returns the nickname, which is the channel name.
    """

    try:
        response = requests.get(
            ACCOUNT_URL,
            headers={"Authorization": f"Bearer {access_token}", "accept": "application/json"},
            timeout=CALL_TIMEOUT_SECONDS,
        )
    except requests.RequestException:
        raise ConnectionFailure(FAILURE_SELLER_MISMATCH, logged_code="transport") from None

    body = _json_body(response)
    if response.status_code != 200 or body is None:
        raise ConnectionFailure(FAILURE_SELLER_MISMATCH, logged_code=f"http_{response.status_code}")

    if str(body.get("id")) != seller_id:
        raise ConnectionFailure(FAILURE_SELLER_MISMATCH, logged_code="id_differs")

    nickname = body.get("nickname")
    name = nickname.strip() if isinstance(nickname, str) else ""
    return (name or seller_id)[:CHANNEL_NAME_MAX_LENGTH]


# ----------------------------------------------------------------------------------------------------------------------
# the connection
# ----------------------------------------------------------------------------------------------------------------------


def provider_failure(error):
    """
    The failure for an error that Mercado Livre sent on the return. Only known codes have their own message.
    """

    if error == PROVIDER_ERROR_ACCESS_DENIED:
        return ConnectionFailure(FAILURE_ACCESS_DENIED)
    if error == PROVIDER_ERROR_INVALID_OPERATOR:
        return ConnectionFailure(FAILURE_INVALID_OPERATOR)
    return ConnectionFailure(FAILURE_PROVIDER_ERROR, logged_code=safe_error_code(error))


def connect(org, user, state, code):
    """
    Finishes the connection: takes the attempt, exchanges the code, confirms the seller and only then creates the
    channel. Raises ConnectionFailure for every failure, with nothing left behind.
    """

    if not is_configured():
        raise ConnectionFailure(FAILURE_NOT_CONFIGURED)

    verifier = take_attempt(state, org, user)
    if not code:
        raise ConnectionFailure(FAILURE_STATE_INVALID)

    grant = exchange_code(code, verifier)
    seller_id = grant.pop("seller_id")
    name = confirm_seller(grant[CONFIG_ACCESS_TOKEN], seller_id)

    config = {
        **grant,
        CONFIG_OAUTH_PROVIDER: OAUTH_PROVIDER,
        CONFIG_OAUTH_STATUS: OAUTH_STATUS_ACTIVE,
        CONFIG_POST_SALE_ENABLED: True,
        CONFIG_PRE_SALE_ENABLED: False,
    }

    # the savepoint keeps a database error in the creation or in the activation from breaking the request transaction.
    # The exception text is never logged, because it can carry the row, and the row holds the tokens
    try:
        with transaction.atomic():
            return Channel.create(
                org, user, None, MERCADOLIVRE_CHANNEL_TYPE_CODE, name=name, address=seller_id, config=config
            )
    except ChannelAddressConflict:
        raise ConnectionFailure(FAILURE_ALREADY_CONNECTED) from None
    except Exception as exc:
        raise ConnectionFailure(FAILURE_CHANNEL_INVALID, logged_code=type(exc).__name__) from None
