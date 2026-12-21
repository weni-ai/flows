from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth.models import AnonymousUser, User
from django.urls import include, path, re_path
from django.views.generic import RedirectView
from django.views.i18n import JavaScriptCatalog
from django.views.static import serve

from celery.signals import worker_process_init

from temba.api.prometheus.metrics import metrics_view
from temba.channels.views import register, sync
from temba.orgs.views import LogoutView
from temba.utils.analytics import init_analytics

from .views import WeniRedirect

urlpatterns = [
    path("", include("temba.airtime.urls")),
    path("", include("temba.api.urls")),
    path("", include("temba.apks.urls")),
    path("", include("temba.archives.urls")),
    path("", include("temba.campaigns.urls")),
    path("", include("temba.channels.urls")),
    path("", include("temba.classifiers.urls")),
    path("", include("temba.contacts.urls")),
    path("", include("temba.dashboard.urls")),
    path("", include("temba.flows.urls")),
    path("", include("temba.globals.urls")),
    path("", include("temba.ivr.urls")),
    path("", include("temba.locations.urls")),
    path("", include("temba.msgs.urls")),
    path("", include("temba.notifications.urls")),
    path("", include("temba.policies.urls")),
    path("", include("temba.public.urls")),
    path("", include("temba.request_logs.urls")),
    path("", include("temba.schedules.urls")),
    path("", include("temba.tickets.urls")),
    path("", include("temba.triggers.urls")),
    path("", include("temba.orgs.urls")),
    path("", include("temba.externals.urls")),
    path("", include("temba.wpp_products.urls")),
    path("", include("temba.wpp_flows.urls")),
    path("", include("temba.templates.urls")),
    path("", include("temba.conversion_events.urls")),
    re_path(r"^relayers/relayer/sync/(\d+)/$", sync, {}, "sync"),
    path("relayers/relayer/register/", register, {}, "register"),
    re_path(r"users/user/forget/", RedirectView.as_view(pattern_name="orgs.user_forget", permanent=True)),
    # must come before the smartmin include to take precedence over its logout route
    path("users/logout/", LogoutView.as_view(), name="users.user_logout"),
    path("users/", include("smartmin.users.urls")),
    path("imports/", include("smartmin.csv_imports.urls")),
    path("assets/", include("temba.assets.urls")),
    path("jsi18n/", JavaScriptCatalog.as_view(domain="django"), name="django.views.i18n.javascript_catalog"),
    re_path(r"^redirect/", WeniRedirect.as_view(), {}, "weni.redirect"),
    path("api/prometheus/metrics", metrics_view, name="metrics_view"),
]


if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
else:
    urlpatterns.append(re_path(r"^sitestatic/(?P<path>.*)$", serve, {"document_root": settings.STATIC_ROOT}))

# import any additional urls
for app in settings.APP_URLS:  # pragma: needs cover
    urlpatterns.append(path("", include(app)))

# initialize our analytics (the signal below will initialize each worker)
init_analytics()


@worker_process_init.connect
def configure_workers(sender=None, **kwargs):
    init_analytics()  # pragma: needs cover


def track_user(self):  # pragma: no cover
    """
    Should the current user be tracked
    """

    # nothing to report if they haven't logged in
    if not self.is_authenticated:
        return False

    return True


User.track_user = track_user
AnonymousUser.track_user = track_user


def handler500(request):
    """
    500 error handler which includes ``request`` in the context.

    Templates: `500.html`
    Context: None
    """
    from django.template import loader
    from django.http import HttpResponseServerError

    from .settings import BRANDING, DEFAULT_BRAND
    from .context_processors_weni import use_weni_layout

    weni_layout = use_weni_layout(request)

    t = loader.get_template("500.html")
    return HttpResponseServerError(
        t.render(
            {"request": request, "brand": BRANDING[DEFAULT_BRAND], "use_weni_layout": weni_layout["use_weni_layout"]}
        )
    )
