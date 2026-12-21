# Engineering Specification: Marketing opt-out fields and filters on contacts_elastic

## Inheritance from Product Spec

- Product Spec: Opt-out de mensagens de marketing no Live Desk — https://github.com/vtex/vtex-cx-engage-specs/blob/6257175de48ea862c37fa56aeab2e861b518698a/specs/008-marketing-opt-out/spec.md
- Pinned version: 6257175de48ea862c37fa56aeab2e861b518698a
- Architecture doc: https://github.com/vtex/vtex-cx-engage-specs/blob/6257175de48ea862c37fa56aeab2e861b518698a/specs/008-marketing-opt-out/architecture.md + commit 6257175de48ea862c37fa56aeab2e861b518698a (arch-v1, Draft; tag `008-marketing-opt-out/arch-v1` not created yet)
- Inherited binding decisions: BD-001 (the Live Desk warning is informational; Flows keeps applying the opt-out on send exactly as today); BD-002 (the preference is the Flows contact field `marketing_opt_in`; `false` is opt-out); BD-006 (opt-out is per contact, per project, so every lookup stays inside one org); AD-001 (Flows is the only owner of the value; consumers keep no copy); AD-005 item 1 (Flows ships the `contacts_elastic.json` delta: `fields` per contact, repeatable `uuid` filter, `fields` JSON filter whose value comparison ignores case); the pinned contract `contracts/openapi.flows.yaml` 1.0.0 (additive, behaviour without `uuid` and `fields` unchanged, trailing-slash path still accepted, OIDC user bearer)
- Scope of this spec: the additive delta on `GET /api/v2/contacts_elastic.json` in `temba/api/v2/elasticsearch/` (response `fields` by key, `uuid` and `fields` filters, top-level `next`), the validation, authorization and failure handling of that endpoint, and its tests. `contacts.json`, `fields.json` and template sending are untouched.
- Divergences: unresolved — replacing the existing raw `fields` array and adding public `400`/`503` responses are not represented as a compatible transition in the pinned architecture/OpenAPI; an approved upstream amendment and immutable re-pin are required before implementation

## Specification Metadata

**Repository**: Flows (`rapidpro`) — backend

**Feature Branch**: `feat/028-marketing-opt-out-contacts-elastic` (spec directory `specs/028-marketing-opt-out-contacts-elastic`; this command did not create or switch a git branch)

**Created**: 2026-12-18

**Status**: Blocked — product provenance and contract compatibility gates below are unresolved

**Cycle**: SDD Full (`/speckit.specify` → `/speckit.plan` → `/speckit.tasks` → `/speckit.analyze` → `/speckit.implement`). The change alters a public contract listed in Principle IV (`GET /api/v2/contacts_elastic.json`).

**Input**: Proposed change to `GET /api/v2/contacts_elastic.json`: return `fields` (key → string or null) on each contact, add a repeatable `uuid` filter and a case-insensitive `fields` JSON filter, and expose a top-level `next`. This is the "External dependency" the architecture document assigns to Flows in AD-005; its upstream “additive” classification is part of the blocking compatibility gate below.

## Provenance and Contract Gate

Notes on the pin:

- The local copies read for this spec (`spec.md`, `architecture.md`, `contracts/openapi.flows.yaml`) were compared byte for byte with the files at commit `6257175` through the GitHub API and are identical. The repository has no tags, so the pin is a commit.
- `architecture.md` inherits the Product Spec at commit `e6216bba4d22731b18f703390df7eb13cfdc2496`. Between `e6216bb` and `6257175` only architecture artifacts were added; `spec.md` is unchanged, so both pins refer to the same Product Spec content.
- `contracts/openapi.flows.yaml` in this directory is a verbatim copy of the pinned upstream contract (SHA-256 `07515277b250f7c1923a83cd82d13126e7fcce878a6b2406ff7a861416223e2b`). It is not edited here; any change goes through an amendment upstream.
- **Implementation gate (blocking)**: before `/speckit.implement`, the product owner MUST publish the constitution-required approved Product Spec tag in the constitution-approved repository (or maintainers MUST amend Principle V separately), and the upstream architecture/OpenAPI MUST either define a backward-compatible transition for the existing raw `fields` array and legacy statuses or approve a versioned breaking change. Re-pin this spec to the resulting immutable tags/commit, update `Divergences` with the amendment link, re-verify the contract hash, and rerun `/speckit.analyze`. The current commit pin is evidence for analysis and design only.

## Scope in This Repository

**This repository implements**:

- `fields` on every contact returned by `GET /api/v2/contacts_elastic.json`: an object of active user contact field key → string value or `null`, on the Elasticsearch path and on the database fallback path.
- A repeatable `uuid` query filter, capped at 500 distinct UUIDs per request.
- A `fields` query filter: a URL-encoded JSON object of field key → string value, compared without regard to case.
- A top-level `next` on Elasticsearch-path responses, alongside the existing `pagination` object.
- Explicit project-membership authorization, boundary validation of the new parameters, a defined `503` on Elasticsearch failure, and flow tests through the Django test client.
- A `WENI-CHANGELOG.md` entry.

**Out of scope here**:

