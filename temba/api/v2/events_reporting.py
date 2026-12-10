"""Failure reports for the datalake events endpoints.

One Sentry event and one warning log per datalake failure. The log stays at warning, without the traceback:
production's logging integration turns an error record into a second Sentry event, and a traceback would repeat
the exception messages this report exists to hide.
"""

import logging

import sentry_sdk
from rest_framework import status
from rest_framework.response import Response

from temba.api.v2.broadcast_media import _redact_exception_messages, correlation_identifier
from temba.utils.sentry import remove_request_body_and_frame_vars

events_report_logger = logging.getLogger(__name__)

EVENTS_QUERY_ERROR = "Error querying events."
EVENTS_HEALTH_UNAVAILABLE = "get_events service is unavailable"


def _next_exception(exc):
    """The next exception in the chain. Explicit __cause__ wins; otherwise the implicit __context__.

    The datalake SDK raises Exception inside except without ``from``, so the original error is __context__
    and __cause__ is empty. ``raise X from Y`` sets __suppress_context__, and that context must stay out.
    """
    if exc.__cause__ is not None:
        return exc.__cause__
    if exc.__suppress_context__:
        return None
    return exc.__context__


def _exception_type_chain(exc):
    """Type names only. Exception messages can carry internal URLs and identifiers, so they stay out of the log."""
    names = []
    current = exc
    seen = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        names.append(type(current).__name__)
        current = _next_exception(current)
    if len(names) == 1:
        return f"outer={names[0]}"
    return f"outer={names[0]} cause={','.join(names[1:])}"


def scrub_events_datalake_event(event, hint):
    """Drop everything on a datalake failure that can carry credentials, addresses or request filters.

    Runs on this scope only. Production sends default PII, so the Django integration attaches every header, the
    cookies, the query string and the user's e-mail, username and IP. The SDK's own exception text carries the
    internal request, so the messages go too. Types and stack frames stay.
    """
    event = remove_request_body_and_frame_vars(event, hint)
    event = _redact_exception_messages(event, hint)
    request_info = event.get("request")
    if isinstance(request_info, dict):
        request_info.pop("query_string", None)
        request_info.pop("cookies", None)
        request_info.pop("headers", None)
        request_info.pop("data", None)
        env = request_info.get("env")
        if isinstance(env, dict):
            env.pop("REMOTE_ADDR", None)
    user = event.get("user")
    if isinstance(user, dict):
        for key in ("email", "username", "ip_address"):
            user.pop(key, None)
    event.pop("breadcrumbs", None)
    return event


def report_events_datalake_failure(request, exc, endpoint, org):
    """One Sentry event and one warning log. temba_exception_handler is not used: its body is plain text."""
    user = getattr(request, "user", None)
    user_id = getattr(user, "id", None)
    project = getattr(org, "proj_uuid", None) if org is not None else None

    with sentry_sdk.push_scope() as scope:
        scope.set_tag("endpoint", endpoint)
        scope.set_tag("org_id", "" if org is None else str(org.id))
        scope.set_tag("project_uuid", "" if not project else str(project))
        scope.set_tag("user_id", "" if not user_id else str(user_id))
        scope.set_tag("correlation_id", correlation_identifier(request))
        scope.add_event_processor(scrub_events_datalake_event)
        sentry_sdk.capture_exception(exc)

    events_report_logger.warning("events datalake query failed: endpoint=%s %s", endpoint, _exception_type_chain(exc))


def events_query_error_response(request, exc, endpoint, org):
    report_events_datalake_failure(request, exc, endpoint, org)
    return Response({"error": EVENTS_QUERY_ERROR}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


def events_health_error_response(request, exc, org):
    report_events_datalake_failure(request, exc, "EventsHealthCheckEndpoint", org)
    return Response(
        {"status": "error", "message": EVENTS_HEALTH_UNAVAILABLE},
        status=status.HTTP_503_SERVICE_UNAVAILABLE,
    )


def events_health_skipped_response(org):
    """No org or no project. The caller's configuration, so nothing is sent to Sentry."""
    reason = "no_org" if org is None else "no_project"
    events_report_logger.warning(
        "events health check skipped: reason=%s org_id=%s",
        reason,
        "" if org is None else org.id,
    )
    return Response(
        {"status": "error", "message": EVENTS_HEALTH_UNAVAILABLE},
        status=status.HTTP_503_SERVICE_UNAVAILABLE,
    )
