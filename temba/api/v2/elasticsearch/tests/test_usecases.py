from decimal import Decimal
from unittest.mock import ANY, Mock, patch
from urllib.parse import parse_qsl, urlparse

from django.test import override_settings

from temba.api.v2.elasticsearch.usecases import (
    URNS_PATH,
    URNS_SCHEME,
    BuildContactNumberQueryUseCase,
    ContactSearchConnection,
    ContactSearchJSONSerializer,
    SearchContactsElasticUseCase,
    _append_query_params,
    get_pagination_links,
    project_contact_fields,
)
from temba.contacts.models import ContactField
from temba.tests import TembaTest


def mock_search_response(mock_search_cls, hits=(), total=0):
    mock_response = Mock()
    mock_response.__iter__ = Mock(return_value=iter(hits))
    mock_response.hits.total.value = total
    mock_response.timed_out = False
    mock_response._shards.failed = 0

    mock_search = mock_search_cls.return_value
    mock_search.query.return_value = mock_search
    mock_search.sort.return_value = mock_search
    mock_search.__getitem__.return_value = mock_search
    mock_search.execute.return_value = mock_response
    return mock_search


class GetPaginationLinksTest(TembaTest):
    def test_first_page_with_more_pages(self):
        links = get_pagination_links("https://test/contacts", 1, 3, 10)
        self.assertEqual(links, {"next": "https://test/contacts?page_number=2&page_size=10"})

    def test_middle_page(self):
        links = get_pagination_links("https://test/contacts", 2, 3, 10)
        self.assertEqual(
            links,
            {
                "next": "https://test/contacts?page_number=3&page_size=10",
                "previous": "https://test/contacts?page_number=1&page_size=10",
            },
        )

    def test_last_page_has_no_next(self):
        links = get_pagination_links("https://test/contacts", 3, 3, 10)
        self.assertEqual(links, {"previous": "https://test/contacts?page_number=2&page_size=10"})

    def test_single_page_has_no_links(self):
        self.assertEqual(get_pagination_links("https://test/contacts", 1, 1, 10), {})

    def test_preserves_existing_query_params(self):
        links = get_pagination_links("https://test/contacts?project_uuid=abc", 1, 3, 10)
        self.assertEqual(links["next"], "https://test/contacts?project_uuid=abc&page_number=2&page_size=10")


class AppendQueryParamsTest(TembaTest):
    def test_keeps_repeated_blank_and_json_parameters_in_order(self):
        url = _append_query_params(
            "https://test/contacts?project_uuid=p&uuid=a&name=&uuid=b&fields=%7B%22k%22%3A%22v%22%7D",
            page_number=2,
            page_size=1,
        )

        parsed = urlparse(url)
        self.assertEqual("https://test/contacts", url.split("?")[0])
        self.assertEqual(
            [
                ("project_uuid", "p"),
                ("uuid", "a"),
                ("name", ""),
                ("uuid", "b"),
                ("fields", '{"k":"v"}'),
                ("page_number", "2"),
                ("page_size", "1"),
            ],
            parse_qsl(parsed.query, keep_blank_values=True),
        )

    def test_replaces_page_parameters_in_place(self):
        self.assertEqual(
            "https://test/contacts?page_number=3&project_uuid=abc&page_size=10",
            _append_query_params(
                "https://test/contacts?page_number=2&project_uuid=abc&page_size=5", page_number=3, page_size=10
            ),
        )

    def test_collapses_repeated_page_parameters(self):
        self.assertEqual(
            "https://test/contacts?page_number=4&uuid=a&page_size=10",
            _append_query_params(
                "https://test/contacts?page_number=1&uuid=a&page_number=9", page_number=4, page_size=10
            ),
        )

    def test_links_preserve_every_uuid(self):
        links = get_pagination_links("https://test/contacts?uuid=a&uuid=b&page_size=1", 2, 3, 1)

        self.assertEqual("https://test/contacts?uuid=a&uuid=b&page_size=1&page_number=3", links["next"])
        self.assertEqual("https://test/contacts?uuid=a&uuid=b&page_size=1&page_number=1", links["previous"])


