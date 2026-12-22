3.116.1
----------
* fix: update weni-commons to 1.9.0a1. The 1.9.0a0 wheel failed on `import weni_commons.auth` with `ModuleNotFoundError: No module named 'weni_commons.auth.resolve'`, breaking every view that uses its authentication classes.

3.116.0
----------
* feat(security): provision SIP credentials in KubeVoIP for TPH channels. Creating a TPH channel creates its own scope, dial policy, route and SIP user through the Kubernetes API, and releasing it revokes them. Two internals endpoints return the connection data and issue a one-time password. Behind TPH_SIP_PROVISIONING_ENABLED (off by default). Needs the flows Role in the kubevoip namespace before enabling.
* feat: accept optional `gmail_api_enabled` boolean flag on the generic email channel claim
* feat: add WASellerRoomPending model, ticket attendance index, and database migrations- #946

3.115.6
----------
* chore: prepare for Django 4.2 by replacing APIs removed in Django 4.0 (stage 0)

3.115.5
----------
* fix: (security) events endpoint errors no longer include internal failure details, and the events health check requires the same API authentication as the events endpoint
* fix: events_group_by requires metadata_key, and an unknown silver table returns 400

3.115.4
----------
* test: add timezone parity and HAML template compilation tests as a safety net for the Django 5.2 upgrade (stage 0)

3.115.3
----------
* feat: update api gateway paths on endpoints, and updating new api gateway domain

3.115.2
----------
* feat: (security) update_contacts_fields accepts internal OIDC callers with can_communicate_internally, alongside JWT and Lambda, and auto-creates the back_in_stock_sku contact field.

3.115.1
----------
* feat: Return default topic of generic ticketer in get departments endpoints

3.115.0
----------
* feat: validate Shopping Assistant components and support Idempotency-Key on internal messages stream endpoint
* fix: security — scope internal messages stream to the module JWT project and declare an explicit permission (SEC-03)

3.114.0
----------
* feat: implement 'Other-owner failure reason' feature, showing "Another service has the conversation" for failure reason H and keeping Resend from sending those messages
* feat: implement periodic cleanup for WhatsApp handover context
* feat: support dual Graph and IMAP tokens in Outlook email consent flow

3.113.0
----------
* feat: accept media files inline (multipart) on WhatsApp broadcasts, public and internal endpoints
* feat: show when another service has the WhatsApp conversation, and keep Resend from retrying those messages
* feat: delete WhatsApp handover context every 15 minutes once it is consumed or 24 hours after its last write

3.112.1
----------
* fix: update weni-rp-apps back to 2.13.2

3.112.0
----------
* feat: Add channel migration consumer for integrations.channel.migrated events

3.111.0
----------
* fix: mpeg audio support on studio
* feat: implement api gateway on v2 .json endpoints, and updating weni-commons
to version 1.8.0

3.110.0
----------
* feat: (security) `update_contacts_fields` accepts internal OIDC callers with `can_communicate_internally`, alongside JWT and Lambda, and auto-creates the `back_in_stock_sku` contact field.
* feat: connect an Outlook mailbox from the email claim page with Microsoft consent, creating one email channel for the confirmed address.

3.109.0
----------
* fix: implement purchase value and currency handling for Meta CAPI
* Update version of weni-rp-apps to 2.13.2

3.108.0
----------
* feat: add public `/api/v2/broadcasts_statistics.json` endpoint, a new externally reachable read API authenticated by API key, session or JWT, readable by every workspace role through the new `msgs.broadcast_statistics_api` permission
* Update constitution to 3.1.0
* feat: Updated CanDownloadOrgMedia permission class to include Viewer role alongside Administrator, Editor, and Agent roles.
* chore: update weni rapid pro apps to version 2.13.1

3.107.0
----------
* feat: implement custom_data validation for WhatsApp broadcasts

3.106.1
----------
* feat: persist platform ElevenLabs voice config on new TPH channels
* fix: sign media URLs in the flow editor and simulator through /flow/media_urls/

3.106.0
----------
* feat: add public `/api/v2/broadcasts_statistics.json` endpoint, a new externally reachable read API authenticated by API key, session or JWT, readable by every workspace role through the new `msgs.broadcast_statistics_api` permission; the internal broadcasts-statistics endpoint is unchanged

3.105.0
----------
* fix: security — close fail-open org membership, empty fixed tokens, mixin auth bypass, cross-tenant internals, and bind module JWTs to token tenant claims (SEC-01, 03, 04, 05, 06, 07, 09, 10, 11)
* chore: update weni rapid pro apps to version 2.13.0

3.104.0
----------
* feat: add PSTN telephony channel type (TPH)
* fix: allow contact field values to break lines in contact read template

3.103.0
----------
* feat: Add Celery task to validate datalake bronze and silver counts
* feat: enhance attachment handling with external URL support
* feat: use private S3 storage and pre-signed URLs for attachments

3.102.0
----------
* feat: add oidc auth to media proxy endpoint and permission class to only allow admin, editors and
human agents to get s3 files.
* feat: implement custom ordering and pagination for flows.json endpoint

3.101.0
----------
* feat: add internal ticketer list GET and item GET/PUT/DELETE on the existing ticketer endpoints
* feat: publish ChangeHistory events (weni-rp-apps 2.12.0, weni-commons 1.6.2) behind CHANGE_HISTORY_ENABLED

3.100.2
----------
* feat: JWT public key to env variable

3.100.1
----------
* feat: Remove channel type validation in whatsapp broadcast API again

3.100.0
----------
* feat: named WhatsApp template parameters — record parameter format/names, accept named broadcast values, resolve per recipient
* fix: Translate global form labels and cancel buttons

3.99.0
----------
* feat: add validation for Instagram comment ID and response type in WhatsappBroadcastWriteSerializer

3.98.0
----------
* feat: Create a hidden WWC Copilot channel when projects are created via EDA with is_live_desk_copilot=True

3.97.1
----------
* feat: Remove channel type validation in whatsapp broadcast API

3.97.0
----------
* feat: add WA Conversation Handovers app

3.96.0
----------
* feat: Full localization review of the project for the officially supported languages: EN (source), ES, PT and RO.

