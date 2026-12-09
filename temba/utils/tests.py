import copy
import datetime
import io
import os
import random
from collections import OrderedDict
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from unittest.mock import MagicMock, PropertyMock, patch

import intercom.errors
import pytz
from django_redis import get_redis_connection
from openpyxl import load_workbook
from redis.exceptions import LockNotOwnedError
from smartmin.tests import SmartminTest

from django.conf import settings
from django.contrib.auth.models import AnonymousUser, User
from django.core import checks
from django.core.management import call_command
from django.db import connection, models
from django.forms import ValidationError
from django.template import Context, Template, engines
from django.template.loader import get_template
from django.template.utils import get_app_template_dirs
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation

from celery.app.task import Task

import temba.utils.analytics
from temba.api.v2.internals.contacts.services import ContactDownloadByStatusService
from temba.contacts.models import Contact, ContactImport, ExportContactsTask
from temba.flows.models import Flow, FlowRun
from temba.middleware import TimezoneMiddleware
from temba.msgs.models import ExportMessagesTask, Msg, SystemLabel
from temba.orgs.models import Org
from temba.projects.usecases.project_update import update_project_config
from temba.schedules.models import Schedule
from temba.tests import TembaTest, matchers
from temba.utils import json, sentry, uuid
from temba.utils.datalake.layer_validation import previous_local_day_window, validate_layers
from temba.utils.templatetags.temba import format_datetime

from . import chunk_list, countries, format_number, languages, percentage, redact, sizeof_fmt, str_to_bool
from .cache import get_cacheable_attr, get_cacheable_result, incrby_existing
from .celery import nonoverlapping_task
from .dates import datetime_to_str, datetime_to_timestamp, timestamp_to_datetime
from .email import is_valid_address, send_simple_email
from .export import TableExporter
from .fields import validate_external_url
from .http import http_headers
from .locks import LockNotAcquiredException, NonBlockingLock
from .models import IDSliceQuerySet, JSONAsTextField, patch_queryset_count
from .templatetags.temba import oxford, short_datetime
from .text import (
    clean_string,
    decode_base64,
    decode_stream,
    generate_token,
    random_string,
    slugify_with,
    truncate,
    unsnakify,
)
from .timezones import TimeZoneFormField, timezone_to_country_code


class InitTest(TembaTest):
    def test_decode_base64(self):
        self.assertEqual("This test\nhas a newline", decode_base64("This test\nhas a newline"))

        self.assertEqual(
            "Please vote NO on the confirmation of Gorsuch.",
            decode_base64("Please vote NO on the confirmation of Gorsuch."),
        )

        # length not multiple of 4
        self.assertEqual(
            "The aim of the game is to be the first player to score 500 points, achieved (usually over several rounds of play)",
            decode_base64(
                "The aim of the game is to be the first player to score 500 points, achieved (usually over several rounds of play)"
            ),
        )

        # end not match base64 characteres
        self.assertEqual(
            "The aim of the game is to be the first player to score 500 points, achieved (usually over several rounds of play) by a player discarding all of their cards!!???",
            decode_base64(
                "The aim of the game is to be the first player to score 500 points, achieved (usually over several rounds of play) by a player discarding all of their cards!!???"
            ),
        )

        self.assertEqual(
            "Bannon Explains The World ...\n\u201cThe Camp of the Saints",
            decode_base64("QmFubm9uIEV4cGxhaW5zIFRoZSBXb3JsZCAuLi4K4oCcVGhlIENhbXAgb2YgdGhlIFNhaW50c+KA\r"),
        )

        self.assertEqual(
            "the sweat, the tears and the sacrifice of working America",
            decode_base64("dGhlIHN3ZWF0LCB0aGUgdGVhcnMgYW5kIHRoZSBzYWNyaWZpY2Ugb2Ygd29ya2luZyBBbWVyaWNh\r"),
        )

        self.assertIn(
            "I find them to be friendly",
            decode_base64(
                "Tm93IGlzDQp0aGUgdGltZQ0KZm9yIGFsbCBnb29kDQpwZW9wbGUgdG8NCnJlc2lzdC4NCg0KSG93IGFib3V0IGhhaWt1cz8NCkkgZmluZCB0aGVtIHRvIGJlIGZyaWVuZGx5Lg0KcmVmcmlnZXJhdG9yDQoNCjAxMjM0NTY3ODkNCiFAIyQlXiYqKCkgW117fS09Xys7JzoiLC4vPD4/fFx+YA0KQUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVphYmNkZWZnaGlqa2xtbm9wcXJzdHV2d3h5eg=="
            ),
        )

        # not 50% ascii letters
        self.assertEqual(
            "8J+YgvCfmITwn5iA8J+YhvCfkY3wn5ii8J+Yn/CfmK3wn5it4pi677iP8J+YjPCfmInwn5iK8J+YivCfmIrwn5iK8J+YivCfmIrwn5iK8J+ko/CfpKPwn6Sj8J+ko/CfpKNvaw==",
            decode_base64(
                "8J+YgvCfmITwn5iA8J+YhvCfkY3wn5ii8J+Yn/CfmK3wn5it4pi677iP8J+YjPCfmInwn5iK8J+YivCfmIrwn5iK8J+YivCfmIrwn5iK8J+ko/CfpKPwn6Sj8J+ko/CfpKNvaw=="
            ),
        )

        with patch("temba.utils.text.Counter") as mock_decode:
            mock_decode.side_effect = Exception("blah")

            self.assertEqual(
                "Tm93IGlzDQp0aGUgdGltZQ0KZm9yIGFsbCBnb29kDQpwZW9wbGUgdG8NCnJlc2lzdC4NCg0KSG93IGFib3V0IGhhaWt1cz8NCkkgZmluZCB0aGVtIHRvIGJlIGZyaWVuZGx5Lg0KcmVmcmlnZXJhdG9yDQoNCjAxMjM0NTY3ODkNCiFAIyQlXiYqKCkgW117fS09Xys7JzoiLC4vPD4/fFx+YA0KQUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVphYmNkZWZnaGlqa2xtbm9wcXJzdHV2d3h5eg==",
                decode_base64(
                    "Tm93IGlzDQp0aGUgdGltZQ0KZm9yIGFsbCBnb29kDQpwZW9wbGUgdG8NCnJlc2lzdC4NCg0KSG93IGFib3V0IGhhaWt1cz8NCkkgZmluZCB0aGVtIHRvIGJlIGZyaWVuZGx5Lg0KcmVmcmlnZXJhdG9yDQoNCjAxMjM0NTY3ODkNCiFAIyQlXiYqKCkgW117fS09Xys7JzoiLC4vPD4/fFx+YA0KQUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVphYmNkZWZnaGlqa2xtbm9wcXJzdHV2d3h5eg=="
                ),
            )

    def test_sizeof_fmt(self):
        self.assertEqual("512.0 b", sizeof_fmt(512))
        self.assertEqual("1.0 Kb", sizeof_fmt(1024))
        self.assertEqual("1.0 Mb", sizeof_fmt(1024**2))
        self.assertEqual("1.0 Gb", sizeof_fmt(1024**3))
        self.assertEqual("1.0 Tb", sizeof_fmt(1024**4))
        self.assertEqual("1.0 Pb", sizeof_fmt(1024**5))
        self.assertEqual("1.0 Eb", sizeof_fmt(1024**6))
        self.assertEqual("1.0 Zb", sizeof_fmt(1024**7))

    def test_str_to_bool(self):
        self.assertFalse(str_to_bool(None))
        self.assertFalse(str_to_bool(""))
        self.assertFalse(str_to_bool("x"))
        self.assertTrue(str_to_bool("Y"))
        self.assertTrue(str_to_bool("Yes"))
        self.assertTrue(str_to_bool("TRUE"))
        self.assertTrue(str_to_bool("1"))

    def test_format_decimal(self):
        self.assertEqual("", format_number(None))
        self.assertEqual("0", format_number(Decimal("0.0")))
        self.assertEqual("10", format_number(Decimal("10")))
        self.assertEqual("100", format_number(Decimal("100.0")))
        self.assertEqual("123", format_number(Decimal("123")))
        self.assertEqual("123", format_number(Decimal("123.0")))
        self.assertEqual("123.34", format_number(Decimal("123.34")))
        self.assertEqual("123.34", format_number(Decimal("123.3400000")))
        self.assertEqual("-123", format_number(Decimal("-123.0")))
        self.assertEqual("-12300", format_number(Decimal("-123E+2")))
        self.assertEqual("-12350", format_number(Decimal("-123.5E+2")))
        self.assertEqual("-1.235", format_number(Decimal("-123.5E-2")))
        self.assertEqual(
            "-1000000000000001467812345696542157800075344236445874615",
            format_number(Decimal("-1000000000000001467812345696542157800075344236445874615")),
        )
        self.assertEqual("", format_number(Decimal("NaN")))

    def test_slugify_with(self):
        self.assertEqual("foo_bar", slugify_with("foo bar"))
        self.assertEqual("foo$bar", slugify_with("foo bar", "$"))

    def test_truncate(self):
        self.assertEqual("abc", truncate("abc", 5))
        self.assertEqual("abcde", truncate("abcde", 5))
        self.assertEqual("ab...", truncate("abcdef", 5))

    def test_unsnakify(self):
        self.assertEqual("", unsnakify(""))
        self.assertEqual("Org Name", unsnakify("org_name"))

    def test_random_string(self):
        rs = random_string(1000)
        self.assertEqual(1000, len(rs))
        self.assertFalse("1" in rs or "I" in rs or "0" in rs or "O" in rs)

    def test_decode_stream(self):
        self.assertEqual("", decode_stream(io.BytesIO(b"")).read())
        self.assertEqual("hello", decode_stream(io.BytesIO(b"hello")).read())
        self.assertEqual("hello👋", decode_stream(io.BytesIO(b"hello\xf0\x9f\x91\x8b")).read())  # UTF-8
        self.assertEqual("سلام", decode_stream(io.BytesIO(b"\xd8\xb3\xd9\x84\xd8\xa7\xd9\x85")).read())  # UTF-8
        self.assertEqual("hello", decode_stream(io.BytesIO(b"\xff\xfeh\x00e\x00l\x00l\x00o\x00")).read())  # UTF-16
        self.assertEqual("hèllo", decode_stream(io.BytesIO(b"h\xe8llo")).read())  # ISO8859-1

    def test_percentage(self):
        self.assertEqual(0, percentage(0, 100))
        self.assertEqual(0, percentage(0, 0))
        self.assertEqual(0, percentage(100, 0))
        self.assertEqual(75, percentage(75, 100))
        self.assertEqual(76, percentage(759, 1000))

    def test_remove_control_charaters(self):
        self.assertIsNone(clean_string(None))
        self.assertEqual(clean_string("ngert\x07in."), "ngertin.")
        self.assertEqual(clean_string("Norbért"), "Norbért")

    def test_replace_non_characters(self):
        self.assertEqual(clean_string("Bangsa\ufddfBangsa"), "Bangsa\ufffdBangsa")

    def test_http_headers(self):
        headers = http_headers(extra={"Foo": "Bar"})
        headers["Token"] = "123456"

        self.assertEqual(headers, {"User-agent": "RapidPro", "Foo": "Bar", "Token": "123456"})
        self.assertEqual(http_headers(), {"User-agent": "RapidPro"})  # check changes don't leak

    def test_generate_token(self):
        self.assertEqual(len(generate_token()), 8)


class DatesTest(TembaTest):
    def test_datetime_to_timestamp(self):
        d1 = datetime.datetime(2014, 1, 2, 3, 4, 5, microsecond=123_456, tzinfo=pytz.utc)
        self.assertEqual(datetime_to_timestamp(d1), 1_388_631_845_123_456)  # from http://unixtimestamp.50x.eu
        self.assertEqual(timestamp_to_datetime(1_388_631_845_123_456), d1)

        tz = pytz.timezone("Africa/Kigali")
        d2 = tz.localize(datetime.datetime(2014, 1, 2, 3, 4, 5, microsecond=123_456))
        self.assertEqual(datetime_to_timestamp(d2), 1_388_624_645_123_456)
        self.assertEqual(timestamp_to_datetime(1_388_624_645_123_456), d2.astimezone(pytz.utc))

    def test_datetime_to_str(self):
        tz = pytz.timezone("Africa/Kigali")
        d2 = tz.localize(datetime.datetime(2014, 1, 2, 3, 4, 5, 6))

        self.assertIsNone(datetime_to_str(None, "%Y-%m-%d %H:%M", tz=tz))
        self.assertEqual(datetime_to_str(d2, "%Y-%m-%d %H:%M", tz=tz), "2014-01-02 03:04")
        self.assertEqual(datetime_to_str(d2, "%Y/%m/%d %H:%M", tz=pytz.UTC), "2014/01/02 01:04")


class CountriesTest(TembaTest):
    def test_from_tel(self):
        self.assertIsNone(countries.from_tel(""))
        self.assertIsNone(countries.from_tel("123"))
        self.assertEqual("EC", countries.from_tel("+593979123456"))
        self.assertEqual("US", countries.from_tel("+1 213 621 0002"))


class TimezonesTest(TembaTest):
    def test_field(self):
        field = TimeZoneFormField(help_text="Test field")

        self.assertEqual(field.choices[0], ("Pacific/Midway", "(GMT-1100) Pacific/Midway"))
        self.assertEqual(field.coerce("Africa/Kigali"), pytz.timezone("Africa/Kigali"))

    def test_timezone_country_code(self):
        self.assertEqual("RW", timezone_to_country_code(pytz.timezone("Africa/Kigali")))
        self.assertEqual("US", timezone_to_country_code(pytz.timezone("America/Chicago")))
        self.assertEqual("US", timezone_to_country_code(pytz.timezone("US/Pacific")))

        # GMT and UTC give empty
        self.assertEqual("", timezone_to_country_code(pytz.timezone("GMT")))
        self.assertEqual("", timezone_to_country_code(pytz.timezone("UTC")))


