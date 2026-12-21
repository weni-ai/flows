---

description: "Task list for 028-marketing-opt-out-contacts-elastic"
---

# Tasks: Marketing opt-out fields and filters on contacts_elastic

**Input**: `specs/028-marketing-opt-out-contacts-elastic/` ([spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [quickstart.md](quickstart.md), [contracts/README.md](contracts/README.md), [contracts/openapi.flows.yaml](contracts/openapi.flows.yaml))

**Constitution**: `.specify/memory/constitution.md` 3.2.0. Tests are mandatory and test-first (Principles XIV, XX): in every story phase the test tasks come first, are written against the real entry point, and MUST fail for the right reason before the implementation tasks start. No test mocks the permission, the org filter or the serializer it proves; only the external OIDC provider backend is stubbed (R6). No new `# pragma: no cover` and no `# noqa`.

**Blocking gate**: T000 MUST be complete before T001 or any implementation task. The current immutable commit and untouched local contract support analysis/design only; they do not satisfy the constitution's product-tag requirement or resolve the public contract incompatibility.

**Organization**: the spec carries no numbered user stories (it inherits one Product Spec criterion, SC-001). Stories below are the independently testable capabilities of the delta, in priority order, each mapped to its FRs.

| Story | Capability | FRs | Priority |
|-------|------------|-----|----------|
| US1 | Explicit project-membership authorization and closed verbs | FR-008 | P1 |
| US2 | `fields` by key on search and fallback results | FR-001, FR-002 | P1 |
| US3 | Repeatable `uuid` and `fields` filters with boundary validation | FR-003, FR-004, FR-005 | P1 |
| US4 | Top-level `next`, stable pagination, backward compatibility | FR-006, FR-007 | P2 |
| US5 | Safe `503` on Elasticsearch failure, read-only guarantee | FR-009, FR-010 | P2 |

**Gate** (end of every phase that changes code, and mandatory before the PR):

```sh
poetry run coverage run manage.py test temba.api.v2.elasticsearch temba.api.v2.tests --keepdb --noinput
./code_check.py
```

**Out of scope** (Principle XVI): `contacts.json`, `fields.json`, template sending, the index mapping and indexer, the unbounded `page_size` of the `name`/`number` path, the per-request ES client, the per-contact URN query of the fallback path, any global Sentry or request-id change, `urls.py` (verify only).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different file, no pending dependency)
- **[Story]**: US1 to US5, as in the table above

---

## Phase 1: Setup

**Purpose**: baseline and local prerequisites before any change.

- [ ] T000 *(2026-12-18: acknowledged, pending externally. The product spec tag and upstream contract amendment are release gates owned by other teams; the orchestrator authorized local implementation with nothing pushed, opened or deployed. Remains open: no release before it closes.)* **BLOCKING — upstream provenance and contract amendment.** Obtain the approved Product Spec tag in the constitution-approved repository (or a separately approved constitution amendment resolving the repository/provenance rule). Obtain an approved upstream architecture/OpenAPI amendment that (a) defines a backward-compatible transition for the existing raw `results[].fields` array or a versioned breaking path, and (b) declares the intended `400` and `503` responses. In a separate, explicitly authorized re-pin change, replace the local pinned contract verbatim from that immutable upstream version, update `spec.md`, `plan.md`, `contracts/README.md` and both `Divergences` fields, verify byte identity and the new hash, then rerun `/speckit.analyze` with zero unresolved CRITICAL findings. The current remediation does not edit `contracts/openapi.flows.yaml`. Do not start T001 while this task is open.
- [X] T001 *(Baseline 2026-12-18 on an isolated harness — PostgreSQL 55442, Redis 56389, ES 7.10 on 59200, rp-indexer 1.0.1 via a docker shim; no Mailroom: 22 tests OK, the 21 search tests plus `APITest.test_contacts`.)* On the branch before any runtime edit, follow `specs/028-marketing-opt-out-contacts-elastic/quickstart.md` to start the local PostgreSQL, Redis, Elasticsearch 7.10.1, Mailroom and the `rp-indexer` 1.0.1 binary, then run `poetry run coverage run manage.py test temba.api.v2.elasticsearch temba.api.v2.tests.APITest.test_contacts --keepdb --noinput` and record the baseline (the 21 existing search tests must be green). Failures caused by missing services are recorded as environmental and re-checked in CI.
- [X] T002 *(Verified: both spellings resolve to `api.v2.contacts_elastic`; the challenge is `Bearer realm="api"`.)* [P] Verify and record, without editing, that `temba/api/v2/urls.py` resolves both `/api/v2/contacts_elastic.json` and `/api/v2/contacts_elastic.json/` to `api.v2.contacts_elastic` (`django.urls.resolve`), and that `OIDCAuthentication.authenticate_header` returns `Bearer realm="api"` (R2, R6).
- [ ] T003 *(Pending T000: the compatibility path decides minor vs. breaking. Current top heading of `WENI-CHANGELOG.md` is 3.116.0, already shipped.)* [P] After T000 fixes the compatibility/versioning path, confirm the shipping version for the changelog from that decision and the top heading of `WENI-CHANGELOG.md`; do not assume a minor release if the approved path is breaking (Principle IV and `README.md`).

