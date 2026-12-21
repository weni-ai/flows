import os
import socket
import sys
import urllib
import warnings
from datetime import timedelta

import iptools
import sentry_sdk
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.django import DjangoIntegration
from sentry_sdk.integrations.logging import LoggingIntegration, ignore_logger

from django.utils.deprecation import RemovedInDjango40Warning
from django.utils.translation import gettext_lazy as _

from celery.schedules import crontab

SENTRY_DSN = os.environ.get("SENTRY_DSN", "")


if SENTRY_DSN:  # pragma: no cover
    sentry_sdk.init(
        dsn=SENTRY_DSN,
        integrations=[DjangoIntegration(), CeleryIntegration(), LoggingIntegration()],
        send_default_pii=True,
        traces_sample_rate=0,
    )
    ignore_logger("django.security.DisallowedHost")


# -----------------------------------------------------------------------------------
# Default to debugging
# -----------------------------------------------------------------------------------
DEBUG = True

# -----------------------------------------------------------------------------------
# Sets TESTING to True if this configuration is read during a unit test
# -----------------------------------------------------------------------------------
TESTING = sys.argv[1:2] == ["test"]

if TESTING:
    PASSWORD_HASHERS = ("django.contrib.auth.hashers.MD5PasswordHasher",)
    DEBUG = False
    # installed here, not in the test runner, because models and urls emit these warnings during django.setup()
    warnings.filterwarnings("error", category=RemovedInDjango40Warning, module=r"temba\.")

ADMINS = (("RapidPro", "code@yourdomain.io"),)
MANAGERS = ADMINS

# -----------------------------------------------------------------------------------
# Location support
# -----------------------------------------------------------------------------------
LOCATION_SUPPORT = True

# hardcode the postgis version so we can do reset db's from a blank database
POSTGIS_VERSION = (2, 1)

# -----------------------------------------------------------------------------------
# set the mail settings, override these in your settings.py
# if your site was at http://temba.io, it might look like this:
# -----------------------------------------------------------------------------------
EMAIL_HOST = "smtp.gmail.com"
EMAIL_HOST_USER = "server@temba.io"
DEFAULT_FROM_EMAIL = "server@temba.io"
EMAIL_HOST_PASSWORD = "mypassword"
EMAIL_USE_TLS = True
EMAIL_TIMEOUT = 10

# Used when sending email from within a flow and the user hasn't configured
# their own SMTP server.
FLOW_FROM_EMAIL = "Temba <no-reply@temba.io>"

# HTTP Headers using for outgoing requests to other services
OUTGOING_REQUEST_HEADERS = {"User-agent": "RapidPro"}

STORAGE_URL = None  # may be an absolute URL to /media (like http://localhost:8000/media) or AWS S3
STORAGE_ROOT_DIR = "test_orgs" if TESTING else "orgs"

# -----------------------------------------------------------------------------------
# AWS S3 storage used in production
# -----------------------------------------------------------------------------------
AWS_ACCESS_KEY_ID = "aws_access_key_id"
AWS_SECRET_ACCESS_KEY = "aws_secret_access_key"
# buckets with ACLs disabled reject uploads that send any x-amz-acl header
AWS_DEFAULT_ACL = None
AWS_S3_REGION_NAME = None

AWS_STORAGE_BUCKET_NAME = "dl-temba-io"
AWS_BUCKET_DOMAIN = AWS_STORAGE_BUCKET_NAME + ".s3.amazonaws.com"

# other buckets whose attachment URLs are pre-signed when rendered, besides AWS_STORAGE_BUCKET_NAME
S3_MEDIA_BUCKETS = []
S3_SIGNED_EXTRA_BUCKETS = []
S3_PRESIGNED_URL_EXPIRES = 60 * 60

# key prefixes under which objects are stored per org as <prefix>/<org_id>/..., only these can be signed for the editor
S3_ORG_SCOPED_KEY_PREFIXES = ["attachments", "media"]

# bucket where archives files are stored
ARCHIVE_BUCKET = "dl-temba-archives"

# -----------------------------------------------------------------------------------
# On Unix systems, a value of None will cause Django to use the same
# timezone as the operating system.
# If running in a Windows environment this must be set to the same as your
# system time zone
# -----------------------------------------------------------------------------------
USE_TZ = True
TIME_ZONE = "GMT"
USER_TIME_ZONE = "Africa/Kigali"

MODELTRANSLATION_TRANSLATION_REGISTRY = "translation"

# -----------------------------------------------------------------------------------
# Default language used for this installation
# -----------------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"

# -----------------------------------------------------------------------------------
# Available languages for translation
# -----------------------------------------------------------------------------------
LANGUAGES = (
    ("en-us", _("English")),
    ("cs", _("Czech")),
    ("es", _("Spanish")),
    ("fr", _("French")),
    ("mn", _("Mongolian")),
    ("pt-br", _("Portuguese")),
    ("ro", _("Romanian")),
    ("ru", _("Russian")),
)
DEFAULT_LANGUAGE = "en-us"

SITE_ID = 1

# If you set this to False, Django will make some optimizations so as not
# to load the internationalization machinery.
USE_I18N = True

# If you set this to False, Django will not format dates, numbers and
# calendars according to the current locale
USE_L10N = True

# URL prefix for admin static files -- CSS, JavaScript and images.
# Make sure to use a trailing slash.
# Examples: "http://foo.com/static/admin/", "/static/admin/".
ADMIN_MEDIA_PREFIX = "/static/admin/"

# List of finder classes that know how to find static files in
# various locations.
STATICFILES_FINDERS = (
    "django.contrib.staticfiles.finders.FileSystemFinder",
    "django.contrib.staticfiles.finders.AppDirectoriesFinder",
    "compressor.finders.CompressorFinder",
)

# Make this unique, and don't share it with anybody.
SECRET_KEY = "your own secret key"

WENI_REDIRECT_WHITELIST_PATHS = os.environ.get("WENI_REDIRECT_WHITELIST_PATHS", default=["/redirect", "/api"])

# -----------------------------------------------------------------------------------
# Directory Configuration
# -----------------------------------------------------------------------------------
PROJECT_DIR = os.path.join(os.path.abspath(os.path.dirname(__file__)))
LOCALE_PATHS = (os.path.join(PROJECT_DIR, "../locale"),)
RESOURCES_DIR = os.path.join(PROJECT_DIR, "../resources")
FIXTURE_DIRS = (os.path.join(PROJECT_DIR, "../fixtures"),)
TESTFILES_DIR = os.path.join(PROJECT_DIR, "../testfiles")
STATICFILES_DIRS = (
    os.path.join(PROJECT_DIR, "../static"),
    os.path.join(PROJECT_DIR, "../media"),
    os.path.join(PROJECT_DIR, "../node_modules/@weni/flow-editor/build"),
    os.path.join(PROJECT_DIR, "../node_modules/@nyaruka/temba-components/dist/static"),
    os.path.join(PROJECT_DIR, "../node_modules"),
    os.path.join(PROJECT_DIR, "../node_modules/react/umd"),
    os.path.join(PROJECT_DIR, "../node_modules/react-dom/umd"),
)
STATIC_ROOT = os.path.join(PROJECT_DIR, "../sitestatic")
STATIC_URL = "/sitestatic/"
COMPRESS_ROOT = os.path.join(PROJECT_DIR, "../sitestatic")
MEDIA_ROOT = os.path.join(PROJECT_DIR, "../media")
MEDIA_URL = "/media/"

HELP_URL = None


# -----------------------------------------------------------------------------------
# Templates Configuration
# -----------------------------------------------------------------------------------
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            os.path.join(PROJECT_DIR, "../templates"),
            os.path.join(PROJECT_DIR, "../node_modules/@nyaruka/temba-components/dist/templates"),
        ],
        "OPTIONS": {
            "context_processors": [
                "django.contrib.auth.context_processors.auth",
                "django.template.context_processors.debug",
                "django.template.context_processors.i18n",
                "django.template.context_processors.media",
                "django.template.context_processors.static",
                "django.contrib.messages.context_processors.messages",
                "django.template.context_processors.request",
                "temba.context_processors.branding",
                "temba.context_processors.analytics",
                "temba.context_processors.config",
                "temba.orgs.context_processors.user_group_perms_processor",
                "temba.channels.views.channel_status_processor",
                "temba.orgs.context_processors.settings_includer",
                "temba.orgs.context_processors.user_orgs_for_brand",
            ],
            "loaders": [
                "temba.utils.haml.HamlFilesystemLoader",
                "temba.utils.haml.HamlAppDirectoriesLoader",
                "django.template.loaders.filesystem.Loader",
                "django.template.loaders.app_directories.Loader",
            ],
            "debug": False if TESTING else DEBUG,
        },
    }
]

if TESTING:
    TEMPLATES[0]["OPTIONS"]["context_processors"] += ("temba.tests.add_testing_flag_to_context",)

FORM_RENDERER = "django.forms.renderers.TemplatesSetting"