- `GET`/`PUT /v1/room/{room_uuid}/marketing_opt_out/` and `POST /v1/project/{project_uuid}/marketing_opt_out_contacts/`, project resolution in unified attendance, field creation and the `mo` feedback message. Owner: `weni-ai/chats-engine` (its spec `specs/017-marketing-opt-out`).
- The Preferences section, the switch, the dispatch warning and the GrowthBook flag. Owner: `weni-ai/chats-webapp` (its spec `specs/016-marketing-opt-out`).
- `GET`/`POST /api/v2/contacts.json` and `GET`/`POST /api/v2/fields.json`. The contract fixes them as existing and unchanged.
- How the platform blocks marketing templates on send (Mailroom `core/models/marketing_opt_in.go`). Out of scope per the Product Spec.
- The Elasticsearch `contacts` index mapping and the indexer (`weni-ai/rp-indexer`). Flows only reads the index.
- Pre-existing gaps of the endpoint outside the new parameters: the unbounded `page_size` on the `name`/`number` path, the Elasticsearch client built per request, and the per-contact URN query of the database fallback path. They are recorded in Constitution Alignment and are not changed here (Principle XVI).

**Depends on**:

- **rp-indexer `contacts` index** (`weni-ai/rp-indexer`, `contacts/index_settings.json`): `fields` is a `nested` array of objects `{field: <ContactField UUID>, text, number, datetime, state, district, ward, …}`; `fields.field` is `keyword`; `fields.text` is `keyword` with the `lowercase` normalizer (`lowercase` + `trim`); `uuid` is `keyword`; documents are routed by `org_id`; inactive contacts are deleted from the index. Verified identical in tag `1.0.1` (the version CI runs) and `main`. Freshness of the index after a write is the indexer's polling lag.
- **chats-engine** consumes the new filters with the user bearer it receives from chats-webapp, in batches (default 100, at most 500 per request, `MARKETING_OPT_OUT_FLOWS_UUID_BATCH_SIZE` in `chats/configs/marketing_opt_out.py`), follows `next` only when it has the same origin as its `FLOWS_API_URL`, and fails closed when a result lacks a `fields` object or carries a UUID outside the batch.
- **chats-webapp** reads `results` (or the bare list of the fallback path) from `GET {FLOWS_API_URL}/contacts_elastic.json/` and keeps `fields.marketing_opt_in` of the selected contacts.

## Current State

- `temba/api/v2/urls.py` — `url(r"^contacts_elastic$", ContactsElasticSearchEndpoint.as_view(), name="api.v2.contacts_elastic")`, wrapped by `format_suffix_patterns(..., allowed=["json", "api"])`. The suffix pattern ends in `/?$`, so `/api/v2/contacts_elastic.json/` (used by chats-webapp) already resolves. No change.
- `temba/api/v2/elasticsearch/views.py` — `ContactsElasticSearchEndpoint(APIView)`:
  - `authentication_classes = [OIDCAuthentication]`, `permission_classes = [IsAuthenticated]`, then an inline `Project.objects.get(project_uuid=...)` (404 when absent) and `project.get_users().filter(id=request.user.id)` (401 when the user is not a member). A malformed `project_uuid` raises a Django `ValidationError` and becomes a 500.
  - With `name` or `number`, it parses `page_number`/`page_size` (default 1 and 10, 400 when not positive integers, no upper bound) and calls `SearchContactsElasticUseCase`. The response is `{"results": [...], "pagination": {"page_number", "page_size", "total_pages", "links": {"next"?, "previous"?}}}`.
  - Without `name` and `number`, it returns a **bare JSON list** of the 10 most recently modified contacts from PostgreSQL, serialized by `GetContactsSerializer`; contacts without URNs serialize to `null`. chats-webapp sends `name=""` and `page_size=100` for the initial listing, so it lands on this path.
  - `get` carries `# pragma: no cover`; the endpoint has no view test.
- `temba/api/v2/elasticsearch/usecases.py` — `SearchContactsElasticUseCase` builds `bool.must` with `match org_id`, optional `match_phrase name` + `exists name`, and the nested URN query of `BuildContactNumberQueryUseCase`. It has no explicit sort (relevance order) and returns `hit.to_dict()` for each hit, i.e. the **raw indexer `_source`**: `id`, `org_id`, `uuid`, `name`, `language`, `status`, `tickets`, `is_active`, timestamps, `modified_on_mu`, `urns`, `groups`, `ctwa_source_ids` and `fields` as the nested array keyed by ContactField UUID. `get_pagination_links` builds links with `_append_query_params`, which collapses the query string through `dict(parse_qsl(...))`, so a repeated parameter keeps only its last value. Elasticsearch errors propagate as an unhandled 500. The client uses `settings.ELASTICSEARCH_URL` and `ELASTICSEARCH_TIMEOUT_REQUEST` (default 10 s).
- `temba/api/v2/elasticsearch/serializers.py` — `GetContactsSerializer` (fallback path: `id`, `uuid`, `name`, `org_id`, `urns` as `{scheme, path}`, `groups`, timestamps; `to_representation` has `# pragma: no cover`). `ContactsElasticSerializer` is unused by the view.
- `temba/api/v2/elasticsearch/tests/test_usecases.py` — unit tests of the use case with a mocked `Search`; no endpoint test.
- `temba/contacts/models.py` — `ContactField.user_fields.active_for_org(org)` lists the org's active user fields; `Contact.fields` is a JSONB keyed by field UUID with engine-typed values; `Contact.get_field_serialized(field)` turns one value into the API string (`text` for text fields, `format_number` for numbers, the engine-type key otherwise).
- `temba/api/v2/serializers.py` — `ContactReadSerializer.get_contact_fields` (used by `contacts.json`) returns `{field.key: contact.get_field_serialized(field)}` for every active user field, `{}` for inactive contacts. This is the reference shape for the new `fields`.
- `temba/api/v2/permissions.py` — `IsUserInOrg` resolves `project_uuid` from query or body, denies unknown or mismatched UUIDs, checks org membership, and sets `request.org`. It lets a request without `project_uuid` through to the view.
- `temba/contacts/tests.py` — `ESIntegrationTest(TembaNonAtomicTest)` runs the real `./rp-indexer -rebuild` (downloaded by `.github/workflows/ci.yml`, version `1.0.1`) against the CI Elasticsearch `7.10.1` and queries the index. This is the precedent for hermetic tests against the harness-provided Elasticsearch.
- Query semantics elsewhere: goflow (`weni-ai/goflow` v1.21.1, `contactql/es/query.go`) expresses `field = "value"` on a text field as `nested(fields, bool(must: term fields.field = <uuid>, term fields.text = lower(value)))` and sorts by `-id` by default. Mailroom (`core/models/marketing_opt_in.go`) blocks marketing templates when the trimmed, lower-cased `marketing_opt_in` is one of `false`, `no`, `0`, `n`.
- Middleware: `weni_commons.kong.middleware.APIGatewayURLMiddleware` rebinds `request.build_absolute_uri` to `API_GATEWAY_PUBLIC_URL` + `X-Gateway-Path` when the request came through the gateway; otherwise links use the request host and `SECURE_PROXY_SSL_HEADER`.