3.95.0
----------
* feat: add speckit
* feat: add broadcast flows trigger group
* fix: normalizing whatsapp urn on create

3.94.1
----------
* feat: increase flow start params string limit from 640 to 4096
* fix: add break-all to CTWA contact fields to prevent overflow

3.94.0
----------
* feat: add search functionality to ListCtwaReferralSource API
* feat: collapse legacy CTWA referral sources into single canonical row per org
* feat: add date formatting utility for Datalake events

3.93.1
----------
* feat: refactored api gateway implementation

3.93.0
----------
* feat: integrate CTWA events into contact detail view
* feat: Add CTWA referral sources internal API endpoint
* feat: enhance CtwaReferralSource model with org field and backfill functionality
* feat: implement Courier fixed access token authentication and add conversation_started event type

3.92.0
----------
* feat: add CtwaReferralSource model and enhance CTWA with new fields

3.91.0
----------
* feat: add URN support in multiple languages and update contact templates
* chore: remove structured logging from EDA consumers
* feat: Add whatsapp contacts without numbers dynamic group

3.90.3
----------
* Avoid get template translations from a inactive channel
* Handle lock not owned error in nonoverlapping tasks

3.90.2
----------
* fix: guard broadcast statistics sent/delivered counters against out-of-order DLRs

3.90.1
----------
* fix: sanitize unpaired Unicode surrogates in WhatsApp Flow assets sync

3.90.0
----------
* feat: add whatsapp bsuid urn validation

3.89.0
----------
* fix: Migrate project consumer to AmazonMQ

3.88.1
----------
* fix: adding missing dynamodb ambiente variables

3.88.0
----------
* feat: first api gateway implementation

3.87.2
----------
* feat: change header for import contacts spreadsheet to URN:whatsapp default

3.87.1
----------
* feat: create commando to inspect flows by org or flow ids

3.87.0
----------
* feat: implement template category update functionality in WhatsApp tasks

3.86.1
----------
* Add classifier, flow, global, and ticket permissions to Marketing group
* Endpoint to update waba in WAC

3.86.0
----------
* feat: add marketing_opt_in field to contact updates
* feat: add request_contact_info to interaction_type in the WhatsappBroadcastsEndpoint documentation

3.85.0
----------
* fix: map project INACTIVE status to is_suspended instead of is_active to prevent contacts module failures
* feat: revert whatsapp and tel urns normalization for old stable state
* feat: allow none topic on open ticket if is not wenichats

3.84.0
----------
* fix: map project INACTIVE status to is_suspended instead of is_active to prevent contacts module failures
* fix: harden contact list derive_group when org is unresolved or system groups are missing
* feat: add ChannelMarketingTags functionality

3.83.2
----------
* feat: enhance squash flowpathcount

3.83.1
----------
* feat: extend InternalChannelView with billing dual auth and additive fields

3.83.0
----------
* feat: default bare phone URNs to whatsapp on API, import and contact create form

3.82.0
----------
* feat: add internal endpoint for ticketer creation

3.81.1
----------
* fix: fall back to local filtering when exporting flow results from archives with records that exceed the S3 Select limit (OverMaxRecordSize)
* feat: add queue porpuse in get departments

3.81.0
----------
* feat: add generic ticketer type

3.80.1
----------
* fix: adjust Instagram page access token pagination check and improve token refresh validation message

3.80.0
----------
* feat: improve endpoint to search contacts in elastic excluding the 9th digit

3.79.0
----------
* feat: enable carousel in catalog messages for WhatsApp broadcasts

3.78.0
----------
* feat: validate contact name length (1-100 characters) and validate phone number length (8-15 digits, ignoring "+")

3.77.1
----------
* feat: add date filter in tickets endpoint
* feat: add vtex_account to auto-create contact fields

3.77.0
----------
* Fix error on change_ticketer
* feat: enhance WhatsApp URN validation and formatting

3.76.1
----------
* feat(serializers): add validation for direct_send_template_name

3.76.0
----------
* feat: Add session field to auto-create contact fields

3.75.1
----------
* fix: Restructure FastAPI initialization and improve module imports

3.75.0
----------
* feat: Add FastAPI server configuration to Docker start script
* feat: FastAPI endpoint for WhatsApp broadcasts

3.74.0
----------
* feat: Avoid subdomain error in Zendesk integration
* feat: Update filter_templates endpoint documentation
* feat: Add JWT authentication on internal first contacts endpoint

3.73.0
----------
* Add sector_uuid filter in ticketer.json API
* Add change_ticketer action in TicketActions endpoint

3.72.0
----------
* feat: Implement Idempotency-Key support for WhatsApp broadcasts endpoint

3.71.2
----------
* feat: Add email field to fallback auto-creation in contact updates

3.71.1
----------
* Increase batch lenght in WhatsAppbroadcast API

3.71.0
----------
* Allow use underscore in label contact field name
* Update weni-rp-apps version to 2.10.9
* Add token deactivation in user permission deletion

3.70.4
----------
* feat: Add consumer action to update project type (is_multy_agents | True or False)
* feat: Update project creation consumer to set org config is_multi_agents | True or False from inline_agent_switch field from body event

3.70.3
----------
* feat: Add overpass to missing user_email in InternalContactFieldsEndpoint

3.70.2
----------
* fix: Update contact field resolution to skip inactive fields and auto-create new active fields

3.70.1
----------
* feat: Add voice_mode key on preview channel creation

3.70.0
----------
* refactor: remove billing stream publication method
* feat: Endpoint to clear contacts fields
* feat: Create WWC channel after project creation

3.65.1
----------
* fix: Add WWC in WhatsappBroadcast write serializer

3.65.0
----------
* feat: add catalog message structure to WhatsappBroadcastsEndpoint
* feat: add validation for direct_send and ttl_seconds in WhatsappBroadcastWriteSerializer
* feat: implement fallback logic for auto-creating contact fields during updates

3.64.0
----------
* feat: Adding internal endpoint that returns the first incoming message per distinct contact URN for a given channel and time range
* feat: Adding timezone on Org (Project) update via EDA

3.63.0
----------
* feat: Adding attribute validation for JWT users

3.62.0
----------
* feat: Adding optional jwt auth on v2 endpoints

