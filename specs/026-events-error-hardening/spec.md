# Engineering Specification: Generic error responses on the datalake events endpoints

**Repository**: weni-ai/flows — backend

**Feature Branch**: `026-events-error-hardening`

**Created**: 2026-12-09

**Status**: Implemented (SDD Lite)

**Cycle**: SDD Lite. The change touches the views, one serializer, a new reporting helper module, tests and the changelog, all in `temba/api`. No migration, no new endpoint, no Courier or Mailroom coordination. Removing anonymous access to the events health check changes a public contract, which is an SDD Full trigger under Principle IV. Lite is kept because the change stays in one app, ships no migration, has no caller in this repository or in the sibling Weni repositories checked, and is announced in the `WENI-CHANGELOG.md` entry (FR-012).

**Source of truth**: local, unversioned analysis `analise_events.md` (not committed). This spec deliberately does not restate hostnames, URLs, account identifiers, ARNs, role or secret names, or sample leaked messages; placeholders such as `<host-interno>` and `<arn>` stand in for them. Read the local analysis for the concrete evidence.

**Input**: User description: "Corrigir o vazamento de detalhes internos nas respostas de erro dos endpoints de events do datalake."

## Origin Without Product Spec

- Product Spec: none
- Problem: Four datalake events endpoints in `temba/api/v2/views.py` catch every exception and return its text to the caller. Exceptions raised by the datalake SDK and its HTTP and AWS clients carry internal infrastructure details and the full request query string, and one of the endpoints (the events health check) is anonymous. Those failures also never reach Sentry, so operators do not see them.
- Acceptance criteria:
  - AC-1: When the datalake call fails with any exception, `GET api/v2/events`, `GET api/v2/events_v2` (gateway alias `api/v1/events`) and `GET api/v2/events_group_by` respond with HTTP 500 and the body `{"error": "Error querying events."}`. The body contains no part of the exception text.
  - AC-2: When the datalake call fails with any exception, `GET api/v2/events_healthcheck` responds with HTTP 503 and the body `{"status": "error", "message": "get_events service is unavailable"}`. The body contains no part of the exception text.
  - AC-3: Every failure of the datalake call (AC-1, AC-2) produces exactly one Sentry event, sent by a single `sentry_sdk.capture_exception` inside a `push_scope` that carries the scrubbing processors and the tags `endpoint`, `org_id`, `project_uuid`, `user_id` and `correlation_id`. It also produces exactly one `WARNING` log record that names the exception types of the chain, with no `exc_info` and no exception message, so the logging integration does not turn it into a second Sentry event.
  - AC-4: The Sentry event contains no exception message (of any exception in the chain), frame local variables, HTTP breadcrumbs, request body, `request.query_string`, `request.cookies`, or request headers (at minimum `Authorization`, `Cookie` and `X-Forwarded-For` are absent). Its `user` holds only `id`, with no `email`, `username` or `ip_address`. Neither the event nor the log record contains the values of the request filters.
  - AC-5: A request with `silver=true` and a `table` outside the SDK's silver tables is rejected with HTTP 400 and a validation error keyed by `table`, and the datalake is not called. This applies to the three events endpoints.
  - AC-6: A request to `events_group_by` without `metadata_key` (or with an empty one) is rejected with HTTP 400 and a validation error keyed by `metadata_key`, and the datalake is not called.
  - AC-7: `GET api/v2/events_healthcheck` uses the same authentication, permission (`orgs.org_api`) and throttle as `GET api/v2/events`. An unauthenticated request, or one whose user lacks `orgs.org_api` in the org, is rejected with the standard DRF 401 or 403 response before any datalake call. An authorized request runs the check against the project of the caller's org. When the request resolves no org (for example, a module JWT without a project claim) or the org has no `proj_uuid`, the datalake is not called and the response is the generic 503 from AC-2. That case produces one `WARNING` log record and no Sentry event.
  - AC-8: Successful responses of the four endpoints keep their status and body. The events endpoints forward the same parameters to the datalake as today; the health check forwards the caller's project instead of a configured one.
  - AC-9: Regression tests in `temba/api/v2/tests.py` cover AC-1 through AC-8, and the existing tests that asserted the exception text in the body, or anonymous access to the health check, are updated.

## Scope in This Repository

**This repository implements**:

- Generic, stable error bodies on the four endpoints, keeping today's keys and status codes.
- One scrubbed Sentry event and one minimal log record per failure, with opaque context and no personal data.
- Validation at the serializer of the two client-input errors that the SDK currently rejects as exceptions (`table` with `silver=true`, `metadata_key` on `events_group_by`).
- The events health check moved under the same authentication, permission and throttle as the events endpoint (AC-7).
- Regression tests and updates to the tests that lock in the current behaviour.
- A `WENI-CHANGELOG.md` entry marked as a security fix.

