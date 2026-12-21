import logging
import uuid

import sentry_sdk
from mozilla_django_oidc.contrib.drf import OIDCAuthentication
from rest_framework import status
from rest_framework.authentication import get_authorization_header
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from django.urls import reverse

from temba.api.v2.elasticsearch.serializers import (
    ES_MAX_RESULT_WINDOW,
    FALLBACK_LIST_SIZE,
    MAX_FIELDS_FILTER_KEYS,
    MAX_FILTERED_PAGE_SIZE,
    MAX_UUID_FILTER,
    ContactsElasticQuerySerializer,
    GetContactsSerializer,
    is_search_request,
)
from temba.api.v2.elasticsearch.usecases import ContactSearchUnavailable, SearchContactsElasticUseCase
from temba.api.v2.permissions import IsProjectMemberWithProjectUUID
from temba.contacts.models import Contact, ContactField

logger = logging.getLogger(__name__)

SEARCH_UNAVAILABLE = "Contact search is unavailable"
REQUEST_ID_HEADER = "X-Request-ID"
IDENTIFIER_TAGS = ("org_id", "org_uuid", "project_uuid", "user_id", "correlation_id")
FAILURE_EXTRA_KEYS = (
    "path",
    "uuid_count",
    "fields_key_count",
    "has_name",
    "has_number",
    "page_number",
    "page_size",
    "exception_class",
)
FAILURE_EVENT_KEYS = (
    "event_id",
    "timestamp",
    "level",
    "logger",
    "logentry",
    "platform",
    "sdk",
    "environment",
    "release",
    "server_name",
    "tags",
)


def request_correlation_id(request):
    """
    The caller's X-Request-ID when it is a UUID, so the failure can be found across services, otherwise a new one
    """
    try:
        return str(uuid.UUID(request.headers.get(REQUEST_ID_HEADER, "")))
    except ValueError:
        return str(uuid.uuid4())


def keep_search_failure_context(event, hint):
    """
    Sentry event processor that rebuilds a search failure event from an allowlist. Production sends default PII, so
    the Django integration would otherwise attach the query string (field keys and values, contact UUIDs, names), the
    headers with the bearer token and the user's e-mail. The identifiers travel as tags, so extra keeps only the other
    fields of the record: Sentry trims extra beyond ten keys.
    """
    kept = {key: event[key] for key in FAILURE_EVENT_KEYS if key in event}
    kept["tags"] = {key: value for key, value in event.get("tags", {}).items() if key in IDENTIFIER_TAGS}
    kept["extra"] = {key: value for key, value in event.get("extra", {}).items() if key in FAILURE_EXTRA_KEYS}
    user_id = event.get("user", {}).get("id")
    if user_id:
        kept["user"] = {"id": user_id}
    return kept