3.61.0
----------
* feat: s3 bucket proxy to more than 1 bucket
* feat: Update CI to avoid error
* fix(tests): Update error messages in ChannelElevenLabsApiKeyViewTest

3.60.0
----------
* fix: Propagates language to Flows on project creation via EDA

3.59.0
----------
* feat: Add ElevenLabs API key endpoint

3.58.1
----------
* feat: Update refresh teams token schedule time to 30 minutes

3.58.0
----------
* feat: s3 proxy endpoint
* fix: changing log level warning for pika-eda lib

3.57.3
----------
* fix: amazon mq publisher

3.57.2
----------
* feat: create health check events endpoint

3.57.1
----------
* fix: poetry lock

3.57.0
----------
* feat: Add support for carousel messages in WhatsApp broadcasts and update validation to include carousel in required fields
* feat: amazon-mq-publisher

3.56.0
----------
* feat: creating view to count all messages and unique contact messages

3.55.0
----------
* feat: new events endpoint with pagination
* feat: Add limit in messages.json endpoint

3.54.1
----------
* feat: Avoid null contact_urn in filter_template endpoint

3.54.0
----------
* feat: implementing parallel test running to decrease pipeline slow runtime

3.53.1
----------
* feat: Add contact_uuid and contact_urn in filter_template endpoint

3.53.0
----------
* feat: Endpoint to save msg without pass to mailroom

3.52.0
----------
* feat: msg count endpoint
* feat: changing whatsapp broadcast internal response

3.51.0
----------
* feat: Add is_carousel and carousel fields to WhatsappBroadcastWriteSerializer and update corresponding tests

3.50.1
----------
* update: coverage-version

3.50.0
----------
* feat: updating python and poetry
* update: weni-rp-apps-2.10.8

3.49.1
----------
* feat: Delay Hotjar tracking script execution until DOM is fully loaded
* feat: smtp server config

3.49.0
----------
* Add Marketing role and permissions to Org model and related functions

3.48.0
----------
* Add project event consumer
* Update OpenTicketSerializer to make conversation_started_on field optional

3.47.4
----------
* Feat/adding seconds on history logs
* Feat/refactor is org

3.47.3
----------
* Update @weni/flow-editor dependency to version 3.6.5

3.47.2
----------
* Add is_mutable in Flow Import API

3.47.1
----------
* Fix read status trigger
* Update events.json API doc

3.47.0
----------
* Changing log error to see if the getbyhostname will still fail on tests
* Feature/adding jwt auth to 3 endpoints 

3.46.1
----------
* Adjust Broadcast Statistics trigger count
* Add v2 option in refresh teams token

3.46.0
----------
* Implementing optional jwt auth on 2 endpoints
* Endpoint and validation to avoid contact duplication in contacts count

3.45.2
----------
* Fix: package-lock.json issue

3.45.1
----------
* Fix: floweditor lock file issue

3.45.0
----------
* Add locale field to WhatsApp broadcast template documentation
* Change FlowPathCount squash to avoid distinct on query
* Update @weni/flow-editor dependency to version 3.6.4
* Add language field to project update consumer
* Refactor OrgCRUDL view to remove unused sections

3.44.1
----------
* Add jwt auth in internal whatsapp broadcast endpoint
* Endpoint to download contacts according msgs status

3.44.0
----------
* Add Freshchat ticketer integration

3.43.3
----------
* Add migration to optimize broadcast statistics trigger

3.43.2
----------
* Update weni-rp-apps version to 2.10.7

3.43.1
----------
* Remove unnecessary validation on twilio flex 2 claim

3.43.0
----------
* Add twilioflex2 ticketer type and respective claim view

3.42.1
----------
* Add task to update msgs async on channel release
* Add silver in events API
* Add ClaimView to E2 channel
* Improve build

3.42.0
----------
* Increase per-type search limit to 50 and enhance group query matching logic in omnibox search
* Rename project parameter to project_uuid in get_pricing method

3.41.7
----------
* Update weni-rp-apps version to 2.10.6
* Add URN filter in messages endpoint
* Adjust internal endpoint to update name field correctly

3.41.6
----------
* Update Poetry version on Dockerfile to 1.8.5

3.41.5
----------
* Update weni-rp-apps version to 2.10.5
* Fix date error in events endpoint
* Improve Flow Category squash
* Return only queues active
* Endpoint to import flow internally
* Add project_language endpoint

3.41.4
----------
* Update floweditor to 3.6.3

3.41.3
----------
* Fix error in create contact endpoint when verify ninth digit is enabled

3.41.2
----------
* Add endpoint to get events aggregated

3.41.1
----------
* Fix success_rate calculation in BroadcastStatistic

3.41.0
----------
* Add endpoint to list broadcasts with statistics
* Feature/template models new fields
* Add new model fields in whatsapp broadcast creation
* Cost API
* Endpoints to Import Contacts via REST API

3.40.2
----------
* External v2 initialization and listed in settings_common CHANNEL_TYPES

3.40.1
----------
* Add pagination to be used in v2 api
* Add channel filter in internal get message
* Endpoint to upload media

3.40.0
----------
* External v2
* Add trigger to save msg status update in BroadcastStatistics table
* BroadcastStatics new model and Broadcast update
* Endpoint to get flows
* Add possiblity to use IsUserOrg in internal whatsapp broadcast API
* Endpoint to get project data
* Add permission in internal ContactField endpoint

3.39.2
----------
* Add limit and offset in get datalake events endpoint
* Add environ variable in lambda validator url

3.39.1
----------
* Handling the extra ninth digit in WhatsApp URNs for CTWA data fetching

3.39.0
----------
* Send value and currency fields to Meta in purchase conversion events

3.38.1
----------
* Send timestamp and waba id in event to data lake

3.38.0
----------
* Update weni-rp-apps version to 2.10.4
* Enhance conversion event handling to send data to Weni Datalake

3.37.2
----------
* Add isOrgUser permission
* Remove API token logger
* Internal endpoint to get channels

3.37.1
----------
* Update weni-rp-apps version to 2.10.3
* Remove filter to get only contacts with more than one message in get contacts message api