**Checkpoint**: baseline recorded, services reachable.

---

## Phase 2: Foundational (blocking prerequisites)

**Purpose**: named limits, the shared value-serialization helper and the test harness that every story uses.

- [X] T004 [P] Write the failing unit test for the shared conversion helper in `temba/contacts/tests.py` (class near the existing `Contact.get_field_serialized` tests): the new helper returns `None` for a missing value, `format_number(Decimal(...))` for number fields including the legacy `decimal` key, and the `ENGINE_TYPES` property otherwise; `Contact.get_field_serialized` returns the same strings as before for text, number, datetime, state, district and ward fields.
- [X] T005 *(`ContactField.serialize_value`. The only intentional difference is `Decimal(str(value))`: the database path always decodes decimals, so it is unchanged, while the search index returns binary floats such as 0.1.)* Extract the value-to-string rule of `Contact.get_field_serialized` into one helper that takes a stored value object and a `ContactField` (for example `ContactField.serialize_value(json_value)` or a module function) in `temba/contacts/models.py`, and make `get_field_serialized` call it. No behavior change; nothing else in the file is touched (Principles XIX, XVI). T004 passes.
- [X] T006 *(Also `FALLBACK_LIST_SIZE = 10` for the legacy list, per the plan's "named page/list defaults".)* [P] Define the named limits once at the top of `temba/api/v2/elasticsearch/serializers.py`: `MAX_UUID_FILTER = 500`, `MAX_FIELDS_FILTER_KEYS = 10`, `MAX_FILTERED_PAGE_SIZE = 500`, `ES_MAX_RESULT_WINDOW = 10_000`, plus the named defaults `DEFAULT_PAGE_NUMBER = 1` and `DEFAULT_PAGE_SIZE = 10` (Principle XV). No other module redefines them.
- [X] T007 Create the test harness in the new `temba/api/v2/elasticsearch/tests/test_views.py` (class bases `TembaTest` for client-only tests and `TembaNonAtomicTest` for the real index, as in `temba/contacts/tests.py::ESIntegrationTest`): helpers that (a) create a real `weni.internal.models.Project` with memberships for two orgs, (b) substitute only `mozilla_django_oidc.contrib.drf.get_oidc_backend` with a backend returning a controlled user while keeping bearer parsing, the challenge and the permission real (R6), (c) run `./rp-indexer -rebuild` against the test connection with a timeout and refresh the `contacts` index, (d) build `reverse("api.v2.contacts_elastic") + ".json"` requests with a repeated `uuid` list and a JSON `fields` query, and (e) assert persistence is unchanged. Never print connection strings. The module must import and collect with no tests yet beyond a smoke test.
- [X] T008 [P] Add the fixture the stories share to `temba/api/v2/elasticsearch/tests/test_views.py`: two orgs, active user fields `marketing_opt_in` (text), `city` (text), a number field, a datetime field and one inactive field in org A; org B with its own `marketing_opt_in`; contacts in org A with `marketing_opt_in` stored as `false`, `False`, `FALSE`, ` false `, `true`, `no`, `0`, `n`, empty and absent, a distractor field holding `false`, and a contact in org B holding `false`. Values are written through `create_contact(fields=...)`/`set_fields`, with an explicit JSONB write where a stored empty string must be told apart from absence (R6).

**Checkpoint**: helper extracted and covered, limits named, harness collects. User stories can start.

---

## Phase 3: User Story 1 - Explicit membership authorization (Priority: P1)

**Goal**: only an authenticated member of the org of `project_uuid` reaches the endpoint, on both URL spellings; every other caller is refused before any query.

**Independent Test**: through the Django test client with the real permission, member → `200`; no credentials → `401`; non-member, foreign, unknown, malformed or missing `project_uuid` → `403`; non-GET verbs refused; Elasticsearch never called on a refusal.

### Tests for User Story 1 (write first, confirm they fail)

- [X] T009 [P] [US1] In `temba/api/v2/elasticsearch/tests/test_views.py`, add `test_member_gets_200_on_both_url_spellings` (`.json` and `.json/`), asserting the legacy fallback list still returns for a member (FR-007, FR-008).
- [X] T010 [P] [US1] In `temba/api/v2/elasticsearch/tests/test_views.py`, add refusal tests proving a refusal leaves state unchanged and does not reach Elasticsearch (the `Search`/client is asserted not called): no credentials → `401` with the `Bearer realm="api"` challenge; authenticated non-member → `403` (was `401`); project of another org → `403`; unknown `project_uuid` → `403` (was `404`); malformed `project_uuid` → `403` (was `500`); missing `project_uuid` → `403`; staff without membership → `403` (Principle XIV, XVII, FR-008).
- [X] T011 [P] [US1] In `temba/api/v2/elasticsearch/tests/test_views.py`, add `test_authorized_member_cannot_use_other_verbs`: `POST`, `PUT`, `PATCH` and `DELETE` by a member return `405` and execute nothing (Principle XVII).

### Implementation for User Story 1

- [X] T012 [US1] In `temba/api/v2/permissions.py`, add a named `IsUserInOrg` subclass for this endpoint (for example `IsProjectMemberWithProjectUUID`) whose `has_permission` requires an authenticated user and one nonblank query `project_uuid`, rejects conflicting candidates through the inherited resolver, resolves the existing unique `Project.project_uuid` (malformed or absent → denial, not an error), checks `_user_is_allowed(project.org, request.user)`, and only then sets `request.org` and `request.project_uuid` (R1). Neither `IsAuthenticated` nor `AllowAny` is used or composed. Shared `IsUserInOrg` behavior for other views is unchanged.
- [X] T013 [US1] In `temba/api/v2/elasticsearch/views.py`, replace `permission_classes = [IsAuthenticated]` and the inline `Project.objects.get(...)`/`get_users()` check with the permission of T012, set `http_method_names = ["get", "head", "options"]` (or the closed set the plan allows), and read the org from `request.org` for every query and queryset (Principle XVII). Keep `OIDCAuthentication`. T009 to T011 pass.

**Checkpoint**: gate green; the endpoint is closed by default. All later stories assume `request.org`.

---

## Phase 4: User Story 2 - `fields` by key on search and fallback (Priority: P1)

**Goal**: every contact returned by either read path carries `fields` as `key → string | null`, using the same strings as `contacts.json`.

**Independent Test**: after a real indexer rebuild, a `name` search and the no-parameter fallback each return `fields` objects with every active user field key, `null` for absent values, original casing, `contacts.json`-formatted numbers, no inactive keys and no raw array.

### Tests for User Story 2 (write first, confirm they fail)

- [X] T014 [P] [US2] In `temba/api/v2/elasticsearch/tests/test_usecases.py`, add unit tests of the projection: a hit whose `_source.fields` is the nested array becomes `{field.key: value}` for the injected active definitions; unknown UUIDs and system/inactive entries are dropped; missing values are `None`; zero definitions yield `{}`; other `_source` keys are untouched; a number value matches `format_number` output (FR-001).
- [X] T015 [P] [US2] Update the exact result assertion of the existing use-case tests in `temba/api/v2/elasticsearch/tests/test_usecases.py` (an empty definition set now means `fields: {}`) without weakening pagination or WhatsApp-variant assertions (plan, Regression).
- [X] T016 [P] [US2] In `temba/api/v2/elasticsearch/tests/test_views.py` (`TembaNonAtomicTest`, real index), add `test_search_results_carry_fields_by_key`: `name=<contact name>` returns each result's `fields` with every active user key, `null` for absent, preserved `False`/`FALSE`/` false ` strings, number formatted as `contacts.json` returns it, inactive field absent, org B values never present, no raw array (SC-001 Flows part, FR-001).
- [X] T017 [P] [US2] In `temba/api/v2/elasticsearch/tests/test_views.py`, add `test_fallback_listing_carries_fields`: the request with none of `name`, `number`, `uuid`, `fields` (and `name=&page_size=100`) returns the bare list, at most 10 contacts ordered by `-modified_on`, a `null` slot for a contact without URNs, each item gaining `fields` with the same strings as T016, `{}` for an inactive contact, and no wrapper, `pagination` or `next` (FR-002, FR-007).
- [X] T018 *(Unedited; green in every story gate.)* [P] [US2] In `temba/api/v2/tests.py`, confirm `APITest.test_contacts` is unchanged and still green after T005 (no edit; run it in the story gate) to prove `contacts.json` returns the same strings.

### Implementation for User Story 2

- [X] T019 [US2] In `temba/api/v2/elasticsearch/usecases.py`, add the projection used by `SearchContactsElasticUseCase.execute`: index each hit's nested `fields` by `field` UUID, iterate the injected active definitions, apply the helper of T005, and replace only `fields` on `hit.to_dict()`. `execute` accepts `contact_fields` (the org's active user definitions). No per-hit SQL (FR-001, R3).
- [X] T020 [US2] In `temba/api/v2/elasticsearch/serializers.py`, make `GetContactsSerializer` emit `fields` from the `contact_fields` serializer context using the same helper (`{}` for an inactive contact), and remove the `# pragma: no cover` from its `to_representation` because T017 covers it (Principle XX).
- [X] T021 [US2] In `temba/api/v2/elasticsearch/views.py`, load `ContactField.user_fields.active_for_org(request.org)` once per request after validation, pass it to the use case and to the serializer context, and remove the `# pragma: no cover` on `get` once T016, T017 and the US1, US3 to US5 tests cover it. T014 to T017 pass.