class BuildContactNumberQueryUseCaseTest(TembaTest):
    def setUp(self):
        super().setUp()
        self.usecase = BuildContactNumberQueryUseCase()

    def _nested_bool(self, query):
        return query.to_dict()["nested"]["query"]["bool"]

    def test_literal_only_matches_any_scheme(self):
        query = self.usecase.execute("558481204567")
        bool_query = self._nested_bool(query)

        self.assertEqual(len(bool_query["should"]), 1)
        self.assertEqual(bool_query["should"][0], {"match_phrase": {URNS_PATH: "558481204567"}})
        self.assertEqual(bool_query["must"], [{"exists": {"field": URNS_PATH}}])

    def test_literal_and_whatsapp_variant(self):
        query = self.usecase.execute("5584981204567")
        bool_query = self._nested_bool(query)

        self.assertEqual(len(bool_query["should"]), 2)
        self.assertEqual(bool_query["should"][0], {"match_phrase": {URNS_PATH: "5584981204567"}})
        self.assertEqual(
            bool_query["should"][1],
            {
                "bool": {
                    "must": [
                        {"match_phrase": {URNS_PATH: "558481204567"}},
                        {"term": {URNS_SCHEME: "whatsapp"}},
                    ]
                }
            },
        )

    def test_short_number_still_builds_literal_query(self):
        query = self.usecase.execute("123")
        bool_query = self._nested_bool(query)

        self.assertEqual(len(bool_query["should"]), 1)
        self.assertEqual(bool_query["should"][0], {"match_phrase": {URNS_PATH: "123"}})

    def test_empty_number_returns_none(self):
        self.assertIsNone(self.usecase.execute(""))
        self.assertIsNone(self.usecase.execute("abc"))

    def test_whatsapp_variant_only_path(self):
        # fragment with 9 prefix generates literal + variant
        query = self.usecase.execute("99676")
        bool_query = self._nested_bool(query)

        self.assertEqual(len(bool_query["should"]), 2)
        self.assertEqual(bool_query["should"][0], {"match_phrase": {URNS_PATH: "99676"}})
        self.assertEqual(
            bool_query["should"][1]["bool"]["must"][0],
            {"match_phrase": {URNS_PATH: "9676"}},
        )


class ProjectContactFieldsTest(TembaTest):
    def setUp(self):
        super().setUp()
        self.opt_in = self.create_field("marketing_opt_in", "Marketing Opt In")
        self.score = self.create_field("score", "Score", value_type=ContactField.TYPE_NUMBER)
        self.city = self.create_field("city", "City")
        self.definitions = [self.opt_in, self.score, self.city]

    def test_indexes_values_by_field_uuid_and_keys_them_by_field_key(self):
        source = {
            "uuid": "c1",
            "name": "Ana",
            "urns": [{"scheme": "tel", "path": "+250788000001"}],
            "fields": [
                {"field": str(self.opt_in.uuid), "text": "FALSE"},
                {"field": str(self.score.uuid), "text": "12.50", "number": 12.5},
                {"field": "00000000-0000-4000-8000-000000000000", "text": "unknown"},
                {"field": str(self.city.uuid), "text": "Kigali", "state_keyword": "kigali"},
            ],
        }

        projected = project_contact_fields(source, self.definitions)

        self.assertEqual({"marketing_opt_in": "FALSE", "score": "12.5", "city": "Kigali"}, projected["fields"])
        self.assertEqual("Ana", projected["name"])
        self.assertEqual("c1", projected["uuid"])
        self.assertEqual([{"scheme": "tel", "path": "+250788000001"}], projected["urns"])

    def test_number_matches_contacts_json_formatting(self):
        source = {"fields": [{"field": str(self.score.uuid), "text": "0.1", "number": Decimal("0.1")}]}

        self.assertEqual("0.1", project_contact_fields(source, [self.score])["fields"]["score"])

    def test_missing_values_are_null(self):
        self.assertEqual(
            {"marketing_opt_in": None, "score": None, "city": None},
            project_contact_fields({"fields": []}, self.definitions)["fields"],
        )
        self.assertEqual(
            {"marketing_opt_in": None, "score": None, "city": None},
            project_contact_fields({}, self.definitions)["fields"],
        )
        self.assertEqual(
            {"marketing_opt_in": None, "score": None, "city": None},
            project_contact_fields({"fields": None}, self.definitions)["fields"],
        )

    def test_inactive_and_system_definitions_are_never_emitted(self):
        retired = self.create_field("retired", "Retired")
        retired.is_active = False
        retired.save(update_fields=("is_active",))
        name_field = ContactField.system_fields.get(org=self.org, key="name")
        source = {
            "fields": [
                {"field": str(retired.uuid), "text": "yes"},
                {"field": str(name_field.uuid), "text": "Ana"},
                {"field": str(self.opt_in.uuid), "text": "false"},
            ]
        }

        definitions = list(ContactField.user_fields.active_for_org(self.org))
        projected = project_contact_fields(source, definitions)

        self.assertEqual({"marketing_opt_in": "false", "score": None, "city": None}, projected["fields"])

    def test_zero_definitions_yield_an_empty_object(self):
        source = {"fields": [{"field": str(self.opt_in.uuid), "text": "false"}], "name": "Ana"}

        self.assertEqual({"fields": {}, "name": "Ana"}, project_contact_fields(source, []))