**Out of scope here** (follow-ups, not implemented by this spec):

- **weni-datalake-sdk**: HTTP requests without a timeout, TLS verification disabled, the request URL embedded in exception messages, and secrets fetched (one STS call plus one Secrets Manager call) on every request. Principle X (explicit timeouts on external calls) can only be met by a change in the SDK; this spec cannot add a timeout around a call the SDK owns.
- Upper bound and validation of `limit` and `offset` on `events` and `events_group_by`.
- A possible similar leak in `temba/conversion_events/views.py`, where the SDK write error over gRPC is returned in the response body (around line 194). Not reproduced.
- Other endpoints outside `temba/api/v2/views.py` that return `str(e)` to the caller.
- `_parse_event_values` in `temba/api/v2/services/events.py` prints parsing errors with `print`, outside the structured logger.
- The platform-wide `send_default_pii=True` (`TODO(SENTRY_PII)` in the constitution). This spec scrubs only the events reported by these four endpoints.

## Current State

- `EventsEndpoint`, `EventsV2Endpoint` and `EventsGroupByCountEndpoint` extend `BaseAPIView` with `permission = "orgs.org_api"`. That gives them the authentication classes of `BaseAPIView` (module JWT, session token, API session, API token, basic), the permissions `SSLPermission` and `HasValidJWT | APIPermission`, and the `v2` throttle scope (`OrgUserRateThrottle`). Each validates the query with `EventFilterSerializer`, then wraps the datalake call in `try/except Exception as e` and returns `Response({"error": str(e)}, status=500)`.
- `EventsHealthCheckEndpoint` extends `views.APIView` with `permission_classes = []` and no throttle. It calls the SDK's `get_events` directly for the project in the `EVENTS_HEALTH_CHECK_PROJECT_UUID` environment variable and returns `{"status": "error", "message": str(e)}` with 503 on any exception. Each anonymous call costs one STS call, one Secrets Manager call and one Redshift query.
- The services in `temba/api/v2/services/events.py` call weni-datalake-sdk 0.6.1. Depending on the failure, the SDK exception (and its chained cause) carries one of the following:
  - the internal datalake API URL (`<host-interno>`) and metric name, when the upstream answers with a status other than 200;
  - the internal host, path and full query string, including the project UUID and the filter values, on a connection or DNS error;
  - AWS account identifiers, the IAM role name, the session name and the secret ARN (`<arn>`) on an access-denied error from STS or Secrets Manager;
  - environment variable names and botocore validation errors when configuration is missing.
- Reproduced locally and confirmed in a non-production environment.
- Because the views return a `Response` themselves, `temba_exception_handler` (`temba/api/support.py`) never sees these exceptions, so nothing is logged and nothing reaches Sentry. That handler cannot simply take over: it answers with a plain-text `HttpResponseServerError` without the `error` key, and only when `REST_HANDLE_EXCEPTIONS` is set, which would change the body format consumers rely on.
- Production initializes sentry-sdk 1.45 with `DjangoIntegration`, `CeleryIntegration`, `LoggingIntegration` (default `event_level` `ERROR`) and `send_default_pii=True` (`temba/settings_common.py`). As a result:
  - every `logger.error` becomes a Sentry event;
  - every event raised during a request carries all request headers (including `Authorization`, `Cookie` and `X-Forwarded-For`), the cookies, the query string and the user's `id`, `email`, `username` and `ip_address`;
  - with locals enabled, events also carry frame variables.
  For these endpoints the query string and frame variables hold `contact_urn`, `value` and `metadata`, which can contain phone numbers.
- The SDK rejects two client-input errors by raising before any network call: `table` not in its module-level `valid_tables` list (`weni_datalake_sdk.clients.redshift.events`) when `silver=true`, and a missing `metadata_key` on both group-by functions. Today both become a 500 whose body carries the SDK message.
- The public OpenAPI document for `GET /api/v1/events` already documents the 500 body as `{"error": "Error querying events."}` and the 400 body as validation errors keyed by parameter name.
- Precedent for reporting without leaking: `report_media_storage_failure` in `temba/api/v2/broadcast_media.py`. It sends a single `sentry_sdk.capture_exception` inside `push_scope`, with the tags `org_id`, `project_uuid`, `user_id` and `correlation_id`. Its scope carries the processors `remove_request_body_and_frame_vars` (`temba/utils/sentry.py`) and `_redact_exception_messages`. It then writes one `logger.warning` that names only the cause type. In the same module, `correlation_identifier` reads `X-Request-ID` or `X-Correlation-ID` and truncates the value to `MAX_CORRELATION_ID_LENGTH` (128).
- Test precedents: `capture_sentry_events` in `temba/flows/tests.py` (around line 3670) builds a client with `DjangoIntegration` and `send_default_pii=True`; `capture_sentry_events` in `temba/tests/media.py` enables locals; `APITest.assertEndpointAccess` checks anonymous, non-org, viewer and admin access.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - API clients never receive internal details in event errors (Priority: P1)