## Technical Approach

### Technical Requirements

- **FR-001 — `fields` on Elasticsearch results**: every contact in `results` carries `fields`, an object with one entry per active user `ContactField` of the org: `key` → the value serialized exactly as `contacts.json` serializes it, or `null` when the contact has no value. Entries of the indexed `fields` array whose `field` UUID is not an active user field of the org are dropped. The raw nested array is no longer returned. All other `_source` keys are returned as today.
- **FR-002 — `fields` on the fallback path**: when the request carries none of `name`, `number`, `uuid`, `fields`, the database fallback keeps its bare-list shape, selection (10 most recently modified) and order, and each serialized contact gains the same `fields` object, read from `Contact.fields`.
- **FR-003 — `uuid` filter**: `uuid` is repeatable (`uuid=<a>&uuid=<b>`). Each value MUST be a valid UUID; any invalid value → `400`. Values are canonicalized to lower case and de-duplicated. More than `MAX_UUID_FILTER` (500) distinct UUIDs → `400`. The search is restricted to those contacts inside the request's org; UUIDs not in the org or not indexed are simply absent from `results`.
- **FR-004 — `fields` filter**: `fields` is a JSON object, URL-encoded, of field key → string value. Invalid JSON, a non-object, an empty object, a non-string or empty value, or more than `MAX_FIELDS_FILTER_KEYS` (10) keys → `400`. Keys combine with AND. Each key resolves to an active user `ContactField` of the org; a key that does not resolve matches no contact and the response is `200` with empty `results` (a project where `marketing_opt_in` was never created has, by definition, no opted-out contact). The value is compared with the indexed `fields.text` of that field without regard to case or surrounding whitespace, so `{"marketing_opt_in": "false"}` matches `false`, `False`, `FALSE` and ` false `, and does not match `no`, `0` or `n`.
- **FR-005 — path selection**: the presence of `uuid` or `fields` sends the request to the Elasticsearch path even without `name` or `number`. All present filters (`name`, `number`, `uuid`, `fields`) combine with AND, always within the org.
- **FR-006 — pagination**:
  - Every Elasticsearch-path response gains a top-level `next`: the absolute URL of the next page, or `null`. It is the same value as `pagination.links.next`; `pagination` is unchanged.
  - Links preserve every query parameter, including each repeated `uuid` and the `fields` JSON.
  - With `uuid` and no `page_size`, `page_size` defaults to the number of distinct UUIDs, so one batch is one page.
  - With `uuid` or `fields`, `page_size` above `MAX_FILTERED_PAGE_SIZE` (500), or a page whose end exceeds `ES_MAX_RESULT_WINDOW` (10,000), → `400`.
  - Without `name` and `number`, results are sorted by `id` descending, so pages are stable; with `name` or `number` the current relevance order is kept.
- **FR-007 — backward compatibility**: without `uuid` and `fields`, the endpoint selects, orders and paginates exactly as today; `/api/v2/contacts_elastic.json/` keeps resolving. The observable differences are the shape of `fields` (FR-001), the added `fields` on the fallback path (FR-002), the added top-level `next` (FR-006), and the failure-path changes of FR-008 and FR-009.
- **FR-008 — authorization**: OIDC bearer authentication stays. The inline membership check and `IsAuthenticated` are replaced by an explicit permission that requires an authenticated user who is a member of the org of `project_uuid`, and denies a request without `project_uuid`. Unauthenticated → `401`; unknown, malformed or foreign `project_uuid`, or a missing one → `403`. Querysets and Elasticsearch queries use `request.org` set by the permission.
- **FR-009 — Elasticsearch failure**: a connection error, timeout or transport error from Elasticsearch returns `503` with `{"error": "Contact search is unavailable"}` and is logged with opaque context (Observability); internal details are not returned.
- **FR-010 — no writes**: the endpoint stays read-only. It persists nothing and does not touch `contacts.json`, `fields.json`, `Contact.fields` or the index.

### Components Affected