class SearchContactsElasticUseCaseTest(TembaTest):
    def setUp(self):
        super().setUp()
        self.client = Mock()
        self.usecase = SearchContactsElasticUseCase(client=self.client)

    @patch("temba.api.v2.elasticsearch.usecases.Search")
    def test_execute_returns_paginated_results(self, mock_search_cls):
        mock_hit = Mock()
        mock_hit.to_dict.return_value = {"name": "John", "uuid": "abc"}
        mock_search_response(mock_search_cls, hits=[mock_hit], total=25)

        result = self.usecase.execute(
            org_id=1,
            name="John",
            page_number=2,
            page_size=10,
            base_url="https://test/contacts?page=1",
        )

        self.assertEqual(result["results"], [{"name": "John", "uuid": "abc", "fields": {}}])
        self.assertEqual(result["pagination"]["page_number"], 2)
        self.assertEqual(result["pagination"]["page_size"], 10)
        self.assertEqual(result["pagination"]["total_pages"], 3)
        self.assertIn("next", result["pagination"]["links"])
        self.assertIn("previous", result["pagination"]["links"])
        mock_search_cls.assert_called_once_with(using=self.client, index="contacts")

    def test_execute_rejects_invalid_pagination(self):
        with self.assertRaises(ValueError):
            self.usecase.execute(org_id=1, page_size=0)
        with self.assertRaises(ValueError):
            self.usecase.execute(org_id=1, page_number=0)

    @patch("temba.api.v2.elasticsearch.usecases.Search")
    def test_execute_first_page_has_no_previous_link(self, mock_search_cls):
        mock_search_response(mock_search_cls, total=5)

        result = self.usecase.execute(org_id=1, name="John", page_number=1, page_size=10)

        self.assertEqual(result["pagination"]["total_pages"], 1)
        self.assertNotIn("previous", result["pagination"]["links"])
        self.assertNotIn("next", result["pagination"]["links"])

    @patch("temba.api.v2.elasticsearch.usecases.Search")
    def test_execute_last_page_has_no_next_link(self, mock_search_cls):
        mock_search_response(mock_search_cls, total=25)

        result = self.usecase.execute(org_id=1, name="John", page_number=3, page_size=10)

        self.assertEqual(result["pagination"]["total_pages"], 3)
        self.assertIn("previous", result["pagination"]["links"])
        self.assertNotIn("next", result["pagination"]["links"])

    @patch("temba.api.v2.elasticsearch.usecases.Search")
    def test_execute_number_only(self, mock_search_cls):
        mock_search = mock_search_response(mock_search_cls, total=0)

        result = self.usecase.execute(org_id=7, number="84981204567")

        self.assertEqual(result["results"], [])
        self.assertEqual(result["pagination"]["total_pages"], 0)
        mock_search.query.assert_called_once()

    @override_settings(ELASTICSEARCH_URL="https://es.test:9200", ELASTICSEARCH_TIMEOUT_REQUEST=15)
    @patch("temba.api.v2.elasticsearch.usecases.Elasticsearch")
    @patch("temba.api.v2.elasticsearch.usecases.Search")
    def test_create_client_when_not_injected(self, mock_search_cls, mock_elasticsearch_cls):
        mock_search_response(mock_search_cls, total=0)

        usecase = SearchContactsElasticUseCase()
        usecase.execute(org_id=1, name="John")

        mock_elasticsearch_cls.assert_called_once_with(
            "https://es.test:9200", timeout=15, connection_class=ContactSearchConnection, serializer=ANY
        )
        self.assertIsInstance(mock_elasticsearch_cls.call_args.kwargs["serializer"], ContactSearchJSONSerializer)

    def test_build_filters_org_id_only(self):
        filters = self.usecase._build_filters(org_id=42, name=None, number=None)

        self.assertEqual(len(filters), 1)
        self.assertEqual(filters[0].to_dict(), {"match": {"org_id": 42}})

    def test_build_filters_name_only(self):
        filters = self.usecase._build_filters(org_id=42, name="Ana", number=None)

        self.assertEqual(len(filters), 3)
        self.assertEqual(filters[1].to_dict(), {"match_phrase": {"name": "Ana"}})
        self.assertEqual(filters[2].to_dict(), {"exists": {"field": "name"}})

    def test_build_filters_skips_invalid_number_query(self):
        number_usecase = Mock()
        number_usecase.execute.return_value = None
        usecase = SearchContactsElasticUseCase(client=self.client, number_query_usecase=number_usecase)

        filters = usecase._build_filters(org_id=42, name=None, number="abc")

        self.assertEqual(len(filters), 1)
        number_usecase.execute.assert_called_once_with("abc")

    def test_default_number_query_usecase(self):
        usecase = SearchContactsElasticUseCase(client=self.client)

        self.assertIsInstance(usecase._number_query_usecase, BuildContactNumberQueryUseCase)

    def test_build_filters_includes_name_and_number(self):
        number_usecase = Mock()
        number_usecase.execute.return_value = {"nested": "query"}
        usecase = SearchContactsElasticUseCase(client=self.client, number_query_usecase=number_usecase)

        filters = usecase._build_filters(org_id=42, name="Ana", number="84981204567")

        self.assertEqual(len(filters), 4)
        self.assertEqual(filters[0].to_dict(), {"match": {"org_id": 42}})
        self.assertEqual(filters[1].to_dict(), {"match_phrase": {"name": "Ana"}})
        self.assertEqual(filters[2].to_dict(), {"exists": {"field": "name"}})
        number_usecase.execute.assert_called_once_with("84981204567")

    @patch("temba.api.v2.elasticsearch.usecases.Search")
    def test_execute_projects_fields_of_every_hit(self, mock_search_cls):
        opt_in = self.create_field("marketing_opt_in", "Marketing Opt In")
        city = self.create_field("city", "City")
        hits = []
        for value in ("FALSE", None):
            hit = Mock()
            entries = [{"field": str(opt_in.uuid), "text": value}] if value else []
            hit.to_dict.return_value = {"uuid": f"c-{value}", "fields": entries}
            hits.append(hit)
        mock_search_response(mock_search_cls, hits=hits, total=2)

        result = self.usecase.execute(org_id=1, name="Ana", contact_fields=[opt_in, city])

        self.assertEqual(
            [
                {"uuid": "c-FALSE", "fields": {"marketing_opt_in": "FALSE", "city": None}},
                {"uuid": "c-None", "fields": {"marketing_opt_in": None, "city": None}},
            ],
            result["results"],
        )