3.37.0
----------
* Endpoint to get contacts with more than one message related

3.36.0
----------
* Add queue field to WhatsappBroadcastWriteSerializer

3.35.10
----------
* Fix: LeadSubmitted event name in Meta Conversion API

3.35.9
----------
* Add logger to see API token and user

3.35.8
----------
* Update floweditor to 3.6.2

3.35.7
----------
* Add internal endpoint to check if contact has open ticket by URN as parameter

3.35.6
----------
* Schedule task squash_flow_category_counts

3.35.5
----------
* Change CAPI endpoint authentication to JWT

3.35.4
----------
* Move squash FlowCategoryCount to a new task 

3.35.3
----------
* Update weni-datalake-sdk version to 0.4.0

3.35.2
----------
* Add environment variable to RedirectMiddleware

3.35.1
----------
* Add config for batch size for squashable models
* Optimization on FLowPathRecentRun prune

3.35.0
----------
* Update weni-rp-apps version to 2.10.2
* Split EDA consumers

3.34.1
----------
* Add protocol param to endpoint request to open ticket

3.34.0
----------
* Add conversion events module with API endpoint for conversion events
* Update weni-ap-apps and weni-datalake-sdk

3.33.0
----------
* Endpoint to get events

3.32.1
----------
* Add filters to flow start logs

3.32.0
----------
* Update weni-rp-apps version to 2.10.0
* Add django-prometheus

3.31.3
----------
* Adjust message template consumer fields to send to datalake
* Bump weni-datalake-sdk version to 0.2.1

3.31.2
----------
* Add router demo number environment variable

3.31.1
----------
* Update weni-rp-apps version to 2.9.4 in poetry.lock and pyproject.toml
* Add MailRoomException in open ticket api

3.31.0
----------
* Feat: remove unused context processors

3.30.0
----------
* Endpoint to get messages with internal authentication

3.29.3
----------
* Update validation in WhatsappBroadcastWriteSerializer to action_type instead of typing_indicator

3.29.2
----------
* Bump weni-rp-apps version to 2.9.3
* Improve validation in WhatsappBroadcastWriteSerializer to require typing_indicator in message payload

3.29.1
----------
* Update floweditor to 3.6.1

3.29.0
----------
* Update weni-rp-apps and add weni-datalake-sdk
* Add consumers to message template

3.28.9
----------
* Remove call to refresh whatsapp products task

3.28.8
----------
* Fix: Convert batch size to int

3.28.7
----------
* Add batch of flow path recent run to environ
* Remove signup form from public index template

3.28.6
----------
* Not save products coming from integrations

3.28.5
----------
* Update floweditor to 3.6.0
* Add instagram feature flag to floweditor

3.28.4
----------
* Update weni-rp-apps version to 2.9.1
* Endpoint to enable/disable channel

3.28.3
----------
* Update floweditor to 3.5.1

3.28.2
----------
* Remove content validation in update template func

3.28.1
----------
* Update channel name length to 128
* Refactor template sync logic and webhook validation
* Add 401 unauthorized template
* Bump weni-rp-apps version to 2.9.0

3.28.0
----------
* fix open ticket endpoint
* Add locale field to template data

3.27.2
----------
* Add validation on update or add urn for contact in edit contact form

3.27.1
----------
* Change get_departments endpoint to return related topics
* Add template validation in contacts templates endpoint

3.27.0
----------
* Internal endpoints to get Departments and Queues
* Change filter to get not null msgs in contacts templates endpoint

3.26.0
----------
* Set verify ninth digit as default in project creation
* Change prune function to flow path recent run
* Add api v2 internal endpoint for open ticket

3.25.0
----------
* Add watchdog mechanism to prevent task overlapping

3.24.4
----------
* Fix task name error
* Update whatsapp flows api permission
* Avoid timeout in flows tasks
* Update postgres version to 15 in CI

3.24.3
----------
* Update weni-rp-apps version to 2.8.16
* Add task to trim all completed flow starts

3.24.2
----------
* Fix error getting data from /accounts in meta
* Add cycle to campaigns_eventfire_id_seq

3.24.1
----------
* Add test and use skip_authentication decorator
* Fix lamba allowed hosts enviroment variable

3.24.0
----------
* Remove error getting next page in products sync
* Endpoint to create ContactField internally
* Add endpoint to add and update field value
* Add endpoint to list project contact fields
* Fix error in sonarcloud

3.23.1
----------
* Add sentry to floweditor
* Update floweditor to 3.5.0

3.23.0
----------
* Add Endpoint to get webchat allowed domains

3.22.0
----------
* Update weni-rp-apps version to 2.8.15
* Endpoint to get contacts internally

3.21.2
----------
* Adjust Internal whatsapp broadcasts tests

3.21.1
----------
* Fix error saving internal whatsapp broadcast

3.21.0
----------
* WhatsappBroadcast to be used internally

3.20.2
----------
* Change template validation in WppBroadcast serializer
* Hide chatgpt key in http logs

3.20.1
----------
* Update weni-rp-apps version to 2.8.14

3.20.0
----------
* Endpoint to assignee user in ticket
* Update weni-rp-apps version to 2.8.13

3.19.1
----------
* Feat: Allow specifying whatsapp broadcast template by name

3.19.0
----------
* Change trim flow session task batch size
* Add task to interrupt flow sessions

3.18.3
----------
* Update floweditor to 3.4.4

3.18.2
----------
* Update floweditor to 3.4.3
* feat: add channel option to whatsapp broadcasts
* feat: update whatsapp broadcasts documentation

3.18.1
----------
* Fix error calling WhatsappBroadcasts in Interface API

3.18.0
----------
* Add new field in Broadcast model to receive whatsapp broadcast
* Add endpoints to whatsapp broadcast
* Add CYCLE in flows_flowstart_contacts_id_seq
* Update weni-rp-apps version to 2.8.12

3.17.0
----------
* Create queue_uuid field in Topic model
* Add queue_uuid in ticketer creation
* Update weni-rp-apps version to 2.8.11

3.16.7
----------
* Increase time sync intents task

3.16.6
----------
* Update keys in Email channel

3.16.5
----------
* Add task to sync whatsapp flows assets
* Fixing telegram lib version
* Fix: Improve contact list response latency by removing reduntant org filtering

