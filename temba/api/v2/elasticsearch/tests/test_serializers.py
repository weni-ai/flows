import json
import uuid
from urllib.parse import urlencode

from django.http import QueryDict

from temba.api.v2.elasticsearch.serializers import (
    ES_MAX_RESULT_WINDOW,
    MAX_FIELDS_FILTER_KEYS,
    MAX_FILTERED_PAGE_SIZE,
    MAX_UUID_FILTER,
    ContactsElasticQuerySerializer,
)
from temba.tests import TembaTest


def query(*pairs):
    return QueryDict(urlencode(pairs))


def uuids(count):
    return [str(uuid.UUID(int=index + 1)) for index in range(count)]


class ContactsElasticQuerySerializerTest(TembaTest):
    def validate(self, *pairs):
        serializer = ContactsElasticQuerySerializer(data=query(*pairs))
        valid = serializer.is_valid()
        return valid, serializer

    def assertValid(self, *pairs):
        valid, serializer = self.validate(*pairs)
        self.assertTrue(valid, serializer.errors)
        return serializer.validated_data

    def assertInvalid(self, message, *pairs):
        valid, serializer = self.validate(*pairs)
        self.assertFalse(valid)
        self.assertEqual(message, serializer.error_message)

    def test_defaults_without_filters(self):
        self.assertEqual(
            {
                "name": None,
                "number": "",
                "uuids": [],
                "field_filters": {},
                "page_number": 1,
                "page_size": 10,
            },
            self.assertValid(),
        )

    def test_name_and_number_are_passed_through_unchanged(self):
        data = self.assertValid(("name", "  Ana "), ("number", " +55 84 "))

        self.assertEqual("  Ana ", data["name"])
        self.assertEqual(" +55 84 ", data["number"])

    def test_uuids_are_canonical_lower_case_and_deduplicated_in_first_seen_order(self):
        first, second = str(uuid.uuid4()), str(uuid.uuid4())

        data = self.assertValid(
            ("uuid", second.upper()), ("uuid", first), ("uuid", second), ("uuid", first.replace("-", ""))
        )

        self.assertEqual([second, first], data["uuids"])
        self.assertEqual(2, data["page_size"])

    def test_invalid_or_blank_uuid_is_rejected(self):
        message = "uuid must be a valid UUID"
        self.assertInvalid(message, ("uuid", "not-a-uuid"))
        self.assertInvalid(message, ("uuid", ""))
        self.assertInvalid(message, ("uuid", "  "))
        self.assertInvalid(message, ("uuid", str(uuid.uuid4())), ("uuid", "x"))

    def test_uuid_limit_counts_distinct_values(self):
        message = f"uuid accepts at most {MAX_UUID_FILTER} distinct values"

        data = self.assertValid(*[("uuid", value) for value in uuids(MAX_UUID_FILTER)])
        self.assertEqual(MAX_UUID_FILTER, len(data["uuids"]))
        self.assertEqual(MAX_UUID_FILTER, data["page_size"])

        repeated = uuids(MAX_UUID_FILTER) + uuids(1)
        self.assertEqual(MAX_UUID_FILTER, len(self.assertValid(*[("uuid", value) for value in repeated])["uuids"]))

        self.assertInvalid(message, *[("uuid", value) for value in uuids(MAX_UUID_FILTER + 1)])

    def test_fields_object_is_kept_literally(self):
        data = self.assertValid(("fields", json.dumps({"marketing_opt_in": " FALSE ", "City": "Natal"})))

        self.assertEqual({"marketing_opt_in": " FALSE ", "City": "Natal"}, data["field_filters"])
        self.assertEqual(10, data["page_size"])

    def test_fields_must_be_one_json_object(self):
        message = "fields must be a JSON object"
        self.assertInvalid(message, ("fields", ""))
        self.assertInvalid(message, ("fields", "{"))
        self.assertInvalid(message, ("fields", "marketing_opt_in=false"))
        self.assertInvalid(message, ("fields", json.dumps(["marketing_opt_in", "false"])))
        self.assertInvalid(message, ("fields", json.dumps("false")))
        self.assertInvalid(message, ("fields", json.dumps({"a": "b"})), ("fields", json.dumps({"c": "d"})))

    def test_fields_key_count_is_bounded(self):
        message = f"fields must have between 1 and {MAX_FIELDS_FILTER_KEYS} keys"
        self.assertInvalid(message, ("fields", "{}"))

        at_limit = {f"key_{index}": "value" for index in range(MAX_FIELDS_FILTER_KEYS)}
        self.assertEqual(at_limit, self.assertValid(("fields", json.dumps(at_limit)))["field_filters"])

        over_limit = {f"key_{index}": "value" for index in range(MAX_FIELDS_FILTER_KEYS + 1)}
        self.assertInvalid(message, ("fields", json.dumps(over_limit)))

    def test_fields_values_must_be_nonblank_strings(self):
        message = "fields values must be non-empty strings"
        for value in (0, 1.5, False, True, None, "", "   ", ["false"], {"value": "false"}):
            with self.subTest(value=value):
                self.assertInvalid(message, ("fields", json.dumps({"marketing_opt_in": value})))

    def test_pagination_must_be_positive_integers(self):
        message = "Invalid pagination parameters"
        for pairs in (
            [("page_number", "abc")],
            [("page_size", "")],
            [("page_number", "0")],
            [("page_size", "-1")],
            [("page_size", "1.5")],
        ):
            for filters in ([("name", "Ana")], [("uuid", str(uuid.uuid4()))], [("fields", '{"a": "b"}')]):
                with self.subTest(pairs=pairs, filters=filters):
                    self.assertInvalid(message, *filters, *pairs)

    def test_explicit_page_size_wins_over_uuid_count(self):
        data = self.assertValid(("uuid", str(uuid.uuid4())), ("page_size", "5"), ("page_number", "2"))

        self.assertEqual(5, data["page_size"])
        self.assertEqual(2, data["page_number"])

    def test_filtered_page_size_and_result_window_are_bounded(self):
        size_message = f"page_size must be at most {MAX_FILTERED_PAGE_SIZE} when filtering by uuid or fields"
        window_message = (
            f"page_number * page_size must be at most {ES_MAX_RESULT_WINDOW} when filtering by uuid or fields"
        )
        last_page = ES_MAX_RESULT_WINDOW // MAX_FILTERED_PAGE_SIZE

        for filters in ([("uuid", str(uuid.uuid4()))], [("fields", '{"a": "b"}')]):
            with self.subTest(filters=filters):
                self.assertValid(*filters, ("page_size", str(MAX_FILTERED_PAGE_SIZE)))
                self.assertInvalid(size_message, *filters, ("page_size", str(MAX_FILTERED_PAGE_SIZE + 1)))
                self.assertValid(*filters, ("page_size", str(MAX_FILTERED_PAGE_SIZE)), ("page_number", str(last_page)))
                self.assertInvalid(
                    window_message,
                    *filters,
                    ("page_size", str(MAX_FILTERED_PAGE_SIZE)),
                    ("page_number", str(last_page + 1)),
                )

    def test_unfiltered_search_keeps_unbounded_pagination(self):
        data = self.assertValid(("name", "Ana"), ("page_size", "5000"), ("page_number", "100"))

        self.assertEqual(5000, data["page_size"])
        self.assertEqual(100, data["page_number"])