class SearchContactsElasticFilterQueryTest(TembaTest):
    def setUp(self):
        super().setUp()
        self.client = Mock()
        self.usecase = SearchContactsElasticUseCase(client=self.client)
        self.opt_in = self.create_field("marketing_opt_in", "Marketing Opt In")
        self.city = self.create_field("city", "City")
        self.definitions = [self.opt_in, self.city]

    def nested_field(self, field, value):
        return {
            "nested": {
                "path": "fields",
                "query": {
                    "bool": {"must": [{"term": {"fields.field": str(field.uuid)}}, {"term": {"fields.text": value}}]}
                },
            }
        }

    def executed_query(self, mock_search):
        return mock_search.query.call_args[0][0].to_dict()

    @patch("temba.api.v2.elasticsearch.usecases.Search")
    def test_uuid_and_field_filters_are_non_scoring_clauses(self, mock_search_cls):
        mock_search = mock_search_response(mock_search_cls)

        self.usecase.execute(
            org_id=3,
            uuids=["a", "b"],
            field_filters={"marketing_opt_in": " FALSE ", "city": "Natal"},
            contact_fields=self.definitions,
        )

        self.assertEqual(
            {
                "bool": {
                    "must": [{"match": {"org_id": 3}}],
                    "filter": [
                        {"terms": {"uuid": ["a", "b"]}},
                        self.nested_field(self.opt_in, "false"),
                        self.nested_field(self.city, "natal"),
                    ],
                }
            },
            self.executed_query(mock_search),
        )

    @patch("temba.api.v2.elasticsearch.usecases.Search")
    def test_filter_only_search_sorts_by_id_descending(self, mock_search_cls):
        mock_search = mock_search_response(mock_search_cls)

        self.usecase.execute(org_id=3, uuids=["a"])

        mock_search.sort.assert_called_once_with({"id": {"order": "desc", "unmapped_type": "long"}})

    @patch("temba.api.v2.elasticsearch.usecases.Search")
    def test_text_search_keeps_relevance_and_adds_filters(self, mock_search_cls):
        for name, number in (("Ana", None), (None, "84981204567")):
            with self.subTest(name=name, number=number):
                mock_search = mock_search_response(mock_search_cls)
                mock_search.reset_mock()

                self.usecase.execute(
                    org_id=3,
                    name=name,
                    number=number,
                    uuids=["a"],
                    field_filters={"city": "Natal"},
                    contact_fields=self.definitions,
                )

                query = self.executed_query(mock_search)["bool"]
                self.assertEqual({"match": {"org_id": 3}}, query["must"][0])
                self.assertGreater(len(query["must"]), 1)
                self.assertEqual([{"terms": {"uuid": ["a"]}}, self.nested_field(self.city, "natal")], query["filter"])
                mock_search.sort.assert_not_called()

    @patch("temba.api.v2.elasticsearch.usecases.Search")
    def test_legacy_search_query_has_no_filter_clause(self, mock_search_cls):
        mock_search = mock_search_response(mock_search_cls)

        self.usecase.execute(org_id=3, name="Ana")

        self.assertEqual(
            {
                "bool": {
                    "must": [
                        {"match": {"org_id": 3}},
                        {"match_phrase": {"name": "Ana"}},
                        {"exists": {"field": "name"}},
                    ]
                }
            },
            self.executed_query(mock_search),
        )
        mock_search.sort.assert_not_called()

    @patch("temba.api.v2.elasticsearch.usecases.Elasticsearch")
    @patch("temba.api.v2.elasticsearch.usecases.Search")
    def test_unresolved_field_key_returns_an_empty_page_without_searching(self, mock_search_cls, mock_es_cls):
        usecase = SearchContactsElasticUseCase()

        for filters in ({"never_created": "x"}, {"city": "Natal", "never_created": "x"}):
            with self.subTest(filters=filters):
                result = usecase.execute(
                    org_id=3,
                    uuids=["a"],
                    field_filters=filters,
                    contact_fields=self.definitions,
                    page_size=5,
                    base_url="https://test/contacts?fields=x",
                )

                self.assertEqual(
                    {
                        "results": [],
                        "next": None,
                        "pagination": {"page_number": 1, "page_size": 5, "total_pages": 0, "links": {}},
                    },
                    result,
                )

        mock_es_cls.assert_not_called()
        mock_search_cls.assert_not_called()