3.16.4
----------
* Update floweditor to 3.4.2

3.16.3
----------
* Update floweditor to 3.4.1

3.16.2
----------
* Update floweditor to 3.4.0

3.16.1
----------
* Fix whatsapp flow error when status is draft

3.16.0
----------
* Update floweditor to 3.3.0
* Email channel type
* Update is_active WhatsappFlow when deprecated status
* Schedule whatsapp flows sync

3.15.2
----------
* Update floweditor to 3.2.1

3.15.1
----------
* Fix bug updating whatsapp flow status

3.15.0
----------
* Sync a new whatsapp flow coming from webhook
* Add is_mutable field in flow model
* Update floweditor to 3.2.0

3.14.1
----------
* Fix bug on create contact api
* Add translations to onboard modal

3.14.0
----------
* Create whatsapp_flows model
* Add task to sync whatsapp flows
* Add whatsapp flows endpoint
* Endpoint to whatsapp flows webhook

3.13.8
----------
* Update weni-rp-apps version to 2.8.9
* Update pt_BR and es translations
* Add more translations

3.13.7
----------
* Update floweditor to 3.1.3

3.13.6
----------
* Change msg field size to variable

3.13.5
----------
* Update weni-rp-apps to 2.8.8
* Update translations ES and pt_BR

3.13.4
----------
* Update vonage methods

3.13.3
----------
* Update floweditor to 3.1.1

3.13.2
----------
* Update floweditor to 3.1.0

3.13.1
----------
* Update floweditor to 3.0.2

3.13.0
----------
* Adjust retail consumers

3.12.4
----------
* Add Hotjar

3.12.3
----------
* Update floweditor to 3.0.1

3.12.2
----------
* Remove references with digit 9 in flows

3.12.1
----------
* Hotfix: Resolve error calling elasticsearch

3.12.0
----------
* Fix error on code_check
* Consumer to delete flows objects
* Publisher that will send event that flows were created
* Add consumer to integrate feature template
* Improve query on elasticsearch

3.11.0
----------
* Update floweditor to 3.0.0
* Support new floweditor static file handling
* Add attributes in headers
* Add waba and phone number in billing endpoint
* Change trim flow start task to delete api starts

3.10.10
----------
* Update floweditor to 2.17.1

3.10.9
----------
* Update flow start endpoint to receive query params
* Remove WAC type from update_api_version call
* feat: allow brain

3.10.8
----------
* Add throttle scope to flowstart endpoint

3.10.7
----------
* Change attribute in elastic return
* Update weni-rp-apps to 2.8.7
* Update floweditor to 2.17.0

3.10.6
----------
* Add active_catalog key in update-catalog endpoint
* Convert timeout variable to int

3.10.5
----------
* Update weni-rp-apps version to 2.8.6
* Create index to channel address

3.10.4
----------
* Update weni-rp-apps version to 2.8.5
* Add status choices in TemplateTranslation model

3.10.3
----------
* Change queryset to bring data of 15 days

3.10.2
----------
* Fix: Users endpoint optimization

3.10.1
----------
* Chore: Bump floweditor to 2.16.1

3.10.0
----------
* Chore: Bump floweditor to 2.16.0

3.9.4
----------
* Fix performance in normalize urns
* Change filter in templates endpoint

3.9.3
----------
* Chore: Bump floweditor to 2.15.1

3.9.2
----------
* Add config page for Teams Channel
* Fix: display messages in correct place

3.9.1
----------
* Add template field in Msg model and refact related endpoint
* Update contacts templates endpoint with new template field
* Remove validation in get_features function

3.9.0
----------
* Chore: Bump floweditor to 2.15.0

3.8.5
----------
* Add filter title in product endpoint
* Adjust database variables in Docker Compose to facilitate project execution
* Update before and after to support time in filter template endpoint
* Adds an endpoint that allows you to list projects from channels
* Chore: Bump floweditor to 2.14.0

3.8.4
----------
* Update weni-rp-apps version to 2.8.4

3.8.3
----------
* New field proj_uuid in org model
* Review inactive template and add status in template translation
* Update weni-rp-apps version to 2.8.3

3.8.2
----------
* Prevent template trimming on webhook calls

3.8.1
----------
* Creates endpoint that allows to simulate a flow

3.8.0
----------
* Create consumer to update user permissions

3.7.11
----------
* Chore: Bump floweditor to 2.13.1

3.7.10
----------
* Update weni-rp-apps to 2.8.2
* Call recent activities when flow is archived

3.7.9
----------
* Create internal endpoints that allows to create flow starts and broadcasts

3.7.8
----------
* Update weni-rp-apps to 2.8.1
* Consumer to update brain on
* Endpoint to update template status

3.7.7
----------
* Allow adding classifiers

3.7.6
----------
* Set fixed credits calculation

3.7.5
----------
* Remove credits check from sidebar

3.7.4
----------
* Fix overwritten floweditor version back to 2.13.0

3.7.3
----------
⚠️ Floweditor rolled back to 2.12.0
* Deactivate topup credits tasks
* Add brain_on in create project consumer
* Add brain_on field in Org model

3.7.2
----------
* Chore: Bump floweditor to 2.13.0

3.7.1
----------
* Block manual broadcast for large groups

3.7.0
----------
* Revert "fix error import contact digit 9"
* Change endpoint to update products vtex to be a celery task
* Fix pagination error and urns list empty
* Add publisher in EDA
* Update max length in product model fields
* Update rp-apps version to 2.8.0

3.6.9
----------
* Chore: Bump floweditor to 2.12.0

3.6.8
----------
* Chore: Bump floweditor to 2.11.1

3.6.7
----------
* Fix error import contact digit 9

3.6.6
----------
* Fix performance in contacts elastic endpoint
* Update rp-apps version to 2.7.11

3.6.5
----------
* Hotfix using 3.6.2 version to adjust permission in contact_elastic endpoint

3.6.4
----------
* Change urn return in elastic serializer

3.6.3
----------
* Add condition when not receive parameter
* Update rp-apps version to 2.7.10

3.6.2
----------
* Add filter to contact_templates endpoint
* Endpoint to get contacts elasticsearch

