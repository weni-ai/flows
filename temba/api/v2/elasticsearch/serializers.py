import json
import uuid

import pytz
from rest_framework import serializers

from temba.contacts.models import Contact

MAX_UUID_FILTER = 500
MAX_FIELDS_FILTER_KEYS = 10
MAX_FILTERED_PAGE_SIZE = 500
ES_MAX_RESULT_WINDOW = 10_000
DEFAULT_PAGE_NUMBER = 1
DEFAULT_PAGE_SIZE = 10
FALLBACK_LIST_SIZE = 10

INVALID_PAGINATION = "Invalid pagination parameters"


def is_search_request(query_params):
    """
    Whether the request goes to the search index rather than the legacy list of recent contacts. A uuid or fields key
    counts even when blank, so that its value is validated instead of silently falling back.
    """
    return bool(query_params.get("name") or query_params.get("number")) or any(
        key in query_params for key in ("uuid", "fields")
    )


def invalid(param, message):
    return serializers.ValidationError({param: [message]})


class ContactsElasticQuerySerializer(serializers.Serializer):
    """
    Validates the query of a contacts_elastic search. Expects the request's QueryDict so that repeated uuid values are
    all read. Errors are keyed by the query parameter they concern.
    """

    def to_internal_value(self, data):
        uuids = self._validate_uuids(data)
        field_filters = self._validate_field_filters(data)
        page_number, page_size = self._validate_pagination(data, uuids)

        if "uuid" in data or "fields" in data:
            if page_size > MAX_FILTERED_PAGE_SIZE:
                raise invalid(
                    "page_size", f"page_size must be at most {MAX_FILTERED_PAGE_SIZE} when filtering by uuid or fields"
                )
            if page_number * page_size > ES_MAX_RESULT_WINDOW:
                raise invalid(
                    "page_number",
                    f"page_number * page_size must be at most {ES_MAX_RESULT_WINDOW} when filtering by uuid or fields",
                )

        return {
            "name": data.get("name"),
            "number": data.get("number", ""),
            "uuids": uuids,
            "field_filters": field_filters,
            "page_number": page_number,
            "page_size": page_size,
        }

    @property
    def error_message(self):
        return next(iter(self.errors.values()))[0]

    def _validate_uuids(self, data):
        try:
            canonical = [str(uuid.UUID(value)) for value in data.getlist("uuid")]
        except ValueError:
            raise invalid("uuid", "uuid must be a valid UUID")

        uuids = list(dict.fromkeys(canonical))
        if len(uuids) > MAX_UUID_FILTER:
            raise invalid("uuid", f"uuid accepts at most {MAX_UUID_FILTER} distinct values")
        return uuids

    def _validate_field_filters(self, data):
        if "fields" not in data:
            return {}

        values = data.getlist("fields")
        try:
            field_filters = json.loads(values[0]) if len(values) == 1 else None
        except (ValueError, RecursionError):
            field_filters = None

        if not isinstance(field_filters, dict):
            raise invalid("fields", "fields must be a JSON object")
        if not 1 <= len(field_filters) <= MAX_FIELDS_FILTER_KEYS:
            raise invalid("fields", f"fields must have between 1 and {MAX_FIELDS_FILTER_KEYS} keys")
        for value in field_filters.values():
            if not isinstance(value, str) or not value.strip():
                raise invalid("fields", "fields values must be non-empty strings")
            try:
                # The JSON decoder accepts lone escaped surrogates, which are not UTF-8 search terms.
                value.encode("utf-8")
            except UnicodeEncodeError:
                raise invalid("fields", "fields values must be valid Unicode strings")
        return field_filters

    def _validate_pagination(self, data, uuids):
        default_page_size = len(uuids) if uuids and "page_size" not in data else DEFAULT_PAGE_SIZE
        try:
            page_number = int(data.get("page_number", DEFAULT_PAGE_NUMBER))
            page_size = int(data.get("page_size", default_page_size))
        except (TypeError, ValueError):
            raise invalid("pagination", INVALID_PAGINATION)

        if page_number < 1 or page_size < 1:
            raise invalid("pagination", INVALID_PAGINATION)
        return page_number, page_size


class GetContactsSerializer(serializers.ModelSerializer):
    urns = serializers.SerializerMethodField()
    created_on = serializers.DateTimeField(default_timezone=pytz.UTC)
    modified_on = serializers.DateTimeField(default_timezone=pytz.UTC)
    last_seen_on = serializers.DateTimeField(default_timezone=pytz.UTC)
    groups = serializers.SerializerMethodField()
    fields = serializers.SerializerMethodField("get_contact_fields")

    def get_urns(self, obj):
        return [{"scheme": urn.scheme, "path": urn.path} for urn in obj.get_urns()]

    def get_groups(self, obj):
        if not obj.is_active:
            return []

        groups = obj.prefetched_user_groups if hasattr(obj, "prefetched_user_groups") else obj.user_groups.all()
        return [{"uuid": g.uuid, "name": g.name} for g in groups]

    def get_contact_fields(self, obj):
        if not obj.is_active:
            return {}

        return {field.key: obj.get_field_serialized(field) for field in self.context["contact_fields"]}

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        urns = instance.get_urns()
        if not urns:
            return None
        return representation

    class Meta:
        model = Contact
        fields = (
            "id",
            "uuid",
            "name",
            "org_id",
            "urns",
            "groups",
            "created_on",
            "modified_on",
            "last_seen_on",
            "fields",
        )


class ContactsElasticSerializer(serializers.ModelSerializer):
    urns = serializers.ListField(child=serializers.CharField(), required=False)
    groups = serializers.ListField(child=serializers.CharField(), required=False)
    created_on = serializers.DateTimeField(default_timezone=pytz.UTC)
    modified_on = serializers.DateTimeField(default_timezone=pytz.UTC)
    last_seen_on = serializers.DateTimeField(default_timezone=pytz.UTC)

    class Meta:
        model = Contact
        fields = (
            "id",
            "uuid",
            "name",
            "org_id",
            "urns",
            "groups",
            "created_on",
            "modified_on",
            "last_seen_on",
        )