def search_unavailable_response(request, query, error):
    """
    One error record with opaque identifiers and counts only, which the logging integration reports to Sentry as one
    event. The exception is left out of both: its message and frames carry internal addresses and request values.
    """
    correlation_id = request_correlation_id(request)
    context = {
        "org_id": request.org.id,
        "org_uuid": str(request.org.uuid),
        "project_uuid": request.project_uuid,
        "user_id": request.user.id,
        "correlation_id": correlation_id,
        "path": request.path,
        "uuid_count": len(query["uuids"]),
        "fields_key_count": len(query["field_filters"]),
        "has_name": bool(query["name"]),
        "has_number": bool(query["number"]),
        "page_number": query["page_number"],
        "page_size": query["page_size"],
        "exception_class": error.cause,
    }

    with sentry_sdk.push_scope() as scope:
        for key in IDENTIFIER_TAGS:
            scope.set_tag(key, str(context[key]))
        scope.set_user({"id": str(request.user.id)})
        scope.add_event_processor(keep_search_failure_context)

        logger.error(
            "contact search unavailable %s",
            " ".join(f"{key}={value}" for key, value in context.items()),
            extra=context,
            exc_info=False,
        )

    response = Response({"error": SEARCH_UNAVAILABLE}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    # Django would otherwise log this response again with the unsanitized request attached.
    response._has_been_logged = True
    response[REQUEST_ID_HEADER] = correlation_id
    return response


class ContactsElasticOIDCAuthentication(OIDCAuthentication):
    def get_access_token(self, request):
        # The OIDC parser otherwise indexes an empty list for a whitespace-only header.
        if not get_authorization_header(request).strip():
            return None
        try:
            return super().get_access_token(request)
        except UnicodeDecodeError:
            raise AuthenticationFailed("Invalid authorization header")


class ContactsElasticSearchEndpoint(APIView):
    """
    This endpoint allows you to list the contacts of the project by elasticsearch.

    Example:

        GET /api/v2/contacts_elastic.json

    """

    authentication_classes = [ContactsElasticOIDCAuthentication]
    permission_classes = [IsProjectMemberWithProjectUUID]
    http_method_names = ["get", "head", "options"]
    pagination_class = None
    renderer_classes = [JSONRenderer]
    throttle_classes = []

    def get(self, request, *args, **kwargs):
        if is_search_request(request.query_params):
            query = ContactsElasticQuerySerializer(data=request.query_params)
            if not query.is_valid():
                return Response({"error": query.error_message}, status=status.HTTP_400_BAD_REQUEST)

            try:
                data = SearchContactsElasticUseCase().execute(
                    org_id=request.org.id,
                    contact_fields=list(ContactField.user_fields.active_for_org(request.org)),
                    base_url=request.build_absolute_uri(),
                    **query.validated_data,
                )
            except ContactSearchUnavailable as e:
                return search_unavailable_response(request, query.validated_data, e)

            return Response(data, status=status.HTTP_200_OK)

        contact_fields = list(ContactField.user_fields.active_for_org(request.org))
        queryset = Contact.objects.filter(org=request.org).order_by("-modified_on")[:FALLBACK_LIST_SIZE]
        serializer = GetContactsSerializer(queryset, many=True, context={"contact_fields": contact_fields})
        return Response(serializer.data, status=status.HTTP_200_OK)

    @classmethod
    def get_read_explorer(cls):
        return {
            "method": "GET",
            "title": "List ElasticSearch contacts",
            "url": reverse("api.v2.contacts_elastic"),
            "slug": "contacts-elastic-list",
            "params": [
                {
                    "name": "project_uuid",
                    "required": True,
                    "help": "Return objects from a project, ex: project_uuid=09d23a05-47fe-11e4-bfe9-b8f6b119e9ab",
                },
                {
                    "name": "name",
                    "required": False,
                    "help": "Only return contacts with this name, ex: name=John",
                },
                {
                    "name": "number",
                    "required": False,
                    "help": "Return contacts with part or literal number, ex: number=12345",
                },
                {
                    "name": "uuid",
                    "required": False,
                    "help": (
                        "Only return these contacts, repeat for each one (at most "
                        f"{MAX_UUID_FILTER}), ex: uuid=5079cb96-a1d8-4f47-8c87-d8c7bb6ddab9&uuid=..."
                    ),
                },
                {
                    "name": "fields",
                    "required": False,
                    "help": (
                        f"Only return contacts whose fields equal these values, ignoring case (a JSON object of 1 to "
                        f'{MAX_FIELDS_FILTER_KEYS} keys), ex: fields={{"marketing_opt_in": "false"}}'
                    ),
                },
                {
                    "name": "page_size",
                    "required": False,
                    "help": (
                        "Only return number of contacts with this page size, ex: page_size=10. With uuid or fields, "
                        f"at most {MAX_FILTERED_PAGE_SIZE}, page_number * page_size at most {ES_MAX_RESULT_WINDOW}, "
                        "and with uuid it defaults to the number of distinct uuid values"
                    ),
                },
                {
                    "name": "page_number",
                    "required": False,
                    "help": "Return the number of the page, ex: page_number=1",
                },
            ],
        }