class TimezoneParityTest(TembaTest):
    """
    Pins the current timezone behaviour of every runtime conversion that uses a non-UTC timezone. Expected values are
    literals captured from the current code and must never be recalculated here.
    """

    ZONES = ("UTC", "Africa/Kigali", "America/New_York", "Europe/Dublin", "America/Sao_Paulo")

    ZONE_DATES = {
        "UTC": ("2026-03-08", "2026-11-01"),
        "Africa/Kigali": ("2026-03-08", "2026-11-01"),
        "America/New_York": ("2026-03-08", "2026-11-01"),
        "Europe/Dublin": ("2026-03-29", "2026-10-25"),
        "America/Sao_Paulo": ("2018-11-04", "2026-11-04"),
    }

    REFERENCE_INSTANTS = {
        ("UTC", "2026-03-08"): datetime.datetime(2026, 3, 8, 3, 0, tzinfo=datetime.timezone.utc),
        ("UTC", "2026-11-01"): datetime.datetime(2026, 11, 1, 3, 0, tzinfo=datetime.timezone.utc),
        ("Africa/Kigali", "2026-03-08"): datetime.datetime(2026, 3, 8, 3, 0, tzinfo=datetime.timezone.utc),
        ("Africa/Kigali", "2026-11-01"): datetime.datetime(2026, 11, 1, 3, 0, tzinfo=datetime.timezone.utc),
        ("America/New_York", "2026-03-08"): datetime.datetime(2026, 3, 8, 7, 0, tzinfo=datetime.timezone.utc),
        ("America/New_York", "2026-11-01"): datetime.datetime(2026, 11, 1, 6, 0, tzinfo=datetime.timezone.utc),
        ("Europe/Dublin", "2026-03-29"): datetime.datetime(2026, 3, 29, 1, 0, tzinfo=datetime.timezone.utc),
        ("Europe/Dublin", "2026-10-25"): datetime.datetime(2026, 10, 25, 1, 0, tzinfo=datetime.timezone.utc),
        ("America/Sao_Paulo", "2018-11-04"): datetime.datetime(2018, 11, 4, 3, 0, tzinfo=datetime.timezone.utc),
        ("America/Sao_Paulo", "2026-11-04"): datetime.datetime(2026, 11, 4, 3, 0, tzinfo=datetime.timezone.utc),
    }

    # local times that don't exist or are ambiguous on the transition date
    SPECIAL_LOCAL_TIMES = {
        ("America/New_York", "2026-03-08"): (2, 30),
        ("America/New_York", "2026-11-01"): (1, 30),
        ("Europe/Dublin", "2026-03-29"): (1, 30),
        ("Europe/Dublin", "2026-10-25"): (1, 30),
        ("America/Sao_Paulo", "2018-11-04"): (0, 30),
    }
    REGULAR_LOCAL_TIME = (9, 0)

    PARITY_FORMAT = "%Y-%m-%d %H:%M:%S %z"
    DATE_FORMATS = (Org.DATE_FORMAT_DAY_FIRST, Org.DATE_FORMAT_MONTH_FIRST, Org.DATE_FORMAT_YEAR_FIRST)

    WEEKLY_REPEAT_DAYS = {
        "2026-03-08": "U",
        "2026-11-01": "U",
        "2026-03-29": "U",
        "2026-10-25": "U",
        "2018-11-04": "U",
        "2026-11-04": "W",
    }

    # the instant the local clock reads the case's local time on the start day, which is before the transition
    SCHEDULE_STARTS = {
        ("UTC", "2026-03-08", "D", "09:00"): datetime.datetime(2026, 3, 7, 9, 0, tzinfo=datetime.timezone.utc),
        ("UTC", "2026-03-08", "W", "09:00"): datetime.datetime(2026, 3, 1, 9, 0, tzinfo=datetime.timezone.utc),
        ("UTC", "2026-03-08", "M", "09:00"): datetime.datetime(2026, 2, 8, 9, 0, tzinfo=datetime.timezone.utc),
        ("UTC", "2026-11-01", "D", "09:00"): datetime.datetime(2026, 10, 31, 9, 0, tzinfo=datetime.timezone.utc),
        ("UTC", "2026-11-01", "W", "09:00"): datetime.datetime(2026, 10, 25, 9, 0, tzinfo=datetime.timezone.utc),
        ("UTC", "2026-11-01", "M", "09:00"): datetime.datetime(2026, 10, 1, 9, 0, tzinfo=datetime.timezone.utc),
        ("Africa/Kigali", "2026-03-08", "D", "09:00"): datetime.datetime(
            2026, 3, 7, 7, 0, tzinfo=datetime.timezone.utc
        ),
        ("Africa/Kigali", "2026-03-08", "W", "09:00"): datetime.datetime(
            2026, 3, 1, 7, 0, tzinfo=datetime.timezone.utc
        ),
        ("Africa/Kigali", "2026-03-08", "M", "09:00"): datetime.datetime(
            2026, 2, 8, 7, 0, tzinfo=datetime.timezone.utc
        ),
        ("Africa/Kigali", "2026-11-01", "D", "09:00"): datetime.datetime(
            2026, 10, 31, 7, 0, tzinfo=datetime.timezone.utc
        ),
        ("Africa/Kigali", "2026-11-01", "W", "09:00"): datetime.datetime(
            2026, 10, 25, 7, 0, tzinfo=datetime.timezone.utc
        ),
        ("Africa/Kigali", "2026-11-01", "M", "09:00"): datetime.datetime(
            2026, 10, 1, 7, 0, tzinfo=datetime.timezone.utc
        ),
        ("America/New_York", "2026-03-08", "D", "09:00"): datetime.datetime(
            2026, 3, 7, 14, 0, tzinfo=datetime.timezone.utc
        ),
        ("America/New_York", "2026-03-08", "W", "09:00"): datetime.datetime(
            2026, 3, 1, 14, 0, tzinfo=datetime.timezone.utc
        ),
        ("America/New_York", "2026-03-08", "M", "09:00"): datetime.datetime(
            2026, 2, 8, 14, 0, tzinfo=datetime.timezone.utc
        ),
        ("America/New_York", "2026-03-08", "D", "02:30"): datetime.datetime(
            2026, 3, 7, 7, 30, tzinfo=datetime.timezone.utc
        ),
        ("America/New_York", "2026-03-08", "W", "02:30"): datetime.datetime(
            2026, 3, 1, 7, 30, tzinfo=datetime.timezone.utc
        ),
        ("America/New_York", "2026-03-08", "M", "02:30"): datetime.datetime(
            2026, 2, 8, 7, 30, tzinfo=datetime.timezone.utc
        ),
        ("America/New_York", "2026-11-01", "D", "09:00"): datetime.datetime(
            2026, 10, 31, 13, 0, tzinfo=datetime.timezone.utc
        ),
        ("America/New_York", "2026-11-01", "W", "09:00"): datetime.datetime(
            2026, 10, 25, 13, 0, tzinfo=datetime.timezone.utc
        ),
        ("America/New_York", "2026-11-01", "M", "09:00"): datetime.datetime(
            2026, 10, 1, 13, 0, tzinfo=datetime.timezone.utc
        ),
        ("America/New_York", "2026-11-01", "D", "01:30"): datetime.datetime(
            2026, 10, 31, 5, 30, tzinfo=datetime.timezone.utc
        ),
        ("America/New_York", "2026-11-01", "W", "01:30"): datetime.datetime(
            2026, 10, 25, 5, 30, tzinfo=datetime.timezone.utc
        ),
        ("America/New_York", "2026-11-01", "M", "01:30"): datetime.datetime(
            2026, 10, 1, 5, 30, tzinfo=datetime.timezone.utc
        ),
        ("Europe/Dublin", "2026-03-29", "D", "09:00"): datetime.datetime(
            2026, 3, 28, 9, 0, tzinfo=datetime.timezone.utc
        ),
        ("Europe/Dublin", "2026-03-29", "W", "09:00"): datetime.datetime(
            2026, 3, 22, 9, 0, tzinfo=datetime.timezone.utc
        ),
        ("Europe/Dublin", "2026-03-29", "M", "09:00"): datetime.datetime(
            2026, 1, 29, 9, 0, tzinfo=datetime.timezone.utc
        ),
        ("Europe/Dublin", "2026-03-29", "D", "01:30"): datetime.datetime(
            2026, 3, 28, 1, 30, tzinfo=datetime.timezone.utc
        ),
        ("Europe/Dublin", "2026-03-29", "W", "01:30"): datetime.datetime(
            2026, 3, 22, 1, 30, tzinfo=datetime.timezone.utc
        ),
        ("Europe/Dublin", "2026-03-29", "M", "01:30"): datetime.datetime(
            2026, 1, 29, 1, 30, tzinfo=datetime.timezone.utc
        ),
        ("Europe/Dublin", "2026-10-25", "D", "09:00"): datetime.datetime(
            2026, 10, 24, 8, 0, tzinfo=datetime.timezone.utc
        ),
        ("Europe/Dublin", "2026-10-25", "W", "09:00"): datetime.datetime(
            2026, 10, 18, 8, 0, tzinfo=datetime.timezone.utc
        ),
        ("Europe/Dublin", "2026-10-25", "M", "09:00"): datetime.datetime(
            2026, 9, 25, 8, 0, tzinfo=datetime.timezone.utc
        ),
        ("Europe/Dublin", "2026-10-25", "D", "01:30"): datetime.datetime(
            2026, 10, 24, 0, 30, tzinfo=datetime.timezone.utc
        ),
        ("Europe/Dublin", "2026-10-25", "W", "01:30"): datetime.datetime(
            2026, 10, 18, 0, 30, tzinfo=datetime.timezone.utc
        ),
        ("Europe/Dublin", "2026-10-25", "M", "01:30"): datetime.datetime(
            2026, 9, 25, 0, 30, tzinfo=datetime.timezone.utc
        ),
        ("America/Sao_Paulo", "2018-11-04", "D", "09:00"): datetime.datetime(
            2018, 11, 3, 12, 0, tzinfo=datetime.timezone.utc
        ),
        ("America/Sao_Paulo", "2018-11-04", "W", "09:00"): datetime.datetime(
            2018, 10, 28, 12, 0, tzinfo=datetime.timezone.utc
        ),
        ("America/Sao_Paulo", "2018-11-04", "M", "09:00"): datetime.datetime(
            2018, 10, 4, 12, 0, tzinfo=datetime.timezone.utc
        ),
        ("America/Sao_Paulo", "2018-11-04", "D", "00:30"): datetime.datetime(
            2018, 11, 3, 3, 30, tzinfo=datetime.timezone.utc
        ),
        ("America/Sao_Paulo", "2018-11-04", "W", "00:30"): datetime.datetime(
            2018, 10, 28, 3, 30, tzinfo=datetime.timezone.utc
        ),
        ("America/Sao_Paulo", "2018-11-04", "M", "00:30"): datetime.datetime(
            2018, 10, 4, 3, 30, tzinfo=datetime.timezone.utc
        ),
        ("America/Sao_Paulo", "2026-11-04", "D", "09:00"): datetime.datetime(
            2026, 11, 3, 12, 0, tzinfo=datetime.timezone.utc
        ),
        ("America/Sao_Paulo", "2026-11-04", "W", "09:00"): datetime.datetime(
            2026, 10, 28, 12, 0, tzinfo=datetime.timezone.utc
        ),
        ("America/Sao_Paulo", "2026-11-04", "M", "09:00"): datetime.datetime(
            2026, 10, 4, 12, 0, tzinfo=datetime.timezone.utc
        ),
    }

    # for each date, one instant whose local hour is the validation hour and one whose local hour isn't
    LAYER_HOUR_INSTANTS = (
        ("UTC", datetime.datetime(2026, 3, 8, 2, 0, tzinfo=datetime.timezone.utc)),
        ("UTC", datetime.datetime(2026, 3, 8, 3, 0, tzinfo=datetime.timezone.utc)),
        ("Africa/Kigali", datetime.datetime(2026, 3, 8, 0, 0, tzinfo=datetime.timezone.utc)),
        ("Africa/Kigali", datetime.datetime(2026, 3, 8, 1, 0, tzinfo=datetime.timezone.utc)),
        ("America/New_York", datetime.datetime(2026, 3, 9, 6, 0, tzinfo=datetime.timezone.utc)),
        ("America/New_York", datetime.datetime(2026, 3, 8, 7, 30, tzinfo=datetime.timezone.utc)),
        ("America/New_York", datetime.datetime(2026, 11, 1, 7, 0, tzinfo=datetime.timezone.utc)),
        ("America/New_York", datetime.datetime(2026, 11, 1, 5, 30, tzinfo=datetime.timezone.utc)),
        ("Europe/Dublin", datetime.datetime(2026, 3, 29, 1, 0, tzinfo=datetime.timezone.utc)),
        ("Europe/Dublin", datetime.datetime(2026, 3, 29, 0, 30, tzinfo=datetime.timezone.utc)),
        ("Europe/Dublin", datetime.datetime(2026, 10, 25, 2, 0, tzinfo=datetime.timezone.utc)),
        ("Europe/Dublin", datetime.datetime(2026, 10, 25, 0, 30, tzinfo=datetime.timezone.utc)),
        ("America/Sao_Paulo", datetime.datetime(2018, 11, 4, 4, 0, tzinfo=datetime.timezone.utc)),
        ("America/Sao_Paulo", datetime.datetime(2018, 11, 4, 3, 30, tzinfo=datetime.timezone.utc)),
        ("America/Sao_Paulo", datetime.datetime(2026, 11, 4, 5, 0, tzinfo=datetime.timezone.utc)),
        ("America/Sao_Paulo", datetime.datetime(2026, 11, 4, 6, 0, tzinfo=datetime.timezone.utc)),
    )

    EXPECTED_SCHEDULES = {
        ("UTC", "2026-03-08", "D", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-03-08T09:00:00+00:00", "2026-03-08T09:00:00+00:00"),
                ("2026-03-09T09:00:00+00:00", "2026-03-09T09:00:00+00:00"),
                ("2026-03-10T09:00:00+00:00", "2026-03-10T09:00:00+00:00"),
            ],
        },
        ("UTC", "2026-03-08", "W", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": "U",
            "fires": [
                ("2026-03-08T09:00:00+00:00", "2026-03-08T09:00:00+00:00"),
                ("2026-03-15T09:00:00+00:00", "2026-03-15T09:00:00+00:00"),
                ("2026-03-22T09:00:00+00:00", "2026-03-22T09:00:00+00:00"),
            ],
        },
        ("UTC", "2026-03-08", "M", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": 8,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-03-08T09:00:00+00:00", "2026-03-08T09:00:00+00:00"),
                ("2026-04-08T09:00:00+00:00", "2026-04-08T09:00:00+00:00"),
                ("2026-05-08T09:00:00+00:00", "2026-05-08T09:00:00+00:00"),
            ],
        },
        ("UTC", "2026-11-01", "D", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-11-01T09:00:00+00:00", "2026-11-01T09:00:00+00:00"),
                ("2026-11-02T09:00:00+00:00", "2026-11-02T09:00:00+00:00"),
                ("2026-11-03T09:00:00+00:00", "2026-11-03T09:00:00+00:00"),
            ],
        },
        ("UTC", "2026-11-01", "W", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": "U",
            "fires": [
                ("2026-11-01T09:00:00+00:00", "2026-11-01T09:00:00+00:00"),
                ("2026-11-08T09:00:00+00:00", "2026-11-08T09:00:00+00:00"),
                ("2026-11-15T09:00:00+00:00", "2026-11-15T09:00:00+00:00"),
            ],
        },
        ("UTC", "2026-11-01", "M", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": 1,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-11-01T09:00:00+00:00", "2026-11-01T09:00:00+00:00"),
                ("2026-12-01T09:00:00+00:00", "2026-12-01T09:00:00+00:00"),
                ("2027-01-01T09:00:00+00:00", "2027-01-01T09:00:00+00:00"),
            ],
        },
        ("Africa/Kigali", "2026-03-08", "D", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-03-08T07:00:00+00:00", "2026-03-08T09:00:00+02:00"),
                ("2026-03-09T07:00:00+00:00", "2026-03-09T09:00:00+02:00"),
                ("2026-03-10T07:00:00+00:00", "2026-03-10T09:00:00+02:00"),
            ],
        },
        ("Africa/Kigali", "2026-03-08", "W", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": "U",
            "fires": [
                ("2026-03-08T07:00:00+00:00", "2026-03-08T09:00:00+02:00"),
                ("2026-03-15T07:00:00+00:00", "2026-03-15T09:00:00+02:00"),
                ("2026-03-22T07:00:00+00:00", "2026-03-22T09:00:00+02:00"),
            ],
        },
        ("Africa/Kigali", "2026-03-08", "M", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": 8,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-03-08T07:00:00+00:00", "2026-03-08T09:00:00+02:00"),
                ("2026-04-08T07:00:00+00:00", "2026-04-08T09:00:00+02:00"),
                ("2026-05-08T07:00:00+00:00", "2026-05-08T09:00:00+02:00"),
            ],
        },
        ("Africa/Kigali", "2026-11-01", "D", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-11-01T07:00:00+00:00", "2026-11-01T09:00:00+02:00"),
                ("2026-11-02T07:00:00+00:00", "2026-11-02T09:00:00+02:00"),
                ("2026-11-03T07:00:00+00:00", "2026-11-03T09:00:00+02:00"),
            ],
        },
        ("Africa/Kigali", "2026-11-01", "W", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": "U",
            "fires": [
                ("2026-11-01T07:00:00+00:00", "2026-11-01T09:00:00+02:00"),
                ("2026-11-08T07:00:00+00:00", "2026-11-08T09:00:00+02:00"),
                ("2026-11-15T07:00:00+00:00", "2026-11-15T09:00:00+02:00"),
            ],
        },
        ("Africa/Kigali", "2026-11-01", "M", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": 1,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-11-01T07:00:00+00:00", "2026-11-01T09:00:00+02:00"),
                ("2026-12-01T07:00:00+00:00", "2026-12-01T09:00:00+02:00"),
                ("2027-01-01T07:00:00+00:00", "2027-01-01T09:00:00+02:00"),
            ],
        },
        ("America/New_York", "2026-03-08", "D", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-03-08T13:00:00+00:00", "2026-03-08T09:00:00-04:00"),
                ("2026-03-09T13:00:00+00:00", "2026-03-09T09:00:00-04:00"),
                ("2026-03-10T13:00:00+00:00", "2026-03-10T09:00:00-04:00"),
            ],
        },
        ("America/New_York", "2026-03-08", "W", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": "U",
            "fires": [
                ("2026-03-08T13:00:00+00:00", "2026-03-08T09:00:00-04:00"),
                ("2026-03-15T13:00:00+00:00", "2026-03-15T09:00:00-04:00"),
                ("2026-03-22T13:00:00+00:00", "2026-03-22T09:00:00-04:00"),
            ],
        },
        ("America/New_York", "2026-03-08", "M", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": 8,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-03-08T13:00:00+00:00", "2026-03-08T09:00:00-04:00"),
                ("2026-04-08T13:00:00+00:00", "2026-04-08T09:00:00-04:00"),
                ("2026-05-08T13:00:00+00:00", "2026-05-08T09:00:00-04:00"),
            ],
        },
        ("America/New_York", "2026-03-08", "D", "02:30"): {
            "repeat_hour_of_day": 2,
            "repeat_minute_of_hour": 30,
            "repeat_day_of_month": None,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-03-08T06:30:00+00:00", "2026-03-08T01:30:00-05:00"),
                ("2026-03-08T07:30:00+00:00", "2026-03-08T03:30:00-04:00"),
                ("2026-03-09T06:30:00+00:00", "2026-03-09T02:30:00-04:00"),
            ],
        },
        ("America/New_York", "2026-03-08", "W", "02:30"): {
            "repeat_hour_of_day": 2,
            "repeat_minute_of_hour": 30,
            "repeat_day_of_month": None,
            "repeat_days_of_week": "U",
            "fires": [
                ("2026-03-08T06:30:00+00:00", "2026-03-08T01:30:00-05:00"),
                ("2026-03-08T07:30:00+00:00", "2026-03-08T03:30:00-04:00"),
                ("2026-03-15T06:30:00+00:00", "2026-03-15T02:30:00-04:00"),
            ],
        },
        ("America/New_York", "2026-03-08", "M", "02:30"): {
            "repeat_hour_of_day": 2,
            "repeat_minute_of_hour": 30,
            "repeat_day_of_month": 8,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-03-08T06:30:00+00:00", "2026-03-08T01:30:00-05:00"),
                ("2026-04-08T06:30:00+00:00", "2026-04-08T02:30:00-04:00"),
                ("2026-05-08T06:30:00+00:00", "2026-05-08T02:30:00-04:00"),
            ],
        },
        ("America/New_York", "2026-11-01", "D", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-11-01T14:00:00+00:00", "2026-11-01T09:00:00-05:00"),
                ("2026-11-02T14:00:00+00:00", "2026-11-02T09:00:00-05:00"),
                ("2026-11-03T14:00:00+00:00", "2026-11-03T09:00:00-05:00"),
            ],
        },
        ("America/New_York", "2026-11-01", "W", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": "U",
            "fires": [
                ("2026-11-01T14:00:00+00:00", "2026-11-01T09:00:00-05:00"),
                ("2026-11-08T14:00:00+00:00", "2026-11-08T09:00:00-05:00"),
                ("2026-11-15T14:00:00+00:00", "2026-11-15T09:00:00-05:00"),
            ],
        },
        ("America/New_York", "2026-11-01", "M", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": 1,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-11-01T14:00:00+00:00", "2026-11-01T09:00:00-05:00"),
                ("2026-12-01T14:00:00+00:00", "2026-12-01T09:00:00-05:00"),
                ("2027-01-01T14:00:00+00:00", "2027-01-01T09:00:00-05:00"),
            ],
        },
        ("America/New_York", "2026-11-01", "D", "01:30"): {
            "repeat_hour_of_day": 1,
            "repeat_minute_of_hour": 30,
            "repeat_day_of_month": None,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-11-01T05:30:00+00:00", "2026-11-01T01:30:00-04:00"),
                ("2026-11-02T06:30:00+00:00", "2026-11-02T01:30:00-05:00"),
                ("2026-11-03T06:30:00+00:00", "2026-11-03T01:30:00-05:00"),
            ],
        },
        ("America/New_York", "2026-11-01", "W", "01:30"): {
            "repeat_hour_of_day": 1,
            "repeat_minute_of_hour": 30,
            "repeat_day_of_month": None,
            "repeat_days_of_week": "U",
            "fires": [
                ("2026-11-01T05:30:00+00:00", "2026-11-01T01:30:00-04:00"),
                ("2026-11-08T06:30:00+00:00", "2026-11-08T01:30:00-05:00"),
                ("2026-11-15T06:30:00+00:00", "2026-11-15T01:30:00-05:00"),
            ],
        },
        ("America/New_York", "2026-11-01", "M", "01:30"): {
            "repeat_hour_of_day": 1,
            "repeat_minute_of_hour": 30,
            "repeat_day_of_month": 1,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-11-01T05:30:00+00:00", "2026-11-01T01:30:00-04:00"),
                ("2026-12-01T06:30:00+00:00", "2026-12-01T01:30:00-05:00"),
                ("2027-01-01T06:30:00+00:00", "2027-01-01T01:30:00-05:00"),
            ],
        },
        ("Europe/Dublin", "2026-03-29", "D", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-03-29T08:00:00+00:00", "2026-03-29T09:00:00+01:00"),
                ("2026-03-30T08:00:00+00:00", "2026-03-30T09:00:00+01:00"),
                ("2026-03-31T08:00:00+00:00", "2026-03-31T09:00:00+01:00"),
            ],
        },
        ("Europe/Dublin", "2026-03-29", "W", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": "U",
            "fires": [
                ("2026-03-29T08:00:00+00:00", "2026-03-29T09:00:00+01:00"),
                ("2026-04-05T08:00:00+00:00", "2026-04-05T09:00:00+01:00"),
                ("2026-04-12T08:00:00+00:00", "2026-04-12T09:00:00+01:00"),
            ],
        },
        ("Europe/Dublin", "2026-03-29", "M", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": 29,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-02-28T09:00:00+00:00", "2026-02-28T09:00:00+00:00"),
                ("2026-03-29T09:00:00+00:00", "2026-03-29T10:00:00+01:00"),
                ("2026-04-29T08:00:00+00:00", "2026-04-29T09:00:00+01:00"),
            ],
        },
        ("Europe/Dublin", "2026-03-29", "D", "01:30"): {
            "repeat_hour_of_day": 1,
            "repeat_minute_of_hour": 30,
            "repeat_day_of_month": None,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-03-29T00:30:00+00:00", "2026-03-29T00:30:00+00:00"),
                ("2026-03-29T01:30:00+00:00", "2026-03-29T02:30:00+01:00"),
                ("2026-03-30T00:30:00+00:00", "2026-03-30T01:30:00+01:00"),
            ],
        },
        ("Europe/Dublin", "2026-03-29", "W", "01:30"): {
            "repeat_hour_of_day": 1,
            "repeat_minute_of_hour": 30,
            "repeat_day_of_month": None,
            "repeat_days_of_week": "U",
            "fires": [
                ("2026-03-29T00:30:00+00:00", "2026-03-29T00:30:00+00:00"),
                ("2026-03-29T01:30:00+00:00", "2026-03-29T02:30:00+01:00"),
                ("2026-04-05T00:30:00+00:00", "2026-04-05T01:30:00+01:00"),
            ],
        },
        ("Europe/Dublin", "2026-03-29", "M", "01:30"): {
            "repeat_hour_of_day": 1,
            "repeat_minute_of_hour": 30,
            "repeat_day_of_month": 29,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-02-28T01:30:00+00:00", "2026-02-28T01:30:00+00:00"),
                ("2026-03-29T01:30:00+00:00", "2026-03-29T02:30:00+01:00"),
                ("2026-04-29T00:30:00+00:00", "2026-04-29T01:30:00+01:00"),
            ],
        },
        ("Europe/Dublin", "2026-10-25", "D", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-10-25T09:00:00+00:00", "2026-10-25T09:00:00+00:00"),
                ("2026-10-26T09:00:00+00:00", "2026-10-26T09:00:00+00:00"),
                ("2026-10-27T09:00:00+00:00", "2026-10-27T09:00:00+00:00"),
            ],
        },
        ("Europe/Dublin", "2026-10-25", "W", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": "U",
            "fires": [
                ("2026-10-25T09:00:00+00:00", "2026-10-25T09:00:00+00:00"),
                ("2026-11-01T09:00:00+00:00", "2026-11-01T09:00:00+00:00"),
                ("2026-11-08T09:00:00+00:00", "2026-11-08T09:00:00+00:00"),
            ],
        },
        ("Europe/Dublin", "2026-10-25", "M", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": 25,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-10-25T09:00:00+00:00", "2026-10-25T09:00:00+00:00"),
                ("2026-11-25T09:00:00+00:00", "2026-11-25T09:00:00+00:00"),
                ("2026-12-25T09:00:00+00:00", "2026-12-25T09:00:00+00:00"),
            ],
        },
        ("Europe/Dublin", "2026-10-25", "D", "01:30"): {
            "repeat_hour_of_day": 1,
            "repeat_minute_of_hour": 30,
            "repeat_day_of_month": None,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-10-25T00:30:00+00:00", "2026-10-25T01:30:00+01:00"),
                ("2026-10-26T01:30:00+00:00", "2026-10-26T01:30:00+00:00"),
                ("2026-10-27T01:30:00+00:00", "2026-10-27T01:30:00+00:00"),
            ],
        },
        ("Europe/Dublin", "2026-10-25", "W", "01:30"): {
            "repeat_hour_of_day": 1,
            "repeat_minute_of_hour": 30,
            "repeat_day_of_month": None,
            "repeat_days_of_week": "U",
            "fires": [
                ("2026-10-25T00:30:00+00:00", "2026-10-25T01:30:00+01:00"),
                ("2026-11-01T01:30:00+00:00", "2026-11-01T01:30:00+00:00"),
                ("2026-11-08T01:30:00+00:00", "2026-11-08T01:30:00+00:00"),
            ],
        },
        ("Europe/Dublin", "2026-10-25", "M", "01:30"): {
            "repeat_hour_of_day": 1,
            "repeat_minute_of_hour": 30,
            "repeat_day_of_month": 25,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-10-25T00:30:00+00:00", "2026-10-25T01:30:00+01:00"),
                ("2026-11-25T01:30:00+00:00", "2026-11-25T01:30:00+00:00"),
                ("2026-12-25T01:30:00+00:00", "2026-12-25T01:30:00+00:00"),
            ],
        },
        ("America/Sao_Paulo", "2018-11-04", "D", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": None,
            "fires": [
                ("2018-11-04T11:00:00+00:00", "2018-11-04T09:00:00-02:00"),
                ("2018-11-05T11:00:00+00:00", "2018-11-05T09:00:00-02:00"),
                ("2018-11-06T11:00:00+00:00", "2018-11-06T09:00:00-02:00"),
            ],
        },
        ("America/Sao_Paulo", "2018-11-04", "W", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": "U",
            "fires": [
                ("2018-11-04T11:00:00+00:00", "2018-11-04T09:00:00-02:00"),
                ("2018-11-11T11:00:00+00:00", "2018-11-11T09:00:00-02:00"),
                ("2018-11-18T11:00:00+00:00", "2018-11-18T09:00:00-02:00"),
            ],
        },
        ("America/Sao_Paulo", "2018-11-04", "M", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": 4,
            "repeat_days_of_week": None,
            "fires": [
                ("2018-11-04T11:00:00+00:00", "2018-11-04T09:00:00-02:00"),
                ("2018-12-04T11:00:00+00:00", "2018-12-04T09:00:00-02:00"),
                ("2019-01-04T11:00:00+00:00", "2019-01-04T09:00:00-02:00"),
            ],
        },
        ("America/Sao_Paulo", "2018-11-04", "D", "00:30"): {
            "repeat_hour_of_day": 0,
            "repeat_minute_of_hour": 30,
            "repeat_day_of_month": None,
            "repeat_days_of_week": None,
            "fires": [
                ("2018-11-04T02:30:00+00:00", "2018-11-03T23:30:00-03:00"),
                ("2018-11-05T02:30:00+00:00", "2018-11-05T00:30:00-02:00"),
                ("2018-11-06T02:30:00+00:00", "2018-11-06T00:30:00-02:00"),
            ],
        },
        ("America/Sao_Paulo", "2018-11-04", "W", "00:30"): {
            "repeat_hour_of_day": 0,
            "repeat_minute_of_hour": 30,
            "repeat_day_of_month": None,
            "repeat_days_of_week": "U",
            "fires": [
                ("2018-11-11T02:30:00+00:00", "2018-11-11T00:30:00-02:00"),
                ("2018-11-18T02:30:00+00:00", "2018-11-18T00:30:00-02:00"),
                ("2018-11-25T02:30:00+00:00", "2018-11-25T00:30:00-02:00"),
            ],
        },
        ("America/Sao_Paulo", "2018-11-04", "M", "00:30"): {
            "repeat_hour_of_day": 0,
            "repeat_minute_of_hour": 30,
            "repeat_day_of_month": 4,
            "repeat_days_of_week": None,
            "fires": [
                ("2018-11-04T02:30:00+00:00", "2018-11-03T23:30:00-03:00"),
                ("2018-11-04T03:30:00+00:00", "2018-11-04T01:30:00-02:00"),
                ("2018-12-04T02:30:00+00:00", "2018-12-04T00:30:00-02:00"),
            ],
        },
        ("America/Sao_Paulo", "2026-11-04", "D", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-11-04T12:00:00+00:00", "2026-11-04T09:00:00-03:00"),
                ("2026-11-05T12:00:00+00:00", "2026-11-05T09:00:00-03:00"),
                ("2026-11-06T12:00:00+00:00", "2026-11-06T09:00:00-03:00"),
            ],
        },
        ("America/Sao_Paulo", "2026-11-04", "W", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": None,
            "repeat_days_of_week": "W",
            "fires": [
                ("2026-11-04T12:00:00+00:00", "2026-11-04T09:00:00-03:00"),
                ("2026-11-11T12:00:00+00:00", "2026-11-11T09:00:00-03:00"),
                ("2026-11-18T12:00:00+00:00", "2026-11-18T09:00:00-03:00"),
            ],
        },
        ("America/Sao_Paulo", "2026-11-04", "M", "09:00"): {
            "repeat_hour_of_day": 9,
            "repeat_minute_of_hour": 0,
            "repeat_day_of_month": 4,
            "repeat_days_of_week": None,
            "fires": [
                ("2026-11-04T12:00:00+00:00", "2026-11-04T09:00:00-03:00"),
                ("2026-12-04T12:00:00+00:00", "2026-12-04T09:00:00-03:00"),
                ("2027-01-04T12:00:00+00:00", "2027-01-04T09:00:00-03:00"),
            ],
        },
    }
    EXPECTED_EXPORT_ROWS = {
        ("UTC", "2026-03-08"): [
            (datetime.datetime(2026, 3, 8, 0, 0), "first"),
            (datetime.datetime(2026, 3, 8, 23, 59, 59), "last"),
        ],
        ("UTC", "2026-11-01"): [
            (datetime.datetime(2026, 11, 1, 0, 0), "first"),
            (datetime.datetime(2026, 11, 1, 23, 59, 59), "last"),
        ],
        ("Africa/Kigali", "2026-03-08"): [
            (datetime.datetime(2026, 3, 8, 0, 0), "first"),
            (datetime.datetime(2026, 3, 8, 23, 59, 59), "last"),
        ],
        ("Africa/Kigali", "2026-11-01"): [
            (datetime.datetime(2026, 11, 1, 0, 0), "first"),
            (datetime.datetime(2026, 11, 1, 23, 59, 59), "last"),
        ],
        ("America/New_York", "2026-03-08"): [
            (datetime.datetime(2026, 3, 8, 0, 0), "first"),
            (datetime.datetime(2026, 3, 8, 23, 59, 59), "last"),
        ],
        ("America/New_York", "2026-11-01"): [
            (datetime.datetime(2026, 11, 1, 0, 0), "first"),
            (datetime.datetime(2026, 11, 1, 23, 59, 59), "last"),
        ],
        ("Europe/Dublin", "2026-03-29"): [
            (datetime.datetime(2026, 3, 29, 0, 0), "first"),
            (datetime.datetime(2026, 3, 29, 23, 59, 59), "last"),
        ],
        ("Europe/Dublin", "2026-10-25"): [
            (datetime.datetime(2026, 10, 25, 0, 0), "first"),
            (datetime.datetime(2026, 10, 25, 23, 59, 59), "last"),
        ],
        ("America/Sao_Paulo", "2018-11-04"): [
            (datetime.datetime(2018, 11, 4, 1, 0), "first"),
            (datetime.datetime(2018, 11, 4, 23, 59, 59), "last"),
        ],
        ("America/Sao_Paulo", "2026-11-04"): [
            (datetime.datetime(2026, 11, 4, 0, 0), "first"),
            (datetime.datetime(2026, 11, 4, 23, 59, 59), "last"),
        ],
    }
    EXPECTED_IMPORT_VALUES = {
        ("UTC", "2026-03-08", "09:00"): "2026-03-08T09:00:00+00:00",
        ("UTC", "2026-11-01", "09:00"): "2026-11-01T09:00:00+00:00",
        ("Africa/Kigali", "2026-03-08", "09:00"): "2026-03-08T09:00:00+02:00",
        ("Africa/Kigali", "2026-11-01", "09:00"): "2026-11-01T09:00:00+02:00",
        ("America/New_York", "2026-03-08", "09:00"): "2026-03-08T09:00:00-04:00",
        ("America/New_York", "2026-03-08", "02:30"): "2026-03-08T02:30:00-05:00",
        ("America/New_York", "2026-11-01", "09:00"): "2026-11-01T09:00:00-05:00",
        ("America/New_York", "2026-11-01", "01:30"): "2026-11-01T01:30:00-05:00",
        ("Europe/Dublin", "2026-03-29", "09:00"): "2026-03-29T09:00:00+01:00",
        ("Europe/Dublin", "2026-03-29", "01:30"): "2026-03-29T01:30:00+00:00",
        ("Europe/Dublin", "2026-10-25", "09:00"): "2026-10-25T09:00:00+00:00",
        ("Europe/Dublin", "2026-10-25", "01:30"): "2026-10-25T01:30:00+01:00",
        ("America/Sao_Paulo", "2018-11-04", "09:00"): "2018-11-04T09:00:00-02:00",
        ("America/Sao_Paulo", "2018-11-04", "00:30"): "2018-11-04T00:30:00-03:00",
        ("America/Sao_Paulo", "2026-11-04", "09:00"): "2026-11-04T09:00:00-03:00",
        "aware": "2026-03-08T09:00:00+00:00",
        "date": "2026-03-08",
        "naive": "2026-03-08T09:00:00",
    }
    EXPECTED_DATETIME_STR = {
        ("UTC", "2026-03-08"): ("2026-03-08 00:00:00 +0000", "2026-03-08 02:30:00 +0000", "2026-03-08 03:30:00 +0000"),
        ("UTC", "2026-11-01"): ("2026-11-01 00:00:00 +0000", "2026-11-01 02:30:00 +0000", "2026-11-01 03:30:00 +0000"),
        ("Africa/Kigali", "2026-03-08"): (
            "2026-03-08 00:00:00 +0200",
            "2026-03-08 04:30:00 +0200",
            "2026-03-08 05:30:00 +0200",
        ),
        ("Africa/Kigali", "2026-11-01"): (
            "2026-11-01 00:00:00 +0200",
            "2026-11-01 04:30:00 +0200",
            "2026-11-01 05:30:00 +0200",
        ),
        ("America/New_York", "2026-03-08"): (
            "2026-03-08 00:00:00 -0500",
            "2026-03-08 01:30:00 -0500",
            "2026-03-08 03:30:00 -0400",
        ),
        ("America/New_York", "2026-11-01"): (
            "2026-11-01 00:00:00 -0400",
            "2026-11-01 01:30:00 -0400",
            "2026-11-01 01:30:00 -0500",
        ),
        ("Europe/Dublin", "2026-03-29"): (
            "2026-03-29 00:00:00 +0000",
            "2026-03-29 00:30:00 +0000",
            "2026-03-29 02:30:00 +0100",
        ),
        ("Europe/Dublin", "2026-10-25"): (
            "2026-10-25 00:00:00 +0100",
            "2026-10-25 01:30:00 +0100",
            "2026-10-25 01:30:00 +0000",
        ),
        ("America/Sao_Paulo", "2018-11-04"): (
            "2018-11-04 01:00:00 -0200",
            "2018-11-03 23:30:00 -0300",
            "2018-11-04 01:30:00 -0200",
        ),
        ("America/Sao_Paulo", "2026-11-04"): (
            "2026-11-04 00:00:00 -0300",
            "2026-11-03 23:30:00 -0300",
            "2026-11-04 00:30:00 -0300",
        ),
    }
    EXPECTED_DAY_WINDOWS = {
        ("UTC", "2026-03-08"): (datetime.date(2026, 3, 8), "2026-03-08T00:00:00Z", "2026-03-08T23:59:59Z"),
        ("UTC", "2026-11-01"): (datetime.date(2026, 11, 1), "2026-11-01T00:00:00Z", "2026-11-01T23:59:59Z"),
        ("Africa/Kigali", "2026-03-08"): (datetime.date(2026, 3, 8), "2026-03-07T22:00:00Z", "2026-03-08T21:59:59Z"),
        ("Africa/Kigali", "2026-11-01"): (datetime.date(2026, 11, 1), "2026-10-31T22:00:00Z", "2026-11-01T21:59:59Z"),
        ("America/New_York", "2026-03-08"): (
            datetime.date(2026, 3, 8),
            "2026-03-08T05:00:00Z",
            "2026-03-09T03:59:59Z",
        ),
        ("America/New_York", "2026-11-01"): (
            datetime.date(2026, 11, 1),
            "2026-11-01T04:00:00Z",
            "2026-11-02T04:59:59Z",
        ),
        ("Europe/Dublin", "2026-03-29"): (datetime.date(2026, 3, 29), "2026-03-29T00:00:00Z", "2026-03-29T22:59:59Z"),
        ("Europe/Dublin", "2026-10-25"): (datetime.date(2026, 10, 25), "2026-10-24T23:00:00Z", "2026-10-25T23:59:59Z"),
        ("America/Sao_Paulo", "2018-11-04"): (
            datetime.date(2018, 11, 4),
            "2018-11-04T03:00:00Z",
            "2018-11-05T01:59:59Z",
        ),
        ("America/Sao_Paulo", "2026-11-04"): (
            datetime.date(2026, 11, 4),
            "2026-11-04T03:00:00Z",
            "2026-11-05T02:59:59Z",
        ),
    }
    EXPECTED_SHORT_DATETIME = {
        ("UTC", "2026-03-08", "D"): ("02:30", "03:30", "7 Mar"),
        ("UTC", "2026-03-08", "M"): ("2:30 am", "3:30 am", "Mar 7"),
        ("UTC", "2026-03-08", "Y"): ("02:30", "03:30", "Mar 7"),
        ("UTC", "2026-11-01", "D"): ("02:30", "03:30", "31 Oct"),
        ("UTC", "2026-11-01", "M"): ("2:30 am", "3:30 am", "Oct 31"),
        ("UTC", "2026-11-01", "Y"): ("02:30", "03:30", "Oct 31"),
        ("Africa/Kigali", "2026-03-08", "D"): ("04:30", "05:30", "7 Mar"),
        ("Africa/Kigali", "2026-03-08", "M"): ("4:30 am", "5:30 am", "Mar 7"),
        ("Africa/Kigali", "2026-03-08", "Y"): ("04:30", "05:30", "Mar 7"),
        ("Africa/Kigali", "2026-11-01", "D"): ("04:30", "05:30", "31 Oct"),
        ("Africa/Kigali", "2026-11-01", "M"): ("4:30 am", "5:30 am", "Oct 31"),
        ("Africa/Kigali", "2026-11-01", "Y"): ("04:30", "05:30", "Oct 31"),
        ("America/New_York", "2026-03-08", "D"): ("01:30", "03:30", "7 Mar"),
        ("America/New_York", "2026-03-08", "M"): ("1:30 am", "3:30 am", "Mar 7"),
        ("America/New_York", "2026-03-08", "Y"): ("01:30", "03:30", "Mar 7"),
        ("America/New_York", "2026-11-01", "D"): ("01:30", "01:30", "31 Oct"),
        ("America/New_York", "2026-11-01", "M"): ("1:30 am", "1:30 am", "Oct 31"),
        ("America/New_York", "2026-11-01", "Y"): ("01:30", "01:30", "Oct 31"),
        ("Europe/Dublin", "2026-03-29", "D"): ("00:30", "02:30", "28 Mar"),
        ("Europe/Dublin", "2026-03-29", "M"): ("12:30 am", "2:30 am", "Mar 28"),
        ("Europe/Dublin", "2026-03-29", "Y"): ("00:30", "02:30", "Mar 28"),
        ("Europe/Dublin", "2026-10-25", "D"): ("01:30", "01:30", "24 Oct"),
        ("Europe/Dublin", "2026-10-25", "M"): ("1:30 am", "1:30 am", "Oct 24"),
        ("Europe/Dublin", "2026-10-25", "Y"): ("01:30", "01:30", "Oct 24"),
        ("America/Sao_Paulo", "2018-11-04", "D"): ("23:30", "01:30", "3 Nov"),
        ("America/Sao_Paulo", "2018-11-04", "M"): ("11:30 pm", "1:30 am", "Nov 3"),
        ("America/Sao_Paulo", "2018-11-04", "Y"): ("23:30", "01:30", "Nov 3"),
        ("America/Sao_Paulo", "2026-11-04", "D"): ("23:30", "00:30", "3 Nov"),
        ("America/Sao_Paulo", "2026-11-04", "M"): ("11:30 pm", "12:30 am", "Nov 3"),
        ("America/Sao_Paulo", "2026-11-04", "Y"): ("23:30", "00:30", "Nov 3"),
        ("America/Sao_Paulo", "other year", "D"): "3/11/18",
        ("America/Sao_Paulo", "other year", "M"): "11/3/18",
        ("America/Sao_Paulo", "other year", "Y"): "2018/11/3",
    }
    EXPECTED_GRANT = {
        "UTC": ("D", "UTC"),
        "Africa/Kigali": ("D", "Africa/Kigali"),
        "America/New_York": ("M", "America/New_York"),
        "Europe/Dublin": ("D", "Europe/Dublin"),
        "America/Sao_Paulo": ("D", "America/Sao_Paulo"),
    }
    EXPECTED_CHOICES_COUNT = 433
    EXPECTED_COUNTRY_CODES = {
        "UTC": "",
        "Africa/Kigali": "RW",
        "America/New_York": "US",
        "Europe/Dublin": "IE",
        "America/Sao_Paulo": "BR",
    }
    EXPECTED_FORMAT_DATETIME = {
        ("UTC", "2026-03-08", "D"): ("08-03-2026 02:30", "08-03-2026 02:30", "08-03-2026 03:30", "08-03-2026 03:30"),
        ("UTC", "2026-03-08", "M"): ("03-08-2026 02:30", "03-08-2026 02:30", "03-08-2026 03:30", "03-08-2026 03:30"),
        ("UTC", "2026-03-08", "Y"): ("2026-03-08 02:30", "2026-03-08 02:30", "2026-03-08 03:30", "2026-03-08 03:30"),
        ("UTC", "2026-11-01", "D"): ("01-11-2026 02:30", "01-11-2026 02:30", "01-11-2026 03:30", "01-11-2026 03:30"),
        ("UTC", "2026-11-01", "M"): ("11-01-2026 02:30", "11-01-2026 02:30", "11-01-2026 03:30", "11-01-2026 03:30"),
        ("UTC", "2026-11-01", "Y"): ("2026-11-01 02:30", "2026-11-01 02:30", "2026-11-01 03:30", "2026-11-01 03:30"),
        ("UTC", "seconds"): ("2026-03-08 03:00:00", "2026-03-08 03:00:00"),
        ("Africa/Kigali", "2026-03-08", "D"): (
            "08-03-2026 04:30",
            "08-03-2026 04:30",
            "08-03-2026 05:30",
            "08-03-2026 05:30",
        ),
        ("Africa/Kigali", "2026-03-08", "M"): (
            "03-08-2026 04:30",
            "03-08-2026 04:30",
            "03-08-2026 05:30",
            "03-08-2026 05:30",
        ),
        ("Africa/Kigali", "2026-03-08", "Y"): (
            "2026-03-08 04:30",
            "2026-03-08 04:30",
            "2026-03-08 05:30",
            "2026-03-08 05:30",
        ),
        ("Africa/Kigali", "2026-11-01", "D"): (
            "01-11-2026 04:30",
            "01-11-2026 04:30",
            "01-11-2026 05:30",
            "01-11-2026 05:30",
        ),
        ("Africa/Kigali", "2026-11-01", "M"): (
            "11-01-2026 04:30",
            "11-01-2026 04:30",
            "11-01-2026 05:30",
            "11-01-2026 05:30",
        ),
        ("Africa/Kigali", "2026-11-01", "Y"): (
            "2026-11-01 04:30",
            "2026-11-01 04:30",
            "2026-11-01 05:30",
            "2026-11-01 05:30",
        ),
        ("Africa/Kigali", "seconds"): ("2026-03-08 05:00:00", "2026-03-08 05:00:00"),
        ("America/New_York", "2026-03-08", "D"): (
            "08-03-2026 01:30",
            "08-03-2026 01:30",
            "08-03-2026 03:30",
            "08-03-2026 03:30",
        ),
        ("America/New_York", "2026-03-08", "M"): (
            "03-08-2026 01:30",
            "03-08-2026 01:30",
            "03-08-2026 03:30",
            "03-08-2026 03:30",
        ),
        ("America/New_York", "2026-03-08", "Y"): (
            "2026-03-08 01:30",
            "2026-03-08 01:30",
            "2026-03-08 03:30",
            "2026-03-08 03:30",
        ),
        ("America/New_York", "2026-11-01", "D"): (
            "01-11-2026 01:30",
            "01-11-2026 01:30",
            "01-11-2026 01:30",
            "01-11-2026 01:30",
        ),
        ("America/New_York", "2026-11-01", "M"): (
            "11-01-2026 01:30",
            "11-01-2026 01:30",
            "11-01-2026 01:30",
            "11-01-2026 01:30",
        ),
        ("America/New_York", "2026-11-01", "Y"): (
            "2026-11-01 01:30",
            "2026-11-01 01:30",
            "2026-11-01 01:30",
            "2026-11-01 01:30",
        ),
        ("America/New_York", "seconds"): ("2026-03-08 03:00:00", "2026-03-08 03:00:00"),
        ("Europe/Dublin", "2026-03-29", "D"): (
            "29-03-2026 00:30",
            "29-03-2026 00:30",
            "29-03-2026 02:30",
            "29-03-2026 02:30",
        ),
        ("Europe/Dublin", "2026-03-29", "M"): (
            "03-29-2026 00:30",
            "03-29-2026 00:30",
            "03-29-2026 02:30",
            "03-29-2026 02:30",
        ),
        ("Europe/Dublin", "2026-03-29", "Y"): (
            "2026-03-29 00:30",
            "2026-03-29 00:30",
            "2026-03-29 02:30",
            "2026-03-29 02:30",
        ),
        ("Europe/Dublin", "2026-10-25", "D"): (
            "25-10-2026 01:30",
            "25-10-2026 01:30",
            "25-10-2026 01:30",
            "25-10-2026 01:30",
        ),
        ("Europe/Dublin", "2026-10-25", "M"): (
            "10-25-2026 01:30",
            "10-25-2026 01:30",
            "10-25-2026 01:30",
            "10-25-2026 01:30",
        ),
        ("Europe/Dublin", "2026-10-25", "Y"): (
            "2026-10-25 01:30",
            "2026-10-25 01:30",
            "2026-10-25 01:30",
            "2026-10-25 01:30",
        ),
        ("Europe/Dublin", "seconds"): ("2026-03-29 02:00:00", "2026-03-29 02:00:00"),
        ("America/Sao_Paulo", "2018-11-04", "D"): (
            "03-11-2018 23:30",
            "03-11-2018 23:30",
            "04-11-2018 01:30",
            "04-11-2018 01:30",
        ),
        ("America/Sao_Paulo", "2018-11-04", "M"): (
            "11-03-2018 23:30",
            "11-03-2018 23:30",
            "11-04-2018 01:30",
            "11-04-2018 01:30",
        ),
        ("America/Sao_Paulo", "2018-11-04", "Y"): (
            "2018-11-03 23:30",
            "2018-11-03 23:30",
            "2018-11-04 01:30",
            "2018-11-04 01:30",
        ),
        ("America/Sao_Paulo", "2026-11-04", "D"): (
            "03-11-2026 23:30",
            "03-11-2026 23:30",
            "04-11-2026 00:30",
            "04-11-2026 00:30",
        ),
        ("America/Sao_Paulo", "2026-11-04", "M"): (
            "11-03-2026 23:30",
            "11-03-2026 23:30",
            "11-04-2026 00:30",
            "11-04-2026 00:30",
        ),
        ("America/Sao_Paulo", "2026-11-04", "Y"): (
            "2026-11-03 23:30",
            "2026-11-03 23:30",
            "2026-11-04 00:30",
            "2026-11-04 00:30",
        ),
        ("America/Sao_Paulo", "seconds"): ("2018-11-04 01:00:00", "2018-11-04 01:00:00"),
    }
    EXPECTED_MIDDLEWARE_DATES = {
        ("UTC", "2026-03-08"): "2026-03-08 03:00",
        ("UTC", "2026-11-01"): "2026-11-01 03:00",
        ("Africa/Kigali", "2026-03-08"): "2026-03-08 05:00",
        ("Africa/Kigali", "2026-11-01"): "2026-11-01 05:00",
        ("America/New_York", "2026-03-08"): "2026-03-08 03:00",
        ("America/New_York", "2026-11-01"): "2026-11-01 01:00",
        ("Europe/Dublin", "2026-03-29"): "2026-03-29 02:00",
        ("Europe/Dublin", "2026-10-25"): "2026-10-25 01:00",
        ("America/Sao_Paulo", "2018-11-04"): "2018-11-04 01:00",
        ("America/Sao_Paulo", "2026-11-04"): "2026-11-04 00:00",
        ("USER_TIME_ZONE", "2026-03-08"): "2026-03-08 05:00",
    }
    EXPECTED_CONTACT_EXPORT = {
        ("UTC", "2026-03-08"): (datetime.datetime(2026, 3, 8, 2, 30), datetime.datetime(2026, 3, 8, 3, 30)),
        ("UTC", "2026-11-01"): (datetime.datetime(2026, 11, 1, 2, 30), datetime.datetime(2026, 11, 1, 3, 30)),
        ("Africa/Kigali", "2026-03-08"): (datetime.datetime(2026, 3, 8, 4, 30), datetime.datetime(2026, 3, 8, 5, 30)),
        ("Africa/Kigali", "2026-11-01"): (
            datetime.datetime(2026, 11, 1, 4, 30),
            datetime.datetime(2026, 11, 1, 5, 30),
        ),
        ("America/New_York", "2026-03-08"): (
            datetime.datetime(2026, 3, 8, 1, 30),
            datetime.datetime(2026, 3, 8, 3, 30),
        ),
        ("America/New_York", "2026-11-01"): (
            datetime.datetime(2026, 11, 1, 1, 30),
            datetime.datetime(2026, 11, 1, 1, 30),
        ),
        ("Europe/Dublin", "2026-03-29"): (
            datetime.datetime(2026, 3, 29, 0, 30),
            datetime.datetime(2026, 3, 29, 2, 30),
        ),
        ("Europe/Dublin", "2026-10-25"): (
            datetime.datetime(2026, 10, 25, 1, 30),
            datetime.datetime(2026, 10, 25, 1, 30),
        ),
        ("America/Sao_Paulo", "2018-11-04"): (
            datetime.datetime(2018, 11, 3, 23, 30),
            datetime.datetime(2018, 11, 4, 1, 30),
        ),
        ("America/Sao_Paulo", "2026-11-04"): (
            datetime.datetime(2026, 11, 3, 23, 30),
            datetime.datetime(2026, 11, 4, 0, 30),
        ),
    }
    EXPECTED_UTCOFFSET = {
        ("UTC", "2026-03-08"): (0, 0),
        ("UTC", "2026-11-01"): (0, 0),
        ("Africa/Kigali", "2026-03-08"): (120, 120),
        ("Africa/Kigali", "2026-11-01"): (120, 120),
        ("America/New_York", "2026-03-08"): (-300, -240),
        ("America/New_York", "2026-11-01"): (-240, -300),
        ("Europe/Dublin", "2026-03-29"): (0, 60),
        ("Europe/Dublin", "2026-10-25"): (60, 0),
        ("America/Sao_Paulo", "2018-11-04"): (-180, -120),
        ("America/Sao_Paulo", "2026-11-04"): (-180, -180),
    }
    EXPECTED_LAYER_HOUR = {
        ("UTC", "2026-03-08T02:00:00+00:00"): [
            (datetime.date(2026, 3, 7), "2026-03-07T00:00:00Z", "2026-03-07T23:59:59Z")
        ],
        ("UTC", "2026-03-08T03:00:00+00:00"): [],
        ("Africa/Kigali", "2026-03-08T00:00:00+00:00"): [
            (datetime.date(2026, 3, 7), "2026-03-06T22:00:00Z", "2026-03-07T21:59:59Z")
        ],
        ("Africa/Kigali", "2026-03-08T01:00:00+00:00"): [],
        ("America/New_York", "2026-03-09T06:00:00+00:00"): [
            (datetime.date(2026, 3, 8), "2026-03-08T05:00:00Z", "2026-03-09T03:59:59Z")
        ],
        ("America/New_York", "2026-03-08T07:30:00+00:00"): [],
        ("America/New_York", "2026-11-01T07:00:00+00:00"): [
            (datetime.date(2026, 10, 31), "2026-10-31T04:00:00Z", "2026-11-01T03:59:59Z")
        ],
        ("America/New_York", "2026-11-01T05:30:00+00:00"): [],
        ("Europe/Dublin", "2026-03-29T01:00:00+00:00"): [
            (datetime.date(2026, 3, 28), "2026-03-28T00:00:00Z", "2026-03-28T23:59:59Z")
        ],
        ("Europe/Dublin", "2026-03-29T00:30:00+00:00"): [],
        ("Europe/Dublin", "2026-10-25T02:00:00+00:00"): [
            (datetime.date(2026, 10, 24), "2026-10-23T23:00:00Z", "2026-10-24T22:59:59Z")
        ],
        ("Europe/Dublin", "2026-10-25T00:30:00+00:00"): [],
        ("America/Sao_Paulo", "2018-11-04T04:00:00+00:00"): [
            (datetime.date(2018, 11, 3), "2018-11-03T03:00:00Z", "2018-11-04T02:59:59Z")
        ],
        ("America/Sao_Paulo", "2018-11-04T03:30:00+00:00"): [],
        ("America/Sao_Paulo", "2026-11-04T05:00:00+00:00"): [
            (datetime.date(2026, 11, 3), "2026-11-03T03:00:00Z", "2026-11-04T02:59:59Z")
        ],
        ("America/Sao_Paulo", "2026-11-04T06:00:00+00:00"): [],
    }

    def _use_timezone(self, name):
        Org.objects.filter(id=self.org.id).update(timezone=name)
        self.org.refresh_from_db(fields=["timezone"])
        return self.org.timezone

    def _use_date_format(self, date_format):
        Org.objects.filter(id=self.org.id).update(date_format=date_format)
        self.org.refresh_from_db(fields=["date_format"])

    @staticmethod
    def _utc(dt):
        return dt.astimezone(datetime.timezone.utc).isoformat()

    def _local(self, dt):
        return dt.astimezone(self.org.timezone).isoformat()

    @staticmethod
    def _parse_utc(value):
        return datetime.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)

    def _local_times(self, zone, day):
        local_times = [self.REGULAR_LOCAL_TIME]
        if (zone, day) in self.SPECIAL_LOCAL_TIMES:
            local_times.append(self.SPECIAL_LOCAL_TIMES[(zone, day)])
        return [f"{hour:02d}:{minute:02d}" for hour, minute in local_times]

    def _assert_expected(self, expected, case, obtained):
        self.assertEqual(expected[case], obtained)

    def test_schedules(self):
        for zone in self.ZONES:
            self._use_timezone(zone)

            for day in self.ZONE_DATES[zone]:
                for local_time in self._local_times(zone, day):
                    for period in (Schedule.REPEAT_DAILY, Schedule.REPEAT_WEEKLY, Schedule.REPEAT_MONTHLY):
                        with self.subTest(zone=zone, date=day, period=period, hour=local_time):
                            start_time = self.SCHEDULE_STARTS[(zone, day, period, local_time)]
                            days = self.WEEKLY_REPEAT_DAYS[day] if period == Schedule.REPEAT_WEEKLY else None
                            now = start_time + datetime.timedelta(minutes=1)

                            schedule = Schedule.create_schedule(
                                self.org, self.admin, start_time, period, days, now=now
                            )
                            schedule.refresh_from_db()

                            fire1 = schedule.next_fire
                            fire2 = schedule.calculate_next_fire(fire1)
                            fire3 = schedule.calculate_next_fire(fire2)

                            obtained = {
                                "repeat_hour_of_day": schedule.repeat_hour_of_day,
                                "repeat_minute_of_hour": schedule.repeat_minute_of_hour,
                                "repeat_day_of_month": schedule.repeat_day_of_month,
                                "repeat_days_of_week": schedule.repeat_days_of_week,
                                "fires": [(self._utc(fire), self._local(fire)) for fire in (fire1, fire2, fire3)],
                            }
                            self._assert_expected(self.EXPECTED_SCHEDULES, (zone, day, period, local_time), obtained)

    def test_message_export_range(self):
        for zone in self.ZONES:
            self._use_timezone(zone)

            for day in self.ZONE_DATES[zone]:
                with self.subTest(zone=zone, date=day):
                    _, window_start, window_end = self.EXPECTED_DAY_WINDOWS[(zone, day)]
                    first, last = self._parse_utc(window_start), self._parse_utc(window_end)

                    contact = self.create_contact(f"Parity {zone} {day}", phone="+12025550100")
                    for text, created_on in (
                        ("before", first - datetime.timedelta(seconds=1)),
                        ("first", first),
                        ("last", last),
                        ("after", last + datetime.timedelta(seconds=1)),
                    ):
                        self.create_incoming_msg(contact, text, created_on=created_on)

                    export_day = datetime.date.fromisoformat(day)
                    task = ExportMessagesTask.create(
                        self.org,
                        self.admin,
                        system_label=SystemLabel.TYPE_INBOX,
                        start_date=export_day,
                        end_date=export_day,
                    )
                    with self.mockReadOnly():
                        temp, _ = task.write_export()

                    sheet = load_workbook(temp.name).worksheets[0]
                    headers = [cell.value for cell in sheet[1]]
                    rows = [
                        (row[headers.index("Date")], row[headers.index("Text")])
                        for row in sheet.iter_rows(min_row=2, values_only=True)
                    ]

                    Msg.objects.filter(contact=contact).delete()
                    contact.urns.all().delete()
                    contact.delete()

                    self._assert_expected(self.EXPECTED_EXPORT_ROWS, (zone, day), rows)

    def test_contact_import_values(self):
        for zone in self.ZONES:
            tz = self._use_timezone(zone)

            for day in self.ZONE_DATES[zone]:
                for local_time in self._local_times(zone, day):
                    with self.subTest(zone=zone, date=day, hour=local_time):
                        value = datetime.datetime.fromisoformat(f"{day}T{local_time}")
                        self._assert_expected(
                            self.EXPECTED_IMPORT_VALUES,
                            (zone, day, local_time),
                            ContactImport._parse_value(value, tz=tz),
                        )

        tz = self.org.timezone
        controls = (
            ("aware", datetime.datetime(2026, 3, 8, 9, 0, tzinfo=datetime.timezone.utc), tz),
            ("date", datetime.date(2026, 3, 8), tz),
            ("naive", datetime.datetime(2026, 3, 8, 9, 0), None),
        )
        for control, value, control_tz in controls:
            with self.subTest(control=control):
                self._assert_expected(
                    self.EXPECTED_IMPORT_VALUES, control, ContactImport._parse_value(value, tz=control_tz)
                )

    def test_datetime_to_str(self):
        for zone in self.ZONES:
            tz = self._use_timezone(zone)

            for day in self.ZONE_DATES[zone]:
                with self.subTest(zone=zone, date=day):
                    instant = self.REFERENCE_INSTANTS[(zone, day)]
                    obtained = (
                        datetime_to_str(datetime.date.fromisoformat(day), self.PARITY_FORMAT, tz),
                        datetime_to_str(instant - datetime.timedelta(minutes=30), self.PARITY_FORMAT, tz),
                        datetime_to_str(instant + datetime.timedelta(minutes=30), self.PARITY_FORMAT, tz),
                    )
                    self._assert_expected(self.EXPECTED_DATETIME_STR, (zone, day), obtained)

        self.assertIsNone(datetime_to_str(None, self.PARITY_FORMAT, self.org.timezone))

    def test_previous_local_day_window(self):
        for zone in self.ZONES:
            tz = self._use_timezone(zone)

            for day in self.ZONE_DATES[zone]:
                with self.subTest(zone=zone, date=day):
                    next_day = datetime.date.fromisoformat(day) + datetime.timedelta(days=1)
                    now = datetime.datetime.combine(next_day, datetime.time(12, 0), tzinfo=datetime.timezone.utc)
                    self._assert_expected(self.EXPECTED_DAY_WINDOWS, (zone, day), previous_local_day_window(now, tz))

    def test_short_datetime(self):
        context = {"user_org": self.org}

        for zone in self.ZONES:
            self._use_timezone(zone)

            for day in self.ZONE_DATES[zone]:
                instant = self.REFERENCE_INSTANTS[(zone, day)]

                for date_format in self.DATE_FORMATS:
                    self._use_date_format(date_format)

                    with self.subTest(zone=zone, date=day, date_format=date_format):
                        with patch.object(timezone, "now", return_value=instant + datetime.timedelta(hours=1)):
                            obtained = tuple(
                                short_datetime(context, instant + delta)
                                for delta in (
                                    datetime.timedelta(minutes=-30),
                                    datetime.timedelta(minutes=30),
                                    datetime.timedelta(hours=-13),
                                )
                            )
                        self._assert_expected(self.EXPECTED_SHORT_DATETIME, (zone, day, date_format), obtained)

        self._use_timezone("America/Sao_Paulo")
        now = datetime.datetime(2026, 11, 4, 4, 0, tzinfo=datetime.timezone.utc)
        dtime = datetime.datetime(2018, 11, 4, 2, 30, tzinfo=datetime.timezone.utc)

        for date_format in self.DATE_FORMATS:
            self._use_date_format(date_format)

            with self.subTest(zone="America/Sao_Paulo", date="other year", date_format=date_format):
                with patch.object(timezone, "now", return_value=now):
                    obtained = short_datetime(context, dtime)
                self._assert_expected(
                    self.EXPECTED_SHORT_DATETIME, ("America/Sao_Paulo", "other year", date_format), obtained
                )

    def test_grant_date_format(self):
        granter = self.create_user("parity_granter", group_names=("Granters",))
        self.login(granter)

        for index, zone in enumerate(self.ZONES):
            with self.subTest(zone=zone):
                self.client.post(
                    reverse("orgs.org_grant"),
                    {
                        "email": f"parity{index}@example.com",
                        "first_name": "Parity",
                        "last_name": f"Zone {index}",
                        "name": f"Parity {zone}",
                        "timezone": zone,
                        "credits": "100000",
                        "password": "dukenukem",
                    },
                )

                org = Org.objects.get(name=f"Parity {zone}")
                self._assert_expected(self.EXPECTED_GRANT, zone, (org.date_format, str(org.timezone)))

    def test_update_project_timezone(self):
        self.org.proj_uuid = uuid.uuid4()
        self.org.save(update_fields=("proj_uuid",))

        for zone in self.ZONES:
            with self.subTest(zone=zone):
                update_project_config(project_uuid=str(self.org.proj_uuid), timezone_location=zone)

                with connection.cursor() as cursor:
                    cursor.execute("SELECT timezone FROM orgs_org WHERE id = %s", [self.org.id])
                    stored = cursor.fetchone()[0]

                self.assertEqual(zone, stored)
                self.assertEqual(zone, str(Org.objects.get(id=self.org.id).timezone))

    def test_timezone_choices(self):
        field = TimeZoneFormField()
        labels = dict(field.choices)

        self.assertEqual(self.EXPECTED_CHOICES_COUNT, len(field.choices))
        self.assertEqual("(GMT+0000) UTC", labels["UTC"])
        self.assertEqual("(GMT+0200) Africa/Kigali", labels["Africa/Kigali"])
        self.assertEqual("(GMT-0300) America/Sao_Paulo", labels["America/Sao_Paulo"])

        # labels are built at import time with the current offset
        self.assertIn(labels["America/New_York"], {"(GMT-0500) America/New_York", "(GMT-0400) America/New_York"})
        self.assertIn(labels["Europe/Dublin"], {"(GMT+0000) Europe/Dublin", "(GMT+0100) Europe/Dublin"})

        offsets = [int(label[4:9]) for _, label in field.choices]
        self.assertEqual(sorted(offsets), offsets)

        for zone in self.ZONES:
            with self.subTest(zone=zone):
                self.assertEqual(zone, str(field.clean(zone)))
                self._assert_expected(
                    self.EXPECTED_COUNTRY_CODES, zone, timezone_to_country_code(self._use_timezone(zone))
                )

    def test_format_datetime(self):
        context = {"user_org": self.org}

        for zone in self.ZONES:
            self._use_timezone(zone)

            for day in self.ZONE_DATES[zone]:
                instant = self.REFERENCE_INSTANTS[(zone, day)]
                before = instant - datetime.timedelta(minutes=30)
                after = instant + datetime.timedelta(minutes=30)

                for date_format in self.DATE_FORMATS:
                    self._use_date_format(date_format)

                    with self.subTest(zone=zone, date=day, date_format=date_format):
                        obtained = (
                            format_datetime(context, before),
                            self.org.format_datetime(before),
                            format_datetime(context, after),
                            self.org.format_datetime(after),
                        )
                        self._assert_expected(self.EXPECTED_FORMAT_DATETIME, (zone, day, date_format), obtained)

            with self.subTest(zone=zone, seconds=True):
                instant = self.REFERENCE_INSTANTS[(zone, self.ZONE_DATES[zone][0])]
                obtained = (
                    format_datetime(context, instant, seconds=True),
                    self.org.format_datetime(instant, seconds=True),
                )
                self._assert_expected(self.EXPECTED_FORMAT_DATETIME, (zone, "seconds"), obtained)

    def test_middleware_activates_org_timezone(self):
        template = Template('{{ value|date:"Y-m-d H:i" }}')

        def render(org, instant):
            request = RequestFactory().get("/")
            request.org = org
            try:
                return TimezoneMiddleware(lambda r: template.render(Context({"value": instant})))(request)
            finally:
                timezone.deactivate()

        for zone in self.ZONES:
            self._use_timezone(zone)

            for day in self.ZONE_DATES[zone]:
                with self.subTest(zone=zone, date=day):
                    rendered = render(self.org, self.REFERENCE_INSTANTS[(zone, day)])
                    self._assert_expected(self.EXPECTED_MIDDLEWARE_DATES, (zone, day), rendered)

        with self.subTest(org=None):
            rendered = render(None, self.REFERENCE_INSTANTS[("Africa/Kigali", "2026-03-08")])
            self._assert_expected(self.EXPECTED_MIDDLEWARE_DATES, ("USER_TIME_ZONE", "2026-03-08"), rendered)

    def test_contact_download_datetimes(self):
        for zone in self.ZONES:
            self._use_timezone(zone)

            for day in self.ZONE_DATES[zone]:
                with self.subTest(zone=zone, date=day):
                    instant = self.REFERENCE_INSTANTS[(zone, day)]
                    contact = self.create_contact(f"Parity {zone} {day}")
                    Contact.objects.filter(id=contact.id).update(
                        created_on=instant - datetime.timedelta(minutes=30),
                        last_seen_on=instant + datetime.timedelta(minutes=30),
                    )

                    with self.mockReadOnly():
                        temp, _ = ContactDownloadByStatusService._generate_xlsx_for_contacts(self.org, [contact.id])

                    sheet = load_workbook(temp.name).worksheets[0]
                    headers = [cell.value for cell in sheet[1]]
                    row = next(sheet.iter_rows(min_row=2, values_only=True))
                    obtained = (row[headers.index("Created On")], row[headers.index("Last Seen On")])

                    contact.delete()

                    self._assert_expected(self.EXPECTED_CONTACT_EXPORT, (zone, day), obtained)

    def test_flow_results_utcoffset(self):
        flow = self.get_flow("color_v13")
        results_url = reverse("flows.flow_results", args=[flow.uuid])
        self.login(self.admin)

        for zone in self.ZONES:
            self._use_timezone(zone)

            for day in self.ZONE_DATES[zone]:
                with self.subTest(zone=zone, date=day):
                    instant = self.REFERENCE_INSTANTS[(zone, day)]
                    offsets = []

                    for moment in (instant - datetime.timedelta(minutes=30), instant + datetime.timedelta(minutes=30)):
                        with patch("temba.flows.views.datetime") as mock_datetime:
                            mock_datetime.now.side_effect = lambda tz, moment=moment: moment.astimezone(tz)
                            response = self.client.get(results_url)

                        offsets.append(response.context["utcoffset"])

                    self._assert_expected(self.EXPECTED_UTCOFFSET, (zone, day), tuple(offsets))

    def test_validate_layers_local_hour(self):
        self.org.proj_uuid = uuid.uuid4()
        self.org.save(update_fields=("proj_uuid",))

        for zone, now in self.LAYER_HOUR_INSTANTS:
            self._use_timezone(zone)

            with self.subTest(zone=zone, now=now.isoformat()):
                with patch("temba.utils.datalake.layer_validation._check_project") as mock_check_project:
                    validate_layers(now, [str(self.org.proj_uuid)])

                checked = [call.args[1:] for call in mock_check_project.call_args_list]
                self._assert_expected(self.EXPECTED_LAYER_HOUR, (zone, now.isoformat()), checked)


