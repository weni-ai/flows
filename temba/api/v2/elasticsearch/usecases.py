from math import ceil
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from elasticsearch import Elasticsearch, SerializationError, TransportError, Urllib3HttpConnection
from elasticsearch.serializer import JSONSerializer
from elasticsearch_dsl import Q, Search

from django.conf import settings

from temba.api.v2.elasticsearch.serializers import DEFAULT_PAGE_NUMBER, DEFAULT_PAGE_SIZE, ES_MAX_RESULT_WINDOW
from temba.utils import json
from temba.utils.whatsapp.ninth_digit import get_number_search_terms

URNS_PATH = "urns.path"
URNS_SCHEME = "urns.scheme"
FIELDS_PATH = "fields"
FIELDS_FIELD = "fields.field"
FIELDS_TEXT = "fields.text"
CONTACTS_INDEX = "contacts"
INCOMPLETE_RESPONSE = "IncompleteResponse"


class ContactSearchConnection(Urllib3HttpConnection):
    # The default hooks log request and response bodies at DEBUG and connection exceptions at WARNING.
    # This endpoint reports a sanitized failure once after transport retries are exhausted.
    def log_request_success(self, *args, **kwargs):
        pass

    def log_request_fail(self, *args, **kwargs):
        pass


class ContactSearchJSONSerializer(JSONSerializer):
    def loads(self, value):
        # Preserve numeric field precision until the same conversion used by contacts.json.
        try:
            return json.loads(value)
        except (ValueError, TypeError) as error:
            raise SerializationError(value, error) from error


class ContactSearchUnavailable(Exception):
    """
    The index could not give a complete answer: a transport failure, a timeout or missing shards. The cause is only
    the name of the failure, because transport exception messages carry internal addresses and request details.
    """

    def __init__(self, cause):
        super().__init__(cause)
        self.cause = cause


def _append_query_params(base_url, **params):
    """
    Sets the given parameters on base_url. Every other pair is kept in order, including repeated uuid values and
    blank values. A replaced parameter keeps its first position; a new one goes at the end.
    """
    parsed = urlparse(base_url)
    pending = {key: str(value) for key, value in params.items()}
    pairs = []
    for key, value in parse_qsl(parsed.query, keep_blank_values=True):
        if key not in params:
            pairs.append((key, value))
        elif key in pending:
            pairs.append((key, pending.pop(key)))
    pairs.extend(pending.items())
    return urlunparse(parsed._replace(query=urlencode(pairs)))


def project_contact_fields(source, contact_fields):
    """
    Replaces the indexed fields array of a contact document with the contacts.json object of the given active field
    definitions: key -> serialized value or None
    """
    values_by_field = {entry.get("field"): entry for entry in source.get("fields") or []}
    source["fields"] = {
        field.key: field.serialize_value(values_by_field.get(str(field.uuid))) for field in contact_fields
    }
    return source


def get_pagination_links(base_url, page_number, total_pages, page_size):
    links = {}
    if page_number < total_pages:
        links["next"] = _append_query_params(
            base_url,
            page_number=page_number + 1,
            page_size=page_size,
        )
    if page_number > 1:
        links["previous"] = _append_query_params(
            base_url,
            page_number=page_number - 1,
            page_size=page_size,
        )
    return links


class BuildContactNumberQueryUseCase:
    """
    Builds the nested Elasticsearch query for contact number search.

    The literal number matches any URN scheme, while the no-9 variant is
    restricted to whatsapp URNs (stripping the 9 is a WhatsApp-only rule).
    Returns None when the input has no digits after sanitization.
    """

    def execute(self, number: str):
        terms = get_number_search_terms(number)
        number_queries = []

        if terms["literal"]:
            number_queries.append(Q("match_phrase", **{URNS_PATH: terms["literal"]}))
        if terms["whatsapp_variant"]:
            number_queries.append(
                Q(
                    "bool",
                    must=[
                        Q("match_phrase", **{URNS_PATH: terms["whatsapp_variant"]}),
                        Q("term", **{URNS_SCHEME: "whatsapp"}),
                    ],
                )
            )
        if not number_queries:
            return None

        return Q(
            "nested",
            path="urns",
            query=Q(
                "bool",
                should=number_queries,
                minimum_should_match=1,
                must=[Q("exists", field=URNS_PATH)],
            ),
        )


