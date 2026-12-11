from django.urls import include, path, re_path

from .models import IntegrationType
from .password_forget import UserCRUDL
from .views import (
    ConfirmAccessView,
    LoginView,
    OrgCRUDL,
    SpaView,
    StripeHandler,
    TopUpCRUDL,
    TwoFactorBackupView,
    TwoFactorVerifyView,
    check_login,
)

urlpatterns = OrgCRUDL().as_urlpatterns()
urlpatterns += TopUpCRUDL().as_urlpatterns()
urlpatterns += UserCRUDL().as_urlpatterns()

# we iterate all our integration types, finding all the URLs they want to wire in
integration_type_urls = []

for integration in IntegrationType.get_all():
    integration_urls = integration.get_urls()
    for u in integration_urls:
        u.name = f"integrations.{integration.slug}.{u.name}"

    if integration_urls:
        integration_type_urls.append(re_path("^%s/" % integration.slug, include(integration_urls)))


spa = SpaView.as_view()

urlpatterns += [
    path("login/", check_login, name="users.user_check_login"),
    path("users/login/", LoginView.as_view(), name="users.login"),
    path("users/two-factor/verify/", TwoFactorVerifyView.as_view(), name="users.two_factor_verify"),
    path("users/two-factor/backup/", TwoFactorBackupView.as_view(), name="users.two_factor_backup"),
    path("users/confirm-access/", ConfirmAccessView.as_view(), name="users.confirm_access"),
    path("handlers/stripe/", StripeHandler.as_view(), name="handlers.stripe_handler"),
    path("integrations/", include(integration_type_urls)),
    # for backwards compatibility
    path("api/v1/stripe/", StripeHandler.as_view()),
    # for spa
    re_path(r"^(?P<level_0>contacts|tickets|messages|channels|flows|plugins|settings)/$", spa, name="spa"),
    re_path(
        r"^(?P<level_0>contacts|tickets|messages|channels|flows|plugins|settings)/(?P<level_1>.+)/$",
        spa,
        name="spa.level_1",
    ),
    re_path(
        r"^(?P<level_0>contacts|tickets|messages|channels|flows|plugins|settings)/(?P<level_1>\w+)/(?P<level_2>.+)/$",
        spa,
        name="spa.level_2",
    ),
    re_path(
        r"^(?P<level_0>contacts|tickets|messages|channels|flows|plugins|settings)/(?P<level_1>\w+)/(?P<level_2>.+)/.*$",
        spa,
        name="spa.level_max",
    ),
]