class HamlTemplatesCompileTest(TembaTest):
    # template name -> reason, for templates that already fail to compile and must keep failing until fixed
    KNOWN_BROKEN_TEMPLATES: dict[str, str] = {}

    def _discover_haml_templates(self):
        project_dir = Path(settings.PROJECT_DIR).resolve()
        template_dirs = [Path(d) for d in engines["django"].engine.dirs] + [
            Path(d) for d in get_app_template_dirs("templates") if Path(d).resolve().is_relative_to(project_dir)
        ]

        templates = {}
        for template_dir in template_dirs:
            if not template_dir.is_dir():
                continue

            for path in sorted(template_dir.rglob("*.haml")):
                templates.setdefault(path.relative_to(template_dir).as_posix(), path.resolve())

        return templates

    def test_all_haml_templates_compile(self):
        templates = self._discover_haml_templates()

        self.assertIn("frame.haml", templates)
        self.assertIn("includes/nav.haml", templates)

        for name, path in sorted(templates.items()):
            if name in self.KNOWN_BROKEN_TEMPLATES:
                continue

            with self.subTest(template=name):
                try:
                    template = get_template(name)
                except Exception as e:
                    self.fail(f"{type(e).__name__}: {e}")

                self.assertEqual(path, Path(template.origin.name).resolve())

        for name in self.KNOWN_BROKEN_TEMPLATES:
            with self.subTest(template=name):
                with self.assertRaises(Exception):
                    get_template(name)