| Component | Change | Why |
|-----------|--------|-----|
| `temba/api/v2/elasticsearch/serializers.py` | modified: a query-parameter serializer (e.g. `ContactsElasticQuerySerializer`) validates `uuid` (list), `fields` (JSON), `page_number`, `page_size` and enforces the named limits; `GetContactsSerializer` gains `fields` from the `contact_fields` context; `# pragma: no cover` removed from `to_representation` | Principle IX: input validated at the boundary; FR-002, FR-003, FR-004 |
| `temba/api/v2/elasticsearch/usecases.py` | modified: `SearchContactsElasticUseCase.execute` accepts `uuids`, `field_filters` (key → value) and the org's `contact_fields`; builds `terms uuid` and one `nested` query per field filter; sorts by `-id` when there is no `name`/`number`; maps each hit's `fields` array to the key object; returns the top-level `next`; `_append_query_params` keeps repeated parameters | FR-001, FR-003 to FR-006 |
| `temba/api/v2/elasticsearch/views.py` | modified: permission replaced (FR-008); routes to the Elasticsearch path when any of `name`, `number`, `uuid`, `fields` is present; loads `ContactField.user_fields.active_for_org(request.org)` once per request; maps Elasticsearch exceptions to `503`; `# pragma: no cover` removed; read explorer lists `uuid` and `fields` | Thin view; FR-005, FR-008, FR-009 |
| `temba/api/v2/permissions.py` | modified (only if needed): a named subclass of `IsUserInOrg` that denies a missing `project_uuid`, or reuse as is if the plan finds an equivalent | Principle XVII: deny by default, no `IsAuthenticated` |
| `temba/contacts/models.py` | modified (minimal): the value-to-string rule of `Contact.get_field_serialized` is exposed as one helper that takes a value object and a `ContactField`, used both by `get_field_serialized` and by the Elasticsearch mapping | Principle XIX: one source of truth for value serialization |
| `temba/api/v2/elasticsearch/tests/test_usecases.py` | modified: query-shape tests for `uuid`, `fields`, sort and link building | Unit coverage of edge inputs |
| `temba/api/v2/elasticsearch/tests/test_views.py` | new: flow tests through the Django test client | Principle XIV |
| `WENI-CHANGELOG.md` | modified | Principle VIII |

### Flow

1. `GET /api/v2/contacts_elastic.json?project_uuid=<p>&uuid=<a>&uuid=<b>&fields=%7B%22marketing_opt_in%22%3A%22false%22%7D` arrives with `Authorization: Bearer <OIDC token>`.
2. `OIDCAuthentication` resolves the user. The project-membership permission resolves `project_uuid` to an `Org`, checks membership and sets `request.org`; otherwise `401`/`403`.
3. The view hands `request.query_params` to the query serializer: `uuid` list parsed, canonicalized, de-duplicated and capped; `fields` decoded and validated; `page_number`/`page_size` parsed with defaults and caps. Any violation → `400 {"error": ...}`.
4. If none of `name`, `number`, `uuid`, `fields` is present, the fallback path runs: `Contact.objects.filter(org=request.org).order_by("-modified_on")[:10]` serialized by `GetContactsSerializer` with `contact_fields` in context. Response: bare list.
5. Otherwise the view loads the org's active user fields once and calls `SearchContactsElasticUseCase.execute(org_id, name, number, uuids, field_filters, contact_fields, page_number, page_size, base_url)`.
6. The use case builds `bool.must`:
   - `match org_id` (unchanged);
   - `name` and `number` clauses (unchanged);
   - `terms uuid: [<a>, <b>]` when `uuid` is present;
   - for each `fields` entry whose key resolves to field UUID `F`: `nested(path=fields, query=bool(must: [term fields.field = F, term fields.text = value.strip().lower()]))`, the same shape goflow emits for `field = "value"`; if any key does not resolve, it returns an empty page without querying Elasticsearch.
   It adds `sort: [{"id": "desc"}]` when there is no `name`/`number`, slices `from`/`size`, and executes with the existing client timeout.
7. For each hit, it replaces `fields` with `{field.key: serialize(value_by_uuid.get(str(field.uuid)), field) for field in contact_fields}` and keeps the other `_source` keys.
8. It returns `{"results", "next", "pagination"}`, building `next`/`previous` through `request.build_absolute_uri()` (and therefore `APIGatewayURLMiddleware`) while preserving repeated parameters.
9. An Elasticsearch exception at step 6 → `503` and a structured log line; nothing is persisted at any step.

### Rejected Alternatives

- **Read `fields` from PostgreSQL for the Elasticsearch hits** (one `Contact` query by the hit UUIDs): rejected. It adds a database round trip per page and can disagree with the filter that selected the hit; the `_source` already holds the indexed values. The index lag is the same one the filter already has.
- **Query `fields.text` with `match` and rely on the normalizer only**: rejected in favour of lower-casing and trimming in Python and issuing a `term`, as goflow does, so the result does not depend on how a given Elasticsearch version applies normalizers to term-level queries.
- **Return `400` for an unknown field key in `fields`**: rejected. chats-engine queries `marketing_opt_in` in projects where the field was never created; a `400` would surface as "could not verify" in the Live Desk warning instead of "nobody opted out".
- **Implement the Product Spec FR-006 rule (`false` only) or Mailroom's rule (`false`/`no`/`0`/`n`) inside the filter**: rejected. The contract asks for value equality without regard to case; the opt-out rule belongs to the consumers. The filter stays generic for any key.
- **Keep the raw nested `fields` array and add the key object under a new name**: rejected. The pinned contract names the key object `fields`, and chats-engine and chats-webapp already read `fields.marketing_opt_in`.
- **Replace `pagination` with top-level `next`/`previous`**: rejected; it would break the current chats-webapp listing and any caller that reads `pagination`. Adding `next` is enough for the contract.
- **Cap `page_size` for every request**: rejected for this change. Without `uuid`/`fields` the contract requires unchanged behaviour; the cap applies to the new filtered requests and the pre-existing gap is recorded in Constitution Alignment.
- **A new endpoint (`contacts_elastic_v2` or similar)**: not selected locally because the architecture binds the delta to the existing endpoint. The upstream amendment must decide whether compatibility on that endpoint is feasible or a versioned path is required.