MIDDLEWARE = (
    "django.middleware.security.SecurityMiddleware",
    "weni_commons.kong.middleware.APIGatewayURLMiddleware",
    "django_permissions_policy.PermissionsPolicyMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "temba.middleware.ConsentMiddleware",
    "temba.middleware.BrandingMiddleware",
    "temba.middleware.OrgMiddleware",
    "temba.middleware.LanguageMiddleware",
    "temba.middleware.TimezoneMiddleware",
)

PERMISSIONS_POLICY = {
    "camera": [
        "https://*.weni.ai",
    ],
    "fullscreen": [
        "https://*.weni.ai",
    ],
    "geolocation": [
        "https://*.weni.ai",
    ],
    "gyroscope": [
        "https://*.weni.ai",
    ],
    "magnetometer": [
        "https://*.weni.ai",
    ],
    "midi": [
        "https://*.weni.ai",
    ],
    "payment": [
        "https://*.weni.ai",
    ],
}

# security middleware configuration
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_BROWSER_XSS_FILTER = True

SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = False
SECURE_HSTS_SECONDS = 86400  # 24 hours
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "HTTPS")
SECURE_REDIRECT_EXEMPT = []
SECURE_SSL_HOST = None
SECURE_SSL_REDIRECT = False

# cross-site request forgery prevention
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_SAMESITE = "Strict"
CSRF_COOKIE_AGE = 10800

ROOT_URLCONF = "temba.urls"

# other urls to add
APP_URLS = []

SITEMAP = ("public.public_index", "public.public_blog", "public.video_list", "api")

INSTALLED_APPS = (
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.sites",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "django.contrib.gis",
    "django.contrib.sitemaps",
    "django.contrib.postgres",
    "django.forms",
    # ""
    # Haml-like templates
    "hamlpy",
    # Redis cache
    "redis",
    # rest framework for api access
    "rest_framework",
    "rest_framework.authtoken",
    # compress our CSS and js
    "compressor",
    # smartmin
    "smartmin",
    "smartmin.csv_imports",
    "smartmin.users",
    # django-timezone-field
    "timezone_field",
    # weni shared utilities
    "weni_commons",
    # temba apps
    "temba.apks",
    "temba.archives",
    "temba.assets",
    "temba.auth_tweaks",
    "temba.api",
    "temba.request_logs",
    "temba.classifiers",
    "temba.dashboard",
    "temba.globals",
    "temba.public",
    "temba.policies",
    "temba.schedules",
    "temba.templates",
    "temba.orgs",
    "temba.contacts",
    "temba.channels",
    "temba.msgs",
    "temba.notifications",
    "temba.flows",
    "temba.tickets",
    "temba.triggers",
    "temba.utils",
    "temba.campaigns",
    "temba.ivr",
    "temba.locations",
    "temba.airtime",
    "temba.sql",
    "temba.externals",
    "temba.wpp_products",
    "temba.wpp_flows",
    "temba.projects",
    "temba.event_driven",
    "weni.eda.django.eda_app",
    "temba.conversion_events",
    "temba.sqs",
    "temba.wa_conversation_handovers",
)

# the last installed app that uses smartmin permissions
PERMISSIONS_APP = "temba.airtime"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": True,
    "root": {"level": "WARNING", "handlers": ["console"]},
    "formatters": {"verbose": {"format": "%(levelname)s %(asctime)s %(module)s %(process)d %(thread)d %(message)s"}},
    "handlers": {
        "console": {"level": "DEBUG", "class": "logging.StreamHandler", "formatter": "verbose"},
        "null": {"class": "logging.NullHandler"},
    },
    "loggers": {
        "pycountry": {"level": "ERROR", "handlers": ["console"], "propagate": False},
        "django.security.DisallowedHost": {"handlers": ["null"], "propagate": False},
        "django.db.backends": {"level": "ERROR", "handlers": ["console"], "propagate": False},
        "temba.formax": {"level": "DEBUG" if DEBUG else "ERROR", "handlers": ["console"], "propagate": False},
        # Enables temba.conversion_events.* loggers under disable_existing_loggers=True (see assertLogs in tests).
        "temba.conversion_events": {"level": "INFO", "handlers": ["console"], "propagate": False},
        "temba.projects": {"level": "INFO", "handlers": ["console"], "propagate": False},
    },
}

# the name of our topup plan
TOPUP_PLAN = "topups"

# Default plan for new orgs
DEFAULT_PLAN = TOPUP_PLAN

# -----------------------------------------------------------------------------------
# Branding Configuration
# -----------------------------------------------------------------------------------
BRANDING = {
    "rapidpro.io": {
        "slug": "rapidpro",
        "name": "RapidPro",
        "org": "UNICEF",
        "colors": dict(primary="#0c6596"),
        "styles": ["brands/rapidpro/font/style.css"],
        "default_plan": TOPUP_PLAN,
        "welcome_topup": 1000,
        "email": "join@rapidpro.io",
        "support_email": "support@rapidpro.io",
        "link": "https://app.rapidpro.io",
        "api_link": "https://api.rapidpro.io",
        "docs_link": "http://docs.rapidpro.io",
        "domain": "app.rapidpro.io",
        "ticket_domain": "tickets.rapidpro.io",
        "favico": "brands/rapidpro/rapidpro.ico",
        "splash": "brands/rapidpro/splash.jpg",
        "logo": "brands/rapidpro/logo.png",
        "allow_signups": True,
        "flow_types": ["M", "V", "B", "S"],  # see Flow.FLOW_TYPES
        "location_support": True,
        "tiers": dict(multi_user=0, multi_org=0),
        "bundles": [],
        "welcome_packs": [dict(size=5000, name="Demo Account"), dict(size=100000, name="UNICEF Account")],
        "title": _("Visually build nationally scalable mobile applications"),
        "description": _("Visually build nationally scalable mobile applications from anywhere in the world."),
        "credits": _("Copyright &copy; 2012-2017 UNICEF, Nyaruka. All Rights Reserved."),
    }
}
DEFAULT_BRAND = os.environ.get("DEFAULT_BRAND", "rapidpro.io")

# -----------------------------------------------------------------------------------
# Permission Management
# -----------------------------------------------------------------------------------

# this lets us easily create new permissions across our objects
PERMISSIONS = {
    "*": (
        "create",  # can create an object
        "read",  # can read an object, viewing it's details
        "update",  # can update an object
        "delete",  # can delete an object,
        "list",  # can view a list of the objects
    ),
    "api.apitoken": ("refresh",),
    "api.resthook": ("api", "list"),
    "api.webhookevent": ("api",),
    "api.resthooksubscriber": ("api",),
    "campaigns.campaign": ("api", "archived", "archive", "activate"),
    "campaigns.campaignevent": ("api",),
    "classifiers.classifier": ("connect", "api", "sync", "menu"),
    "classifiers.intent": ("api",),
    "contacts.contact": (
        "api",
        "archive",
        "archived",
        "block",
        "blocked",
        "break_anon",
        "export",
        "stopped",
        "filter",
        "history",
        "menu",
        "omnibox",
        "restore",
        "search",
        "start",
        "update_fields",
        "update_fields_input",
    ),
    "contacts.contactfield": ("api", "json", "menu", "update_priority", "featured", "filter_by_type"),
    "contacts.contactgroup": ("api", "menu"),
    "contacts.contactimport": ("preview",),
    "ivr.ivrcall": ("start",),
    "archives.archive": ("api", "run", "message"),
    "globals.global": ("api", "unused"),
    "locations.adminboundary": ("alias", "api", "boundaries", "geometry"),
    "orgs.org": (
        "account",
        "accounts",
        "smtp_server",
        "api",
        "country",
        "clear_cache",
        "create_login",
        "create_sub_org",
        "dashboard",
        "download",
        "edit",
        "edit_sub_org",
        "export",
        "grant",
        "home",
        "import",
        "join",
        "join_accept",
        "languages",
        "manage",
        "manage_accounts",
        "manage_accounts_sub_org",
        "manage_integrations",
        "menu",
        "vonage_account",
        "vonage_connect",
        "plan",
        "plivo_connect",
        "whatsapp_cloud_connect",
        "profile",
        "prometheus",
        "resthooks",
        "service",
        "signup",
        "spa",
        "sub_orgs",
        "surveyor",
        "transfer_credits",
        "trial",
        "twilio_account",
        "twilio_connect",
        "two_factor",
        "token",
        "workspace",
    ),
    "channels.channel": (
        "api",
        "bulk_sender_options",
        "claim",
        "configuration",
        "create_bulk_sender",
        "create_caller",
        "errors",
        "facebook_whitelist",
        "menu",
    ),
    "channels.channellog": ("connection",),
    "channels.channelevent": ("api", "calls"),
    "flows.flowstart": ("api",),
    "flows.flow": (
        "activity",
        "activity_chart",
        "activity_list",
        "api",
        "archived",
        "assets",
        "broadcast",
        "campaign",
        "category_counts",
        "change_language",
        "copy",
        "editor",
        "export",
        "export_translation",
        "download_translation",
        "import_translation",
        "export_results",
        "filter",
        "media_urls",
        "menu",
        "recent_messages",
        "recent_contacts",
        "results",
        "revisions",
        "run_table",
        "simulate",
        "upload_action_recording",
        "upload_media_action",
    ),
    "flows.flowsession": ("json",),
    "msgs.msg": (
        "api",
        "archive",
        "archived",
        "export",
        "failed",
        "filter",
        "flow",
        "inbox",
        "label",
        "menu",
        "outbox",
        "sent",
        "update",
    ),
    "msgs.broadcast": ("api", "detail", "schedule", "schedule_list", "schedule_read", "send", "statistics_api"),
    "msgs.label": ("api", "create_folder", "delete_folder"),
    "orgs.topup": ("manage",),
    "policies.policy": ("admin", "history", "give_consent"),
    "products.product": ("api",),
    "request_logs.httplog": ("webhooks", "classifier", "ticketer"),
    "templates.template": ("api",),
    "tickets.ticket": ("api", "assign", "assignee", "menu", "note"),
    "tickets.ticketer": ("api", "connect", "configure"),
    "tickets.topic": ("api",),
    "triggers.trigger": ("archived", "type"),
    "wpp_flows.whatsapp_flows": ("api"),
}


