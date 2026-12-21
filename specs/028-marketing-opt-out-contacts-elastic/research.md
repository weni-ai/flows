# Phase 0: Contacts search decisions

**Scope**: [028](spec.md), 2026-12-18. The [OpenAPI subset](contracts/openapi.flows.yaml) is the upstream artifact, not a description of every legacy response. Its SHA-256 matches the spec. No technology or interface choice remains open.

## R1. Keep the project identity and membership set (FR-008)

**Decision.** Keep `OIDCAuthentication`. Use an endpoint-specific `IsUserInOrg` subclass with a strict `has_permission`: require an authenticated user and one nonblank `project_uuid` in the query, reject conflicting candidates using the inherited resolver, resolve the **existing unique** `Project.project_uuid`, and check `_user_is_allowed(project.org, request.user)` before setting `request.org` and `request.project_uuid`. Handle malformed UUIDs and absent projects as denials, not database outages. No identity-only fallback. Use an explicit GET method allowlist.

**Rationale.** `temba/api/v2/elasticsearch/views.py` uses `Project.get_users()`. Installed `weni.internal.models.Project` inherits `Org`, implements `org` via the parent pointer and mirrors its UUID to `Org.proj_uuid` on save. The latter is nullable and not unique in `temba/orgs/models.py`. `Org.has_user` uses the same explicit roles and membership test as the old endpoint. The subclass can reuse `temba/api/v2/permissions.py`'s candidate disagreement and role checks without changing which records qualify as projects. Do not trust a body, `project` alias or implicit staff status as a substitute.

**Alternatives considered.** Unmodified `IsUserInOrg` accepts missing scope. Merely guarding its call still switches to `Org.objects.get(proj_uuid=...)`, which can match a bare org or encounter duplicate mirrors. Changing the shared permission would affect unrelated views. A second view-level check repeats work and risks different decisions.

## R2. Separate authentication from project refusal (FR-007/008)

