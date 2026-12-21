from rest_framework.urlpatterns import format_suffix_patterns

from django.urls import include, path, re_path

from temba.api.v2 import weni_authz_patches  # noqa: F401  — patch weni OrgViewSet / ticketer queues
from temba.api.v2.elasticsearch.views import ContactsElasticSearchEndpoint
from temba.api.v2.flows.views import InternalFlowsAPIView
from temba.api.v2.projects.views import (
    GetProjectView,
    InternalProjectMessageCountView,
    ProjectLanguageView,
    ProjectMessageCountView,
)
from temba.api.v2.templates.views import (
    TemplateByIdEndpoint,
    TemplateLastDispatchesEndpoint,
    TemplatesTranslationsEndpoint,
)

from .billing.views import BillingPricingEndpoint
from .broadcasts_statistics.views import BroadcastsStatisticsEndpoint
from .flows.urls import urlpatterns as flows_urlpatterns
from .internals.urls import urlpatterns as internals_urlpatterns
from .views import (
    ArchivesEndpoint,
    AuthenticateView,
    BoundariesEndpoint,
    BroadcastsEndpoint,
    CampaignEventsEndpoint,
    CampaignsEndpoint,
    ChannelEventsEndpoint,
    ChannelsEndpoint,
    ClassifiersEndpoint,
    ContactActionsEndpoint,
    ContactsEndpoint,
    ContactsLeanEndpoint,
    ContactsTemplatesEndpoint,
    ContactsTemplatesEndpointNew,
    DefinitionsEndpoint,
    EventsEndpoint,
    EventsGroupByCountEndpoint,
    EventsHealthCheckEndpoint,
    EventsV2Endpoint,
    ExplorerView,
    ExternalServicesEndpoint,
    FieldsEndpoint,
    FilterTemplatesEndpoint,
    FilterTemplatesEndpointNew,
    FlowsEndpoint,
    FlowsLabelsEndpoint,
    FlowStartsEndpoint,
    GlobalsEndpoint,
    GroupsEndpoint,
    LabelsEndpoint,
    MediaEndpoint,
    MessageActionsEndpoint,
    MessagesEndpoint,
    ProductsEndpoint,
    ResthookEventsEndpoint,
    ResthooksEndpoint,
    ResthookSubscribersEndpoint,
    RootView,
    RunsEndpoint,
    TemplatesEndpoint,
    TicketActionsEndpoint,
    TicketersEndpoint,
    TicketsEndpoint,
    ToggleChannelsEndpoint,
    TopicsEndpoint,
    UsersEndpoint,
    WhatsappBroadcastsEndpoint,
    WhatsappFlowsEndpoint,
    WorkspaceEndpoint,
)
from .wenibrain.views import BrainInfoEndpoint
from .wenigpt.views import IntelligencesEndpoint