## Contracts

| Interface | Change | Version impact | Backward compatible |
|-----------|--------|----------------|---------------------|
| `GET /api/v2/contacts_elastic.json` — query parameters `uuid` (repeatable) and `fields` (JSON) | added | minor | yes. Optional parameters; absent, the selection is unchanged |
| `GET /api/v2/contacts_elastic.json` — `results[].fields` on the Elasticsearch path | modified: raw nested array keyed by ContactField UUID → object keyed by field key, as in the pinned contract `ElasticContact.fields` | major unless an upstream-approved compatibility transition is added | no for a caller that consumes the existing raw array. Known consumers do not, but known-client evidence does not make the wire change backward compatible |
| `GET /api/v2/contacts_elastic.json` — `fields` on each item of the fallback bare list | added | minor | yes. New key |
| `GET /api/v2/contacts_elastic.json` — top-level `next` on Elasticsearch-path responses | added | minor | yes. `pagination` is kept |
| `GET /api/v2/contacts_elastic.json` — failure responses | modified: non-member `401` → `403`; unknown project `404` → `403`; malformed `project_uuid` `500` → `403`; Elasticsearch failure `500` → `503`; invalid new parameters → `400` | upstream contract amendment required | the pinned operation declares `200`, `401` and `403`, but not `400` or `503`; these responses MUST be added upstream and re-pinned before implementation |
| Pinned upstream contract `contracts/openapi.flows.yaml` 1.0.0 | implemented, not edited | none | — |

The release version is blocked on the upstream compatibility decision. The additive filters and keys qualify for a minor Weni release, but replacing the existing `fields` type requires either an upstream-approved compatibility transition or a major/versioned contract path (Principle IV). No Courier or Mailroom version is required. The required indexer is any `weni-ai/rp-indexer` whose mapping has `fields.field` as `keyword` and `fields.text` as `keyword` with the `lowercase` normalizer; production and CI (`1.0.1`) both satisfy it.

**Consumers affected**:

- `weni-ai/chats-webapp` (`src/services/api/resources/flows/flowsTrigger.js`) reads `response.data.results || response.data` and, with its pending spec `016-marketing-opt-out`, `fields.marketing_opt_in`. It does not read the raw `fields` array or the `pagination` links.
- `weni-ai/chats-engine` (`chats/apps/contacts/marketing_opt_out/flows_client.py`, spec `017-marketing-opt-out`) is the new caller of `uuid` + `fields`. It already expects top-level `next` and a `fields` object, and fails closed until this ships.
- A search of the `weni-ai` organization for `contacts_elastic` found no other caller. The changelog entry states the new `fields` shape for any unlisted caller.
- Notified through the PR, the `WENI-CHANGELOG.md` entry, and the tech lead of chats-engine named in the architecture document.

## Non-Functional Requirements

### Peak Load

- **Declared peak**: 50 requests/s to `GET /api/v2/contacts_elastic.json` across all projects, sustained for a 5-minute window, during business-hour campaign dispatch peaks (Black Friday week included). Of these, up to 30 requests/s carry `uuid` (≤ 500 UUIDs each, one page) and/or `fields`; the rest are the current chats-webapp listing.
- **Derivation**: one opt-out check per flow selection in the Live Desk dispatch, split by chats-engine into batches of 100 UUIDs (at most 5 per chats-engine request, at most 4 concurrent), plus the current per-search listing. The current request rate could not be measured (the self-hosted Sentry does not expose the traces API, and the architecture document lists the peak as unmeasured); this figure is a design ceiling to be validated against gateway metrics before the Live Desk flag reaches all projects (Rollout).
- **Per-request bounds**: one Elasticsearch query per request (none when a `fields` key does not resolve); one `ContactField` query per request; at most 500 `terms` values, 10 nested field clauses and 500 hits per filtered page; no per-hit database query on the Elasticsearch path.
- **Latency target** (not a new success criterion; it keeps chats-engine inside the binding NFR-002 budget of AD-009): p95 ≤ 500 ms for a request with 100 UUIDs and one `fields` key, measured in staging against the production-sized index.

### Observability

- On Elasticsearch failure (FR-009), one structured error record, captured by Sentry without the raw exception message, traceback locals or request data, with: opaque `org_id`, opaque `org_uuid` as the account identifier, `project_uuid`, authenticated `user_id`, `correlation_id`, request path, the counts `uuid_count` and `fields_key_count`, whether `name`/`number` were present (booleans), `page_number`, `page_size` and the exception class.
- Validation failures (`400`) are not logged; they are client errors with a deterministic message.
- Never logged or attached to Sentry: field values, field keys from the request, contact names, URNs, contact UUIDs, the bearer token, or response bodies (Principles III and XIII). The pre-existing `send_default_pii=True` (constitution TODO(SENTRY_PII)) is not extended by this change: no new personal data goes into extras or tags.
- Correlation: accept `X-Request-ID` only when it parses as a UUID; otherwise generate a UUID for this request. Record the canonical value as `correlation_id` and return it in the `X-Request-ID` response header on the handled `503`. A valid caller-provided value preserves cross-service correlation; a generated value still makes the Flows error independently traceable. Adding Flows-wide request-id middleware is out of scope.