3.6.1
----------
* Endpoint contacts_lean
* Disable template instead deleting

3.6.0
----------
* Chore: Bump floweditor to 2.11.0

3.5.9
----------
* Add endpoint to get contacts templates
* Add user token in facebook tasks
* Add params to filter groups in contacts endpoint

3.5.8
----------
* Chore: Bump floweditor to 2.10.4

3.5.7
----------
* Chore: Bump floweditor to 2.10.3

3.5.6
----------
* Add test for intelligence endpoint
* Add endpoint to update products by integrations
* Update rp-apps from 2.7.8 to 2.7.9

3.5.5
----------
* Chore: Bump floweditor to 2.10.2

3.5.4
----------
* Chore: Bump floweditor to 2.10.1

3.5.3
----------
* Fix error when nexus return 500

3.5.2
----------
* Sync products for only active_catalog
* Create endpoint to get project intelligences
* feat: add knowledge bases endpoint for the floweditor
* feat: update floweditor to 2.10.0

3.5.1
----------
* Update active catalog endpoint

3.5.0
----------
* Add endpoint to receive templates from integrations
* Refact Templates models
* Add endpoints to create catalog
* Update task according to new templates models
* Add trim template method to delete template

3.4.3
----------
* Hotfix: Remove icontains in contacts endpoint

3.4.2
----------
* Update contact URN filter to icontains
* Endpoint to get flows labels
* Add labels parameter in flow endpoint
* Remove empty body in 204 status return
* Add user_email in update project config
* Add translations in template and webhook emails
* Add search parameter in contact endpoint
* Bump floweditor to version 2.9.2 

3.4.1
----------
* Fix error when project is template

3.4.0
----------
* Add contact foreign key in httplog model
* Add log url button in contact history
* Add description in create project and create update project queue
* Dockerfile refactoring and add cache for build
* Bump floweditor version to 2.9.1

3.3.5
----------
* Add filters to Webhook view
* Create endpoint to export webhook and send email
* Filters and export in webhook page
* Update floweditor to 2.9.0

3.3.4
----------
* Change update_api_version method to save channel with update_fields
* Fix duplicated registers in template.json endpoint
* Add cycle attribute in request_logs sequence

3.3.3
----------
* Handle updated geo attachments

3.3.2
----------
* Fix error when not exist an active catalog
* Add catalogs in get_features flow view
* Update Floweditor to 2.8.2

3.3.1
----------
* Update Floweditor to 2.8.1

3.3.0
----------
* Update Floweditor to 2.8.0
* Add models to wpp_product app
* Create task to update catalog and product
* Add endpoint to GET products
* Implement SentenX in flows
* Create endpoint to create/update catalog
* Send product contact history event

3.2.1
----------
* Chore: Update Floweditor to 2.7.1

3.2.0
----------
* Add filters in template.json endpoint
* Fix error in import trigger
* Chore: Update Floweditor to 2.7.0
* Feat: Remove Helphero
* Feat: Control tools guide and modal

3.1.5
----------
* Update FlowEditor to version 2.6.5

3.1.4
----------
* Update FlowEditor to version 2.6.4
* Re-add feedback delayed toggle

3.1.3
----------
* Update FlowEditor to version 2.6.3

3.1.2
----------
* Update FlowEditor to version 2.6.2

3.1.1
----------
* Update FlowEditor to version 2.6.1

3.1.0
----------
* Fix CI
* Update FlowEditor to version 2.6.0
* Remove workspace edit and classifier delete
* Redesign FlowEditor feedback

3.0.1
----------
* Add INTENT_URL in environment and add classifier intention sync
* Update version of weni-rp-apps to 2.7.8

3.0.0
----------
* Add authorizations for users in project creation
* Add get_or_create in project creation
* Remove has issues in flows
* Add handle consumers in event_driven handle
* Create classifier consumer
* Create ticketer consumer

2.2.4
----------
* Update FlowEditor to version 2.5.2

2.2.3
----------
* Update FlowEditor to version 2.5.1

2.2.2
----------
* Update FlowEditor to version 2.5.0

2.2.1
----------
* Update FlowEditor to version 2.4.1

2.2.0
----------
* Update FlowEditor to version 2.4.0

2.1.0
----------
* Create function to add integrations list to export flow
* Create projets and template type consumers
* Add project and template type handlers in event_driven
* Update FlowEditor to version 2.3.0

2.0.7
----------
⚠️ FlowEditor broken due to incorrect build
* Update settings.dev to include weni.internal apps
* Create integration request model
* Update version of weni-rp-apps to 2.7.7
* Create projects and TemplateType model

2.0.6
----------
⚠️ FlowEditor broken due to incorrect build
* Update FlowEditor to version 2.2.0

2.0.5
----------
* Update FlowEditor to version 2.1.0

2.0.4
----------
* Update FlowEditor to version 2.0.3

2.0.3
----------
* Create and Setup event driven app
* Checks if the user user_org exists before fetching triggers 

2.0.2
----------
* Update FlowEditor to version 2.0.2
* Add id prefix on jquery selectors to prevent css conflict with unnnic modals 
* Remove delayed toggle and changed alert color

2.0.1
----------
* Update FlowEditor to version 2.0.1

2.0.0
----------
* Update FlowEditor to version 2.0.0
* Modified trigger flow button text

1.9.11-rapidpro-7.1.27
----------
* Update version of weni-rp-apps to 2.7.6

1.9.10-rapidpro-7.1.27
----------
* Add tests to tickets model
* Add test to instagram
* Add test to legacy/migrations file

1.9.9-rapidpro-7.1.27
----------
* Add tests to Templatetag
* Add test to Teams channel
* Add tests to api app

1.9.8-rapidpro-7.1.27
----------
* Feat: Added new rate again step into floweditor feedback

1.9.7-rapidpro-7.1.27
----------
* Update version of weni-rp-apps to 2.7.5

1.9.6-rapidpro-7.1.27
----------
* Update version of weni-rp-apps to 2.7.4

