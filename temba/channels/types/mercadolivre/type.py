import re

from django.core.exceptions import ValidationError
from django.urls import re_path
from django.utils.translation import gettext_lazy as _

from temba.contacts.models import URN

from ...models import MERCADOLIVRE_ACTIVE_ADDRESS_CONSTRAINT, MERCADOLIVRE_CHANNEL_TYPE_CODE, ChannelType
from . import oauth
from .usecases import ensure_mercadolivre_contact_fields
from .views import ClaimView, MercadoLivreCallback, MercadoLivreStart

# the same limit as Channel.address
MERCADOLIVRE_ADDRESS_MAX_LENGTH = 255


class MercadoLivreType(ChannelType):
    """
    A Mercado Livre channel type. One channel is one connected seller, and its address is the seller id. It serves both
    post-sale and pre-sale. The channel is created by the OAuth callback, only after Mercado Livre has confirmed the
    seller, so the claim view has no form of its own.
    """

    code = MERCADOLIVRE_CHANNEL_TYPE_CODE
    category = ChannelType.Category.SOCIAL_MEDIA

    # one path for every seller, the seller is found by the channel address
    courier_url = r"^ml/receive"

    name = "Mercado Livre"
    show_config_page = False

    claim_blurb = _("Connect a Mercado Livre seller to receive and answer its post-sale messages.")
    claim_view = ClaimView

    schemes = [URN.MERCADOLIVRE_SCHEME]
    max_length = 350
    attachment_support = True

    # the database allows only one active channel per seller id, in any organization
    unique_active_address_constraint = MERCADOLIVRE_ACTIVE_ADDRESS_CONSTRAINT

    def is_available_to(self, user):
        # offered only where the Mercado Livre application is configured, as the Outlook option is
        configured = oauth.is_configured()
        return configured, configured

    def get_urls(self):
        return [
            self.get_claim_url(),
            re_path(r"^start$", MercadoLivreStart.as_view(), name="start"),
            re_path(r"^callback$", MercadoLivreCallback.as_view(), name="callback"),
        ]

    def clean_address(self, address):
        """
        The address is the seller id: digits only, without surrounding whitespace. Only the format is checked here.
        """

        if not isinstance(address, str):
            raise ValidationError(_("The seller id is required."))

        address = address.strip()

        if not address or len(address) > MERCADOLIVRE_ADDRESS_MAX_LENGTH or not re.match(r"^[0-9]+\Z", address):
            raise ValidationError(_("The seller id must be a number."))

        return address

    def activate(self, channel):
        # the type has no external call. It only makes sure the organization has the context fields. An organization at
        # its field limit is logged and skipped by the use case, and the channel stays. Any other exception makes
        # Channel.create release the channel and raise
        ensure_mercadolivre_contact_fields(channel.org, channel.created_by)

    def deactivate(self, channel):
        # a released channel keeps no grant. This does not call Mercado Livre, revoking the grant is the disconnect
        config = dict(channel.config or {})
        config.pop(oauth.CONFIG_ACCESS_TOKEN, None)
        config.pop(oauth.CONFIG_REFRESH_TOKEN, None)
        channel.config = config