# assigns the permissions that each group should have
GROUP_PERMISSIONS = {
    "Service Users": ("flows.flow_assets", "msgs.msg_create"),  # internal Temba services have limited permissions
    "Alpha": (),
    "Beta": ("tickets.ticket_list",),
    "Dashboard": ("orgs.org_dashboard",),
    "Surveyors": (
        "contacts.contact_api",
        "contacts.contactgroup_api",
        "contacts.contactfield_api",
        "flows.flow_api",
        "locations.adminboundary_api",
        "orgs.org_api",
        "orgs.org_spa",
        "orgs.org_surveyor",
        "msgs.broadcast_statistics_api",
        "msgs.msg_api",
    ),
    "Granters": ("orgs.org_grant",),
    "Customer Support": (
        "auth.user_list",
        "auth.user_update",
        "apks.apk_create",
        "apks.apk_list",
        "apks.apk_update",
        "campaigns.campaign_read",
        "channels.channel_configuration",
        "channels.channel_read",
        "channels.channellog_read",
        "contacts.contact_break_anon",
        "contacts.contact_read",
        "flows.flow_editor",
        "flows.flow_revisions",
        "flows.flowrun_delete",
        "flows.flowsession_json",
        "notifications.log_list",
        "orgs.org_dashboard",
        "orgs.org_delete",
        "orgs.org_grant",
        "orgs.org_manage",
        "orgs.org_update",
        "orgs.org_service",
        "orgs.org_spa",
        "orgs.topup_create",
        "orgs.topup_manage",
        "orgs.topup_update",
        "policies.policy_create",
        "policies.policy_update",
        "policies.policy_admin",
        "policies.policy_history",
    ),
    "Marketing": (
        "classifiers.classifier_api",
        "classifiers.classifier_read",
        "classifiers.classifier_list",
        "classifiers.classifier_menu",
        "classifiers.intent_api",
        "contacts.contact_api",
        "contacts.contact_archive",
        "contacts.contact_archived",
        "contacts.contact_block",
        "contacts.contact_blocked",
        "contacts.contact_create",
        "contacts.contact_delete",
        "contacts.contact_export",
        "contacts.contact_filter",
        "contacts.contact_history",
        "contacts.contact_list",
        "contacts.contact_menu",
        "contacts.contact_omnibox",
        "contacts.contact_read",
        "contacts.contact_restore",
        "contacts.contact_search",
        "contacts.contact_start",
        "contacts.contact_stopped",
        "contacts.contact_update",
        "contacts.contact_update_fields",
        "contacts.contact_update_fields_input",
        "contacts.contactfield.*",
        "contacts.contactgroup.*",
        "contacts.contactimport.*",
        "flows.flow.*",
        "flows.flowstart_api",
        "flows.flowstart_list",
        "flows.flowlabel.*",
        "flows.ruleset.*",
        "globals.global_api",
        "msgs.broadcast.*",
        "msgs.broadcastschedule.*",
        "msgs.label.*",
        "msgs.msg_api",
        "msgs.msg_archive",
        "msgs.msg_archived",
        "msgs.msg_delete",
        "msgs.msg_export",
        "msgs.msg_failed",
        "msgs.msg_filter",
        "msgs.msg_flow",
        "msgs.msg_inbox",
        "msgs.msg_label",
        "msgs.msg_menu",
        "msgs.msg_outbox",
        "msgs.msg_sent",
        "msgs.msg_update",
        "tickets.ticket.*",
        "tickets.ticketer_api",
        "tickets.topic_api",
    ),
    "Administrators": (
        "airtime.airtimetransfer_list",
        "airtime.airtimetransfer_read",
        "api.apitoken_refresh",
        "api.resthook_api",
        "api.resthooksubscriber_api",
        "api.webhookevent_api",
        "archives.archive.*",
        "campaigns.campaign.*",
        "campaigns.campaignevent.*",
        "classifiers.classifier_api",
        "classifiers.classifier_connect",
        "classifiers.classifier_read",
        "classifiers.classifier_delete",
        "classifiers.classifier_list",
        "classifiers.classifier_menu",
        "classifiers.classifier_sync",
        "classifiers.intent_api",
        "contacts.contact_api",
        "contacts.contact_archive",
        "contacts.contact_archived",
        "contacts.contact_block",
        "contacts.contact_blocked",
        "contacts.contact_create",
        "contacts.contact_delete",
        "contacts.contact_export",
        "contacts.contact_filter",
        "contacts.contact_history",
        "contacts.contact_list",
        "contacts.contact_menu",
        "contacts.contact_omnibox",
        "contacts.contact_read",
        "contacts.contact_restore",
        "contacts.contact_search",
        "contacts.contact_start",
        "contacts.contact_stopped",
        "contacts.contact_update",
        "contacts.contact_update_fields",
        "contacts.contact_update_fields_input",
        "contacts.contactfield.*",
        "contacts.contactgroup.*",
        "contacts.contactimport.*",
        "csv_imports.importtask.*",
        "globals.global.*",
        "ivr.ivrcall.*",
        "locations.adminboundary_alias",
        "locations.adminboundary_api",
        "locations.adminboundary_boundaries",
        "locations.adminboundary_geometry",
        "notifications.notification.*",
        "notifications.incident.*",
        "orgs.org_account",
        "orgs.org_accounts",
        "orgs.org_smtp_server",
        "orgs.org_api",
        "orgs.org_country",
        "orgs.org_create_sub_org",
        "orgs.org_dashboard",
        "orgs.org_download",
        "orgs.org_edit",
        "orgs.org_edit_sub_org",
        "orgs.org_export",
        "orgs.org_home",
        "orgs.org_import",
        "orgs.org_languages",
        "orgs.org_manage_accounts",
        "orgs.org_manage_accounts_sub_org",
        "orgs.org_manage_integrations",
        "orgs.org_menu",
        "orgs.org_vonage_account",
        "orgs.org_vonage_connect",
        "orgs.org_plan",
        "orgs.org_plivo_connect",
        "orgs.org_whatsapp_cloud_connect",
        "orgs.org_profile",
        "orgs.org_prometheus",
        "orgs.org_resthooks",
        "orgs.org_spa",
        "orgs.org_sub_orgs",
        "orgs.org_transfer_credits",
        "orgs.org_twilio_account",
        "orgs.org_twilio_connect",
        "orgs.org_two_factor",
        "orgs.org_token",
        "orgs.org_workspace",
        "orgs.topup_list",
        "orgs.topup_read",
        "channels.channel_api",
        "channels.channel_bulk_sender_options",
        "channels.channel_claim",
        "channels.channel_configuration",
        "channels.channel_create",
        "channels.channel_create_bulk_sender",
        "channels.channel_create_caller",
        "channels.channel_facebook_whitelist",
        "channels.channel_delete",
        "channels.channel_list",
        "channels.channel_menu",
        "channels.channel_read",
        "channels.channel_update",
        "channels.channelevent.*",
        "channels.channellog_list",
        "channels.channellog_read",
        "channels.channellog_connection",
        "flows.flow.*",
        "flows.flowstart.*",
        "flows.flowlabel.*",
        "flows.ruleset.*",
        "flows.flowrun_delete",
        "schedules.schedule.*",
        "msgs.broadcast.*",
        "msgs.broadcastschedule.*",
        "msgs.label.*",
        "msgs.msg_api",
        "msgs.msg_archive",
        "msgs.msg_archived",
        "msgs.msg_delete",
        "msgs.msg_export",
        "msgs.msg_failed",
        "msgs.msg_filter",
        "msgs.msg_flow",
        "msgs.msg_inbox",
        "msgs.msg_label",
        "msgs.msg_menu",
        "msgs.msg_outbox",
        "msgs.msg_sent",
        "msgs.msg_update",
        "policies.policy_read",
        "policies.policy_list",
        "policies.policy_give_consent",
        "products.product_api",
        "request_logs.httplog_list",
        "request_logs.httplog_read",
        "request_logs.httplog_webhooks",
        "templates.template_api",
        "tickets.ticket.*",
        "tickets.ticketer.*",
        "tickets.topic.*",
        "triggers.trigger.*",
        "externals.external_services_api",
        "wpp_flows.whatsapp_flows_api",
    ),
    "Editors": (
        "api.apitoken_refresh",
        "api.resthook_api",
        "api.resthooksubscriber_api",
        "api.webhookevent_api",
        "api.webhookevent_list",
        "api.webhookevent_read",
        "archives.archive.*",
        "airtime.airtimetransfer_list",
        "airtime.airtimetransfer_read",
        "campaigns.campaign.*",
        "campaigns.campaignevent.*",
        "classifiers.classifier_api",
        "classifiers.classifier_read",
        "classifiers.classifier_list",
        "classifiers.classifier_menu",
        "classifiers.intent_api",
        "contacts.contact_api",
        "contacts.contact_archive",
        "contacts.contact_archived",
        "contacts.contact_block",
        "contacts.contact_blocked",
        "contacts.contact_create",
        "contacts.contact_delete",
        "contacts.contact_export",
        "contacts.contact_filter",
        "contacts.contact_history",
        "contacts.contact_list",
        "contacts.contact_menu",
        "contacts.contact_omnibox",
        "contacts.contact_read",
        "contacts.contact_restore",
        "contacts.contact_search",
        "contacts.contact_start",
        "contacts.contact_stopped",
        "contacts.contact_update",
        "contacts.contact_update_fields",
        "contacts.contact_update_fields_input",
        "contacts.contactfield.*",
        "contacts.contactgroup.*",
        "contacts.contactimport.*",
        "csv_imports.importtask.*",
        "ivr.ivrcall.*",
        "globals.global_api",
        "locations.adminboundary_alias",
        "locations.adminboundary_api",
        "locations.adminboundary_boundaries",
        "locations.adminboundary_geometry",
        "notifications.notification_list",
        "orgs.org_account",
        "orgs.org_api",
        "orgs.org_download",
        "orgs.org_export",
        "orgs.org_home",
        "orgs.org_import",
        "orgs.org_menu",
        "orgs.org_profile",
        "orgs.org_resthooks",
        "orgs.org_spa",
        "orgs.org_two_factor",
        "orgs.org_token",
        "orgs.org_workspace",
        "orgs.topup_list",
        "orgs.topup_read",
        "channels.channel_api",
        "channels.channel_bulk_sender_options",
        "channels.channel_claim",
        "channels.channel_configuration",
        "channels.channel_create",
        "channels.channel_create_bulk_sender",
        "channels.channel_create_caller",
        "channels.channel_delete",
        "channels.channel_list",
        "channels.channel_menu",
        "channels.channel_read",
        "channels.channel_update",
        "channels.channelevent.*",
        "flows.flow.*",
        "flows.flowstart_api",
        "flows.flowstart_list",
        "flows.flowlabel.*",
        "flows.ruleset.*",
        "schedules.schedule.*",
        "msgs.broadcast.*",
        "msgs.broadcastschedule.*",
        "msgs.label.*",
        "msgs.msg_api",
        "msgs.msg_archive",
        "msgs.msg_archived",
        "msgs.msg_delete",
        "msgs.msg_export",
        "msgs.msg_failed",
        "msgs.msg_filter",
        "msgs.msg_flow",
        "msgs.msg_inbox",
        "msgs.msg_label",
        "msgs.msg_menu",
        "msgs.msg_outbox",
        "msgs.msg_sent",
        "msgs.msg_update",
        "policies.policy_read",
        "policies.policy_list",
        "policies.policy_give_consent",
        "products.product_api",
        "request_logs.httplog_webhooks",
        "templates.template_api",
        "tickets.ticket.*",
        "tickets.ticketer_api",
        "tickets.topic_api",
        "triggers.trigger.*",
        "externals.external_services_api",
        "wpp_flows.whatsapp_flows_api",
    ),
    "Viewers": (
        "campaigns.campaign_archived",
        "campaigns.campaign_list",
        "campaigns.campaign_read",
        "campaigns.campaignevent_read",
        "classifiers.classifier_api",
        "classifiers.classifier_read",
        "classifiers.classifier_list",
        "classifiers.classifier_menu",
        "classifiers.intent_api",
        "contacts.contact_archived",
        "contacts.contact_blocked",
        "contacts.contact_export",
        "contacts.contact_filter",
        "contacts.contact_history",
        "contacts.contact_list",
        "contacts.contact_menu",
        "contacts.contact_read",
        "contacts.contact_stopped",
        "contacts.contactfield_api",
        "contacts.contactfield_read",
        "contacts.contactgroup_api",
        "contacts.contactgroup_list",
        "contacts.contactgroup_menu",
        "contacts.contactgroup_read",
        "contacts.contactimport_read",
        "globals.global_api",
        "msgs.broadcast_statistics_api",
        "locations.adminboundary_boundaries",
        "locations.adminboundary_geometry",
        "locations.adminboundary_alias",
        "notifications.notification_list",
        "orgs.org_account",
        "orgs.org_download",
        "orgs.org_export",
        "orgs.org_home",
        "orgs.org_menu",
        "orgs.org_profile",
        "orgs.org_spa",
        "orgs.org_two_factor",
        "orgs.org_workspace",
        "orgs.topup_list",
        "orgs.topup_read",
        "channels.channel_list",
        "channels.channel_menu",
        "channels.channel_read",
        "channels.channelevent_calls",
        "flows.flow_activity",
        "flows.flow_activity_chart",
        "flows.flow_archived",
        "flows.flow_assets",
        "flows.flow_campaign",
        "flows.flow_category_counts",
        "flows.flow_export",
        "flows.flow_export_results",
        "flows.flow_filter",
        "flows.flow_list",
        "flows.flow_media_urls",
        "flows.flow_menu",
        "flows.flow_editor",
        "flows.flow_recent_messages",
        "flows.flow_recent_contacts",
        "flows.flow_results",
        "flows.flow_revisions",
        "flows.flow_run_table",
        "flows.flow_simulate",
        "flows.flowstart_list",
        "msgs.broadcast_schedule_list",
        "msgs.broadcast_schedule_read",
        "msgs.label_api",
        "msgs.label_read",
        "msgs.msg_archived",
        "msgs.msg_export",
        "msgs.msg_failed",
        "msgs.msg_filter",
        "msgs.msg_flow",
        "msgs.msg_inbox",
        "msgs.msg_menu",
        "msgs.msg_outbox",
        "msgs.msg_sent",
        "orgs.org_menu",
        "policies.policy_read",
        "policies.policy_list",
        "policies.policy_give_consent",
        "tickets.ticketer_api",
        "tickets.topic_api",
        "triggers.trigger_archived",
        "triggers.trigger_list",
        "triggers.trigger_type",
        "externals.external_services_api",
        "wpp_flows.whatsapp_flows_api",
    ),
    "Agents": (
        "contacts.contact_api",
        "contacts.contact_history",
        "contacts.contactfield_api",
        "contacts.contactgroup_api",
        "globals.global_api",
        "msgs.broadcast_api",
        "msgs.broadcast_statistics_api",
        "notifications.notification_list",
        "tickets.ticket_api",
        "tickets.ticket_assign",
        "tickets.ticket_assignee",
        "tickets.ticket_list",
        "tickets.ticket_menu",
        "tickets.ticket_note",
        "tickets.topic_api",
        "orgs.org_account",
        "orgs.org_home",
        "orgs.org_menu",
        "orgs.org_profile",
        "orgs.org_spa",
        "policies.policy_give_consent",
    ),
    "Prometheus": (),
}