A project integration queries events through the public API (directly or through the gateway). When the datalake is unavailable, misconfigured or denies access, the client gets a stable, generic error that tells it the request failed, without any internal host, path, query string, cloud account, role or secret identifier.

**Why this priority**: The leak is active on a public, documented endpoint and exposes infrastructure identifiers useful for further attacks.

**Independent Test**: For each of the three events endpoints, make the datalake service raise an exception whose message contains a fake internal URL with a fake phone number in its query string, a fake ARN and a fake account ID. Assert the status, the exact body, and that none of the fake strings appear in the body.

**Acceptance Scenarios**:

1. **Given** an authenticated API caller, **When** the datalake call for `events`, `events_v2` or `events_group_by` raises any exception, **Then** the response is 500 with exactly `{"error": "Error querying events."}`.
2. **Given** the same failure, **When** the response body is inspected, **Then** it contains none of the exception text, including text from chained causes.
3. **Given** the datalake call succeeds, **When** any of the three endpoints is queried, **Then** the response is identical to today's.

---

### User Story 2 - Only authorized API callers can run the health check, and they learn only up or down (Priority: P1)

Today any unauthenticated caller on the internet can call the events health check, trigger datalake calls at will and read cloud identifiers from its error message. After the change, the health check accepts exactly the callers the events endpoint accepts. It runs against the caller's own project, is throttled like the events endpoint, and answers with one of two fixed bodies.

**Why this priority**: The health check holds the largest leak (account identifiers and secret ARN), requires no credential today and costs three backend calls per request.

**Independent Test**: Call the health check anonymously, as a user outside the org, and as an admin with a failing and with a healthy datalake. Assert the access results, that the datalake is not called for rejected callers, and the exact bodies for the authorized caller.

**Acceptance Scenarios**:

1. **Given** an anonymous caller or a user outside the org, **When** it calls `events_healthcheck`, **Then** the response is 401 or 403 with the standard DRF body and the datalake is not called.
2. **Given** a caller with `orgs.org_api` and a failing datalake, **When** it calls `events_healthcheck`, **Then** the response is 503 with exactly `{"status": "error", "message": "get_events service is unavailable"}`.
3. **Given** a caller with `orgs.org_api` and a healthy datalake, **When** it calls `events_healthcheck`, **Then** the response is 200 with exactly `{"status": "healthy", "message": "get_events service is operational"}`, and the datalake was queried for the caller's org project.
4. **Given** an authorized caller whose request resolves no org (for example, a module JWT without a project claim), or whose org has no project UUID, **When** it calls `events_healthcheck`, **Then** the datalake is not called, the response is the generic 503, one `WARNING` log record names the reason, and no Sentry event is sent.

---

### User Story 3 - Operators can diagnose datalake failures without personal data (Priority: P2)

When an events request fails, an operator finds one issue in Sentry that can be filtered by org, project, user, endpoint and correlation id, and shows which exception types and code path were involved. A log line names the exception types for the same failure. Neither carries a phone number, credential, session cookie, e-mail address or IP address.

**Why this priority**: Moving detail out of the response is only safe if it lands somewhere operators can use. Today these failures are invisible.

**Independent Test**: With a Sentry client configured as in production, trigger a failure from a request that holds a fake phone number in `contact_urn` and `value` and authenticates with a fake API token, and repeat it with a logged-in session. Assert one event with the expected tags and none of the sensitive values, and one `WARNING` log record with type names only.

**Acceptance Scenarios**:

1. **Given** a failing datalake call on any of the four endpoints, **When** the request completes, **Then** exactly one Sentry event is captured, with stack frames and exception types but empty exception messages.
2. **Given** the same failure, **When** the event is inspected, **Then** it is tagged `endpoint`, `org_id`, `project_uuid`, `user_id` and `correlation_id`, and its `user` holds only `id`.
3. **Given** the request carried an `Authorization` token, a session cookie, an `X-Forwarded-For` header and filter values, **When** the event is inspected, **Then** none of them appears, and neither does the query string, the cookies, the request body, frame variables or HTTP breadcrumbs.
4. **Given** the same failure, **When** logs are captured, **Then** exactly one `WARNING` record names the exception types of the chain and carries no `exc_info` and no exception message.

---

### User Story 4 - Clients get a useful 400 for their own input mistakes (Priority: P2)