class TemplateTagTest(TembaTest):
    def test_icon(self):
        from temba.campaigns.models import Campaign
        from temba.triggers.models import Trigger
        from temba.flows.models import Flow
        from temba.utils.templatetags.temba import icon

        campaign = Campaign.create(self.org, self.admin, "Test Campaign", self.create_group("Test group", []))
        flow = Flow.create(self.org, self.admin, "Test Flow")
        trigger = Trigger.objects.create(
            org=self.org, keyword="trigger", flow=flow, created_by=self.admin, modified_by=self.admin
        )

        self.assertEqual("icon-campaign", icon(campaign))
        self.assertEqual("icon-feed", icon(trigger))
        self.assertEqual("icon-flow", icon(flow))
        self.assertEqual("", icon(None))

    def test_format_datetime(self):
        with patch.object(timezone, "now", return_value=datetime.datetime(2015, 9, 15, 0, 0, 0, 0, pytz.UTC)):
            self.org.date_format = "D"
            self.org.save()

            # date without timezone and no user org in context
            test_date = datetime.datetime(2012, 7, 20, 17, 5, 30, 0)
            self.assertEqual("20-07-2012 17:05", format_datetime(dict(), test_date))
            self.assertEqual("20-07-2012 17:05:30", format_datetime(dict(), test_date, seconds=True))

            test_date = datetime.datetime(2012, 7, 20, 17, 5, 30, 0).replace(tzinfo=pytz.utc)
            self.assertEqual("20-07-2012 17:05", format_datetime(dict(), test_date))
            self.assertEqual("20-07-2012 17:05:30", format_datetime(dict(), test_date, seconds=True))

            context = dict(user_org=self.org)

            # date without timezone
            test_date = datetime.datetime(2012, 7, 20, 17, 5, 0, 0)
            self.assertEqual("20-07-2012 19:05", format_datetime(context, test_date))

            test_date = datetime.datetime(2012, 7, 20, 17, 5, 0, 0).replace(tzinfo=pytz.utc)
            self.assertEqual("20-07-2012 19:05", format_datetime(context, test_date))

            # the org has month first configured
            self.org.date_format = "M"
            self.org.save()

            # date without timezone
            test_date = datetime.datetime(2012, 7, 20, 17, 5, 0, 0)
            self.assertEqual("07-20-2012 19:05", format_datetime(context, test_date))

            test_date = datetime.datetime(2012, 7, 20, 17, 5, 0, 0).replace(tzinfo=pytz.utc)
            self.assertEqual("07-20-2012 19:05", format_datetime(context, test_date))

            # the org has year first configured
            self.org.date_format = "Y"
            self.org.save()

            # date without timezone
            test_date = datetime.datetime(2012, 7, 20, 17, 5, 0, 0)
            self.assertEqual("2012-07-20 19:05", format_datetime(context, test_date))

            test_date = datetime.datetime(2012, 7, 20, 17, 5, 0, 0).replace(tzinfo=pytz.utc)
            self.assertEqual("2012-07-20 19:05", format_datetime(context, test_date))

    def test_short_datetime(self):
        with patch.object(timezone, "now", return_value=datetime.datetime(2015, 9, 15, 0, 0, 0, 0, pytz.UTC)):
            self.org.date_format = "D"
            self.org.save()

            context = dict(user_org=self.org)

            # date without timezone
            test_date = datetime.datetime.now()
            modified_now = test_date.replace(hour=17, minute=5, second=30)
            self.assertEqual("19:05", short_datetime(context, modified_now))
            self.assertEqual("19:05:30", short_datetime(context, modified_now, seconds=True))

            # given the time as now, should display as 24 hour time
            now = timezone.now()
            self.assertEqual("08:10", short_datetime(context, now.replace(hour=6, minute=10)))
            self.assertEqual("19:05", short_datetime(context, now.replace(hour=17, minute=5)))

            # given the time beyond 12 hours ago within the same month, should display "DayOfMonth MonthName" eg. "2 Jan"
            test_date = now.replace(day=2)
            self.assertEqual("2 " + test_date.strftime("%b"), short_datetime(context, test_date))

            # last February should still be pretty
            test_date = test_date.replace(month=2)
            self.assertEqual("2 " + test_date.strftime("%b"), short_datetime(context, test_date))

            # but a different year is different
            jan_2 = datetime.datetime(2012, 7, 20, 17, 5, 0, 0).replace(tzinfo=pytz.utc)
            self.assertEqual("20/7/12", short_datetime(context, jan_2))

            # the org has month first configured
            self.org.date_format = "M"
            self.org.save()

            # given the time as now, should display "Hour:Minutes AM|PM" eg. "5:05 pm"
            now = timezone.now()
            modified_now = now.replace(hour=17, minute=5, second=30)
            self.assertEqual("7:05 pm", short_datetime(context, modified_now))
            self.assertEqual("7:05:30 pm", short_datetime(context, modified_now, seconds=True))

            # given the time beyond 12 hours ago within the same month, should display "MonthName DayOfMonth" eg. "Jan 2"
            test_date = now.replace(day=2)
            self.assertEqual(test_date.strftime("%b") + " 2", short_datetime(context, test_date))

            # last February should still be pretty
            test_date = test_date.replace(month=2)
            self.assertEqual(test_date.strftime("%b") + " 2", short_datetime(context, test_date))

            # but a different year is different
            jan_2 = datetime.datetime(2012, 7, 20, 17, 5, 0, 0).replace(tzinfo=pytz.utc)
            self.assertEqual("7/20/12", short_datetime(context, jan_2))

            # the org has year first configured
            self.org.date_format = "Y"
            self.org.save()

            # date without timezone
            test_date = datetime.datetime.now()
            modified_now = test_date.replace(hour=17, minute=5)
            self.assertEqual("19:05", short_datetime(context, modified_now))

            # given the time as now, should display as 24 hour time
            now = timezone.now()
            self.assertEqual("08:10", short_datetime(context, now.replace(hour=6, minute=10)))
            self.assertEqual("19:05", short_datetime(context, now.replace(hour=17, minute=5)))

            # given the time beyond 12 hours ago within the same month, should display "MonthName DayOfMonth" eg. "Jan 2"
            test_date = now.replace(day=2)
            self.assertEqual(test_date.strftime("%b") + " 2", short_datetime(context, test_date))

            # last February should still be pretty
            test_date = test_date.replace(month=2)
            self.assertEqual(test_date.strftime("%b") + " 2", short_datetime(context, test_date))

            # but a different year is different
            jan_2 = datetime.datetime(2012, 7, 20, 17, 5, 0, 0).replace(tzinfo=pytz.utc)
            self.assertEqual("2012/7/20", short_datetime(context, jan_2))