urlpatterns = [
    path("", RootView.as_view(), name="api.v2"),
    path("explorer/", ExplorerView.as_view(), name="api.v2.explorer"),
    path("authenticate", AuthenticateView.as_view(), name="api.v2.authenticate"),
    # ========== endpoints A-Z ===========
    path("archives", ArchivesEndpoint.as_view(), name="api.v2.archives"),
    path("boundaries", BoundariesEndpoint.as_view(), name="api.v2.boundaries"),
    path("broadcasts", BroadcastsEndpoint.as_view(), name="api.v2.broadcasts"),
    path("whatsapp_broadcasts", WhatsappBroadcastsEndpoint.as_view(), name="api.v2.whatsapp_broadcasts"),
    path("broadcasts_statistics", BroadcastsStatisticsEndpoint.as_view(), name="api.v2.broadcasts_statistics"),
    path("campaigns", CampaignsEndpoint.as_view(), name="api.v2.campaigns"),
    path("campaign_events", CampaignEventsEndpoint.as_view(), name="api.v2.campaign_events"),
    path("channels", ChannelsEndpoint.as_view(), name="api.v2.channels"),
    path("channel_events", ChannelEventsEndpoint.as_view(), name="api.v2.channel_events"),
    path("toggle_channels", ToggleChannelsEndpoint.as_view(), name="api.v2.toggle_channels"),
    path("classifiers", ClassifiersEndpoint.as_view(), name="api.v2.classifiers"),
    path("contacts", ContactsEndpoint.as_view(), name="api.v2.contacts"),
    path("contacts_lean", ContactsLeanEndpoint.as_view(), name="api.v2.contacts_lean"),
    path("contact_actions", ContactActionsEndpoint.as_view(), name="api.v2.contact_actions"),
    path("contact_templates", ContactsTemplatesEndpoint.as_view(), name="api.v2.contact_templates"),
    path("contact_templates_new", ContactsTemplatesEndpointNew.as_view(), name="api.v2.contact_templates_new"),
    path("contacts_elastic", ContactsElasticSearchEndpoint.as_view(), name="api.v2.contacts_elastic"),
    path("events", EventsEndpoint.as_view(), name="api.v2.events"),
    path("events_v2", EventsV2Endpoint.as_view(), name="api.v2.events_v2"),
    path("events_group_by", EventsGroupByCountEndpoint.as_view(), name="api.v2.events_group_by"),
    path("events_healthcheck", EventsHealthCheckEndpoint.as_view(), name="api.v2.events_healthcheck"),
    path("filter_templates", FilterTemplatesEndpoint.as_view(), name="api.v2.filter_templates"),
    path("filter_templates_new", FilterTemplatesEndpointNew.as_view(), name="api.v2.filter_templates_new"),
    path("internal_flows", InternalFlowsAPIView.as_view(), name="api.v2.internal_flows"),
    path("definitions", DefinitionsEndpoint.as_view(), name="api.v2.definitions"),
    path("fields", FieldsEndpoint.as_view(), name="api.v2.fields"),
    path("flow_starts", FlowStartsEndpoint.as_view(), name="api.v2.flow_starts"),
    path("flows", FlowsEndpoint.as_view(), name="api.v2.flows"),
    path("flows_labels", FlowsLabelsEndpoint.as_view(), name="api.v2.flows_labels"),
    path("globals", GlobalsEndpoint.as_view(), name="api.v2.globals"),
    path("groups", GroupsEndpoint.as_view(), name="api.v2.groups"),
    path("labels", LabelsEndpoint.as_view(), name="api.v2.labels"),
    path("media", MediaEndpoint.as_view(), name="api.v2.media"),
    path("messages", MessagesEndpoint.as_view(), name="api.v2.messages"),
    path("message_actions", MessageActionsEndpoint.as_view(), name="api.v2.message_actions"),
    path("org", WorkspaceEndpoint.as_view(), name="api.v2.org"),  # deprecated
    path("products", ProductsEndpoint.as_view(), name="api.v2.products"),
    path("resthooks", ResthooksEndpoint.as_view(), name="api.v2.resthooks"),
    path("resthook_events", ResthookEventsEndpoint.as_view(), name="api.v2.resthook_events"),
    path("resthook_subscribers", ResthookSubscribersEndpoint.as_view(), name="api.v2.resthook_subscribers"),
    path("runs", RunsEndpoint.as_view(), name="api.v2.runs"),
    path("templates", TemplatesEndpoint.as_view(), name="api.v2.templates"),
    path("templates/translations", TemplatesTranslationsEndpoint.as_view(), name="api.v2.templates_translations"),
    re_path(
        r"^templates/translations/(?P<template_id>\d+)$",
        TemplateByIdEndpoint.as_view(),
        name="api.v2.templates_translation_by_id",
    ),
    path("ticketers", TicketersEndpoint.as_view(), name="api.v2.ticketers"),
    path("external_services", ExternalServicesEndpoint.as_view(), name="api.v2.external_services"),
    path("tickets", TicketsEndpoint.as_view(), name="api.v2.tickets"),
    path("ticket_actions", TicketActionsEndpoint.as_view(), name="api.v2.ticket_actions"),
    path("topics", TopicsEndpoint.as_view(), name="api.v2.topics"),
    path("users", UsersEndpoint.as_view(), name="api.v2.users"),
    path("workspace", WorkspaceEndpoint.as_view(), name="api.v2.workspace"),
    path("billing_pricing", BillingPricingEndpoint.as_view(), name="api.v2.billing_pricing"),
    path("intelligences", IntelligencesEndpoint.as_view(), name="api.v2.intelligences"),
    path("brain_info", BrainInfoEndpoint.as_view(), name="api.v2.brain_info"),
    path("whatsapp_flows", WhatsappFlowsEndpoint.as_view(), name="api.v2.whatsapp_flows"),
    path("projects", GetProjectView.as_view(), name="api.v2.projects"),
    re_path(r"^projects/project_language", ProjectLanguageView.as_view(), name="api.v2.project_language"),
    path("projects/message_count", ProjectMessageCountView.as_view(), name="api.v2.project_message_count"),
    path(
        "projects/internal/message_count",
        InternalProjectMessageCountView.as_view(),
        name="api.v2.internal_project_message_count",
    ),
]

urlpatterns = format_suffix_patterns(urlpatterns, allowed=["json", "api"])

urlpatterns += [path("internals/", include(internals_urlpatterns))]
urlpatterns += flows_urlpatterns
urlpatterns += [
    url(
        r"^templates/last_dispatches$",
        TemplateLastDispatchesEndpoint.as_view(),
        name="api.v2.templates_last_dispatches",
    ),
]