1.9.5-rapidpro-7.1.27
----------
* Add test to Twilio Flex
* Add test to RocketChat
* Add tests to Weni Chats
* Add tests to ChatGPT
* Add tests to org app
* Add tests for flows views
* Refact externals model to not use ConnectViewBase
* update floweditor to 1.3.1
* Feat: FlowEditor Feedback component
* Remove Org name edit option

1.9.4-rapidpro-7.1.27
----------
* Update version of weni-rp-apps to 2.7.3
* Add mail_base.html and msg_mail_body.haml 

1.9.3-rapidpro-7.1.27
----------
* Update version of weni-rp-apps to 2.7.2
* Remove weni.internal.msgs module import from INSTALLED_APPS

1.9.2-rapidpro-7.1.27
----------
* Update version of weni-rp-apps to 2.7.1
* Add task generate_sent_report_messages
* Change staging build

1.9.1-rapidpro-7.1.27
----------
* Update version of weni-rp-apps to 2.7.0

1.9.0-rapidpro-7.1.27
----------
* Implement tests for context_processors_weni
* Add tests to middleware
* Add tests to omie type
* Update python version in docker file
* External service chatgpt
* remove migration 0091 org plan
* Create action endpoint to chatgpt
* Update version of weni-rp-apps to 2.6.0
* Update FlowEditor to 1.3.0

1.8.10-rapidpro-7.1.27
----------
* Update version of weni-rp-apps to 2.5.0

1.8.9-rapidpro-7.1.27
----------
* Update version of weni-rp-apps to 2.4.4

1.8.8-rapidpro-7.1.27
----------
* Change in CI, from './manage.py' to 'python manage.py'
* Update verion of weni-rp-apps to 2.4.3

1.8.7-rapidpro-7.1.27
----------
* Add a condition to enable httplog_webhook to a org
* New trigger onboard modal

1.8.6-rapidpro-7.1.27
----------
* Update version of weni-rp-apps to 2.4.2

1.8.5-rapidpro-7.1.27
----------
* Update version of weni-rp-apps to 2.4.1
* Chore: Update FlowEditor to 1.2.1
* fix: add weni prefix to css classes
* Remove iso-639 lib from pip-requires and lock in CI

1.8.4-rapidpro-7.1.27
----------
* Update README to flows build status
* Adjust ticketers errors tests
* Adjust tests in flows
* Resolve errors in flows CI
* Run black in flows
* Update Dockerfile to lock requests version

1.8.3-rapidpro-7.1.27
----------
* Update weni-rp-apps from 2.3.4 to 2.4.0

1.8.2-rapidpro-7.1.27
----------
* Update weni-rp-apps from 2.3.3 to 2.3.4

1.8.1-rapidpro-7.1.27
----------
* Update weni-rp-apps from 2.3.2 to 2.3.3
* Removing the internal ticketer this will no longer be used
* Update release function in external services
* Add contact name filter in ContactEndpoint

1.8.0-rapidpro-7.1.27
----------
* Use Weni Floweditor from package.json

1.7.2-rapidpro-7.1.27
----------
* Update weni-rp-apps from 2.3.0 to 2.3.2
* Remove codecov package from pyproject
* Add read field in serializer of MsgReadSerializer

1.7.1-rapidpro-7.1.27
----------
* Add teams app in temba celery autodiscovery list

1.7.0-rapidpro-7.1.27
----------
* Update weni-rp-apps from 2.2.0 to 2.3.0
* External services support on Weni Flows
* Add endpoint to list type action

1.6.23-rapidpro-7.1.27
----------
* Update weni-rp-apps from 2.1.3 to 2.2.0

1.6.22-rapidpro-7.1.27
----------
* Adds read status in status choices

1.6.21-rapidpro-7.1.27
----------
* Update weni-rp-apps from 2.1.2 to 2.1.3

1.6.20-rapidpro-7.1.27
----------
* Transforms ContactImport model constants into environment variables

1.6.19-rapidpro-7.1.27
----------
* Update gunicorn start