class TemplateTagTestSimple(TestCase):
    def test_format_seconds(self):
        from temba.utils.templatetags.temba import format_seconds

        self.assertIsNone(format_seconds(None))

        # less than a minute
        self.assertEqual("30 sec", format_seconds(30))

        # round down
        self.assertEqual("1 min", format_seconds(89))

        # round up
        self.assertEqual("2 min", format_seconds(100))

    def test_delta(self):
        from temba.utils.templatetags.temba import delta_filter

        # empty
        self.assertEqual("", delta_filter(datetime.timedelta(seconds=0)))

        # in the future
        self.assertEqual("0 seconds", delta_filter(datetime.timedelta(seconds=-10)))

        # some valid times
        self.assertEqual("2 minutes, 40 seconds", delta_filter(datetime.timedelta(seconds=160)))
        self.assertEqual("5 minutes", delta_filter(datetime.timedelta(seconds=300)))
        self.assertEqual("10 minutes, 1 second", delta_filter(datetime.timedelta(seconds=601)))

        # non-delta arg
        self.assertEqual("", delta_filter("Invalid"))

    def test_oxford(self):
        def forloop(idx, total):
            """
            Creates a dict like that available inside a template tag
            """
            return dict(counter0=idx, counter=idx + 1, revcounter=total - idx, last=total == idx + 1)

        # list of two
        self.assertEqual(" and ", oxford(forloop(0, 2)))
        self.assertEqual(".", oxford(forloop(1, 2), "."))

        # list of three
        self.assertEqual(", ", oxford(forloop(0, 3)))
        self.assertEqual(", and ", oxford(forloop(1, 3)))
        self.assertEqual(".", oxford(forloop(2, 3), "."))

        # list of four
        self.assertEqual(", ", oxford(forloop(0, 4)))
        self.assertEqual(", ", oxford(forloop(1, 4)))
        self.assertEqual(", and ", oxford(forloop(2, 4)))
        self.assertEqual(".", oxford(forloop(3, 4), "."))

        with translation.override("es"):
            self.assertEqual(", ", oxford(forloop(0, 3)))
            self.assertEqual(" y ", oxford(forloop(0, 2)))
            self.assertEqual(", y ", oxford(forloop(1, 3)))

        with translation.override("fr"):
            self.assertEqual(", ", oxford(forloop(0, 3)))
            self.assertEqual(" et ", oxford(forloop(0, 2)))
            self.assertEqual(", et ", oxford(forloop(1, 3)))

    def test_to_json(self):
        from temba.utils.templatetags.temba import to_json

        # only works with plain str objects
        self.assertRaises(ValueError, to_json, dict())

        self.assertEqual(to_json(json.dumps({})), 'JSON.parse("{}")')
        self.assertEqual(to_json(json.dumps({"a": 1})), 'JSON.parse("{\\u0022a\\u0022: 1}")')
        self.assertEqual(
            to_json(json.dumps({"special": '"'})),
            'JSON.parse("{\\u0022special\\u0022: \\u0022\\u005C\\u0022\\u0022}")',
        )

        # ecapes special <script>
        self.assertEqual(
            to_json(json.dumps({"special": '<script>alert("XSS");</script>'})),
            'JSON.parse("{\\u0022special\\u0022: \\u0022\\u003Cscript\\u003Ealert(\\u005C\\u0022XSS\\u005C\\u0022)\\u003B\\u003C/script\\u003E\\u0022}")',
        )