**Checkpoint**: gate green; MVP slice together with US1 (listing carries `fields`).

---

## Phase 5: User Story 3 - `uuid` and `fields` filters (Priority: P1)

**Goal**: the chats-engine call `uuid=a&uuid=b&fields={"marketing_opt_in":"false"}` returns exactly the in-org contacts that match, case-insensitively, validated at the boundary.

**Independent Test**: repeated `uuid`, `fields` JSON, and both together return the correct intersection on the real index; every invalid input returns `400` with no Elasticsearch call; unknown key → `200` empty.

### Tests for User Story 3 (write first, confirm they fail)

- [X] T022 [P] [US3] In `temba/api/v2/elasticsearch/tests/test_serializers.py` (new), unit-test `ContactsElasticQuerySerializer`: `uuid` list parsed with `getlist`, lower-cased, de-duplicated in first-seen order; blank or invalid UUID → error; 500 distinct accepted and 501 rejected (after de-duplication); `fields` must be a JSON object with 1 to 10 keys and nonblank string values, rejecting invalid JSON, arrays, `{}`, numbers/booleans/null as values, empty or blank strings and 11 keys; absent key distinguished from blank value; `page_number`/`page_size` positive integers with the existing `Invalid pagination parameters` message (FR-003, FR-004, R4).
- [X] T023 *(The sort is `{"id": {"order": "desc", "unmapped_type": "long"}}`: `id` is mapped dynamically by rp-indexer, so an index with no documents would otherwise fail the sort.)* [P] [US3] In `temba/api/v2/elasticsearch/tests/test_usecases.py`, add query-shape tests with the existing mocked `Search` style: `terms uuid` in `bool.filter`; one `nested(path="fields")` per key pairing `term fields.field = <uuid>` and `term fields.text = value.strip().lower()`; two keys give two independent nested clauses; `match org_id` always present; unresolved key short-circuits to an empty page and never builds a client; sort `[{"id": "desc"}]` only when there is no `name`/`number`; relevance kept otherwise (FR-003 to FR-006).
- [X] T024 [P] [US3] In `temba/api/v2/elasticsearch/tests/test_views.py` (real index), add `test_uuid_filter`: `uuid=a&uuid=b` returns exactly those two; upper-case UUIDs match; duplicates collapse; an org-B UUID and an unindexed UUID are absent; `uuid` alone uses Elasticsearch (envelope with `results`) even without `name`/`number` (FR-003, FR-005).
- [X] T025 [P] [US3] In `temba/api/v2/elasticsearch/tests/test_views.py` (real index), add `test_fields_filter_ignores_case`: `{"marketing_opt_in":"false"}` returns exactly the contacts stored as `false`, `False`, `FALSE`, ` false `, and not `true`, `no`, `0`, `n`, empty, absent, the distractor-field holder or the org-B contact; the response keeps original value casing; `{"marketing_opt_in":" FALSE "}` behaves the same (FR-004).
- [X] T026 [P] [US3] In `temba/api/v2/elasticsearch/tests/test_views.py`, add `test_uuid_and_fields_filters_intersect_within_org` (the chats-engine call) including a wrong-row decoy, a two-key AND, a combination with `name`/`number` (AND), and `test_unknown_fields_key_returns_empty_200` (key never created, inactive key, system key, and an unknown key combined with a known one → `200`, `results: []`, no Elasticsearch query) (FR-004, FR-005).
- [X] T027 *(No record from `temba.api.v2.elasticsearch` is emitted for a 400. Django's own `django.request` warning for 4xx responses is generic, has no query string, and is out of scope.)* [P] [US3] In `temba/api/v2/elasticsearch/tests/test_views.py`, add `test_invalid_filter_inputs_return_400_without_search`: invalid `uuid`, blank `uuid`, 501 distinct UUIDs (500 accepted), invalid JSON, JSON array, empty object, non-string value, empty value, 11 keys (10 accepted), `page_size=501` with a filter (500 accepted), a page whose end exceeds 10,000, and non-positive pagination → `400 {"error": ...}`, Elasticsearch asserted not called, no log record emitted for 400 (FR-003, FR-004, FR-006, Observability).

### Implementation for User Story 3

- [X] T028 [US3] In `temba/api/v2/elasticsearch/serializers.py`, implement `ContactsElasticQuerySerializer` that validates `uuid`, `fields`, `page_number`, `page_size` per the data model and returns typed values (`uuids`, `field_filters`, `page_number`, `page_size`, defaults of `page_size` = distinct UUID count when `uuid` is sent without it, else 10), applying the named caps only when `uuid` or `fields` is present, and keeping the legacy pagination error text (FR-003, FR-004, FR-006, Principle IX). T022 passes.
- [X] T029 [US3] In `temba/api/v2/elasticsearch/usecases.py`, extend `SearchContactsElasticUseCase.execute` with `uuids` and `field_filters`: add `terms uuid` and one `nested` query per key (resolved through the active-definition key lookup) in non-scoring `bool.filter`, keep the existing `bool.must` org, name and number clauses, short-circuit unresolved keys to an empty page before creating a client, and add `sort [{"id": "desc"}]` only when there is no `name`/`number`. Values go only as typed DSL values, never interpolated (Principle IX). A comment states why unknown keys return empty and why value casing is normalized in Python (Principle XVIII). T023 passes.
- [X] T030 [US3] In `temba/api/v2/elasticsearch/views.py`, call the query serializer, return `400 {"error": ...}` on violation before any query, route to the Elasticsearch path when any of `name`, `number`, `uuid`, `fields` is present, keep the fallback otherwise, and add `uuid` and `fields` with their bounds to `get_read_explorer`. T024 to T027 pass.

**Checkpoint**: gate green; the chats-engine batch call works end to end on the Elasticsearch path.

---

## Phase 6: User Story 4 - `next`, stable pages and compatibility (Priority: P2)

**Goal**: every Elasticsearch-path response carries a top-level `next` equal to `pagination.links.next`; links keep every repeated `uuid` and the `fields` JSON; pages are stable; legacy behavior without the new filters is unchanged.

**Independent Test**: follow `next` across a multi-page filtered query on the real index and reach `next: null` without losing any filter; the legacy `name`/`number` responses are unchanged.

### Tests for User Story 4 (write first, confirm they fail)

- [X] T031 [P] [US4] In `temba/api/v2/elasticsearch/tests/test_usecases.py`, add `_append_query_params` tests: repeated `uuid` pairs, blank values and the `fields` JSON survive; only `page_number` and `page_size` are replaced; the order of the other pairs is kept; the existing link-building assertions stay green unchanged (FR-006, R4).
- [X] T032 [P] [US4] In `temba/api/v2/elasticsearch/tests/test_views.py` (real index), add `test_next_link_traversal`: a `fields`-filtered query with `page_size=1` returns `next == pagination.links.next`; following it returns the next page sorted by `-id` with every `uuid` and the `fields` JSON preserved; `previous` works; the last page has `next: null`; page one with zero matches returns `results: []`, `total_pages: 0`, `links: {}`, `next: null`; a `uuid` request without `page_size` returns a single page; direct-host and gateway links (`X-Gateway-Path` with `API_GATEWAY_PUBLIC_URL`) keep the right origin and path (FR-006).
- [X] T033 [P] [US4] In `temba/api/v2/elasticsearch/tests/test_views.py`, add `test_legacy_requests_unchanged`: `name` and `number` searches (including WhatsApp variants) keep selection, relevance order, envelope and `pagination`, differing from before only by `fields` shape and top-level `next`; `page_size` stays unbounded without `uuid`/`fields`; `/api/v2/contacts_elastic.json/` returns `200` (FR-007).

### Implementation for User Story 4

- [X] T034 [US4] In `temba/api/v2/elasticsearch/usecases.py`, rewrite `_append_query_params` to preserve ordered query pairs (repeated and blank values), replace only `page_number` and `page_size`, and encode once, so the existing link output stays identical for single-valued queries (FR-006). T031 passes.
- [X] T035 [US4] In `temba/api/v2/elasticsearch/usecases.py`, compute one page calculation for the metadata and both links, build links from `request.build_absolute_uri()` (so `APIGatewayURLMiddleware` applies), and return `{"results", "next", "pagination"}` with `next = links.get("next")` or `null`. In `temba/api/v2/elasticsearch/views.py`, serialize the new key. T032 and T033 pass.

**Checkpoint**: gate green; contract `ElasticContactsPage` satisfied.

---

## Phase 7: User Story 5 - Safe `503` and read-only endpoint (Priority: P2)

**Goal**: an Elasticsearch failure returns the fixed `503` body with no internal detail and one privacy-safe log record; nothing is ever written.

**Independent Test**: inject connection, timeout and transport errors at the Elasticsearch client boundary and assert the exact body, no partial results, one sanitized record and no personal data in captured telemetry.

### Tests for User Story 5 (write first, confirm they fail)

- [X] T036 [P] [US5] In `temba/api/v2/elasticsearch/tests/test_views.py`, add `test_elasticsearch_failure_returns_503`: `elasticsearch.ConnectionError`, `ConnectionTimeout` and a generic `TransportError` raised by the injected client each return `503` with exactly `{"error": "Contact search is unavailable"}`, no stack trace or Elasticsearch detail, no fallback to the database; a timed-out or failed-shard response is treated the same way (FR-009, R5).
- [X] T037 *(The five identifiers go into Sentry as tags and the other eight fields as `extra`, because Sentry trims `extra` beyond ten keys.)* [P] [US5] In `temba/api/v2/elasticsearch/tests/test_views.py`, add `test_503_log_is_opaque` using `assertLogs`: one record and captured Sentry event with opaque `org_id`, account `org_uuid`, `project_uuid`, `user_id`, `correlation_id`, path without query, `uuid_count`, `fields_key_count`, `name`/`number` presence booleans, `page_number`, `page_size` and exception class. An `X-Request-ID` that parses as a UUID is retained canonically; an absent or invalid one generates a UUID, and the handled response returns that value in `X-Request-ID`. Assert no field keys or values, contact names, URNs, contact UUIDs, bearer token, query string, raw exception message, traceback locals or request data appear in the record or captured event (local transport, event processor allowlist) (Observability, Principles III, XIII).
- [X] T038 [P] [US5] In `temba/api/v2/elasticsearch/tests/test_views.py`, add `test_endpoint_is_read_only`: after success, filter, `400`, `403` and `503` requests the counts and content of `Contact`, `ContactField` and `Contact.fields` rows are unchanged and nothing is written to the index (FR-010).

### Implementation for User Story 5

- [X] T039 [US5] In `temba/api/v2/elasticsearch/views.py` (and the search boundary in `usecases.py` if the client call lives there), catch `elasticsearch.TransportError` (covering connection and timeout subclasses) and timed-out or failed-shard responses only, return the fixed `503` body with the chosen `X-Request-ID`, and emit one structured error record built from the opaque fields of T037 with `exc_info=False`, plus the scoped Sentry event processor with an explicit allowlist from R5. Do not attach the raw exception or request context, catch unrelated database/programming errors, or change `ELASTICSEARCH_TIMEOUT_REQUEST`. T036 to T038 pass.

**Checkpoint**: gate green; all FRs implemented.

---

## Phase 8: Polish and cross-cutting

**Purpose**: changelog, constitution gates, regression and PR readiness.

- [ ] T040 *(Pending T000/T003: both the version heading and the compatibility wording for the former raw `fields` array depend on the upstream amendment. Not written, to avoid recording an unapproved compatibility claim.)* Add the `WENI-CHANGELOG.md` entry under the version chosen in T003 and using the compatibility/deprecation language approved by T000 (Principle VIII, exception format `* <type>: ...`, newest first). Include the new keyed `fields`, repeatable `uuid`, JSON `fields`, top-level `next`, authorization statuses and fixed `503`, plus the approved migration path for the former raw array. Do not call the shape replacement backward compatible unless the upstream amendment provides a transition, and do not edit `CHANGELOG.md`.
- [X] T041 *(Only the two original exclusions removed; no `noqa` in the change.)* [P] Confirm no new coverage exclusions or suppressions: `git diff -U0 | rg "pragma: no cover|noqa"` shows only removals, and the two original exclusions (`get`, `GetContactsSerializer.to_representation`) are gone and covered (Principle XX).
- [X] T042 *(Scope as declared; no migration, settings, dependency or `urls.py` change. Runtime plus tests: about 1,943 changed lines, under the limit but close, so use the predeclared stack; feature docs: 1,417 lines as their own unit; the changelog is pending T040.)* [P] Confirm contained scope (Principle XVI) with `git diff --stat`: only `temba/api/v2/elasticsearch/`, `temba/api/v2/permissions.py`, the helper in `temba/contacts/models.py`, their tests, `WENI-CHANGELOG.md` and this spec directory changed; no migration, no settings, no dependency, no `urls.py` edit. Count each planned review unit including specs/tests and keep every one below 2,000 changed lines (Principle I). Use the predeclared stack below; split a runtime slice further before review if its count approaches the limit.
- [ ] T043 *(Partial, 2026-12-18. `temba.api.v2.elasticsearch` + `temba.api.v2.tests` under coverage: 585 tests, 16 error (80 error entries across subtests); `temba.contacts`: 14 errors. Every error is an environmental Mailroom dependency (`localhost:8090`, including sample-flow import in `org.initialize`); Mailroom is not part of this harness. `temba/api/v2/elasticsearch/*.py` is at 100% coverage with no skipped tests. The full suite and the `channels`/`core`/`others` groups are left to CI with Mailroom.)* Run `poetry run coverage run manage.py test --keepdb --noinput` for the whole suite (CI groups `api`, `channels`, `core`, `others`) and `poetry run coverage report -m --include='temba/api/v2/elasticsearch/*.py'`; the new code paths must be covered with no skipped test (Principle XIV, XX).
- [ ] T044 *(2026-12-18, uncommitted working tree: `makemigrations --check --dry-run` reports "No changes detected"; Black reformatted only the new test files, which now pass `--check`; flake8 and isort are clean. `./code_check.py` still exits 1 on its final `git diff temba` step only because the work is intentionally uncommitted. Rerun in a clean checkout after the commits exist.)* Run the repository gate in a clean checkout of the branch: `./code_check.py` (Black `--line-length=119`, flake8, isort, missing-migrations check; it can modify files, review any change) and `poetry run python manage.py makemigrations --check --dry-run`; expect exit zero, no output, no formatting or migration changes. Do not silence any check.
- [X] T045 *(Items 1 to 4 are executed by `test_views.py` against the local PostgreSQL, ES 7.10 and a real rp-indexer 1.0.1 rebuild. The harness services belong to the orchestrator and were left running.)* Execute the verification list of `specs/028-marketing-opt-out-contacts-elastic/quickstart.md` ("What the client tests must prove", items 1 to 4) end to end against the local services, then stop the services it created (`kill "$mailroom_pid"`, `docker stop flows028-es flows028-redis flows028-db`).
- [ ] T046 *(Pending T000: the notes must cite the approved product/architecture/contract pins and the resolved amendment, which do not exist yet. No PR opened, per instruction.)* Prepare review-description notes (text only, do not open a PR): cycle followed (SDD Full), the final approved product/architecture/contract pins and resolved amendment, tests, no migration, changelog entry, approved compatibility path communicated to chats-engine and chats-webapp owners, and the pre-flag staging checks. Commits follow Principle VII (for example `feat: add contacts elastic filters`, imperative, ≤ 50 characters, atomic).
- [ ] T047 *(Skipped: staging and deploy work is out of scope for local implementation.)* **Release gate (not a local deploy task).** Before enabling the Live Desk flag, the release owner runs and records a five-minute staging test at the declared 50 requests/s mix (up to 30 filtered requests/s), including 100 UUIDs plus one field, and proves filtered-request p95 ≤ 500 ms with no cross-org results or partial pages. Also record same-origin `next`, CORS preflight and the gateway request-line result for 500 UUIDs. A failed limit blocks rollout; it does not permit changing the pinned API without another upstream amendment.

---

## Dependencies and execution order

- **T000** (blocking upstream gate) → **Phase 1** (Setup) → **Phase 2** (Foundational: T004-T005 helper, T006 limits, T007-T008 harness) → user stories → **Phase 8**.
- **US1 (authorization)** first: every other flow test goes through the real permission and needs `request.org`. Depends on T007.
- **US2** depends on Phase 2 (helper T005, fixture T008) and US1. **US3** depends on US1 and on T019/T021 for `contact_fields` in the use case. **US4** depends on US3 (links carry the new parameters). **US5** depends on US3 (counts in the log) and can be written in parallel with US4 on a different region of the view.
- Within a story: tests (fail) → serializer → use case → view. T005 → T019/T020; T006 → T022/T028; T028 → T029/T030.
- Tasks that edit the same file (`views.py`, `usecases.py`, `serializers.py`, `test_views.py`) are sequential across stories even where marked [P] inside a story, because [P] only means no dependency inside that story's test authoring; merge test additions to `test_views.py` one task at a time.

```text
T000 ─ T001 ─ T002/T003 ─ T004 ─ T005 ─┐
               T006 ───────────┤
               T007 ─ T008 ────┴─ US1 (T009-T011 → T012 → T013)
                                   └─ US2 (T014-T018 → T019 → T020 → T021)
                                        └─ US3 (T022-T027 → T028 → T029 → T030)
                                             ├─ US4 (T031-T033 → T034 → T035)
                                             └─ US5 (T036-T038 → T039)
                                                  └─ Polish (T040-T047)
```

## Parallel opportunities

- Setup: T002 and T003 together.
- Foundational: T004, T006 and T008 together (different files or regions), then T005; T007 before T008.
- US1 tests: T009, T010, T011 as three independent test methods.
- US2 tests: T014 and T015 (`test_usecases.py`) with T016 and T017 (`test_views.py`).
- US3 tests: T022 (new file) and T023 (`test_usecases.py`) in parallel with the view tests T024 to T027.
- US4 and US5 test authoring: T031 to T033 and T036 to T038 in parallel; implementations T034/T035 and T039 are separate regions but share `usecases.py` and `views.py`, so land them one after the other.
- Polish: T041 and T042 together.

## Implementation strategy

- **MVP**: Phases 1 and 2 plus US1, US2 and US3. That is the full chats-engine batch check (`uuid` + `fields` returning `fields.marketing_opt_in`) behind a closed permission, and it is the minimum for the Live Desk warning. Validate with T024 to T027 on the real index.
- **Incremental delivery**: US4 (`next`, which chats-engine already expects when a batch exceeds one page) then US5 (503 mapping), then Polish. Each phase ends with the gate and leaves the branch in a working state.
- **Stacked review units**, each independently green and below 2,000 changed lines: (1) approved/re-pinned documentation only; (2) shared serialization plus authorization and their tests; (3) keyed field projection and its tests; (4) filters, pagination, failure handling and their tests; (5) changelog/release evidence if it cannot fit safely in the preceding slice. Recount before review and split further when needed. Example atomic commits include `refactor: share contact field serialization`, `fix: require project membership`, `feat: return keyed contact fields`, `feat: add contacts elastic filters`, `feat: add contacts next link`, `fix: handle contact search failure`, and `docs: note contacts elastic changes`.
- **Release gate**: Flows ships before the Live Desk flag; before enabling it, complete and retain the evidence from T047.

## Phase 9: Review

- [ ] T048 [CRITICAL] Resolve the public-contract conflicts through T000 before release: version the raw `fields` array replacement and changed statuses, declare the `400`/`503` responses, and reconcile the OpenAPI page/URN schemas with the legacy bare list and nullable indexed `urns`. Re-pin `contracts/openapi.flows.yaml` upstream and test each approved response shape per Constitution: Versioned Contracts; No Silent Divergence (review: contract)
- [ ] T049 [CRITICAL] Close the product-provenance gate in T000 with an approved Product Spec tag and verify its immutable pin in `spec.md` per Constitution: Specification Traceability (review: divergence)
- [X] T050 [CRITICAL] Restrict `temba/api/v2/elasticsearch/views.py` to GET, HEAD and OPTIONS (OPTIONS kept for browser CORS preflight from chats-webapp; HEAD is DRF default); write methods return 405 per Constitution: Explicit, Scoped Authorization (review: security)
- [X] T051 [CRITICAL] Prevent raw Elasticsearch connection diagnostics and Django's duplicate response-error log from escaping the sanitized search failure boundary; prove one opaque event with Django logging enabled and exercise the real Elasticsearch connection failure in `temba/api/v2/elasticsearch/tests/test_views.py` per Constitution: Observability; Diagnosable Errors (review: observability)
- [X] T052 [HIGH] Refuse malformed authorization headers and deeply nested or invalid-Unicode `fields` input with deterministic `401` or `400` responses, respectively, before Elasticsearch; add Django-client regression tests in `temba/api/v2/elasticsearch/tests/test_views.py` per Constitution: Never Trust the Client; Fail Gracefully and Predictably (review: security)
- [X] T053 [HIGH] Preserve exact numeric `_source.fields` values through Elasticsearch response decoding and compare high-precision indexed and database results in `temba/api/v2/elasticsearch/tests/test_views.py` per Constitution: Versioned Contracts; Tests Exercise Flows (review: contract)
- [X] T054 [HIGH] Never advertise a filtered next page that violates the Elasticsearch result-window bounds; prove the last legal page and rejection of the following page through `temba/api/v2/elasticsearch/tests/test_views.py`, including page sizes that do not divide the window, per Constitution: Fail Gracefully and Predictably (review: contract)
- [ ] T055 [HIGH] Add the security-marked `WENI-CHANGELOG.md` entry under the approved shipping version once T000/T003 settle compatibility, as tracked by T040, per Constitution: Changelog Maintenance (review: contract)
- [X] T056 [MEDIUM] Bound the pagination traversal test in `temba/api/v2/elasticsearch/tests/test_views.py` to the expected page count, so a repeating next link fails promptly, per Constitution: Verification Integrity (review: verification)