1.6.18-rapidpro-7.1.27
----------
* fix: case removal and reorder on expression and field routers [flow-editor #19](https://github.com/Ilhasoft/floweditor/pull/19)
* fix: change the has_issues field to False, when create flow

1.6.17-rapidpro-7.1.27
----------
* Fix: add weni.s3 to installed_apps

1.6.16-rapidpro-7.1.27
----------
* Revert "fix: add weni.s3 to installed_apps"

1.6.15-rapidpro-7.1.27
----------
* Update weni-rp-apps from 2.0.1 to 2.1.0
* Add activities app on INSTALLED_APPS
* fix: add weni.s3 to installed_apps
* feat: Adjustment in welcome flow

1.6.14-rapidpro-7.1.27
----------
* Add Courier S3 endpoint env key
* Update weni-rp-apps to 2.0.1

1.6.13-rapidpro-7.1.27
----------
* Adds exclusion list of channels that go to integrations
* Update rp-apps to 2.0.0

1.6.12-rapidpro-7.1.27
----------
* Create endpoint that returns success orgs

1.6.11-rapidpro-7.1.27
----------
* Update weni-rp-apps package to support gRPC-REST conversion

1.6.10-rapidpro-7.1.27
----------
* Internal ticketer conditional on org initialize

1.6.9-rapidpro-7.1.27
----------
* Modify contact history request trigger method to `load`

1.6.8-rapidpro-7.1.27
----------
* Add weni-rp-apps orgs_api app

1.6.7-rapidpro-7.1.27
----------
* Weni announcement as billing alert

1.6.6-rapidpro-7.1.27
----------
* Add ticketer name input field on twilioflex connect #380

1.6.5-rapidpro-7.1.27
----------
* Env for `refresh_whatsapp_templates` task time schedule

1.6.4-rapidpro-7.1.27
----------
* Improve `trim_channel_logs_task` performance by splitting the query

1.6.3-rapidpro-7.1.27
----------
* Bump weni-rp-apps from 1.0.28 to 1.0.29
* Locks the Poetry version to 1.1.15 #371

1.6.2-rapidpro-7.1.27
----------
* Improve trim_http_logs_task performance by splitting the query

1.6.1-rapidpro-7.1.27
----------
* Bump weni-rp-apps from 1.0.27 to 1.0.28

1.6.0-rapidpro-7.1.27
----------
* Bump weni-rp-apps from 1.0.26 to 1.0.27
* connect wenichats ticketer integration
* Enable CORS on Rapidpro
* fix: sidemenu padding
* Downgrade Sentry version from 1.9.9 to 1.9.8

1.5.9-rapidpro-7.1.27
----------
* Bump weni-rp-apps from 1.0.25 to 1.0.26

1.5.8-rapidpro-7.1.27
----------
* Remove gcc dependencies from Dockerfile

1.5.7-rapidpro-7.1.27
----------
* Lock dulwich package version into 0.20.45

1.5.6-rapidpro-7.1.27
----------
* Add build dependencies on Dockerfile

1.5.5-rapidpro-7.1.27
----------
* Update gunicorn to support max_requests #348 

1.5.4-rapidpro-7.1.27
----------
* Bump weni-rp-apps from 1.0.24 to 1.0.25

1.5.3-rapidpro-7.1.27
----------
* Adjust weni.internal in INSTALLED_APPS

1.5.2-rapidpro-7.1.27
----------
* Add weni.internals to INSTALLED_APPS

1.5.1-rapidpro-7.1.27
----------
* Bump weni-rp-apps from 1.0.22 to 1.0.23
* add iframe post message on editor load

1.5.0-rapidpro-7.1.27
----------
* Feat: Hide org config fields
* Remove mozilla_django_oidc SessionRefresh middleware
* RocketChat Ticketer out of beta

1.4.0-rapidpro-7.1.27
----------
* Integration support with Microsoft Teams

1.3.5-rapidpro-7.1.27
----------
* Update FB api version to 14.0 to get templates for WhatsApp Cloud
* Redirect advice #325 

1.3.4-rapidpro-7.1.27
----------
* Fix message templates syncing for new categories #321 (Nyaruka refference change api facebook version)

1.3.3-rapidpro-7.1.27
----------
* Fix Facebook channel creation #319 

1.3.2-rapidpro-7.1.27
----------
* Update weni-rp-apps to 1.0.20

1.3.1-rapidpro-7.1.27
----------
* Update weni-rp-apps to 1.0.19

1.3.0-rapidpro-7.1.27
----------
* Update weni-rp-apps to 1.0.18
* WhatsApp Cloud New Channel Feature
* Slack channel

1.2.7-rapidpro-7.1.27
----------
* Link translation using MutationObserver for FlowEditor links

1.2.6-rapidpro-7.1.27
----------
* RapidPro updated to v7.1.27

1.2.6-rapidpro-7.0.4
----------
 * HelpHero iframe event

1.2.5-rapidpro-7.0.4
----------
 * Helphero integration
 * New Sample Flow

1.2.4-rapidpro-7.0.4
----------
 * New Weni announcement
 * Option to disable OIDC Authentication

1.2.3-rapidpro-7.0.4
----------
 * Update weni-rp-apps to 1.0.16

1.2.2-rapidpro-7.0.4
----------
 * Update weni-rp-apps to 1.0.15
 * Change twilioflex form labels and help text

1.2.1-rapidpro-7.0.4
----------
 * Change refresh templates task schedule to 1h

1.2.0-rapidpro-7.0.4
----------
 * Add ticketer Twilio Flex

1.1.8-rapidpro-7.0.4
----------
 * Added option to exclude channels from claim view when not in the Weni Flows design

1.1.7-rapidpro-7.0.4
----------
 * Added LogRocket in place of Hotjar

1.1.6-rapidpro-7.0.4
----------
 * Add subscribed_apps permission for Instagram Channel
 * Feature to limit recovery password to 5 times in 12 hours.

1.1.5-rapidpro-7.0.4
----------
 * Update weni-rp-apps to 1.0.13
 * Add pages_read_engagement permission for Instagram
 * Fix: back button history behavior 
 * Downgrade elasticsearch version to 7.13.4

1.1.4-rapidpro-7.0.4
----------
 * Update weni-rp-apps to 1.0.12

1.1.3-rapidpro-7.0.4
----------
 * Fix: Use original filename instead uuid at end of path on upload attachment

1.1.2-rapidpro-7.0.4
----------
 * Fix: Branding with privacy url

1.1.1-rapidpro-7.0.4
----------
 * Fix: Kyrgyzstan whatsapp language code

1.1.0-rapidpro-7.0.4
----------
 * Merge instagram channel
 * Lock weni-rp-apps to 1.0.8
 * Feat/back button missing

1.0.7-rapidpro-7.0.4
----------
 * Fix: Gujarati whatsapp language code

1.0.6-rapidpro-7.0.4
----------
 * Add background flow type, location support and title variables in branding info.

1.0.5-rapidpro-7.0.4
----------
 * set NON_ISO6391_LANGUAGES on temba/settings.py.prod

1.0.4-rapidpro-7.0.4
----------
 * fixed CELERY_BROKER_URL

1.0.3-rapidpro-7.0.4
----------
 * DATABASES["readonly"] setting fixed

1.0.2-rapidpro-7.0.4
----------
 * Removed old two-factor authentication

1.0.1-rapidpro-7.0.4
----------
* RapidPro updated to v7.0.4
  * Settings updated on temba/settings.py.prod
    * LOG_TRIM_* variables replaced by RETENTION_PERIODS
    * CELERYBEAT_SCHEDULE updated to CELERY_BEAT_SCHEDULE
* Python updated to 3.9

1.0.1-rapidpro-6.5.15
----------
 * Downgrade psycopg2-binary version to 2.8.6 
 * Removes discontinued elasticapm processor 
 * Add weni-rp-apps to pip dependencies

1.0.0-rapidpro-6.5.15
----------
 * RapidPro v6.5.15
 * Dockerfile with python 3.6 and NodeJS 12
 * Dockerfile with Varnish 6.0 for static files caching
 * Added APM
 * Added log config
 * Allowed 32MB of client body size
 * Added a new env var to enable/disable existing loggers
 * Added weni-rp-apps into INSTALLED_APPS
 * Added Custom layout for use within Weni Connect
 * Enabled authentication from OIDC
 * Enabled CSP configuration
 * Removed Authorization from webhookresult and channellog requests on read
 * Added communication with Weni Connect via PostMessage