# -----------------------------------------------------------------------------------
# Login / Logout
# -----------------------------------------------------------------------------------
LOGIN_URL = "/users/login/"
LOGOUT_URL = "/users/logout/"
LOGIN_REDIRECT_URL = "/org/choose/"
LOGOUT_REDIRECT_URL = "/"

AUTHENTICATION_BACKENDS = ("smartmin.backends.CaseInsensitiveBackend",)

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
]

ANONYMOUS_USER_NAME = "AnonymousUser"

# -----------------------------------------------------------------------------------
# Our test runner includes the ability to exclude apps
# -----------------------------------------------------------------------------------
TEST_RUNNER = "temba.tests.runner.TembaTestRunner"
TEST_EXCLUDE = ("smartmin",)

# -----------------------------------------------------------------------------------
# Need a PostgreSQL database on localhost with postgis extension installed.
# -----------------------------------------------------------------------------------
_default_database_config = {
    "ENGINE": "django.contrib.gis.db.backends.postgis",
    "NAME": "temba",
    "USER": "temba",
    "PASSWORD": "temba",
    "HOST": "localhost",
    "PORT": "5432",
    "ATOMIC_REQUESTS": True,
    "CONN_MAX_AGE": 60,
    "OPTIONS": {},
    "DISABLE_SERVER_SIDE_CURSORS": True,
}