class CacheTest(TembaTest):
    def test_get_cacheable_result(self):
        self.create_contact("Bob", phone="1234")

        def calculate():
            return Contact.objects.all().count(), 60

        with self.assertNumQueries(1):
            self.assertEqual(get_cacheable_result("test_contact_count", calculate), 1)  # from db
        with self.assertNumQueries(0):
            self.assertEqual(get_cacheable_result("test_contact_count", calculate), 1)  # from cache

        self.create_contact("Jim", phone="2345")

        with self.assertNumQueries(0):
            self.assertEqual(get_cacheable_result("test_contact_count", calculate), 1)  # not updated

        get_redis_connection().delete("test_contact_count")  # delete from cache for force re-fetch from db

        with self.assertNumQueries(1):
            self.assertEqual(get_cacheable_result("test_contact_count", calculate), 2)  # from db
        with self.assertNumQueries(0):
            self.assertEqual(get_cacheable_result("test_contact_count", calculate), 2)  # from cache

    def test_get_cacheable_attr(self):
        def calculate():
            return "CALCULATED"

        self.assertEqual(get_cacheable_attr(self, "_test_value", calculate), "CALCULATED")
        self._test_value = "CACHED"
        self.assertEqual(get_cacheable_attr(self, "_test_value", calculate), "CACHED")

    def test_incrby_existing(self):
        r = get_redis_connection()
        r.setex("foo", 100, 10)
        r.set("bar", 20)

        incrby_existing("foo", 3, r)  # positive delta
        self.assertEqual(r.get("foo"), b"13")
        self.assertTrue(r.ttl("foo") > 0)

        incrby_existing("foo", -1, r)  # negative delta
        self.assertEqual(r.get("foo"), b"12")
        self.assertTrue(r.ttl("foo") > 0)

        r.setex("foo", 100, 0)
        incrby_existing("foo", 5, r)  # zero val key
        self.assertEqual(r.get("foo"), b"5")
        self.assertTrue(r.ttl("foo") > 0)

        incrby_existing("bar", 5, r)  # persistent key
        self.assertEqual(r.get("bar"), b"25")
        self.assertTrue(r.ttl("bar") < 0)

        incrby_existing("xxx", -2, r)  # non-existent key
        self.assertIsNone(r.get("xxx"))


class EmailTest(TembaTest):
    @override_settings(SEND_EMAILS=True)
    def test_send_simple_email(self):
        send_simple_email(["recipient@bar.com"], "Test Subject", "Test Body")
        self.assertOutbox(0, settings.DEFAULT_FROM_EMAIL, "Test Subject", "Test Body", ["recipient@bar.com"])

        send_simple_email(["recipient@bar.com"], "Test Subject", "Test Body", from_email="no-reply@foo.com")
        self.assertOutbox(1, "no-reply@foo.com", "Test Subject", "Test Body", ["recipient@bar.com"])

    def test_is_valid_address(self):
        self.VALID_EMAILS = [
            # Cases from https://en.wikipedia.org/wiki/Email_address
            "prettyandsimple@example.com",
            "very.common@example.com",
            "disposable.style.email.with+symbol@example.com",
            "other.email-with-dash@example.com",
            "x@example.com",
            '"much.more unusual"@example.com',
            '"very.unusual.@.unusual.com"@example.com'
            '"very.(),:;<>[]".VERY."very@\\ "very".unusual"@strange.example.com',
            "example-indeed@strange-example.com",
            "#!$%&'*+-/=?^_`{}|~@example.org",
            '"()<>[]:,;@\\"!#$%&\'-/=?^_`{}| ~.a"@example.org' '" "@example.org',
            "example@localhost",
            "example@s.solutions",
            # Cases from Django tests
            "email@here.com",
            "weirder-email@here.and.there.com",
            "email@[127.0.0.1]",
            "email@[2001:dB8::1]",
            "email@[2001:dB8:0:0:0:0:0:1]",
            "email@[::fffF:127.0.0.1]",
            "example@valid-----hyphens.com",
            "example@valid-with-hyphens.com",
            "test@domain.with.idn.tld.उदाहरण.परीक्षा",
            "email@localhost",
            '"test@test"@example.com',
            "example@atm.%s" % ("a" * 63),
            "example@%s.atm" % ("a" * 63),
            "example@%s.%s.atm" % ("a" * 63, "b" * 10),
            '"\\\011"@here.com',
            "a@%s.us" % ("a" * 63),
        ]

        self.INVALID_EMAILS = [
            # Cases from https://en.wikipedia.org/wiki/Email_address
            None,
            "",
            "abc",
            "a@b",
            " @ .c",
            "a @b.c",
            "{@flow.email}",
            "Abc.example.com",
            "A@b@c@example.com",
            r'a"b(c)d,e:f;g<h>i[j\k]l@example.com'
            'just"not"right@example.com'
            'this is"not\allowed@example.com'
            r'this\ still"not\\allowed@example.com'
            "1234567890123456789012345678901234567890123456789012345678901234+x@example.com"
            "john..doe@example.com"
            "john.doe@example..com"
            # Cases from Django tests
            "example@atm.%s" % ("a" * 64),
            "example@%s.atm.%s" % ("b" * 64, "a" * 63),
            None,
            "",
            "abc",
            "abc@",
            "abc@bar",
            "a @x.cz",
            "abc@.com",
            "something@@somewhere.com",
            "email@127.0.0.1",
            "email@[127.0.0.256]",
            "email@[2001:db8::12345]",
            "email@[2001:db8:0:0:0:0:1]",
            "email@[::ffff:127.0.0.256]",
            "example@invalid-.com",
            "example@-invalid.com",
            "example@invalid.com-",
            "example@inv-.alid-.com",
            "example@inv-.-alid.com",
            'test@example.com\n\n<script src="x.js">',
            # Quoted-string format (CR not allowed)
            '"\\\012"@here.com',
            "trailingdot@shouldfail.com.",
            # Max length of domain name labels is 63 characters per RFC 1034.
            "a@%s.us" % ("a" * 64),
            # Trailing newlines in username or domain not allowed
            "a@b.com\n",
            "a\n@b.com",
            '"test@test"\n@example.com',
            "a@[127.0.0.1]\n",
        ]

        for email in self.VALID_EMAILS:
            self.assertTrue(is_valid_address(email), "FAILED: %s should be a valid email" % email)

        for email in self.INVALID_EMAILS:
            self.assertFalse(is_valid_address(email), "FAILED: %s should be an invalid email" % email)


class JsonTest(TembaTest):
    def test_encode_decode(self):
        # create a time that has a set millisecond
        now = timezone.now().replace(microsecond=1000)

        # our dictionary to encode
        source = dict(name="Date Test", age=Decimal("10"), now=now)

        # encode it
        encoded = json.dumps(source)

        self.assertEqual(
            json.loads(encoded), {"name": "Date Test", "age": Decimal("10"), "now": json.encode_datetime(now)}
        )

        # try it with a microsecond of 0 instead
        source["now"] = timezone.now().replace(microsecond=0)

        # encode it
        encoded = json.dumps(source)

        # test that we throw with unknown types
        with self.assertRaises(TypeError):
            json.dumps(dict(foo=Exception("invalid")))


class CeleryTest(TembaTest):
    @patch("redis.client.StrictRedis.lock")
    @patch("redis.client.StrictRedis.get")
    def test_nonoverlapping_task(self, mock_redis_get, mock_redis_lock):
        mock_redis_get.return_value = None
        task_calls = []

        @nonoverlapping_task()
        def test_task1(foo, bar):
            task_calls.append("1-%d-%d" % (foo, bar))

        @nonoverlapping_task(name="task2", time_limit=100)
        def test_task2(foo, bar):
            task_calls.append("2-%d-%d" % (foo, bar))

        @nonoverlapping_task(name="task3", time_limit=100, lock_key="test_key", lock_timeout=55)
        def test_task3(foo, bar):
            task_calls.append("3-%d-%d" % (foo, bar))

        self.assertIsInstance(test_task1, Task)
        self.assertIsInstance(test_task2, Task)
        self.assertEqual(test_task2.name, "task2")
        self.assertEqual(test_task2.time_limit, 100)
        self.assertIsInstance(test_task3, Task)
        self.assertEqual(test_task3.name, "task3")
        self.assertEqual(test_task3.time_limit, 100)

        test_task1(11, 12)
        test_task2(21, bar=22)
        test_task3(foo=31, bar=32)

        mock_redis_get.assert_any_call("celery-task-lock:test_task1")
        mock_redis_get.assert_any_call("celery-task-lock:task2")
        mock_redis_get.assert_any_call("test_key")
        mock_redis_lock.assert_any_call("celery-task-lock:test_task1", timeout=900)
        mock_redis_lock.assert_any_call("celery-task-lock:task2", timeout=100)
        mock_redis_lock.assert_any_call("test_key", timeout=55)

        self.assertEqual(task_calls, ["1-11-12", "2-21-22", "3-31-32"])

        # simulate task being already running
        mock_redis_get.reset_mock()
        mock_redis_get.return_value = "xyz"
        mock_redis_lock.reset_mock()

        # try to run again
        test_task1(13, 14)

        # check that task is skipped
        mock_redis_get.assert_called_once_with("celery-task-lock:test_task1")
        self.assertEqual(mock_redis_lock.call_count, 0)
        self.assertEqual(task_calls, ["1-11-12", "2-21-22", "3-31-32"])

    @patch("redis.client.StrictRedis.lock")
    @patch("redis.client.StrictRedis.get")
    def test_nonoverlapping_task_lock_expired_on_release(self, mock_redis_get, mock_redis_lock):
        mock_redis_get.return_value = None
        task_calls = []

        mock_lock = MagicMock()
        mock_lock.__enter__ = MagicMock(return_value=mock_lock)
        mock_lock.__exit__ = MagicMock(side_effect=LockNotOwnedError("Cannot release a lock that's no longer owned"))
        mock_redis_lock.return_value = mock_lock

        @nonoverlapping_task()
        def test_task(foo, bar):
            task_calls.append("called")

        test_task(1, 2)

        self.assertEqual(task_calls, ["called"])


class ModelsTest(TembaTest):
    def test_require_update_fields(self):
        contact = self.create_contact("Bob", urns=["twitter:bobby"])
        flow = self.get_flow("color")
        run = FlowRun.objects.create(org=self.org, flow=flow, contact=contact)

        # we can save if we specify update_fields
        run.modified_on = timezone.now()
        run.save(update_fields=("modified_on",))

        # but not without
        with self.assertRaises(ValueError):
            run.modified_on = timezone.now()
            run.save()

    def test_chunk_list(self):
        curr = 0
        for chunk in chunk_list(range(100), 7):
            batch_curr = curr
            for item in chunk:
                self.assertEqual(item, curr)
                curr += 1

            # again to make sure things work twice
            curr = batch_curr
            for item in chunk:
                self.assertEqual(item, curr)
                curr += 1

        self.assertEqual(curr, 100)

    def test_patch_queryset_count(self):
        self.create_contact("Ann", urns=["twitter:ann"])
        self.create_contact("Bob", urns=["twitter:bob"])

        with self.assertNumQueries(0):
            qs = Contact.objects.all()
            patch_queryset_count(qs, lambda: 33)

            self.assertEqual(qs.count(), 33)


class ExportTest(TembaTest):
    def setUp(self):
        super().setUp()

        self.group = self.create_group("New contacts", [])
        self.task = ExportContactsTask.objects.create(
            org=self.org, group=self.group, created_by=self.admin, modified_by=self.admin
        )

    def test_prepare_value(self):
        self.assertEqual(self.task.prepare_value(None), "")
        self.assertEqual(self.task.prepare_value("=()"), "'=()")  # escape formulas
        self.assertEqual(self.task.prepare_value(123), "123")
        self.assertEqual(self.task.prepare_value(True), True)
        self.assertEqual(self.task.prepare_value(False), False)

        dt = pytz.timezone("Africa/Nairobi").localize(datetime.datetime(2017, 2, 7, 15, 41, 23, 123_456))
        self.assertEqual(self.task.prepare_value(dt), datetime.datetime(2017, 2, 7, 14, 41, 23, 0))

    def test_task_status(self):
        self.assertEqual(self.task.status, ExportContactsTask.STATUS_PENDING)

        self.task.perform()

        self.assertEqual(self.task.status, ExportContactsTask.STATUS_COMPLETE)

        task2 = ExportContactsTask.objects.create(
            org=self.org, group=self.group, created_by=self.admin, modified_by=self.admin
        )

        # if task throws exception, will be marked as failed
        with patch.object(task2, "write_export") as mock_write_export:
            mock_write_export.side_effect = ValueError("Problem!")

            with self.assertRaises(Exception):
                task2.perform()

            self.assertEqual(task2.status, ExportContactsTask.STATUS_FAILED)

    @patch("temba.utils.export.BaseExportTask.MAX_EXCEL_ROWS", new_callable=PropertyMock)
    def test_tableexporter_xls(self, mock_max_rows):
        test_max_rows = 1500
        mock_max_rows.return_value = test_max_rows

        cols = []
        for i in range(32):
            cols.append("Column %d" % i)

        extra_cols = []
        for i in range(16):
            extra_cols.append("Extra Column %d" % i)

        exporter = TableExporter(self.task, "test", cols + extra_cols)

        values = []
        for i in range(32):
            values.append("Value %d" % i)

        extra_values = []
        for i in range(16):
            extra_values.append("Extra Value %d" % i)

        # write out 1050000 rows, that'll make two sheets
        for i in range(test_max_rows + 200):
            exporter.write_row(values + extra_values)

        temp_file, file_ext = exporter.save_file()
        workbook = load_workbook(filename=temp_file.name)

        self.assertEqual(2, len(workbook.worksheets))

        # check our sheet 1 values
        sheet1 = workbook.worksheets[0]

        rows = tuple(sheet1.rows)

        self.assertEqual(cols + extra_cols, [cell.value for cell in rows[0]])
        self.assertEqual(values + extra_values, [cell.value for cell in rows[1]])

        self.assertEqual(test_max_rows, len(list(sheet1.rows)))
        self.assertEqual(32 + 16, len(list(sheet1.columns)))

        sheet2 = workbook.worksheets[1]
        rows = tuple(sheet2.rows)
        self.assertEqual(cols + extra_cols, [cell.value for cell in rows[0]])
        self.assertEqual(values + extra_values, [cell.value for cell in rows[1]])

        self.assertEqual(200 + 2, len(list(sheet2.rows)))
        self.assertEqual(32 + 16, len(list(sheet2.columns)))

        os.unlink(temp_file.name)