A client that asks for an unknown silver table, or calls the group-by endpoint without `metadata_key`, gets a 400 that names the offending parameter and says what is expected, instead of a 500.

**Why this priority**: These are client errors that the SDK message describes today. Without serializer validation, User Story 1 would hide that useful message behind the generic 500.

**Independent Test**: Send `silver=true&table=<unknown>` to each events endpoint and a request without `metadata_key` to `events_group_by`. Assert 400, the error key, and that the service was not called.

**Acceptance Scenarios**:

1. **Given** `silver=true` and a `table` not in the SDK's silver tables, **When** any of the three events endpoints is called, **Then** the response is 400 with an error keyed by `table` listing the allowed values, and the datalake is not called.
2. **Given** `silver=false` (or absent) and any `table`, **When** the endpoint is called, **Then** `table` is ignored as today and no 400 is raised for it.
3. **Given** a call to `events_group_by` without `metadata_key` or with an empty one, **When** it is validated, **Then** the response is 400 with an error keyed by `metadata_key`, and the datalake is not called.
4. **Given** a call to `events` or `events_v2` without `metadata_key`, **When** it is validated, **Then** no error is raised for it, as today.

---

### Edge Cases

- The SDK wraps the original error in a new exception, so the stack trace has a chained cause whose message also carries the URL or AWS identifiers. Response, log and Sentry rules apply to the whole chain, not only to the outermost exception.
- Exceptions not raised by the SDK, such as an error while resolving the org or parsing the results inside the protected block, get the same generic response and the same reporting.
- Validation errors raised by the serializer (missing dates, the existing `table` requirement when `silver=true`, the new rules) still return 400 with the field-keyed body; they are not reported to Sentry.
- The correlation id follows `correlation_identifier` (FR-005): a header longer than 128 characters is truncated to its first 128, and an absent or empty header yields an empty `correlation_id` tag.
- `table` matching is exact and case-sensitive, like the SDK.
- The allowed silver tables come from the installed SDK version, so an SDK upgrade that adds or removes a table changes what the serializer accepts in the same change, with no copy to keep in sync.
- A module-JWT caller of the health check is accepted exactly as on the events endpoint (`HasValidJWT`) and has no user; its Sentry `user_id` tag is empty.
- `Org.proj_uuid` is nullable, and `str(None)` is the non-empty string `"None"`, which passes the SDK's `if not kwargs.get("project")` check. Without an explicit guard, an org without a project would send `project="None"` to the datalake. FR-013 stops this before the call. The case is the caller's configuration, not a datalake failure, so it is logged at `WARNING` and not sent to Sentry. A datalake outage therefore never hides behind it, and a misconfigured monitor does not raise alerts.
- Health check calls made with an API token are throttled per org and user under the `v2` scope, as on the events endpoint. Session callers (editor, explorer) are not throttled, as on every `BaseAPIView` endpoint.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: On any exception raised while fetching events, `EventsEndpoint`, `EventsV2Endpoint` and `EventsGroupByCountEndpoint` MUST respond with HTTP 500 and the body `{"error": "Error querying events."}`. The message MUST be a named constant shared by the three endpoints.
- **FR-002**: On any exception raised while checking the datalake, `EventsHealthCheckEndpoint` MUST respond with HTTP 503 and the body `{"status": "error", "message": "get_events service is unavailable"}`. The message MUST be a named constant.
- **FR-003**: No response of the four endpoints MUST contain any part of the text of an exception, including chained causes, raised by the datalake, the SDK, the HTTP client or the AWS client.
- **FR-004**: Each failure covered by FR-001 and FR-002 MUST be reported following `report_media_storage_failure` (`temba/api/v2/broadcast_media.py`):
  - exactly one `sentry_sdk.capture_exception` inside a `sentry_sdk.push_scope()` whose scope carries the tags in FR-005 and the processors in FR-006;
  - then exactly one log record that names the exception types of the chain (for example `outer=Exception cause=ConnectionError`), written without `exc_info`, without any exception message, and at `WARNING` level, so the production `LoggingIntegration` (`event_level` `ERROR`) does not create a second Sentry event.
- **FR-005**: The scope MUST be tagged `endpoint` (the view name), `org_id`, `project_uuid`, `user_id` (empty when there is no user) and `correlation_id` taken from `correlation_identifier` in `temba/api/v2/broadcast_media.py`, which reads `X-Request-ID` or `X-Correlation-ID` and truncates to 128 characters.
- **FR-006**: The processors on that scope MUST remove from the event:
  - the message of every exception in the chain, keeping types and stack frames (`_redact_exception_messages`);
  - frame local variables and `request.data` (`remove_request_body_and_frame_vars`);
  - HTTP breadcrumbs;
  - `request.query_string`, `request.cookies` and `request.headers`. Dropping the whole headers map is preferred; at minimum `Authorization`, `Cookie` and `X-Forwarded-For` MUST be absent. The client address in `request.env` (`REMOTE_ADDR`) MUST be absent as well;
  - from `event["user"]`: `email`, `username` and `ip_address`, keeping only `id`.

  The log record of FR-004 MUST NOT contain any of the above or any request filter value (`contact_urn`, `value`, `key`, `metadata`, `metadata_key`, `metadata_value`, `event_name`, `value_type`). Scrubbing MUST be scoped to these reports and MUST NOT change Sentry behaviour elsewhere.
