from smartmin.views import SmartFormView, SmartView

from django.contrib import messages
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views import View

from temba.orgs.views import OrgPermsMixin

from ...views import ClaimViewMixin
from . import oauth


class ClaimView(ClaimViewMixin, SmartFormView):
    """
    The claim page of the type. It has no fields: the seller is connected by signing in at Mercado Livre, through the
    start endpoint, and the channel is created by the callback only after Mercado Livre has confirmed the seller.
    """

    class Form(ClaimViewMixin.Form):
        pass

    form_class = Form
    form_blurb = _("Connect a Mercado Livre seller by signing in at Mercado Livre with its administrator account.")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["configured"] = oauth.is_configured()
        return context

    def form_valid(self, form):
        # nothing is created from this page, so a post to it only goes back to it
        return HttpResponseRedirect(reverse("channels.types.mercadolivre.claim"))


class _MercadoLivreView(OrgPermsMixin, SmartView, View):
    permission = "channels.channel_claim"

    def _claim_url(self):
        return reverse("channels.types.mercadolivre.claim")


class MercadoLivreStart(_MercadoLivreView):
    """
    Sends the user to sign in at Mercado Livre. Post only, so that it needs the CSRF token of the claim page.
    """

    def post(self, request, *args, **kwargs):
        if not oauth.is_configured():
            messages.error(request, oauth.FAILURE_MESSAGES[oauth.FAILURE_NOT_CONFIGURED])
            return HttpResponseRedirect(self._claim_url())

        return HttpResponseRedirect(oauth.start_attempt(request.user.get_org(), request.user))


class MercadoLivreCallback(_MercadoLivreView):
    """
    The return from Mercado Livre. Every failure goes back to the claim page with one message.
    """

    def get(self, request, *args, **kwargs):
        org = request.user.get_org()
        state = request.GET.get("state")

        try:
            error = request.GET.get("error")
            if error:
                # the attempt is consumed first, so it belongs to this user and org and cannot be used again
                oauth.take_attempt(state, org, request.user)
                raise oauth.provider_failure(error)

            channel = oauth.connect(org, request.user, state, request.GET.get("code"))
        except oauth.ConnectionFailure as failure:
            oauth.report_failure(failure, org, request.user, request)
            messages.error(request, oauth.FAILURE_MESSAGES[failure.code])
            return HttpResponseRedirect(self._claim_url())

        return HttpResponseRedirect(reverse("channels.channel_read", args=[channel.uuid]))