# installs can provide a default connection and an optional read-only connection (e.g. a separate read replica) which
# will be used for certain fetch operations
DATABASES = {"default": _default_database_config, "readonly": _default_database_config.copy()}

DEFAULT_AUTO_FIELD = "django.db.models.AutoField"

INTERNAL_IPS = iptools.IpRangeList("127.0.0.1", "192.168.0.10", "192.168.0.0/24", "0.0.0.0")  # network block

HOSTNAME = "localhost"

# The URL and port of the proxy server to use when needed (if any, in requests format)
OUTGOING_PROXIES = {}

# -----------------------------------------------------------------------------------
# Caching using Redis
# -----------------------------------------------------------------------------------
REDIS_HOST = "localhost"
REDIS_PORT = 6379
REDIS_DB = 10 if TESTING else 15  # we use a redis db of 10 for testing so that we maintain caches for dev

CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": "redis://%s:%s/%s" % (REDIS_HOST, REDIS_PORT, REDIS_DB),
        "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
    }
}

# -----------------------------------------------------------------------------------
# Async tasks using Celery
# -----------------------------------------------------------------------------------
CELERY_RESULT_BACKEND = None
CELERY_BROKER_URL = "redis://%s:%d/%d" % (REDIS_HOST, REDIS_PORT, REDIS_DB)

# by default, celery doesn't have any timeout on our redis connections, this fixes that
CELERY_BROKER_TRANSPORT_OPTIONS = {"socket_timeout": 5}

CELERY_BEAT_SCHEDULE = {
    "check-channels": {"task": "check_channels_task", "schedule": timedelta(seconds=300)},
    # "check-credits": {"task": "check_credits_task", "schedule": timedelta(seconds=900)},
    "check-elasticsearch-lag": {"task": "check_elasticsearch_lag", "schedule": timedelta(seconds=300)},
    # "check-topup-expiration": {"task": "check_topup_expiration_task", "schedule": crontab(hour=2, minute=0)},
    "delete-orgs": {"task": "delete_orgs_task", "schedule": crontab(hour=4, minute=0)},
    "interrupt-flow-sessions": {"task": "interrupt_flow_sessions", "schedule": crontab(hour=22, minute=15)},
    "fail-old-messages": {"task": "fail_old_messages", "schedule": crontab(hour=0, minute=0)},
    "resolve-twitter-ids-task": {"task": "resolve_twitter_ids_task", "schedule": timedelta(seconds=900)},
    # keep in step with RECONCILE_INTERVAL_SECS in temba/channels/types/telephony/constants.py
    "reconcile-tph-sip": {"task": "reconcile_tph_sip_task", "schedule": timedelta(seconds=900)},
    "refresh-jiochat-access-tokens": {"task": "refresh_jiochat_access_tokens", "schedule": timedelta(seconds=3600)},
    "refresh-wechat-access-tokens": {"task": "refresh_wechat_access_tokens", "schedule": timedelta(seconds=3600)},
    "refresh-whatsapp-tokens": {"task": "refresh_whatsapp_tokens", "schedule": crontab(hour=6, minute=0)},
    "refresh-whatsapp-templates": {"task": "refresh_whatsapp_templates", "schedule": timedelta(seconds=900)},
    "refresh-whatsapp-flows": {"task": "refresh_whatsapp_flows", "schedule": crontab(hour=2, minute=30)},
    "refresh-whatsapp-flows-assets": {"task": "refresh_whatsapp_flows_assets", "schedule": timedelta(minutes=15)},
    "send-notification-emails": {"task": "send_notification_emails", "schedule": timedelta(seconds=60)},
    "squash-channelcounts": {"task": "squash_channelcounts", "schedule": timedelta(seconds=60)},
    "squash-contactgroupcounts": {"task": "squash_contactgroupcounts", "schedule": timedelta(seconds=60)},
    "squash-flowcounts": {"task": "squash_flowcounts", "schedule": timedelta(seconds=60)},
    "squash-msgcounts": {"task": "squash_msgcounts", "schedule": timedelta(seconds=60)},
    "squash-notificationcounts": {"task": "squash_notificationcounts", "schedule": timedelta(seconds=60)},
    # "squash-topupcredits": {"task": "squash_topupcredits", "schedule": timedelta(seconds=60)},
    "squash-ticketcounts": {"task": "squash_ticketcounts", "schedule": timedelta(seconds=60)},
    # "suspend-topup-orgs": {"task": "suspend_topup_orgs_task", "schedule": timedelta(hours=1)},
    "sync-classifier-intents": {"task": "sync_classifier_intents", "schedule": timedelta(seconds=600)},
    "sync-old-seen-channels": {"task": "sync_old_seen_channels_task", "schedule": timedelta(seconds=600)},
    "track-org-channel-counts": {"task": "track_org_channel_counts", "schedule": crontab(hour=4, minute=0)},
    "trim-channel-log": {"task": "trim_channel_log_task", "schedule": crontab(hour=3, minute=0)},
    "trim-event-fires": {"task": "trim_event_fires_task", "schedule": timedelta(seconds=900)},
    "trim-flow-revisions": {"task": "trim_flow_revisions", "schedule": crontab(hour=0, minute=0)},
    "trim-flow-sessions-and-starts": {"task": "trim_flow_sessions_and_starts", "schedule": crontab(hour=0, minute=0)},
    "trim-all-flow-starts": {"task": "trim_all_flow_starts", "schedule": crontab(hour=3, minute=0)},
    "trim-http-logs": {"task": "trim_http_logs_task", "schedule": crontab(hour=3, minute=0)},
    "trim-sync-events": {"task": "trim_sync_events_task", "schedule": crontab(hour=3, minute=0)},
    "trim-webhook-event": {"task": "trim_webhook_event_task", "schedule": crontab(hour=3, minute=0)},
    "trim-wa-conversation-handovers": {
        "task": "trim_wa_conversation_handovers_task",
        "schedule": timedelta(minutes=15),
    },
    "update-org-activity": {"task": "update_org_activity_task", "schedule": crontab(hour=3, minute=5)},
    "update-unique-contact-counts": {"task": "update_unique_contact_counts", "schedule": crontab(hour=8, minute=0)},
    "validate-datalake-layers": {"task": "validate_datalake_layers_task", "schedule": crontab(minute=30)},
    "refresh-teams-tokens": {"task": "refresh_teams_tokens", "schedule": timedelta(minutes=30)},
    "squash-flow-category-counts": {"task": "squash_flow_category_counts", "schedule": timedelta(seconds=60)},
}

# -----------------------------------------------------------------------------------
# Django-rest-framework configuration
# -----------------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "temba.api.support.APISessionAuthentication",
        "temba.api.support.APITokenAuthentication",
        "temba.api.support.APIBasicAuthentication",
    ),
    "DEFAULT_THROTTLE_CLASSES": ("temba.api.support.OrgUserRateThrottle",),
    "DEFAULT_THROTTLE_RATES": {
        "v2": "2500/hour",
        "v2.contacts": "2500/hour",
        "v2.messages": "2500/hour",
        "v2.broadcasts": "36000/hour",
        "v2.runs": "2500/hour",
        "v2.api": "2500/hour",
        "v2.flowstart": "2500/hour",
    },
    "PAGE_SIZE": 250,
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.LimitOffsetPagination",
    "DEFAULT_RENDERER_CLASSES": ("temba.api.support.DocumentationRenderer", "rest_framework.renderers.JSONRenderer"),
    "EXCEPTION_HANDLER": "temba.api.support.temba_exception_handler",
    "UNICODE_JSON": False,
    "STRICT_JSON": False,
}
REST_HANDLE_EXCEPTIONS = not TESTING

# -----------------------------------------------------------------------------------
# Django Compressor configuration
# -----------------------------------------------------------------------------------

if TESTING:
    # if only testing, disable less compilation
    COMPRESS_PRECOMPILERS = ()
else:
    COMPRESS_PRECOMPILERS = (
        ("text/less", 'lessc --include-path="%s" {infile} {outfile}' % os.path.join(PROJECT_DIR, "../static", "less")),
    )

COMPRESS_ENABLED = False
COMPRESS_OFFLINE = False

# build up our offline compression context based on available brands
COMPRESS_OFFLINE_CONTEXT = []
for brand in BRANDING.values():
    context = dict(STATIC_URL=STATIC_URL, base_template="frame.html", debug=False, testing=False)
    context["brand"] = dict(slug=brand["slug"], styles=brand["styles"])
    COMPRESS_OFFLINE_CONTEXT.append(context)