**Decision.** Use 401 with the OIDC challenge for absent/invalid credentials. Authenticated non-member (now 401), unknown project (404), missing or malformed project (including today's possible 500) all get one generic 403. Do not distinguish existence. Apply the same rule to filtered and unfiltered calls on both URL spellings.

**Rationale.** Both statuses are `FlowsAuthError` in `flowsSearchContacts`; 404 is not. DRF calls `OIDCAuthentication.authenticate_header`, verified locally as `Bearer realm="api"`. The [webapp's `getContacts` at 6983986](https://github.com/weni-ai/chats-webapp/blob/6983986efd6e816141e28dcf6ecaae9ebeadd6e9/src/services/api/resources/flows/flowsTrigger.js) uses a separate Axios instance with a request interceptor, normalizes `results || response.data`, and returns the same error result for every non-cancellation failure. [AllContacts.vue](https://github.com/weni-ai/chats-webapp/blob/6983986efd6e816141e28dcf6ecaae9ebeadd6e9/src/layouts/ChatsLayout/components/FlowsTrigger/AllContacts.vue) consumes the results, not the HTTP status. Listing failure can already look empty. There is no 401-specific refresh here. The engine's batch lookup treats these 4xx responses as rejected, not transient.

**Alternatives considered.** Keeping 401 for membership is allowed by the schema alone but contradicts FR-008 and signals the wrong remediation. Preserving 404 or branching by filter presence violates the agreed failure mapping. The wire change can break status-sensitive third parties, even though the inspected client is unaffected. See [rollout](plan.md#compatibility-and-rollout).

## R3. Index terms select; original values render (FR-001–005)

**Decision.** Materialize `ContactField.user_fields.active_for_org(request.org)` once. Use a key lookup for filtering and a per-hit UUID lookup for projection. Query one `terms` on contact `uuid` and a separate nested `fields` clause for each key. Within that clause require both `fields.field` equal to the definition UUID and `fields.text` equal to the stripped, lowercased request string. Unknown keys yield an empty search page before constructing a client.

**Rationale.** CI's [rp-indexer 1.0.1 mapping](https://github.com/weni-ai/rp-indexer/blob/1.0.1/contacts/index_settings.json) uses keywords for `uuid` and `fields.field`, and a lowercase + trim normalizer on `fields.text`. Its [contactQuery](https://github.com/weni-ai/rp-indexer/blob/1.0.1/indexer.go) merges each JSONB value with its field UUID and location helpers. Normalization changes indexed terms, **not** `_source`. It does not manufacture a missing `text` companion. Text equality is not typed numeric/date comparison or Mailroom's send policy. Separate nested clauses let different entries satisfy separate keys; pairing the terms prevents a match on another field's value. Routing by org is not authorization: retain `match org_id` in every query.

**Alternatives considered.** No flat field lookups, `match` on text, per-hit SQL or second contact read per page. A SQL refresh can disagree with the selected snapshot. No serialized-text shortcut: `Contact.get_field_serialized` uses the engine key, with `number`/legacy `decimal` and `format_number(Decimal(...))`. Extract only that conversion, sharing it with the existing model method. Match `ContactReadSerializer.get_contact_fields` on inactive contacts and missing values.

## R4. Preserve routing, validation and pagination (FR-003–007)

**Decision.** Read repeated UUIDs with `getlist`, distinguish an absent key from a blank value and validate raw JSON types before DRF string coercion. Only search requests parse pagination. Keep existing `int`/positive validation, error text, name and number handling; add caps only with new filters. Use non-scoring filter context for the new restrictions alongside the existing `bool.must`, so matching text retains its relevance order. Sort only filter-only searches by descending `id`.

**Rationale.** `urls.py` and DRF suffix patterns already resolve `.json` and `.json/` to `api.v2.contacts_elastic` (verified with `resolve`). Empty `name` with `page_size=100` currently selects ten recent rows. The fallback `GetContactsSerializer.to_representation` emits `null` for a row without URNs. `BuildContactNumberQueryUseCase` preserves WhatsApp-specific variants and omits a number clause with no digits. The current `dict(parse_qsl(...))` loses repetitions. Preserve ordered pairs including blanks, replace only page keys and encode once. Build on `request.build_absolute_uri()` so `APIGatewayURLMiddleware` retains the configured gateway origin and path.

**Alternatives considered.** No global cap, new URL, response wrapper for fallback, replacement of `pagination`, or independent top-level link builder. Retain hit totals and window validation; never treat a request beyond the filtered result window as a successful empty verification. UUID batches fit well inside the window.

## R5. Fail explicitly and privately (FR-009/010)

**Decision.** Keep `_create_client` and `ELASTICSEARCH_TIMEOUT_REQUEST` (10 s default) with the existing client retry policy. Catch `elasticsearch.TransportError` including connection and timeout subclasses at the search boundary. Reject timed-out or failed-shard responses as unavailable too; no partial pages, database substitution or further retries. Return the fixed 503 and record one safe structured failure. No new write, cache, REST propagation or transaction.

**Rationale.** `temba/settings_common.py` enables Sentry logging and `send_default_pii=True` when configured. A safe message alone is insufficient: exception text, traceback locals and automatic request context can include values. For this endpoint use a sanitized log record (no raw exception tuple), a scoped Sentry event processor with an allowlist, and test the resulting event with a local transport. Carry opaque org/account (`Org.pk`/`Org.uuid`), project and user IDs, method/path without query, counts, search flags, page coordinates, exception class and validated opaque `X-Request-ID` or generated correlation ID. Do not record queries, keys, values, headers, URLs, source bodies or contact identifiers.

**Alternatives considered.** Unfiltered `logger.exception` leaks exception data; use the spec's exception-level record with explicit `exc_info=False` and safe metadata. No broad exception catch or Sentry-wide configuration change. Do not translate unrelated database/programming errors to ES failures.

## R6. Verify the actual integration

**Decision.** Use `TembaTest` for ordinary client tests; `TembaNonAtomicTest` for the real index rebuild as in `temba/contacts/tests.py::ESIntegrationTest`. Initialize a real `Project` and memberships explicitly, populate fixtures via `create_contact`, run the pinned binary against the test connection with a timeout and refresh `contacts` before requests. Do not print connection strings. Run serially on isolated services.

**Rationale.** A subprocess cannot see uncommitted `TembaTest` fixtures. `temba/tests/mailroom.py` removes empty field values; use an explicit JSONB fixture if distinguishing stored empty text from absence. The local OIDC class raises `ImproperlyConfigured` during construction before `.authenticate` can be patched. Substitute `mozilla_django_oidc.contrib.drf.get_oidc_backend` in tests, returning a backend with controlled `get_or_create_user`, leaving bearer parsing, challenge and all membership/storage checks real. The project runner discovered 21 existing search tests both directly and under `temba.api`; [quickstart](quickstart.md) records missing services.

**Alternatives considered.** Mocked `Search` remains useful for query structure, not for proving nested matching. Only inject ES transport faults for failure tests. Do not `force_authenticate`, patch permissions, contact a live provider, or require a production index.