class SearchContactsElasticUseCase:
    def __init__(self, client=None, number_query_usecase=None):
        self._client = client
        self._number_query_usecase = number_query_usecase or BuildContactNumberQueryUseCase()

    def execute(
        self,
        org_id,
        name=None,
        number=None,
        uuids=(),
        field_filters=None,
        contact_fields=(),
        page_number=DEFAULT_PAGE_NUMBER,
        page_size=DEFAULT_PAGE_SIZE,
        base_url="",
    ):
        if page_size < 1:
            raise ValueError("page_size must be at least 1")
        if page_number < 1:
            raise ValueError("page_number must be at least 1")

        field_queries = self._build_field_queries(field_filters or {}, contact_fields)
        if field_queries is None:
            return self._page([], 0, page_number, page_size, base_url)

        restrictions = [Q("terms", uuid=list(uuids))] if uuids else []
        restrictions.extend(field_queries)

        must = self._build_filters(org_id, name, number)
        qs = Q("bool", must=must, filter=restrictions) if restrictions else Q("bool", must=must)

        client = self._client or self._create_client()
        from_index = (page_number - 1) * page_size
        search = Search(using=client, index=CONTACTS_INDEX).query(qs)
        if not (name or number):
            # without a text search every hit scores the same, so only an explicit order keeps pages stable; id is
            # mapped dynamically by the indexer, so an index without documents has no mapping for it yet
            search = search.sort({"id": {"order": "desc", "unmapped_type": "long"}})
        search = search[from_index : from_index + page_size]
        try:
            response = search.execute()
        except (TransportError, SerializationError) as e:
            raise ContactSearchUnavailable(type(e).__name__) from e

        if response.timed_out or response._shards.failed:
            raise ContactSearchUnavailable(INCOMPLETE_RESPONSE)

        results = [project_contact_fields(hit.to_dict(), contact_fields) for hit in response]
        total_results = response.hits.total.value
        if restrictions:
            # Only complete page slots fit in the validated window; links must never advertise an invalid slot.
            max_page_end = (ES_MAX_RESULT_WINDOW // page_size) * page_size
            total_results = min(total_results, max_page_end)
        return self._page(results, total_results, page_number, page_size, base_url)

    def _page(self, results, total_results, page_number, page_size, base_url):
        total_pages = ceil(total_results / page_size)
        links = get_pagination_links(base_url, page_number, total_pages, page_size)
        return {
            "results": results,
            "next": links.get("next"),
            "pagination": {
                "page_number": page_number,
                "page_size": page_size,
                "total_pages": total_pages,
                "links": links,
            },
        }

    def _build_field_queries(self, field_filters, contact_fields):
        """
        One nested query per requested key, pairing the field UUID and the value inside the same indexed entry. Returns
        None when a key is not an active user field of the org: such a field has no values, so nothing can match, and
        callers like the opt-out check ask for keys that a project may never have created.
        """
        fields_by_key = {field.key: field for field in contact_fields}
        queries = []
        for key, value in field_filters.items():
            field = fields_by_key.get(key)
            if field is None:
                return None

            # the index normalizes fields.text with lowercase and trim; doing the same here keeps the term query
            # independent of how a given Elasticsearch version applies normalizers to term-level queries
            queries.append(
                Q(
                    "nested",
                    path=FIELDS_PATH,
                    query=Q(
                        "bool",
                        must=[
                            Q("term", **{FIELDS_FIELD: str(field.uuid)}),
                            Q("term", **{FIELDS_TEXT: value.strip().lower()}),
                        ],
                    ),
                )
            )
        return queries

    def _build_filters(self, org_id, name, number):
        filters = [Q("match", org_id=org_id)]
        if name:
            filters.append(Q("match_phrase", name=name))
            filters.append(Q("exists", field="name"))
        if number:
            number_query = self._number_query_usecase.execute(number)
            if number_query is not None:
                filters.append(number_query)
        return filters

    def _create_client(self):
        base_url = settings.ELASTICSEARCH_URL
        timeout = int(settings.ELASTICSEARCH_TIMEOUT_REQUEST)
        return Elasticsearch(
            base_url,
            timeout=timeout,
            connection_class=ContactSearchConnection,
            serializer=ContactSearchJSONSerializer(),
        )