- **FR-007**: When `silver=true`, `EventFilterSerializer` MUST reject a `table` that is not in the SDK's silver tables with a 400 error keyed by `table` that lists the allowed values. The allowed tables MUST come from `valid_tables` imported from `weni_datalake_sdk.clients.redshift.events`, exposed under a named, immutable constant in Flows, not a copied list. When `silver` is false, `table` MUST keep being ignored.
- **FR-008**: `events_group_by` MUST require a non-empty `metadata_key` and reject its absence with a 400 error keyed by `metadata_key`. `events` and `events_v2` MUST keep treating `metadata_key` as optional.
- **FR-009**: Requests rejected by FR-007 or FR-008 MUST NOT call the datalake.
- **FR-010**: `EventsHealthCheckEndpoint` MUST extend `BaseAPIView` with `permission = "orgs.org_api"`, inheriting its authentication classes, `SSLPermission`, `HasValidJWT | APIPermission` and the `v2` throttle scope. It MUST NOT declare its own `permission_classes`, `authentication_classes` or `throttle_classes`. A caller rejected by them MUST NOT trigger any datalake call. The check MUST query the project of the org resolved for the request (`self.get_org()`), and `EVENTS_HEALTH_CHECK_PROJECT_UUID` MUST no longer be read.
- **FR-011**: Successful responses of the four endpoints MUST keep their status and body.
- **FR-012**: `WENI-CHANGELOG.md` MUST record the change as a security fix in neutral wording that does not describe the vector, and MUST state that the events health check now requires the same API authentication as the events endpoint.
- **FR-013**: If `self.get_org()` returns `None` (for example, a module JWT without a project claim), or the org's `proj_uuid` is empty, the health check MUST NOT call the datalake and MUST respond with the generic 503 of FR-002. It MUST write exactly one `WARNING` log record naming the reason (`no_org` or `no_project`) and, when there is one, the org id. It MUST NOT send a Sentry event, because this is the caller's configuration and not a datalake failure.

### Key Entities

- **Datalake events request**: an org-scoped query (dates, optional filters, `silver`, `table`, `metadata_key`, `group_by`, `limit`, `offset`) that Flows forwards to the datalake through the SDK, with the org's project UUID added.
- **Generic error body**: the stable, documented error payload of each endpoint (`error` for the three events endpoints; `status` and `message` for the health check).
- **Failure report**: one scrubbed Sentry event (opaque tags, exception types, stack frames, user id only) and one `WARNING` log record (exception type names) per failure.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Across the regression matrix (four endpoints × four failure types: upstream non-200, connection error, access denied, missing configuration), 0 response bodies contain any fake URL, host, ARN, account ID or phone number placed in the exception text.
- **SC-002**: 100% of simulated datalake failures produce exactly one Sentry event with the required tags and exactly one `WARNING` log record. 0 events or records contain the fake phone number, the query string, the fake API token, the session cookie or the user's e-mail address.
- **SC-003**: 100% of requests with an invalid silver `table` or a missing `metadata_key` on group-by receive 400 without a datalake call.
- **SC-004**: After rollout, 0 unauthenticated requests to the health check reach the datalake, verified by the regression tests and by an anonymous call in staging that returns 401 or 403.
- **SC-005**: In the 24 hours after rollout, the rate of 200 responses on the three events endpoints stays at its pre-deploy baseline; the only expected shift is from 500 to 400 for the invalid-input requests in SC-003.

## Assumptions

- The generic 500 message is `Error querying events.`, matching the example already published in the public OpenAPI document, so consumers that display the message keep a coherent text. The health check message mirrors its existing success message.
- No consumer depends on the exception text in the `error` or `message` field to make decisions; no caller of these endpoints was found in the sibling Weni repositories checked (Connect, Chats, Nexus, Insights, billing, CLI, commons).
- No caller of the health check was found in those repositories either. A monitor that calls it anonymously will start receiving 401 or 403 and must be given an API token of an org whose project has events access.
- Moving the invalid-input cases from 500 to 400 does not break any working caller: those requests already fail before the SDK contacts the datalake.
- Sentry tags carry opaque identifiers only. The API token caller has no separate account concept here, so no account identifier is tagged (see Constitution Alignment, XIII).
- **Peak load (Principle XII)**: unchanged for the three events endpoints. The declared peak is their current peak; the change adds no outbound call, fan-out or state, and the views stay stateless. The health check stops being an anonymous cost vector. Today every anonymous call triggers one STS call, one Secrets Manager call and one Redshift query with no throttle. After the change, only authorized callers can trigger those calls, and token callers are bounded by the `v2` throttle like the events endpoint.