### Failure Handling

- **Elasticsearch**: the existing client timeout `settings.ELASTICSEARCH_TIMEOUT_REQUEST` (default 10 s) and the client's built-in connection retries stay as they are. `elasticsearch.TransportError` (client 7.17, which covers `ConnectionError` and `ConnectionTimeout`) → `503 {"error": "Contact search is unavailable"}`. No stack trace or Elasticsearch detail is returned. chats-engine applies its own per-call timeout (4 s) and deadline (10 s) and retries `5xx` once within the deadline.
- **PostgreSQL**: the org and `ContactField` lookups run inside the request transaction (`ATOMIC_REQUESTS`); their failures stay the generic `500` of the project.
- **Retry policy (Principle XI)**: Flows makes no outbound REST call in this flow, so it defines no retry. The endpoint is a read; repeating a request is safe and idempotent, which is what lets chats-engine retry it.
- **Index lag**: a value written seconds ago (by the Live Desk switch, a flow or an AI agent) may not be in the index yet. This is a property of the indexer polling interval, already accepted in the architecture's Risks; the endpoint does not try to compensate.
- **Partial results**: none. A request either returns the whole page or fails; chats-engine treats any failing batch as a failed verification.

### Security and Authorization

- **Trust boundary**: every query parameter (`project_uuid`, `uuid`, `fields`, `name`, `number`, `page_number`, `page_size`) is external input. The new ones are validated by the query serializer for type, format and range before any query is built. Values reach Elasticsearch only as typed `terms`/`term` query values through `elasticsearch_dsl`; nothing is interpolated into query strings, scripts or URLs.
- **Authentication**: OIDC user bearer (`mozilla_django_oidc` `OIDCAuthentication`), unchanged.
- **Authorization**: a named permission (Principle XVII) that requires an authenticated user who is a member of the org of `project_uuid` (any role, as today), and denies a missing, malformed or unknown `project_uuid`. `IsAuthenticated` is removed from the view.
- **Org scope in the data layer**: the Elasticsearch query always carries the org filter, and the `uuid` filter only narrows within it; UUIDs of other orgs never return. The fallback queryset filters by `request.org`. Field keys resolve only against `ContactField.user_fields.active_for_org(request.org)`.
- **Data exposure**: `fields` values were already exposed by this endpoint (keyed by field UUID inside the raw `_source`); the change re-keys them and drops values of inactive fields. The fallback path now exposes field values to the same project members who can already read them through the raw Elasticsearch path. Opt-out values are not sent to AI providers (BD-007 is upheld by the consumers; Flows adds no such call).
- **Secrets**: none new.

## Test Strategy

The Product Spec has one success criterion. Flows does not serve the switch (it reads `contacts.json`, unchanged), so this repository proves the parts of the chain it owns: the warning and the listing read the value written outside the Live Desk through `contacts_elastic.json`.

| Success / acceptance criterion | How this repository proves it |
|--------------------------------|-------------------------------|
| SC-001 (inherited; text and measurement in the pinned Product Spec) | Flows' part: `contacts.json` is unchanged and keeps its existing tests in `temba/api/v2/tests.py` (`ContactsEndpoint`). In `temba/api/v2/elasticsearch/tests/test_views.py`, an integration test sets `marketing_opt_in` on contacts the way flows and AI agents do (`Contact.fields`, through `create_contact(fields=...)`/`set_fields`), runs `./rp-indexer -rebuild` against the CI Elasticsearch, calls the endpoint through the Django test client, and asserts that `results[].fields.marketing_opt_in` equals the stored value and that the `fields` filter selects those contacts |

Binding obligations of AD-005 item 1 and the pinned contract, mapped to tests (all in `temba/api/v2/elasticsearch/tests/test_views.py` unless stated):

| Obligation | Test |
|------------|------|
| Each contact returns `fields` by key (FR-001, FR-002) | Integration: Elasticsearch-path results carry every active user field key, `null` for absent values, number fields formatted as `contacts.json` does, inactive fields absent. Fallback path (no search params): each item carries `fields`, list shape and 10-item selection unchanged |
| Repeatable `uuid` restricts the search (FR-003, FR-005) | Integration: `uuid=a&uuid=b` returns exactly `a` and `b`; a UUID of another org is not returned; upper-case input matches; duplicates are collapsed; `uuid` without `name`/`number` uses Elasticsearch |
| `fields` filter ignores case (FR-004) | Integration with `marketing_opt_in` stored as `false`, `False`, `FALSE`, ` false `, `true`, `no`, `0`, empty and absent: `{"marketing_opt_in":"false"}` returns exactly the first four; combined with `uuid` it returns the intersection; an unknown key returns `200` with empty `results` |
| Without `uuid`/`fields`, behaviour unchanged; trailing slash accepted (FR-007) | `name` and `number` searches return the same `results` and `pagination` as before (existing use-case tests kept green); the same request on `/api/v2/contacts_elastic.json/` returns `200` |
| Top-level `next` (FR-006) | Integration: multi-page `fields` query returns `next` equal to `pagination.links.next`, following it returns the next stable page (sorted by `-id`) and keeps every `uuid` and the `fields` JSON; the last page has `next: null`; `uuid` without `page_size` returns one page. Unit (`test_usecases.py`): `_append_query_params` keeps repeated parameters |
| User bearer + project membership (FR-008) | Only `mozilla_django_oidc.contrib.drf.get_oidc_backend` is substituted with a controlled backend (R6); bearer parsing, the OIDC authentication class and the permission stay real: non-member → `403`, unknown project → `403`, missing `project_uuid` → `403`, no credentials → `401`, and Elasticsearch is not called in any of them |