# -----------------------------------------------------------------------------------
# RapidPro configuration settings
# -----------------------------------------------------------------------------------

######
# DANGER: only turn this on if you know what you are doing!
#         could cause emails to be sent in test environment
SEND_EMAILS = False

# Whether to send receipts on TopUp purchases
SEND_RECEIPTS = True

INTEGRATION_TYPES = [
    "temba.orgs.integrations.dtone.DTOneType",
]

CLASSIFIER_TYPES = [
    "temba.classifiers.types.wit.WitType",
    "temba.classifiers.types.luis.LuisType",
    "temba.classifiers.types.bothub.BothubType",
]

TICKETER_TYPES = [
    "temba.tickets.types.internal.InternalType",
    "temba.tickets.types.mailgun.MailgunType",
    "temba.tickets.types.zendesk.ZendeskType",
    "temba.tickets.types.rocketchat.RocketChatType",
    "temba.tickets.types.twilioflex.TwilioFlexType",
    "temba.tickets.types.wenichats.WeniChatsType",
    "temba.tickets.types.freshchat.FreshchatType",
    "temba.tickets.types.twilioflex2.TwilioFlex2Type",
    "temba.tickets.types.generic.GenericType",
]

CHANNEL_TYPES = [
    "temba.channels.types.arabiacell.ArabiaCellType",
    "temba.channels.types.whatsapp.WhatsAppType",
    "temba.channels.types.whatsapp_cloud.WhatsAppCloudType",
    "temba.channels.types.dialog360.Dialog360Type",
    "temba.channels.types.zenvia_whatsapp.ZenviaWhatsAppType",
    "temba.channels.types.twilio.TwilioType",
    "temba.channels.types.twilio_whatsapp.TwilioWhatsappType",
    "temba.channels.types.twilio_messaging_service.TwilioMessagingServiceType",
    "temba.channels.types.signalwire.SignalWireType",
    "temba.channels.types.vonage.VonageType",
    "temba.channels.types.africastalking.AfricasTalkingType",
    "temba.channels.types.blackmyna.BlackmynaType",
    "temba.channels.types.bongolive.BongoLiveType",
    "temba.channels.types.burstsms.BurstSMSType",
    "temba.channels.types.chikka.ChikkaType",
    "temba.channels.types.clickatell.ClickatellType",
    "temba.channels.types.clickmobile.ClickMobileType",
    "temba.channels.types.clicksend.ClickSendType",
    "temba.channels.types.dartmedia.DartMediaType",
    "temba.channels.types.dmark.DMarkType",
    "temba.channels.types.external.ExternalType",
    "temba.channels.types.facebook.FacebookType",
    "temba.channels.types.facebookapp.FacebookAppType",
    "temba.channels.types.firebase.FirebaseCloudMessagingType",
    "temba.channels.types.freshchat.FreshChatType",
    "temba.channels.types.globe.GlobeType",
    "temba.channels.types.highconnection.HighConnectionType",
    "temba.channels.types.hormuud.HormuudType",
    "temba.channels.types.hub9.Hub9Type",
    "temba.channels.types.i2sms.I2SMSType",
    "temba.channels.types.infobip.InfobipType",
    "temba.channels.types.jasmin.JasminType",
    "temba.channels.types.jiochat.JioChatType",
    "temba.channels.types.junebug.JunebugType",
    "temba.channels.types.kaleyra.KaleyraType",
    "temba.channels.types.kannel.KannelType",
    "temba.channels.types.line.LineType",
    "temba.channels.types.m3tech.M3TechType",
    "temba.channels.types.macrokiosk.MacrokioskType",
    "temba.channels.types.mtarget.MtargetType",
    "temba.channels.types.mblox.MbloxType",
    "temba.channels.types.messangi.MessangiType",
    "temba.channels.types.novo.NovoType",
    "temba.channels.types.playmobile.PlayMobileType",
    "temba.channels.types.plivo.PlivoType",
    "temba.channels.types.redrabbit.RedRabbitType",
    "temba.channels.types.shaqodoon.ShaqodoonType",
    "temba.channels.types.smscentral.SMSCentralType",
    "temba.channels.types.start.StartType",
    "temba.channels.types.telegram.TelegramType",
    "temba.channels.types.telesom.TelesomType",
    "temba.channels.types.thinq.ThinQType",
    "temba.channels.types.twiml_api.TwimlAPIType",
    "temba.channels.types.twitter.TwitterType",
    "temba.channels.types.twitter_legacy.TwitterLegacyType",
    "temba.channels.types.verboice.VerboiceType",
    "temba.channels.types.viber_public.ViberPublicType",
    "temba.channels.types.vk.VKType",
    "temba.channels.types.wavy.WavyType",
    "temba.channels.types.wechat.WeChatType",
    "temba.channels.types.yo.YoType",
    "temba.channels.types.zenvia.ZenviaType",
    "temba.channels.types.zenvia_sms.ZenviaSMSType",
    "temba.channels.types.android.AndroidType",
    "temba.channels.types.discord.DiscordType",
    "temba.channels.types.rocketchat.RocketChatType",
    "temba.channels.types.weniwebchat.WeniWebChatType",
    "temba.channels.types.instagram.InstagramType",
    "temba.channels.types.slack.SlackType",
    "temba.channels.types.teams.TeamsType",
    "temba.channels.types.telephony.TelephonyPSTNType",
    "temba.channels.types.email.EmailType",
    "temba.channels.types.externalv2.ExternalV2Type",
]

EXTERNALSERVICE_TYPES = [
    "temba.externals.types.omie.OmieType",
    "temba.externals.types.chatgpt.ChatGPTType",
]

# set of ISO-639-3 codes of languages to allow in addition to all ISO-639-1 languages
NON_ISO6391_LANGUAGES = {}

# -----------------------------------------------------------------------------------
# Store sessions in our cache
# -----------------------------------------------------------------------------------
SESSION_ENGINE = "django.contrib.sessions.backends.cached_db"
SESSION_CACHE_ALIAS = "default"

# -----------------------------------------------------------------------------------
# 3rd Party Integration Keys
# -----------------------------------------------------------------------------------
TWITTER_API_KEY = os.environ.get("TWITTER_API_KEY", "MISSING_TWITTER_API_KEY")
TWITTER_API_SECRET = os.environ.get("TWITTER_API_SECRET", "MISSING_TWITTER_API_SECRET")

# Segment.io key for analytics
SEGMENT_IO_KEY = os.environ.get("SEGMENT_IO_KEY", "")

# Intercom token and app_id for support
INTERCOM_APP_ID = os.environ.get("INTERCOM_APP_ID", "")
INTERCOM_TOKEN = os.environ.get("INTERCOM_TOKEN", "")

# Crisp id and key support option
SUPPORT_SECRET = os.environ.get("SUPPORT_SECRET", "")
CRISP_IDENTIFIER = os.environ.get("CRISP_IDENTIFIER", "")
CRISP_KEY = os.environ.get("CRISP_KEY", "")
CRISP_WEBSITE_ID = os.environ.get("CRISP_WEBSITE_ID", "")

# Google analytics tracking ID
GOOGLE_TRACKING_ID = os.environ.get("GOOGLE_TRACKING_ID", "")

# Librato for gauge support
LIBRATO_USER = os.environ.get("LIBRATO_USER", "")
LIBRATO_TOKEN = os.environ.get("LIBRATO_TOKEN", "")

MAILGUN_API_KEY = os.environ.get("MAILGUN_API_KEY", "")

ZENDESK_CLIENT_ID = os.environ.get("ZENDESK_CLIENT_ID", "")
ZENDESK_CLIENT_SECRET = os.environ.get("ZENDESK_CLIENT_SECRET", "")

# Chatgpt token
CHATGPT_KEY = os.environ.get("CHATGPT_KEY", "")

# PROMETHEUS AUTH
PROMETHEUS_AUTH_TOKEN = os.environ.get("PROMETHEUS_AUTH_TOKEN", "")

# -----------------------------------------------------------------------------------
#
#    1. Create an Facebook app on https://developers.facebook.com/apps/
#
#    2. Copy the Facebook Application ID
#
#    3. From Settings > Basic, show and copy the Facebook Application Secret
#
#    4. Generate a Random Secret to use as Facebook Webhook Secret as described
#       on https://developers.facebook.com/docs/messenger-platform/webhook#setup
#
# -----------------------------------------------------------------------------------
FACEBOOK_APPLICATION_ID = os.environ.get("FACEBOOK_APPLICATION_ID", "")
FACEBOOK_APPLICATION_SECRET = os.environ.get("FACEBOOK_APPLICATION_SECRET", "")
FACEBOOK_WEBHOOK_SECRET = os.environ.get("FACEBOOK_WEBHOOK_SECRET", "")

# Outlook mailbox consent. Leave the client id empty until email-proxy can refresh
# Microsoft tokens. The secret is used only for the code exchange.
APP_MICROSOFT_CLIENT_ID = os.environ.get("APP_MICROSOFT_CLIENT_ID", "")
APP_MICROSOFT_CLIENT_SECRET = os.environ.get("APP_MICROSOFT_CLIENT_SECRET", "")