class MiddlewareTest(TembaTest):
    def test_org(self):
        response = self.client.get(reverse("public.public_index"))
        self.assertFalse(response.has_header("X-Temba-Org"))

        self.login(self.superuser)

        response = self.client.get(reverse("public.public_index"))
        self.assertFalse(response.has_header("X-Temba-Org"))

        self.login(self.admin)

        response = self.client.get(reverse("public.public_index"))
        self.assertEqual(response["X-Temba-Org"], str(self.org.id))

    def test_branding(self):
        response = self.client.get(reverse("public.public_index"))
        self.assertEqual(response.context["request"].branding, settings.BRANDING["rapidpro.io"])

    def test_redirect(self):
        self.assertNotRedirect(self.client.get(reverse("public.public_index")), None)

        # now set our brand to redirect
        branding = copy.deepcopy(settings.BRANDING)
        branding["rapidpro.io"]["redirect"] = "/redirect"
        with self.settings(BRANDING=branding):
            self.assertRedirect(self.client.get(reverse("public.public_index")), "/redirect")

    def test_language(self):
        def assert_text(text: str):
            self.assertContains(self.client.get(reverse("public.public_index")), text)

        # default is English
        assert_text("Visually build nationally scalable mobile applications")

        # can be overridden in Django settings
        with override_settings(DEFAULT_LANGUAGE="es"):
            assert_text("Crea visualmente aplicaciones móviles")

        # if we have an authenticated user, their setting takes priority
        self.login(self.admin)

        user_settings = self.admin.get_settings()
        user_settings.language = "fr"
        user_settings.save(update_fields=("language",))

        assert_text("Créez visuellement des applications mobiles")


class PreDeployTest(TembaTest):
    def test_command(self):
        buffer = io.StringIO()
        call_command("pre_deploy", stdout=buffer)

        self.assertEqual("", buffer.getvalue())

        ExportContactsTask.create(self.org, self.admin)
        ExportContactsTask.create(self.org, self.admin)

        buffer = io.StringIO()
        call_command("pre_deploy", stdout=buffer)

        self.assertEqual(
            "WARNING: there are 2 unfinished tasks of type contact-export. Last one started 0\xa0minutes ago.\n",
            buffer.getvalue(),
        )


class JsonModelTestDefaultNull(models.Model):
    field = JSONAsTextField(default=dict, null=True)


class JsonModelTestDefault(models.Model):
    field = JSONAsTextField(default=dict, null=False)


class JsonModelTestNull(models.Model):
    field = JSONAsTextField(null=True)


class TestJSONAsTextField(TestCase):
    def test_invalid_default(self):
        class InvalidJsonModel(models.Model):
            field = JSONAsTextField(default={})

        model = InvalidJsonModel()
        self.assertEqual(
            model.check(),
            [
                checks.Warning(
                    msg=(
                        "JSONAsTextField default should be a callable instead of an instance so that it's not shared "
                        "between all field instances."
                    ),
                    hint="Use a callable instead, e.g., use `dict` instead of `{}`.",
                    obj=InvalidJsonModel._meta.get_field("field"),
                    id="postgres.E003",
                )
            ],
        )

    def test_to_python(self):
        field = JSONAsTextField(default=dict)

        self.assertEqual(field.to_python({}), {})

        self.assertEqual(field.to_python("{}"), {})

    def test_default_with_null(self):
        model = JsonModelTestDefaultNull()
        model.save()
        model.refresh_from_db()

        # the field in the database is null, and we have set the default value so we get the default value
        self.assertEqual(model.field, {})

        with connection.cursor() as cur:
            cur.execute("select * from utils_jsonmodeltestdefaultnull")

            data = cur.fetchall()
        # but in the database the field is saved as null
        self.assertEqual(data[0][1], None)

    def test_default_without_null(self):
        model = JsonModelTestDefault()
        model.save()
        model.refresh_from_db()

        # the field in the database saves the default value, and we get the default value back
        self.assertEqual(model.field, {})

        with connection.cursor() as cur:
            cur.execute("select * from utils_jsonmodeltestdefault")

            data = cur.fetchall()
        # and in the database the field saved as default value
        self.assertEqual(data[0][1], "{}")

    def test_invalid_field_values(self):
        model = JsonModelTestDefault()
        model.field = "53"
        self.assertRaises(ValueError, model.save)

        model.field = 34
        self.assertRaises(ValueError, model.save)

        model.field = ""
        self.assertRaises(ValueError, model.save)

    def test_invalid_unicode(self):
        # invalid unicode escape sequences are stripped out
        model = JsonModelTestDefault()
        model.field = {"foo": "bar\u0000"}
        model.save()

        self.assertEqual({"foo": "bar"}, JsonModelTestDefault.objects.first().field)

    def test_write_None_value(self):
        model = JsonModelTestDefault()
        # assign None (null) value to the field
        model.field = None

        self.assertRaises(Exception, model.save)

    def test_read_values_db(self):
        with connection.cursor() as cur:
            # read a NULL as None
            cur.execute("DELETE FROM utils_jsonmodeltestnull")
            cur.execute("INSERT INTO utils_jsonmodeltestnull (field) VALUES (%s)", (None,))
            self.assertEqual(JsonModelTestNull.objects.first().field, None)

            # read JSON object as dict
            cur.execute("DELETE FROM utils_jsonmodeltestdefault")
            cur.execute("INSERT INTO utils_jsonmodeltestdefault (field) VALUES (%s)", ('{"foo": "bar"}',))
            self.assertEqual({"foo": "bar"}, JsonModelTestDefault.objects.first().field)

    def test_jsonb_columns(self):
        with connection.cursor() as cur:
            # simulate field being converted to actual JSONB
            cur.execute("DELETE FROM utils_jsonmodeltestdefault")
            cur.execute("INSERT INTO utils_jsonmodeltestdefault (field) VALUES (%s)", ('{"foo": "bar"}',))
            cur.execute("ALTER TABLE utils_jsonmodeltestdefault ALTER COLUMN field TYPE jsonb USING field::jsonb;")

            obj = JsonModelTestDefault.objects.first()
            self.assertEqual({"foo": "bar"}, obj.field)

            obj.field = {"zed": "doh"}
            obj.save()

            self.assertEqual({"zed": "doh"}, JsonModelTestDefault.objects.first().field)

    def test_invalid_field_values_db(self):
        with connection.cursor() as cur:
            cur.execute("DELETE FROM utils_jsonmodeltestdefault")
            cur.execute("INSERT INTO utils_jsonmodeltestdefault (field) VALUES (%s)", ("53",))
            self.assertRaises(ValueError, JsonModelTestDefault.objects.first)

            cur.execute("DELETE FROM utils_jsonmodeltestdefault")
            cur.execute("INSERT INTO utils_jsonmodeltestdefault (field) VALUES (%s)", ("None",))
            self.assertRaises(ValueError, JsonModelTestDefault.objects.first)

            cur.execute("DELETE FROM utils_jsonmodeltestdefault")
            cur.execute("INSERT INTO utils_jsonmodeltestdefault (field) VALUES (%s)", ("null",))
            self.assertRaises(ValueError, JsonModelTestDefault.objects.first)

            # simulate field being something non-JSON at db-level
            cur.execute("DELETE FROM utils_jsonmodeltestdefault")
            cur.execute("INSERT INTO utils_jsonmodeltestdefault (field) VALUES (%s)", ("1234",))
            cur.execute("ALTER TABLE utils_jsonmodeltestdefault ALTER COLUMN field TYPE int USING field::int;")
            self.assertRaises(ValueError, JsonModelTestDefault.objects.first)


class TestJSONField(TembaTest):
    def test_jsonfield_decimal_encoding(self):
        contact = self.create_contact("Xavier", phone="+5939790990001")

        contact.fields = {"1eaf5c91-8d56-4ca0-8e00-9b1c0b12e722": {"number": Decimal("123.4567890")}}
        contact.save(update_fields=("fields",))

        contact.refresh_from_db()
        self.assertEqual(contact.fields, {"1eaf5c91-8d56-4ca0-8e00-9b1c0b12e722": {"number": Decimal("123.4567890")}})


class LanguagesTest(TembaTest):
    def test_get_name(self):
        with override_settings(NON_ISO6391_LANGUAGES={"acx", "frc", "kir"}):
            languages.reload()
            self.assertEqual("French", languages.get_name("fra"))
            self.assertEqual("Arabic (Omani, ISO-639-3)", languages.get_name("acx"))  # name is overridden
            self.assertEqual("Cajun French", languages.get_name("frc"))  # non ISO-639-1 lang explicitly included
            self.assertEqual("Kyrgyz", languages.get_name("kir"))

            self.assertEqual("", languages.get_name("cpi"))  # not in our allowed languages
            self.assertEqual("", languages.get_name("xyz"))

            # should strip off anything after an open paren or semicolon
            self.assertEqual("Haitian", languages.get_name("hat"))

        languages.reload()

    def test_search_by_name(self):
        # check that search returns results and in the proper order
        self.assertEqual(
            [
                {"value": "afr", "name": "Afrikaans"},
                {"value": "fra", "name": "French"},
                {"value": "fry", "name": "Western Frisian"},
            ],
            languages.search_by_name("Fr"),
        )

        # usually only return ISO-639-1 languages but can add inclusions in settings
        with override_settings(NON_ISO6391_LANGUAGES={"afr", "afb", "acx", "frc"}):
            languages.reload()

            # order is based on name rather than code
            self.assertEqual(
                [
                    {"value": "afr", "name": "Afrikaans"},
                    {"value": "frc", "name": "Cajun French"},
                    {"value": "fra", "name": "French"},
                    {"value": "fry", "name": "Western Frisian"},
                ],
                languages.search_by_name("Fr"),
            )

            # searching and ordering uses overridden names
            self.assertEqual(
                [
                    {"value": "ara", "name": "Arabic"},
                    {"value": "afb", "name": "Arabic (Gulf, ISO-639-3)"},
                    {"value": "acx", "name": "Arabic (Omani, ISO-639-3)"},
                ],
                languages.search_by_name("Arabic"),
            )

        languages.reload()

    def alpha2_to_alpha3(self):
        self.assertEqual("eng", languages.alpha2_to_alpha3("en"))
        self.assertEqual("eng", languages.alpha2_to_alpha3("en-us"))
        self.assertEqual("spa", languages.alpha2_to_alpha3("es"))
        self.assertIsNone(languages.alpha2_to_alpha3("xx"))


class MatchersTest(TembaTest):
    def test_string(self):
        self.assertEqual("abc", matchers.String())
        self.assertEqual("", matchers.String())
        self.assertNotEqual(None, matchers.String())
        self.assertNotEqual(123, matchers.String())

        self.assertEqual("abc", matchers.String(pattern=r"\w{3}$"))
        self.assertNotEqual("ab", matchers.String(pattern=r"\w{3}$"))
        self.assertNotEqual("abcd", matchers.String(pattern=r"\w{3}$"))

    def test_isodate(self):
        self.assertEqual("2013-02-01T07:08:09.100000+04:30", matchers.ISODate())
        self.assertEqual("2018-02-21T20:34:07.198537686Z", matchers.ISODate())
        self.assertEqual("2018-02-21T20:34:07.19853768Z", matchers.ISODate())
        self.assertEqual("2018-02-21T20:34:07.198Z", matchers.ISODate())
        self.assertEqual("2018-02-21T20:34:07Z", matchers.ISODate())
        self.assertEqual("2013-02-01T07:08:09.100000Z", matchers.ISODate())
        self.assertNotEqual(None, matchers.ISODate())
        self.assertNotEqual("abc", matchers.ISODate())

    def test_uuid4string(self):
        self.assertEqual("85ECBE45-E2DF-4785-8FC8-16FA941E0A79", matchers.UUID4String())
        self.assertEqual("85ecbe45-e2df-4785-8fc8-16fa941e0a79", matchers.UUID4String())
        self.assertNotEqual(None, matchers.UUID4String())
        self.assertNotEqual("abc", matchers.UUID4String())

    def test_dict(self):
        self.assertEqual({}, matchers.Dict())
        self.assertEqual({"a": "b"}, matchers.Dict())
        self.assertNotEqual(None, matchers.Dict())
        self.assertNotEqual([], matchers.Dict())


class NonBlockingLockTest(TestCase):
    def test_nonblockinglock(self):
        with NonBlockingLock(redis=get_redis_connection(), name="test_nonblockinglock", timeout=5) as lock:
            # we are able to get the initial lock
            self.assertTrue(lock.acquired)

            with NonBlockingLock(redis=get_redis_connection(), name="test_nonblockinglock", timeout=5) as lock:
                # but we are not able to get it the second time
                self.assertFalse(lock.acquired)
                # we need to terminate the execution
                lock.exit_if_not_locked()

        def raise_exception():
            with NonBlockingLock(redis=get_redis_connection(), name="test_nonblockinglock", timeout=5) as lock:
                if not lock.acquired:
                    raise LockNotAcquiredException

                raise Exception

        # any other exceptions are handled as usual
        self.assertRaises(Exception, raise_exception)


class JSONTest(TestCase):
    def test_json(self):
        self.assertEqual(OrderedDict({"one": 1, "two": Decimal("0.2")}), json.loads('{"one": 1, "two": 0.2}'))
        self.assertEqual(
            '{"dt": "2018-08-27T20:41:28.123Z"}',
            json.dumps({"dt": datetime.datetime(2018, 8, 27, 20, 41, 28, 123000, tzinfo=pytz.UTC)}),
        )