## Contracts

- `GET api/v2/events`, `GET api/v2/events_v2` (`api/v1/events` on the gateway), `GET api/v2/events_group_by`: 200 unchanged; 500 keeps `{"error": <string>}` with a fixed message; 400 now also covers invalid silver `table` and, on group-by, missing `metadata_key`, with the existing field-keyed validation body. Backward compatible; no SemVer major change.
- `GET api/v2/events_healthcheck`: 200 and 503 keep their keys, and the 503 message becomes fixed. The endpoint now requires the same API authentication and `orgs.org_api` permission as `GET api/v2/events`, so unauthenticated callers get 401 or 403. It also checks the caller's project instead of a configured one. This removes anonymous access, which is not backward compatible for an anonymous caller (see Constitution Alignment, IV).

## Health Check Access Decision

- **Decision (2026-12-09, requester)**: the events health check stays, with the same authentication, permission and throttle as the events endpoint (`BaseAPIView`, `permission = "orgs.org_api"`).
- **Why this complies with Principle XVII**: the endpoint declares an explicit, role-based permission (`orgs.org_api` in the caller's org, or a module JWT through `HasValidJWT`), the same one the events endpoint uses. No empty permission list, `IsAuthenticated`, `AllowAny` or always-allow permission remains.
- **Why the check runs on the caller's project**: XVII asks that the permission authorize the action on that specific resource. With the configured project, any caller holding `orgs.org_api` in any org would make Flows query a project that is not theirs. Querying the caller's own project keeps the action inside the org the permission was checked against. It still proves the datalake path end to end.
- **Callers**: none found in this repository or in the sibling Weni repositories checked. Any external monitor must switch to an authenticated call.

## Observability

- One Sentry event per failure, sent by a single `capture_exception` inside `push_scope`. It is tagged `endpoint`, `org_id`, `project_uuid`, `user_id` and `correlation_id` and scrubbed as in FR-006: no exception messages, frame variables, breadcrumbs, body, query string, cookies or headers, and `user` reduced to `id`.
- One `WARNING` log record per failure naming the exception types of the chain, with no `exc_info` and no messages. `WARNING` is below the production `LoggingIntegration` event level, so it does not create a second Sentry event.
- A health check request with no org or no project (FR-013) writes one `WARNING` log record with the reason and no Sentry event.
- Validation 400s and access rejections are standard DRF responses and are not reported to Sentry.

## Failure Handling

- Any exception in the datalake block becomes the generic 500 (503 for the health check), plus the Sentry event and the log record.
- No retry is added; callers own retry, as today.
- Timeouts on the datalake call remain the SDK's responsibility (follow-up above).

## Test Strategy

All tests live in `temba/api/v2/tests.py` using the existing `APITest` / `TembaTest` classes. Fake values: a URL under the reserved `.invalid` TLD whose query string carries a fake phone number, a fake ARN with an all-zero account ID, a fake environment variable name, a fake API token and a fake `X-Forwarded-For` address. No real value is used.

Sentry assertions use a client configured as in production: `DjangoIntegration`, `LoggingIntegration` (default `event_level` `ERROR`) and `send_default_pii=True`, with locals enabled. It is built like the `capture_sentry_events` helper in `temba/flows/tests.py` (around line 3670), with `LoggingIntegration` listed explicitly. Events are collected after every processor has run and nothing is sent. Each Sentry test asserts that exactly one event was captured. That proves the `WARNING` log record did not become a second event.

| Acceptance criterion | How this repository proves it |
|----------------------|-------------------------------|
| AC-1 generic 500 | For `events`, `events_v2` and `events_group_by`, patch the service to raise an exception built from the fake values, with a chained cause carrying them too. Assert 500, the exact body, and that no fake value appears in `response.content`. Replaces the body assertions of `test_get_events_exception`, `test_events_v2_get_events_exception` and `test_get_events_group_by_count_exception`. |
| AC-2 generic 503 | As an admin, patch `temba.api.v2.views.dl_get_events` to raise the same exception; assert 503, the exact body, and no fake value in the response. Replaces the `assertIn("Service unavailable", data["message"])` assertion in `test_health_check_service_error`. |
| AC-3 one event, one log | For each endpoint, under the production-like client: exactly one event, with the tags `endpoint`, `org_id`, `project_uuid`, `user_id` and `correlation_id`. `assertLogs("temba.api.v2.events_reporting", level="WARNING")` (the helper's logger, not the root logger) shows exactly one record naming the exception types, with `record.exc_info` empty and no fake value in `record.getMessage()`. No record at `ERROR` or above is emitted on that logger. |
| AC-4 no personal data | Two requests per endpoint. One authenticates with the fake API token in `Authorization` and also sends `X-Forwarded-For` and `X-Request-ID`. The other is a logged-in session, so it carries the session cookie and the user has an e-mail address. Both put the fake phone number in `contact_urn` and `value`. In the serialized event, assert these are absent: the token, the session cookie value, the user's e-mail, the fake address, the phone number, the query string and exception messages. Assert `request` has no `headers`, `cookies` or `query_string` (or at minimum no `Authorization`, `Cookie` or `X-Forwarded-For`), that frames have no `vars`, that there are no breadcrumbs, and that `user` equals `{"id": <user id>}`. Also check that a correlation header longer than 128 characters is tagged truncated to 128. |
| AC-5 silver table | Each events endpoint: `silver=true&table=<unknown>` returns 400 keyed `table`; service mock not called. Every table in the SDK's `valid_tables` is accepted. Update `test_events_endpoint_passes_silver_and_table` and `test_events_v2_passes_silver_and_table` to use a table from `valid_tables` instead of `my_table`. Add a case with `silver=false` and an arbitrary `table` returning 200. |
| AC-6 metadata_key | `events_group_by` without `metadata_key` and with an empty one returns 400 keyed `metadata_key`; service not called. Existing group-by tests that expect 200 (`test_events_group_by_count_endpoint`, the payload parsing tests, `test_events_group_by_endpoint_uses_org_without_user`) and the exception test send a `metadata_key`. `events` without `metadata_key` still returns 200. |
| AC-7 health check access | `assertEndpointAccess` on `events_healthcheck` (anonymous and non-org user get 403; admin gets 200), with `dl_get_events` asserted not called for rejected callers. Admin success asserts the datalake was called with the org's `proj_uuid` and that `EVENTS_HEALTH_CHECK_PROJECT_UUID` is ignored. `test_health_check_success` and `test_health_check_service_error` are updated to log in and drop the environment patch. No-org and no-project cases are tested under the production-like client: an org whose `proj_uuid` is `None`, and a request that resolves no org (for example, a module JWT without a project claim). Each asserts the generic 503, that `dl_get_events` was not called, exactly one `WARNING` record on `temba.api.v2.events_reporting` naming the reason, and zero Sentry events. |
| AC-8 success unchanged | Existing success tests for the four endpoints pass with only the input and authentication changes above. |
| AC-9 | All of the above in `temba/api/v2/tests.py`. |

**Flow coverage** (Principle XIV): each regression test goes through the full request path: URL → authentication and permission → serializer → service → response, with only the SDK or service boundary mocked.

**Failure paths**: upstream non-200, connection error, access denied, missing configuration, invalid silver table, missing `metadata_key`, unauthenticated and non-org health check callers, health check request with no org or with an org without a project.

**Gates**: `poetry run coverage run manage.py test temba.api.v2`, clean `./code_check.py`, green `.github/workflows/ci.yml`. No new `# pragma: no cover`.

## Rollout and Rollback

1. Deploy Flows. No migration.
2. Watch 5xx and 400 rates on the three events endpoints and 401/403 on the health check, and confirm that failures now appear in Sentry as one event each, with the expected tags and without personal data. Call the health check anonymously in staging and confirm 401 or 403.
3. **Rollback**: revert the change. Rolling back reopens the leak and anonymous access, so prefer a forward fix.

## Constitution Alignment

| Principle | How this spec complies | Exception + justification |
|-----------|------------------------|---------------------------|
| I. Version Control and Review | PR to `main` with review and green `ci.yml`. | none |
| II. Security and Secrets | Stops returning infrastructure and secret identifiers to callers; strips credentials and cookies from the Sentry event. No new secret. | none |
| III. Observability | One structured log record per failure with exception type names only; no filter values, messages or credentials; correlation id tagged in Sentry. | none |
| IV. Versioned Contracts | Body keys and status codes kept; fixed message already in the public OpenAPI example; invalid inputs move from 500 to 400 within the documented 400 shape. | Removing anonymous access to the health check is not backward compatible for an anonymous caller. It ships without a deprecation window because keeping the endpoint open would violate XVII. No caller was found, and the change is announced in the changelog entry. |
| V. Specification Traceability | Opens with `## Origin Without Product Spec`; each AC maps to a test. | none |
| VI. No Silent Divergence | Not applicable: no product spec. | none |
| VII. Commit Messages | Atomic Conventional Commits, e.g. `fix: return generic errors on events endpoints`, `fix: validate events table and metadata_key`, `fix: require api auth on events healthcheck`. | none |
| VIII. Changelog Maintenance | `fix: (security) …` bullet in `WENI-CHANGELOG.md`, neutral wording, noting the health check authentication requirement. | none |
| IX. Never Trust the Client | `table` and `metadata_key` validated in the serializer before the datalake call; health check authorization enforced on the server. | none |
| X. Fail Gracefully and Predictably | Consistent generic error responses; no internal details returned. | Explicit timeout on the datalake call needs an SDK change (follow-up). |
| XI. Bounded Retry Over REST | No new propagation; no retry added. | none |
| XII. Scalability and Peak Load | Stateless; peak declared in Assumptions; the health check's anonymous cost vector is removed and token callers are throttled. | none |
| XIII. Diagnosable Errors | One Sentry event per failure with org id, project UUID, user id and correlation id; user reduced to `id`; no personal data. | No account identifier applies to API token callers on these endpoints. The platform's `send_default_pii=True` stays `TODO(SENTRY_PII)`; the scoped processors neutralize it for these reports. |
| XIV. Tests Exercise Flows | Full-request regression tests per endpoint and failure type, with a production-like Sentry client; tests that locked in the leak or anonymous access are updated. | none |
| XV. Explicit Over Clever | Error messages are named constants; the allowed tables come from the SDK under a named constant; the log level choice is explained where the log is written. | none |
| XVI. Contained Changes | Only the four endpoints, `EventFilterSerializer` (or a group-by subclass), the scoped report helper, tests and changelog. Other `str(e)` endpoints stay as follow-ups. | none |
| XVII. Explicit, Scoped Authorization | All four endpoints declare `orgs.org_api` through `BaseAPIView`; the health check loses `permission_classes = []` and acts only on the caller's project. | none |
| Backend Standards | `code_check.py`; no new locale strings (API error messages are not translated today). | none |

### Verification (2026-12-09)

- The events regression set passed: 40 tests, OK. It covers `EventsErrorHardeningTest`, the events, events v2, group-by and health check tests, and the two org-without-user cases.
- `poetry run coverage run manage.py test temba.api.v2 --keepdb`: 1198 tests, 90 errors, 0 assertion failures. Every error is `Connection refused` to mailroom on `localhost:8090` (`/mr/flow/migrate`, `/mr/flow/inspect`) from flow-definition tests. Mailroom was not running. None of the errors are in the events failure tests.
- `poetry run ./code_check.py`: `makemigrations` created nothing, black left 1191 files unchanged, flake8 passed, isort made no further edits. The script then exits 1 because `git diff temba` is not empty. That diff is this uncommitted change. The formatters themselves are clean.

## Implementation Decisions

- SDD Lite: one app, no migration.
- Keep the explicit catch in the views rather than deferring to `temba_exception_handler`, because that handler's plain-text body would drop the `error` key.
- One helper in `temba/api/v2/views.py`, modelled on `report_media_storage_failure`, is used by the four endpoints to tag, capture, log and build the response, so the scrubbing rules live in one place. It logs on the dedicated logger `temba.api.v2.events_reporting` (`logging.getLogger` with that name, not the views module logger) so `assertLogs` stays scoped to these reports. It reuses `correlation_identifier`, `_redact_exception_messages` and `remove_request_body_and_frame_vars` instead of copying them; the processor still missing from those (headers, cookies, query string, env address, user fields, breadcrumbs) is added next to the call. The helper lives in the views module, not a new file, so the change stays inside the files this fix was limited to.
- The log record stays at `WARNING` without `exc_info` on purpose: at `ERROR`, the production `LoggingIntegration` would send a second event, and with `exc_info` the formatted traceback would repeat the exception messages. The reason is stated in a comment where the log is written.
- **Allowed silver tables: import, not copy.** `valid_tables` is a module-level list in `weni_datalake_sdk.clients.redshift.events`, the same module Flows already imports `get_events` and the group-by functions from. Importing it keeps one source of truth and removes the drift between the SDK and Flows. The SDK version is pinned in `poetry.lock`, and if an upgrade renames or removes the name, the import fails at load time and CI catches it, which beats a silent mismatch. Flows wraps it in an immutable named constant (for example a `frozenset` or `tuple`) so the serializer neither mutates the SDK list nor depends on its type. A copy would be justified only if Flows needed to accept fewer tables than the SDK, which is not the case.
- Requiring `metadata_key` only on group-by can be done with a serializer subclass for that endpoint, so `events` and `events_v2` keep sharing `EventFilterSerializer` unchanged.

## Open Questions

None.