WHATSAPP_ADMIN_SYSTEM_USER_ID = os.environ.get("WHATSAPP_ADMIN_SYSTEM_USER_ID", "")
WHATSAPP_ADMIN_SYSTEM_USER_TOKEN = os.environ.get("WHATSAPP_ADMIN_SYSTEM_USER_TOKEN", "")
WHATSAPP_FACEBOOK_BUSINESS_ID = os.environ.get("WHATSAPP_FACEBOOK_BUSINESS_ID", "")
WHATSAPP_APPLICATION_ID = os.environ.get("WHATSAPP_APPLICATION_ID", "")
WHATSAPP_APPLICATION_SECRET = os.environ.get("WHATSAPP_APPLICATION_SECRET", "")
WHATSAPP_WEBHOOK_SECRET = os.environ.get("WHATSAPP_WEBHOOK_SECRET", "")

WHATSAPP_VERSION = os.environ.get("WHATSAPP_VERSION", default="v16.0")
WHATSAPP_API_URL = urllib.parse.urljoin(
    os.environ.get("WHATSAPP_API_URL", default="https://graph.facebook.com/"), WHATSAPP_VERSION
)


# -----------------------------------------------------------------------------------
# IP Addresses
# These are the externally accessible IP addresses of the servers running RapidPro.
# Needed for channel types that authenticate by whitelisting public IPs.
#
# You need to change these to real addresses to work with these.
# -----------------------------------------------------------------------------------
IP_ADDRESSES = ("172.16.10.10", "162.16.10.20")

# -----------------------------------------------------------------------------------
# Data model limits
# -----------------------------------------------------------------------------------
MSG_FIELD_SIZE = os.environ.get("MSG_FIELD_SIZE", 1500)  # used for broadcast text and message campaign events
FLOW_START_PARAMS_SIZE = 256  # used for params passed to flow start API endpoint
FLOW_START_PARAM_VALUE_SIZE = int(
    os.environ.get("FLOW_START_PARAM_VALUE_SIZE", 4096)
)  # max length of each string in flow start params
GLOBAL_VALUE_SIZE = 10_000  # max length of global values

ORG_LIMIT_DEFAULTS = {
    "fields": 250,
    "globals": 250,
    "groups": 250,
    "labels": 250,
    "topics": 250,
}

# Default batch size for squashing model counts, can be overridden by model classes
SQUASH_BATCH_SIZE = int(os.environ.get("SQUASH_BATCH_SIZE", 5000))

FLOW_CATEGORY_COUNT_SQUASH_BATCH_SIZE = int(os.environ.get("FLOW_CATEGORY_COUNT_SQUASH_BATCH_SIZE", 100))
FLOW_CATEGORY_COUNT_DELETE_BATCH_LIMIT = int(os.environ.get("FLOW_CATEGORY_COUNT_DELETE_BATCH_LIMIT", 10000))
FLOW_PATH_COUNT_SQUASH_BATCH_SIZE = int(os.environ.get("FLOW_PATH_COUNT_SQUASH_BATCH_SIZE", 5000))

# -----------------------------------------------------------------------------------
# Data retention periods - tasks trim away data older than these settings
# -----------------------------------------------------------------------------------
RETENTION_PERIODS = {
    "channellog": timedelta(days=3),
    "eventfire": timedelta(days=90),  # matches default rp-archiver behavior
    "flowsession": timedelta(days=7),
    "flowstart": timedelta(days=7),
    "httplog": timedelta(days=3),
    "syncevent": timedelta(days=7),
    "webhookevent": timedelta(hours=48),
    "all_flowstart": timedelta(days=60),
    "wa_conversation_handover": timedelta(hours=24),  # WhatsApp thread-idle window, same TTL as Courier's wac:* keys
}

# -----------------------------------------------------------------------------------
# Mailroom
# -----------------------------------------------------------------------------------
MAILROOM_URL = None
MAILROOM_AUTH_TOKEN = None

# Concurrent mailroom contact creates when arming trigger_flow_uuid on a WhatsApp broadcast.
# Sequential fallback is used inside atomic blocks (Django TestCase) so tests share the transaction.
WHATSAPP_BROADCAST_URN_RESOLVE_CONCURRENCY = int(
    os.environ.get("WHATSAPP_BROADCAST_URN_RESOLVE_CONCURRENCY", default=20)
)

# Mailroom timeout for Opt-in contact create. Other mailroom calls stay without a timeout.
OPT_IN_MAILROOM_TIMEOUT_SECONDS = int(os.environ.get("OPT_IN_MAILROOM_TIMEOUT_SECONDS", default=5))

# To allow manage fields to support up to 1000 fields
DATA_UPLOAD_MAX_NUMBER_FIELDS = 4000

# When reporting metrics we use the hostname of the physical machine, not the hostname of the service
MACHINE_HOSTNAME = socket.gethostname().split(".")[0]


# ElasticSearch configuration (URL RFC-1738)
ELASTICSEARCH_URL = os.environ.get("ELASTICSEARCH_URL", "http://localhost:9200")
ELASTICSEARCH_TIMEOUT_REQUEST = os.environ.get("ELASTICSEARCH_TIMEOUT_REQUEST", default=10)

# Contact number search (Brazilian 9th digit) configuration.
# CONTACT_SEARCH_MIN_VARIANT_LEN: minimum digits the no-9 variant must keep to be searched,
# avoiding overly broad short fragments (e.g. "9676" -> "676").
CONTACT_SEARCH_MIN_VARIANT_LEN = int(os.environ.get("CONTACT_SEARCH_MIN_VARIANT_LEN", default=4))

# SextenX url
SENTENX_URL = os.environ.get("SENTENX_URL", default="")

# Intelligence Token
INTELLIGENCES_TOKEN = os.environ.get("INTELLIGENCES_TOKEN", default="")

# Nexus url
NEXUS_BASE_URL = os.environ.get("NEXUS_BASE_URL", default="https://nexus.dev.cloud.weni.ai")

BILLING_BASE_URL = os.environ.get("BILLING_BASE_URL", default="https://billing.stg.cloud.weni.ai")

INTEGRATIONS_BASE_URL = os.environ.get("INTEGRATIONS_BASE_URL", default="")

FLOWEDITOR_SENTRY_DSN = os.environ.get("FLOWEDITOR_SENTRY_DSN", default="")

INTERNAL_USER_EMAIL = os.environ.get("INTERNAL_USER_EMAIL", default="")

DATALAKE_SERVER_ADDRESS = os.environ.get("DATALAKE_SERVER_ADDRESS", default="localhost:50051")

# Connect session tokens (weni_commons.auth.SessionTokenAuthentication).
# Override per environment via env vars — DynamoDB table/region differ between staging and production.
WENI_SESSION_TOKEN_DYNAMODB_TABLE = os.environ.get(
    "WENI_SESSION_TOKEN_DYNAMODB_TABLE", default="arn:aws:dynamodb:sa-east-1:739649339569:table/weni-session-tokens"
)
WENI_SESSION_TOKEN_DYNAMODB_REGION = os.environ.get("WENI_SESSION_TOKEN_DYNAMODB_REGION", default="sa-east-1")
WENI_SESSION_TOKEN_MAX_REDIS_TTL = int(os.environ.get("WENI_SESSION_TOKEN_MAX_REDIS_TTL", default="3600"))
WENI_SESSION_TOKEN_REDIS_ALIAS = os.environ.get("WENI_SESSION_TOKEN_REDIS_ALIAS", default="default")

# Connect project authorization (weni_commons.auth.ConnectProjectAuthorization).
# Without WENI_CONNECT_API_URL the permission class denies every request.
WENI_CONNECT_API_URL = os.environ.get("WENI_CONNECT_API_URL", default="")
WENI_CONNECT_AUTHORIZATION_TIMEOUT = int(os.environ.get("WENI_CONNECT_AUTHORIZATION_TIMEOUT", default="5"))

# Kong API Gateway (weni_commons.kong) — used by kong_sync / kong_ensure_service.
# Resolved from Django settings first, then env; no CLI flags needed when these are set.
KONG_ADMIN_URL = os.environ.get("KONG_ADMIN_URL", default="http://kong-kong-admin.kong.svc:8001")
KONG_URL_PREFIX = os.environ.get("KONG_URL_PREFIX", default="/flows")
KONG_SERVICE = os.environ.get("KONG_SERVICE", default="flows-service")
KONG_SERVICE_URL = os.environ.get("KONG_SERVICE_URL", default="https://flows.weni.ai")
API_GATEWAY_PUBLIC_URL = os.environ.get("API_GATEWAY_PUBLIC_URL", default="https://cx.vtex.com")


FLOW_PATH_RECENT_RUN_BATCH_SIZE = os.environ.get("FLOW_PATH_RECENT_RUN_BATCH_SIZE", default=50)