class AnalyticsTest(SmartminTest):
    def setUp(self):
        super().setUp()

        random.seed(1)

        # create org and user stubs
        self.org = SimpleNamespace(
            id=1000, name="Some Org", brand="Some Brand", created_on=timezone.now(), account_value=lambda: 1000
        )

        self.admin = MagicMock()
        self.admin.username = "admin@example.com"
        self.admin.first_name = ""
        self.admin.last_name = ""
        self.admin.email = "admin@example.com"
        self.admin.is_authenticated = True

        self.intercom_mock = MagicMock()
        temba.utils.analytics._intercom = self.intercom_mock

        self.crisp_mock = MagicMock()
        temba.utils.analytics._crisp = self.crisp_mock

        temba.utils.analytics.init_analytics()

    def test_identify_intercom_exception(self):
        self.intercom_mock.users.create.side_effect = Exception("Kimi says bwoah...")

        with patch("temba.utils.analytics.logger") as mocked_logging:
            temba.utils.analytics.identify(self.admin, {"slug": "test", "host": "rapidpro.io"}, self.org)

        mocked_logging.error.assert_called_with("error posting to intercom", exc_info=True)

    def test_identify(self):
        self.crisp_mock.website.get_people_profile.side_effect = Exception("No Profile")
        temba.utils.analytics.identify(self.admin, {"slug": "test", "host": "rapidpro.io"}, self.org)

        # assert mocks
        self.intercom_mock.users.create.assert_called_with(
            custom_attributes={
                "brand": "test",
                "segment": mock.ANY,
                "org": self.org.name,
                "paid": self.org.account_value(),
            },
            email=self.admin.email,
            name=" ",
        )

        self.assertListEqual(
            self.intercom_mock.users.create.return_value.companies,
            [
                {
                    "company_id": self.org.id,
                    "name": self.org.name,
                    "created_at": mock.ANY,
                    "custom_attributes": {"brand": self.org.brand, "org_id": self.org.id},
                }
            ],
        )

        # did we actually call save?
        self.intercom_mock.users.save.assert_called_once()
        self.crisp_mock.website.add_new_people_profile.assert_called_with(
            self.crisp_mock.website_id,
            {
                "person": {"nickname": " "},
                "company": {
                    "name": "Some Org",
                    "url": "https://rapidpro.io/org/update/1000/",
                    "domain": "rapidpro.io/org/update/1000",
                },
                "segments": ["test", "random-3"],
                "email": "admin@example.com",
            },
        )

        # now identify when there is an existing profile
        self.crisp_mock = MagicMock()
        temba.utils.analytics._crisp = self.crisp_mock
        temba.utils.analytics.identify(self.admin, {"slug": "test", "host": "rapidpro.io"}, self.org)

        self.crisp_mock.website.update_people_profile.assert_called_with(
            self.crisp_mock.website_id,
            self.admin.email,
            {
                "person": {"nickname": " "},
                "company": {
                    "name": "Some Org",
                    "url": "https://rapidpro.io/org/update/1000/",
                    "domain": "rapidpro.io/org/update/1000",
                },
                "segments": mock.ANY,
            },
        )

    def test_track(self):
        temba.utils.analytics.track(self.admin, "temba.flow_created", properties={"name": "My Flow"})

        self.intercom_mock.events.create.assert_called_with(
            event_name="temba.flow_created",
            created_at=mock.ANY,
            email=self.admin.username,
            metadata={"name": "My Flow"},
        )

        self.crisp_mock.website.add_people_event.assert_called_with(
            self.crisp_mock.website_id,
            self.admin.username,
            {"color": "blue", "text": "temba.flow_created", "data": {"name": "My Flow"}},
        )

        # different events get different colors in crisp
        temba.utils.analytics.track(self.admin, "temba.user_signup")
        self.crisp_mock.website.add_people_event.assert_called_with(
            self.crisp_mock.website_id,
            self.admin.username,
            {"color": "green", "text": "temba.user_signup", "data": {}},
        )

        # test None is removed
        temba.utils.analytics.track(
            self.admin,
            "temba.flow_broadcast",
            dict(contacts=1, groups=0, query=None),
        )

        self.crisp_mock.website.add_people_event.assert_called_with(
            self.crisp_mock.website_id,
            self.admin.username,
            {"color": "grey", "text": "temba.flow_broadcast", "data": {"contacts": 1, "groups": 0}},
        )

    def test_track_not_anon_user(self):
        anon = AnonymousUser()
        result = temba.utils.analytics.track(anon, "test event", properties={"plan": "free"})

        self.assertIsNone(result)

        self.intercom_mock.events.create.assert_not_called()

    def test_track_intercom_exception(self):
        self.intercom_mock.events.create.side_effect = Exception("It's raining today")

        with patch("temba.utils.analytics.logger") as mocked_logging:
            temba.utils.analytics.track(self.admin, "test event", properties={"plan": "free"})

        mocked_logging.error.assert_called_with("error posting to intercom", exc_info=True)

    def test_consent_missing_user(self):
        self.intercom_mock.users.find.return_value = None
        temba.utils.analytics.change_consent(self.admin.email, consent=True)

        self.intercom_mock.users.create.assert_called_with(
            email=self.admin.email, custom_attributes=dict(consent=True, consent_changed=mock.ANY)
        )

    def test_consent_invalid_user_decline(self):
        self.intercom_mock.users.find.return_value = None
        temba.utils.analytics.change_consent(self.admin.email, consent=False)

        self.intercom_mock.users.create.assert_not_called()
        self.intercom_mock.users.delete.assert_not_called()

    def test_consent_valid_user(self):
        # valid user which did not consent
        self.intercom_mock.users.find.return_value = MagicMock(custom_attributes={"consent": False})
        self.crisp_mock.website.get_people_profile.return_value = {"segments": []}

        temba.utils.analytics.change_consent(self.admin.email, consent=True)

        self.intercom_mock.users.create.assert_called_with(
            email=self.admin.email, custom_attributes=dict(consent=True, consent_changed=mock.ANY)
        )

        self.crisp_mock.website.update_people_profile.assert_called_with(
            self.crisp_mock.website_id,
            "admin@example.com",
            {"segments": ["consented"]},
        )

    def test_consent_valid_user_already_consented(self):
        # valid user which did not consent
        self.intercom_mock.users.find.return_value = MagicMock(custom_attributes={"consent": True})

        temba.utils.analytics.change_consent(self.admin.email, consent=True)

        self.intercom_mock.users.create.assert_not_called()

    def test_consent_valid_user_decline(self):
        # valid user which did not consent
        self.intercom_mock.users.find.return_value = MagicMock(custom_attributes={"consent": False})
        self.crisp_mock.website.get_people_profile.return_value = {"segments": ["random-3", "consented"]}
        self.crisp_mock.website.get_people_data.return_value = {"data": {}}

        temba.utils.analytics.change_consent(self.admin.email, consent=False)

        self.intercom_mock.users.create.assert_called_with(
            email=self.admin.email, custom_attributes=dict(consent=False, consent_changed=mock.ANY)
        )
        self.intercom_mock.users.delete.assert_called_with(mock.ANY)

        self.crisp_mock.website.save_people_data.assert_called_with(
            self.crisp_mock.website_id, self.admin.email, {"data": {"consent_changed": mock.ANY}}
        )

    def test_consent_exception(self):
        self.intercom_mock.users.find.side_effect = Exception("Kimi says bwoah...")

        with patch("temba.utils.analytics.logger") as mocked_logging:
            temba.utils.analytics.change_consent(self.admin.email, consent=False)

        mocked_logging.error.assert_called_with("error posting to intercom", exc_info=True)

    def test_get_intercom_user(self):
        temba.utils.analytics.get_intercom_user(email="an email")

        self.intercom_mock.users.find.assert_called_with(email="an email")

    def test_get_intercom_user_resourcenotfound(self):
        self.intercom_mock.users.find.side_effect = intercom.errors.ResourceNotFound

        result = temba.utils.analytics.get_intercom_user(email="an email")

        self.assertIsNone(result)

    def test_set_orgs_invalid_user(self):
        self.intercom_mock.users.find.return_value = None

        temba.utils.analytics.set_orgs(email="an email", all_orgs=[self.org])

        self.intercom_mock.users.find.assert_called_with(email="an email")
        self.intercom_mock.users.save.assert_not_called()

    def test_set_orgs_valid_user_same_company(self):
        intercom_user = MagicMock(companies=[MagicMock(company_id=self.org.id)])
        self.intercom_mock.users.find.return_value = intercom_user

        temba.utils.analytics.set_orgs(email="an email", all_orgs=[self.org])

        self.intercom_mock.users.find.assert_called_with(email="an email")

        self.assertEqual(intercom_user.companies, [{"company_id": self.org.id, "name": self.org.name}])

        self.intercom_mock.users.save.assert_called_with(mock.ANY)

    def test_set_orgs_valid_user_new_company(self):
        intercom_user = MagicMock(companies=[MagicMock(company_id=-1), MagicMock(company_id=self.org.id)])
        self.intercom_mock.users.find.return_value = intercom_user

        temba.utils.analytics.set_orgs(email="an email", all_orgs=[self.org])

        self.intercom_mock.users.find.assert_called_with(email="an email")

        self.assertListEqual(
            intercom_user.companies,
            [{"company_id": self.org.id, "name": self.org.name}, {"company_id": -1, "remove": True}],
        )

        self.intercom_mock.users.save.assert_called_with(mock.ANY)

    def test_set_orgs_valid_user_without_a_company(self):
        intercom_user = MagicMock(companies=[MagicMock(company_id=-1), MagicMock(company_id=self.org.id)])
        self.intercom_mock.users.find.return_value = intercom_user

        # we are not setting any org for the user
        temba.utils.analytics.set_orgs(email="an email", all_orgs=[])

        self.intercom_mock.users.find.assert_called_with(email="an email")

        self.assertListEqual(
            intercom_user.companies, [{"company_id": -1, "remove": True}, {"company_id": self.org.id, "remove": True}]
        )

        self.intercom_mock.users.save.assert_called_with(mock.ANY)

    def test_identify_org_empty_attributes(self):
        result = temba.utils.analytics.identify_org(org=self.org, attributes=None)

        self.assertIsNone(result)

        self.intercom_mock.companies.create.assert_called_with(
            company_id=self.org.id,
            created_at=mock.ANY,
            custom_attributes={"brand": self.org.brand, "org_id": self.org.id},
            name=self.org.name,
        )

    def test_identify_org_with_attributes(self):
        attributes = dict(
            website="https://example.com",
            industry="Mining",
            monthly_spend="a lot",
            this_is_not_an_intercom_attribute="or is it?",
        )

        result = temba.utils.analytics.identify_org(org=self.org, attributes=attributes)

        self.assertIsNone(result)

        self.intercom_mock.companies.create.assert_called_with(
            company_id=self.org.id,
            created_at=mock.ANY,
            custom_attributes={
                "brand": self.org.brand,
                "org_id": self.org.id,
                "this_is_not_an_intercom_attribute": "or is it?",
            },
            name=self.org.name,
            website="https://example.com",
            industry="Mining",
            monthly_spend="a lot",
        )


class IDSliceQuerySetTest(TembaTest):
    def test_fields(self):
        # if we don't specify fields, we fetch *
        users = IDSliceQuerySet(User, [self.user.id, self.editor.id], offset=0, total=3)

        self.assertEqual(
            f"""SELECT t.* FROM auth_user t JOIN (VALUES (1, {self.user.id}), (2, {self.editor.id})) tmp_resultset (seq, model_id) ON t.id = tmp_resultset.model_id ORDER BY tmp_resultset.seq""",
            users.raw_query,
        )

        with self.assertNumQueries(1):
            users = list(users)
        with self.assertNumQueries(0):  # already fetched
            users[0].email

        # if we do specify fields, it's like only on a regular queryset
        users = IDSliceQuerySet(User, [self.user.id, self.editor.id], only=("id", "first_name"), offset=0, total=3)

        self.assertEqual(
            f"""SELECT t.id, t.first_name FROM auth_user t JOIN (VALUES (1, {self.user.id}), (2, {self.editor.id})) tmp_resultset (seq, model_id) ON t.id = tmp_resultset.model_id ORDER BY tmp_resultset.seq""",
            users.raw_query,
        )

        with self.assertNumQueries(1):
            users = list(users)
        with self.assertNumQueries(1):  # requires fetch
            users[0].email

    def test_slicing(self):
        empty = IDSliceQuerySet(User, [], offset=0, total=0)
        self.assertEqual(0, len(empty))

        users = IDSliceQuerySet(User, [self.user.id, self.editor.id, self.admin.id], offset=0, total=3)
        self.assertEqual(self.user.id, users[0].id)
        self.assertEqual(self.editor.id, users[0:3][1].id)
        self.assertEqual(0, users.offset)
        self.assertEqual(3, users.total)

        with self.assertRaises(IndexError):
            users[4]

        with self.assertRaises(IndexError):
            users[-1]

        with self.assertRaises(IndexError):
            users[1:2]

        with self.assertRaises(TypeError):
            users["foo"]

        users = IDSliceQuerySet(User, [self.user.id, self.editor.id, self.admin.id], offset=10, total=100)
        self.assertEqual(self.user.id, users[10].id)
        self.assertEqual(self.user.id, users[10:11][0].id)

        with self.assertRaises(IndexError):
            users[0]

        with self.assertRaises(IndexError):
            users[11:15]

    def test_filter(self):
        users = IDSliceQuerySet(User, [self.user.id, self.editor.id, self.admin.id], offset=10, total=100)

        filtered = users.filter(pk=self.user.id)
        self.assertEqual(User, filtered.model)
        self.assertEqual([self.user.id], filtered.ids)
        self.assertEqual(0, filtered.offset)
        self.assertEqual(1, filtered.total)

        filtered = users.filter(pk__in=[self.user.id, self.admin.id])
        self.assertEqual(User, filtered.model)
        self.assertEqual([self.user.id, self.admin.id], filtered.ids)
        self.assertEqual(0, filtered.offset)
        self.assertEqual(2, filtered.total)

        # pks can be strings
        filtered = users.filter(pk=str(self.user.id))
        self.assertEqual([self.user.id], filtered.ids)

        # only filtering by pk is supported
        with self.assertRaises(ValueError):
            users.filter(name="Bob")

    def test_none(self):
        users = IDSliceQuerySet(User, [self.user.id, self.editor.id], offset=0, total=2)
        empty = users.none()
        self.assertEqual([], empty.ids)
        self.assertEqual(0, empty.total)

    def test_prefetch_related(self):
        flow1 = self.create_flow()
        flow2 = self.create_flow()
        with self.assertNumQueries(2):
            flows = list(IDSliceQuerySet(Flow, [flow1.id, flow2.id], offset=0, total=2).prefetch_related("org"))
            self.assertEqual(self.org, flows[0].org)
            self.assertEqual(self.org, flows[1].org)


class RedactTest(TestCase):
    def test_variations(self):
        # phone number variations
        self.assertEqual(
            redact._variations("+593979099111"),
            [
                "%2B593979099111",
                "0593979099111",
                "+593979099111",
                "593979099111",
                "93979099111",
                "3979099111",
                "979099111",
                "79099111",
                "9099111",
            ],
        )

        # reserved XML/HTML characters escaped and unescaped
        self.assertEqual(
            redact._variations("<?&>"),
            [
                "0&lt;?&amp;&gt;",
                "+&lt;?&amp;&gt;",
                "%2B%3C%3F%26%3E",
                "&lt;?&amp;&gt;",
                "0%3C%3F%26%3E",
                "%3C%3F%26%3E",
                "0<?&>",
                "+<?&>",
                "<?&>",
            ],
        )

        # reserved JSON characters escaped and unescaped
        self.assertEqual(
            redact._variations("\n\r\t😄"),
            [
                "%2B%0A%0D%09%F0%9F%98%84",
                "0%0A%0D%09%F0%9F%98%84",
                "%0A%0D%09%F0%9F%98%84",
                "0\\n\\r\\t\\ud83d\\ude04",
                "+\\n\\r\\t\\ud83d\\ude04",
                "\\n\\r\\t\\ud83d\\ude04",
                "0\n\r\t😄",
                "+\n\r\t😄",
                "\n\r\t😄",
            ],
        )

    def test_text(self):
        # no match returns original and false
        self.assertEqual(redact.text("this is <+private>", "<public>", "********"), "this is <+private>")
        self.assertEqual(redact.text("this is 0123456789", "9876543210", "********"), "this is 0123456789")

        # text contains un-encoded raw value to be redacted
        self.assertEqual(redact.text("this is <+private>", "<+private>", "********"), "this is ********")

        # text contains URL encoded version of the value to be redacted
        self.assertEqual(redact.text("this is %2Bprivate", "+private", "********"), "this is ********")

        # text contains JSON encoded version of the value to be redacted
        self.assertEqual(redact.text('this is "+private"', "+private", "********"), 'this is "********"')

        # text contains XML encoded version of the value to be redacted
        self.assertEqual(redact.text("this is &lt;+private&gt;", "<+private>", "********"), "this is ********")

        # test matching the value partially
        self.assertEqual(redact.text("this is 123456789", "+123456789", "********"), "this is ********")

        self.assertEqual(redact.text("this is +123456789", "123456789", "********"), "this is ********")
        self.assertEqual(redact.text("this is 123456789", "0123456789", "********"), "this is ********")

        # '3456789' matches the input string
        self.assertEqual(redact.text("this is 03456789", "+123456789", "********"), "this is 0********")

        # only rightmost 7 chars of the test matches
        self.assertEqual(redact.text("this is 0123456789", "xxx3456789", "********"), "this is 012********")

        # all matches replaced
        self.assertEqual(
            redact.text('{"number_full": "+593979099111", "number_short": "0979099111"}', "+593979099111", "********"),
            '{"number_full": "********", "number_short": "0********"}',
        )

        # custom mask
        self.assertEqual(redact.text("this is private", "private", "🌼🌼🌼🌼"), "this is 🌼🌼🌼🌼")

    def test_http_trace(self):
        # not an HTTP trace
        self.assertEqual(redact.http_trace("hello", "12345", "********", ("name",)), "********")

        # a JSON body
        self.assertEqual(
            redact.http_trace(
                'POST /c/t/23524/receive HTTP/1.1\r\nHost: yy12345\r\n\r\n{"name": "Bob Smith", "number": "xx12345"}',
                "12345",
                "********",
                ("name",),
            ),
            'POST /c/t/23524/receive HTTP/1.1\r\nHost: yy********\r\n\r\n{"name": "********", "number": "xx********"}',
        )

        # a URL-encoded body
        self.assertEqual(
            redact.http_trace(
                "POST /c/t/23524/receive HTTP/1.1\r\nHost: yy12345\r\n\r\nnumber=xx12345&name=Bob+Smith",
                "12345",
                "********",
                ("name",),
            ),
            "POST /c/t/23524/receive HTTP/1.1\r\nHost: yy********\r\n\r\nnumber=xx********&name=********",
        )

        # a body with neither encoding redacted as text if body keys not provided
        self.assertEqual(
            redact.http_trace(
                "POST /c/t/23524/receive HTTP/1.1\r\nHost: yy12345\r\n\r\n//xx12345//", "12345", "********"
            ),
            "POST /c/t/23524/receive HTTP/1.1\r\nHost: yy********\r\n\r\n//xx********//",
        )

        # a body with neither encoding returned as is if body keys provided but we couldn't parse the body
        self.assertEqual(
            redact.http_trace(
                "POST /c/t/23524/receive HTTP/1.1\r\nHost: yy12345\r\n\r\n//xx12345//", "12345", "********", ("name",)
            ),
            "POST /c/t/23524/receive HTTP/1.1\r\nHost: yy********\r\n\r\n********",
        )


class TestValidators(TestCase):
    def test_validate_external_url(self):
        cases = (
            dict(url="ftp://google.com", error="Must use HTTP or HTTPS"),
            dict(url="http://localhost/foo", error="Can't be a local or private host"),
            dict(url="http://localhost:80/foo", error="Can't be a local or private host"),
            dict(url="http://127.0.00.1/foo", error="Can't be a local or private host"),  # loop back
            dict(url="http://192.168.0.0/foo", error="Can't be a local or private host"),  # private
            dict(url="http://255.255.255.255", error="Can't be a local or private host"),  # multicast
            dict(url="http://169.254.169.254/latest", error="Can't be a local or private host"),  # link local
            dict(url="http://::1:80/foo", error="Couldn't resolve host"),  # no ipv6 addresses for now
            dict(url="http://google.com/foo", error=None),
            dict(url="http://google.com:8000/foo", error=None),
            dict(url="HTTP://google.com:8000/foo", error=None),
            dict(url="HTTP://8.8.8.8/foo", error=None),
        )

        for tc in cases:
            if tc["error"]:
                with self.assertRaises(ValidationError) as cm:
                    validate_external_url(tc["url"])

                self.assertEqual(tc["error"], cm.exception.message)
            else:
                try:
                    validate_external_url(tc["url"])
                except Exception:
                    self.fail(f"unexpected validation error for URL '{tc['url']}'")


class TestUUIDs(TembaTest):
    def test_seeded_generator(self):
        g = uuid.seeded_generator(123)
        self.assertEqual(uuid.UUID("66b3670d-b37d-4644-aedd-51167c53dac4", version=4), g())
        self.assertEqual(uuid.UUID("07ff4068-f3de-4c44-8a3e-921b952aa8d6", version=4), g())

        # same seed, same UUIDs
        g = uuid.seeded_generator(123)
        self.assertEqual(uuid.UUID("66b3670d-b37d-4644-aedd-51167c53dac4", version=4), g())
        self.assertEqual(uuid.UUID("07ff4068-f3de-4c44-8a3e-921b952aa8d6", version=4), g())

        # different seed, different UUIDs
        g = uuid.seeded_generator(456)
        self.assertEqual(uuid.UUID("8c338abf-94e2-4c73-9944-72f7a6ff5877", version=4), g())
        self.assertEqual(uuid.UUID("c8e0696f-b3f6-4e63-a03a-57cb95bdb6e3", version=4), g())


class SentryTest(TestCase):
    def test_remove_request_body_and_frame_vars(self):
        event = {
            "request": {"url": "https://example.com/", "data": {"urls": ["https://example.com/a.jpg"]}},
            "exception": {
                "values": [
                    {"stacktrace": {"frames": [{"function": "f", "vars": {"url": "https://example.com/a.jpg"}}]}},
                    {"stacktrace": None},
                    {},
                ]
            },
        }

        scrubbed = sentry.remove_request_body_and_frame_vars(event, {})

        self.assertEqual({"url": "https://example.com/"}, scrubbed["request"])
        self.assertEqual([{"function": "f"}], scrubbed["exception"]["values"][0]["stacktrace"]["frames"])

        # events without a request or exception are left alone
        self.assertEqual({"message": "hi"}, sentry.remove_request_body_and_frame_vars({"message": "hi"}, {}))

    def test_scrub_events_for_current_request(self):
        with patch("sentry_sdk.configure_scope") as mock_configure_scope:
            sentry.scrub_events_for_current_request()

        scope = mock_configure_scope.return_value.__enter__.return_value
        scope.add_event_processor.assert_called_once_with(sentry.remove_request_body_and_frame_vars)