**Flow coverage**: complete requests through `self.client.get(reverse("api.v2.contacts_elastic") + ".json", ...)`, the real URL conf, the real permission and serializer, the real use case and the CI Elasticsearch populated by the real `rp-indexer`, from query string to JSON body: listing with `fields`, `uuid` batch, `fields` filter, `uuid` + `fields` (the chats-engine call), pagination through `next`, and the fallback path.

**Failure paths covered**: invalid `uuid` value, 501 distinct UUIDs, invalid JSON in `fields`, JSON array, empty object, non-string value, empty value, 11 keys, `page_size` 501 with a filter, page beyond the result window, non-positive pagination (existing) → each `400` with no Elasticsearch call; unauthenticated, non-member, cross-org, unknown and missing project → `401`/`403`; Elasticsearch `ConnectionError` and `ConnectionTimeout` → `503` with no internal detail in the body and a log record without personal data (asserted with `assertLogs`).

**Stubbed at the boundary**: only the external OIDC provider backend factory (`mozilla_django_oidc.contrib.drf.get_oidc_backend`), because the identity provider is outside the harness; bearer parsing, the authentication class, permission and org scope are not stubbed. The `503` tests make the injected Elasticsearch client raise; every other test uses the harness Elasticsearch and rp-indexer (Principle XX allows services provisioned by `.github/workflows/ci.yml`). Unit tests of query shapes keep the existing mocked `Search` style and are not the only coverage of any behaviour.

## Rollout and Rollback

- **Order** (architecture "Delivery Sequence"): Flows ships this delta first, in parallel with chats-engine. chats-engine already fails closed without it (the Live Desk warning shows "could not verify"), and the chats-webapp flag stays off until this is in production.
- **Enablement**: no flag in Flows. The parameters are inert until a caller sends them; the `fields` re-keying and top-level `next` take effect on deploy.
- **Verification before the Live Desk flag is turned on**: in staging, run the chats-engine opt-out check against a project with contacts at `false`/`False`/`FALSE`/`true`; confirm `next` carries the same origin as chats-engine's `FLOWS_API_URL` when it calls Flows (direct host or `API_GATEWAY_PUBLIC_URL`); measure p95 and request rate on the gateway to validate the declared peak.
- **Rollback**: revert the Flows deploy. Nothing is persisted, so there is no data to undo. After rollback, `fields` returns to the raw array and the new parameters are ignored: chats-engine rejects the page (no `fields` object) and the Live Desk warning falls back to "could not verify"; the switch keeps working because it uses `contacts.json`. No other consumer reads the changed keys.

## Constitution Alignment

| Principle | How this spec complies | Exception + justification |
|-----------|------------------------|---------------------------|
| I. Version Control and Review | Reviewable stacked changes, each below 2,000 changed lines and green independently; documentation and runtime/test slices are counted separately before submission | none |
| II. Security and Secrets | No secret and no new dependency (`elasticsearch_dsl` already used) | none |
| III. Observability | Structured log on Elasticsearch failure with opaque ids and counts only; no swallowed errors: the caught Elasticsearch exceptions are logged and turned into `503` | none |
| IV. Versioned Contracts | Additive parameters and keys are minor; the existing `fields` type replacement and undeclared `400`/`503` responses are explicitly blocked pending an upstream compatibility/versioning decision | **BLOCKED**: announcement alone is not backward compatibility or a deprecation path. Amend upstream and re-pin before implementation |
| V. Specification Traceability | Opens with the inheritance section in the mandated format and uses an immutable commit for analysis | **BLOCKED**: the Product Spec lacks the required prior approved tag, and its repository name differs from the constitution. Product owners and maintainers must resolve provenance before implementation |
| VI. No Silent Divergence | The conflict between the inherited “additive/unchanged” claim and the observed raw-array replacement is recorded in both `Divergences` fields | **BLOCKED**: link the approved upstream amendment and re-pin before implementation |
| VII. Commit Messages | Conventional Commits, e.g. `feat: add contacts elastic filters` | none |
| VIII. Changelog Maintenance | `WENI-CHANGELOG.md` entry under the shipping version, stating the new parameters and the new `fields` shape; marked `(security)` for the authorization change | none |
| IX. Never Trust the Client | All new parameters validated in a serializer at the boundary; typed Elasticsearch DSL values, no interpolation; view stays thin, logic in the use case | none |
| X. Fail Gracefully and Predictably | Explicit Elasticsearch timeout (existing setting); `503` with a fixed message on Elasticsearch failure; `400` for invalid input and result-window overflow instead of a `500` | none |
| XI. Bounded Retry Over REST | Flows makes no outbound REST call here; the endpoint is an idempotent read so callers may retry | none |
| XII. Scalability and Peak Load | Peak declared; filtered requests bounded (500 UUIDs, 10 keys, `page_size` ≤ 500, result window ≤ 10,000); one query per request, no N+1 on the Elasticsearch path; stateless | The pre-existing `name`/`number` path keeps an unbounded `page_size`, and the fallback path keeps its per-contact URN query for 10 rows. Justification: the contract requires unchanged behaviour without `uuid`/`fields`, and fixing them is outside this change (Principle XVI); recorded as follow-up |
| XIII. Diagnosable Errors | Sentry events carry opaque org/project, account (`org_uuid`), user and correlation identifiers; an invalid or absent caller ID is replaced with a generated UUID; no names, URNs, values or tokens | none |
| XIV. Tests Exercise Flows | Flow tests through the Django test client, real permission, real Elasticsearch and indexer; success, failure and refusal paths (unauthenticated, non-member, cross-org) | none |
| XV. Explicit Over Clever | `MAX_UUID_FILTER`, `MAX_FIELDS_FILTER_KEYS`, `MAX_FILTERED_PAGE_SIZE`, `ES_MAX_RESULT_WINDOW` as named constants | none |
| XVI. Contained Changes | Only `temba/api/v2/elasticsearch/`, the permission it needs, the one serialization helper in `temba/contacts/models.py`, tests and changelog | none |
| XVII. Explicit, Scoped Authorization | `IsAuthenticated` removed from this view; named membership permission denies by default, including a missing `project_uuid`; `GET` only (`APIView` with only `get`); org scope enforced in the Elasticsearch query and queryset | none |
| XVIII. Code Clarity and Language | English identifiers and comments; comments only for the non-obvious (why unknown keys return empty, why lower-case in Python) | none |
| XIX. Proportional Design | Extends the existing use case and endpoint; reuses `IsUserInOrg` and the `contacts.json` value serialization through one helper | none |
| XX. Verification Integrity | Permission and org filter are never mocked; Elasticsearch is the harness instance; the existing `# pragma: no cover` on the view and on `GetContactsSerializer.to_representation` are removed because the new tests cover them; no new exclusions | none |
| XXI. Backward-Compatible Data Evolution | No schema or data migration | none |