LAMBDA_VALIDATION_URL = os.environ.get("LAMBDA_VALIDATION_URL", default="")

# Datalake configuration
DATALAKE_SERVER_ADDRESS = os.environ.get("DATALAKE_SERVER_ADDRESS", default="localhost:50051")
EVENTS_METRIC_NAME = os.environ.get("EVENTS_METRIC_NAME", default="")
REDSHIFT_QUERY_BASE_URL = os.environ.get("REDSHIFT_QUERY_BASE_URL", default="")
REDSHIFT_SECRET = os.environ.get("REDSHIFT_SECRET", default="")
REDSHIFT_ROLE_ARN = os.environ.get("REDSHIFT_ROLE_ARN", default="")
DATALAKE_VALIDATION_SLACK_WEBHOOK_URL = os.environ.get("DATALAKE_VALIDATION_SLACK_WEBHOOK_URL", default="")
DATALAKE_VALIDATION_PROJECTS = [
    project.strip()
    for project in os.environ.get("DATALAKE_VALIDATION_PROJECTS", default="").split(",")
    if project.strip()
]


def load_jwt_public_key(raw):
    """Return the RS256 public key PEM from an env value, or None when unset.

    Newlines may be real or escaped as \\n, which is how single-line secrets are stored.
    """
    raw = (raw or "").strip()
    if not raw:
        return None
    return raw.replace("\\n", "\n").encode()


# JWT public key used to verify RS256 Bearer tokens.
JWT_PUBLIC_KEY = load_jwt_public_key(os.environ.get("JWT_PUBLIC_KEY", ""))

# JWT secret key
JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", default="")

WENI_VOICE_TOKEN = os.environ.get("WENI_VOICE_TOKEN", default="")

WENI_ELEVENLABS_VOICE_ID = os.environ.get("WENI_ELEVENLABS_VOICE_ID", default="")

WENI_WEBCHAT_ALLOWED_DOMAINS = [
    domain.strip()
    for domain in os.environ.get("WENI_WEBCHAT_ALLOWED_DOMAINS", default="").split(",")
    if domain.strip()
]

SOCKET_BASE_URL = os.environ.get("SOCKET_BASE_URL", default="")

# -----------------------------------------------------------------------------------
# TPH (PSTN telephony) SIP credential provisioning in KubeVoIP
# -----------------------------------------------------------------------------------


def _csv_env(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


# Off by default: the cluster permissions and policies it depends on are delivered separately.
TPH_SIP_PROVISIONING_ENABLED = os.environ.get("TPH_SIP_PROVISIONING_ENABLED", "false").lower() in ("true", "1", "yes")
TPH_SIP_K8S_NAMESPACE = os.environ.get("TPH_SIP_K8S_NAMESPACE", "kubevoip")
TPH_SIP_GATEWAY_NAME = os.environ.get("TPH_SIP_GATEWAY_NAME", "voice-mode")
TPH_SIP_ASTERISK_POOL = os.environ.get("TPH_SIP_ASTERISK_POOL", "voice-mode")
# extension of the Asterisk pool that opens the voice session for an inbound call
TPH_SIP_ASTERISK_EXTENSION = os.environ.get("TPH_SIP_ASTERISK_EXTENSION", "100")
TPH_SIP_CREDENTIALS_SECRET = os.environ.get("TPH_SIP_CREDENTIALS_SECRET", "voice-mode-tph-credentials")
TPH_SIP_EXTENSION_PREFIX = os.environ.get("TPH_SIP_EXTENSION_PREFIX", "9")
TPH_SIP_K8S_TIMEOUT_SECS = float(os.environ.get("TPH_SIP_K8S_TIMEOUT_SECS", "5"))
TPH_SIP_ISSUE_MAX_PER_WINDOW = int(os.environ.get("TPH_SIP_ISSUE_MAX_PER_WINDOW", "5"))

# connection data returned to the customer PBX (entries of TPH_SIP_TRANSPORTS are "protocol:port")
TPH_SIP_DOMAIN = os.environ.get("TPH_SIP_DOMAIN", "")
TPH_SIP_TRANSPORTS = _csv_env("TPH_SIP_TRANSPORTS", "tls:5061,udp:5060,tcp:5060")
TPH_SIP_SIGNALING_IPS = _csv_env("TPH_SIP_SIGNALING_IPS")
TPH_SIP_MEDIA_IPS = _csv_env("TPH_SIP_MEDIA_IPS")
TPH_SIP_RTP_PORT_RANGE = os.environ.get("TPH_SIP_RTP_PORT_RANGE", "10000-10035")
TPH_SIP_CODECS = _csv_env("TPH_SIP_CODECS", "PCMA,PCMU")
TPH_SIP_DTMF_MODE = os.environ.get("TPH_SIP_DTMF_MODE", "rfc4733")

# -----------------------------------------------------------------------------------
# Event Driven Architecture configurations
# -----------------------------------------------------------------------------------

USE_EDA = os.environ.get("USE_EDA", "false").lower() in ("true", "1", "yes")

# Project actions still applied by the legacy flows.project-events consumer; the AmazonMQ consumer applies the rest.
# Validated against EventAction by the projects.E001 system check.
PROJECT_EVENTS_LEGACY_ACTIONS = [
    action.strip()
    for action in os.environ.get(
        "PROJECT_EVENTS_LEGACY_ACTIONS", "updated,status_updated,project_type_update,deleted"
    ).split(",")
    if action.strip()
]

if USE_EDA:
    _eda_connection_backend = os.environ.get("EDA_CONNECTION_BACKEND")
    if _eda_connection_backend:
        EDA_CONNECTION_BACKEND = _eda_connection_backend

    EDA_CONSUMERS_HANDLE = os.environ.get("EDA_CONSUMERS_HANDLE", "temba.event_driven.handle.handle_consumers")

    EDA_BROKER_HOST = os.environ.get("EDA_BROKER_HOST", "localhost")
    EDA_VIRTUAL_HOST = os.environ.get("EDA_VIRTUAL_HOST", "/")
    EDA_BROKER_PORT = int(os.environ.get("EDA_BROKER_PORT", 5672))
    EDA_BROKER_USER = os.environ.get("EDA_BROKER_USER", "guest")
    EDA_BROKER_PASSWORD = os.environ.get("EDA_BROKER_PASSWORD", "guest")
    EDA_WAIT_TIME_RETRY = int(os.environ.get("EDA_WAIT_TIME_RETRY", 5))

    PIKA_EDA_BROKER_HOST = os.environ.get("PIKA_EDA_BROKER_HOST", EDA_BROKER_HOST)
    PIKA_EDA_BROKER_PORT = int(os.environ.get("PIKA_EDA_BROKER_PORT", 5671))
    PIKA_EDA_BROKER_USER = os.environ.get("PIKA_EDA_BROKER_USER", EDA_BROKER_USER)
    PIKA_EDA_BROKER_PASSWORD = os.environ.get("PIKA_EDA_BROKER_PASSWORD", EDA_BROKER_PASSWORD)
    PIKA_EDA_VIRTUAL_HOST = os.environ.get("PIKA_EDA_VIRTUAL_HOST", EDA_VIRTUAL_HOST)
    PIKA_EDA_SSL_ENABLED = os.environ.get("PIKA_EDA_SSL_ENABLED", "true").lower() in ("true", "1", "yes")

    AMQ_BROKER_HOST = os.environ.get("AMQ_BROKER_HOST", PIKA_EDA_BROKER_HOST)
    AMQ_BROKER_PORT = int(os.environ.get("AMQ_BROKER_PORT", PIKA_EDA_BROKER_PORT))
    AMQ_BROKER_USER = os.environ.get("AMQ_BROKER_USER", PIKA_EDA_BROKER_USER)
    AMQ_BROKER_PASSWORD = os.environ.get("AMQ_BROKER_PASSWORD", PIKA_EDA_BROKER_PASSWORD)
    AMQ_VIRTUAL_HOST = os.environ.get("AMQ_VIRTUAL_HOST", PIKA_EDA_VIRTUAL_HOST)
    AMQ_BROKER_HEARTBEAT = int(os.environ.get("AMQ_BROKER_HEARTBEAT", 300))
    AMQ_BROKER_SSL_SERVER_HOSTNAME = os.environ.get("AMQ_BROKER_SSL_SERVER_HOSTNAME")

# -----------------------------------------------------------------------------------
# Recent activities / Change history (weni.activities)
# -----------------------------------------------------------------------------------

RECENT_ACTIVITIES_LEGACY_ENABLED = os.environ.get("RECENT_ACTIVITIES_LEGACY_ENABLED", "true").lower() in (
    "true",
    "1",
    "yes",
)
# Publishing requires USE_EDA and the AMQ_* broker settings above
CHANGE_HISTORY_ENABLED = USE_EDA and os.environ.get("CHANGE_HISTORY_ENABLED", "false").lower() in ("true", "1", "yes")