## Implementation Decisions

- **`uuid` batch size 500**: matches chats-engine's `MARKETING_OPT_OUT_MAX_CONTACTS_PER_REQUEST` (500) and the contract's per-request selection cap; chats-engine's default batch of 100 fits. Agreed through this spec with the chats-engine tech lead named in the architecture document.
- **Unknown `fields` key → empty `200`**: the field may not exist yet in a project (Product Spec FR-014 creates it lazily); an empty result is the correct answer, not an error.
- **Value comparison on `fields.text`, lower-cased and trimmed in Python**: mirrors goflow's `field = value` query and the index normalizer, so `false`/`False`/`FALSE` match; matching on `fields.text` works for every value type because the indexer stores the text form of every value.
- **Generic equality, not an opt-out rule**: the filter does not know that `false` means opt-out. The Live Desk rule (`false` only, Product Spec FR-006) lives in chats-engine and chats-webapp. Context: Mailroom blocks marketing templates on `false`, `no`, `0` or `n`; the Product Spec edge cases count `no` and `0` as "no opt-out" for the switch. Flows does not resolve that difference; it belongs to the product owners and is outside this scope.
- **`fields` mapping from the indexed `_source`**, not from PostgreSQL, with the active field list loaded once per request; values serialized by the same helper as `contacts.json` so both endpoints return the same string for the same value.
- **Fallback path also returns `fields`**: chats-webapp's initial listing hits this path, and AD-005 treats a listing without `fields` as a failed verification.
- **Top-level `next` only** (no top-level `previous`): it is all the contract requires; `pagination.links` keeps `previous`.
- **`page_size` defaults to the number of UUIDs** when `uuid` is sent without it, so a chats-engine batch is one Elasticsearch query and one page.
- **Sort by `-id` when no `name`/`number`**: deterministic pages for filter-only queries, the same default mailroom uses; relevance order is kept when there is a text search.
- **Status codes for authorization**: `403` for non-member and unknown project (no enumeration of project UUIDs), `401` only for missing or invalid credentials, as the pinned contract's `FlowsAuthError` allows.
- **Error body**: keeps the endpoint's existing `{"error": "<message>"}` shape for `400` and `503`.
- **`_append_query_params` keeps repeated parameters**: replaces only `page_number` and `page_size` and keeps the order of the other parameters, which also keeps the existing link test output unchanged.

## Divergences

Unresolved: the pinned architecture and OpenAPI call the `contacts_elastic.json` delta additive and say behavior without the new filters is unchanged, while the existing endpoint exposes `fields` as a raw array and this design replaces it with an object for legacy searches. The proposed public `400` and `503` responses are also absent from the pinned operation. An approved upstream amendment must define the compatibility/versioning path and responses; add its immutable link here and in the inheritance section before implementation.

## Open Questions

Blocking:

- Which approved Product Spec tag and constitution-approved repository establish the required provenance? Product owner and Flows maintainers must resolve this before implementation.
- Will the upstream amendment define a compatibility transition for `results[].fields`, or approve a versioned breaking change, and add the `400`/`503` responses? Re-pin the architecture and contract after that decision.

Non-blocking follow-ups, owned outside this spec:

- The difference between Mailroom's opt-out values (`false`/`no`/`0`/`n`) and the Live Desk switch rule (`false` only) — Product owner of `008-marketing-opt-out`.
- Re-pin this spec when the Product Spec and `008-marketing-opt-out/arch-v1` tags exist — author of this spec.
