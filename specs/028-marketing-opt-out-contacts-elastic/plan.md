# Implementation Plan: Marketing opt-out fields and filters on contacts_elastic

**Branch**: `feat/028-marketing-opt-out-contacts-elastic` | **Date**: 2026-12-18 | **Spec**: [spec.md](spec.md)

**Input**: `specs/028-marketing-opt-out-contacts-elastic/spec.md` (SDD Full)

**Contract**: [flowsSearchContacts, version 1.0.0](contracts/openapi.flows.yaml) at `6257175de48ea862c37fa56aeab2e861b518698a`.

## Summary

Extend the existing OIDC-protected GET for Live Desk's listing and batch checks. Return active contact fields by key on both read paths; add optional repeated UUIDs, nested field equality and an absolute next-page link on the search path. No opt-out policy, state change or new endpoint.

**Implementation is blocked.** Design artifacts may be reviewed, but no runtime task starts until (1) the Product Spec has the constitution-required approved provenance/tag and this feature is re-pinned, and (2) an approved upstream architecture/OpenAPI amendment defines the compatibility/versioning path for the existing raw `fields` array and adds the intended `400`/`503` responses. The pinned `contracts/openapi.flows.yaml` remains untouched.

## Technical Context

- **Runtime**: Python 3.11 on Linux (project requires `>=3.10,<3.12`), Django web service.
- **Primary dependencies**: Django 3.2.25, DRF 3.15.1, mozilla-django-oidc 2.0.0, elasticsearch 7.17.13 and elasticsearch-dsl 7.4.1 (`poetry.lock`, unchanged).
- **Storage**: PostgreSQL/PostGIS for membership, field definitions and fallback; Elasticsearch 7 `contacts` for search. No new Redis state.
- **Testing**: Django client, real membership and harness services, coverage and `./code_check.py`.
- **Peak load**: design ceiling, not observed traffic: 50 requests/s across projects over five minutes, up to 30 filtered. Validate p95 ≤ 500 ms for 100 UUIDs and one field in staging.
- **Constraints**: one field-definition query and at most one search per valid request; 500 distinct UUIDs, 10 keys, filtered pages ≤ 500 and end ≤ 10,000. Preserve legacy listing and relevance.
- **Research**: [research.md](research.md) resolves permission semantics and client compatibility, index representation and API parity, pagination, safe failures and local prerequisites.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Before Phase 0 — constitution 3.2.0

**FAIL for implementation; analysis/design work only.** Principle V requires prior approved product provenance/tagging, which is absent, and Principles IV/VI require the wire-compatibility conflict to be resolved upstream. Research and design may document evidence, but this gate cannot pass through a local justification or waiver.

- **I, VII, VIII**: use stacked review units below 2,000 changed lines each, with documentation separate from independently green runtime/test slices. Require all four CI groups, atomic Conventional Commits with imperative descriptions ≤ 50 characters and a security-marked shipping entry in `WENI-CHANGELOG.md`.
- **II, III, XIII**: no new secrets or dependencies. Handle failures explicitly with structured opaque account, project, user and correlation identifiers; never capture input, token, contact data or raw ES details.
- **IV–VI**: preserve AD-005 and BD-001/002/006, AD-001; announce status and array-shape transitions before rollout, with a migration path. No inherited change without upstream amendment. Product and architecture are pinned to the same immutable commit; see Principle V constraint below.
- **IX, XVII**: validate untrusted query values before search. Require real OIDC and explicit GET membership permission, deny missing scope and scope all reads in the data layer. No webhooks, worker input or writable server fields.
- **X–XII, XXI**: retain explicit timeout, bounded search and statelessness at the declared peak; no REST propagation, multi-step writes, side effects or migrations. Preserve legacy behavior only as identified below.
- **XIV, XX**: require real end-to-end success, failure and refusal tests, no bypassed permissions, skipped checks or new exclusions. External identity provider only at the harness boundary.
- **XV, XVI, XVIII, XIX**: named limits, English technical text, only endpoint-specific changes and shared value serialization. No new service, option, channel or channel layout.

### After Phase 1 — design recheck

**FAIL for implementation.** Rechecked the gates above against [research](research.md), [read model](data-model.md), [contract notes](contracts/README.md) and [validation guide](quickstart.md). The design is reviewable, but the [provenance and contract issues](#complexity-tracking) require upstream and maintainer action, an immutable re-pin and another `/speckit.analyze` run before implementation.

- **I, VII, VIII**: feature documentation is already substantial before code and tests. Use stacked review units—documentation first, then independently green runtime/test slices—and verify each stays below 2,000 changed lines. Commit, review and release-note requirements remain in force.
- **II, III, X, XI, XIII**: R5 specifies bounded ES access, explicit failure mapping, privacy-safe logging and correlation; no credential, dependency, write, external side effect or retry loop introduced.
- **IV–VI, XXI**: contract hash verified, but the array replacement and undeclared failures remain blocked as an explicit inherited-contract conflict; no shared-data evolution. The immutable commit does not establish prior tagging.
- **IX, XII, XV–XIX**: R1, R3 and R4 bind all reads to the project, close verbs, validate typed inputs, bound new queries and reuse existing components. Named limits, English documentation and contained scope; no channel, webhook, worker or new cache.
- **XIV, XX**: R6 and the quickstart cover success, refusal, unchanged persistence and failures using the harness. This is a test design check, not evidence of test execution. Local service prerequisites are absent.

## Project Structure

### Documentation (this feature)

```text
specs/028-marketing-opt-out-contacts-elastic/
├── spec.md
├── checklists/requirements.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
└── contracts/
    ├── openapi.flows.yaml       # immutable upstream subset
    └── README.md                # Flows behavior and migration notes
```

### Source Code (repository root)

```text
temba/api/v2/
├── urls.py                      # verify only; both paths resolve
├── permissions.py               # strict permission for this endpoint only
└── elasticsearch/
    ├── views.py                 # orchestration, failure boundary and explorer
    ├── serializers.py           # validated query and fallback representation
    ├── usecases.py              # search, field projection and pagination
    └── tests/
        ├── test_usecases.py     # query shape, projection and links
        └── test_views.py        # new: real HTTP flows
temba/contacts/models.py         # extract only existing field conversion
WENI-CHANGELOG.md                # shipping release notes
```

**Structure decision**: extend the existing endpoint and use case. Keep `contacts.json`, `fields.json`, `ContactsElasticSerializer` (unused here), sending, global settings, mappings and indexer untouched. The two shared modules above are limited to the permission and conversion described in the spec.

## Design and verification

1. **Authorize first (FR-008).** Keep OIDC and JSON rendering. Replace `IsAuthenticated` and inline checks with a named `IsUserInOrg` subclass requiring authenticated membership and one explicit query `project_uuid`. Use the unique `Project` lookup and existing role semantics, not the nullable org mirror (R1). Bind only authorized `request.org`. Set `http_method_names` to GET only; test method refusal for authenticated members. Check browser CORS preflight at the gateway before rollout.
2. **Validate and dispatch (FR-003–007).** `ContactsElasticQuerySerializer` owns the [input rules](data-model.md#request-scoped-values), preserving repeated UUIDs and strictly typed JSON. Define `MAX_UUID_FILTER`, `MAX_FIELDS_FILTER_KEYS`, `MAX_FILTERED_PAGE_SIZE`, `ES_MAX_RESULT_WINDOW` and named page/list defaults once. Return 400 with the existing error envelope before searching. Extend `get_read_explorer` with both filters and bounds. Evaluate the authorized field list once after validation.
3. **Initial list (FR-002/007).** For empty/absent `name` and `number` and absent new keys, keep `Contact.objects.filter(org=request.org).order_by("-modified_on")[:10]` and the bare list. Pass definitions through serializer context. Preserve null placeholders and every existing field. Add `fields` via the existing model serialization rule, `{}` for inactive rows.
4. **Search (FR-001/003–006).** Pass validated `uuids`, `field_filters`, definitions and authorized org ID to `SearchContactsElasticUseCase.execute`. Keep the existing org, phrase and nested URN clauses in `bool.must`; add required non-scoring restrictions in `bool.filter` so they intersect without changing relevance. Use `terms uuid` and one `nested(path=fields)` per key pairing `term fields.field` and `term fields.text` (R3). Short-circuit any unresolved key to zero hits. With no text search sort by `-id`; otherwise keep current relevance. Preserve the raw hit except for [field projection](data-model.md#projection-and-invariants). No contact refetch.
5. **Pages (FR-006/007).** Use the existing total and slice math. Preserve ordered query pairs in `_append_query_params` and update only `page_number` and `page_size`. Build links once from `request.build_absolute_uri()` and set `next` from `links.get("next")`. Honor the gateway path, repeated UUIDs and `fields` JSON on both links. Filtered page ends above 10,000 return 400, never a false empty success.
6. **Failures and integrity (FR-009/010).** After the upstream contract declares it, follow R5: retain the configured ES timeout, translate transport failures and incomplete responses to the [fixed 503](contracts/README.md#failures), record one sanitized structured error with opaque `org_id`, account `org_uuid`, `project_uuid`, `user_id` and `correlation_id`, and never fall back on failure. Accept `X-Request-ID` only when it parses as a UUID; otherwise generate one, returning the canonical chosen value on the handled response. No application retries, writes, cache entry or migration. Preserve generic unrelated failure handling.

### Evidence required before release

- **SC-001 / AD-005**: follow the [quickstart](quickstart.md). In `test_views.py`, use `TembaNonAtomicTest` with explicit project fixtures, real `./rp-indexer` 1.0.1 rebuild and ES 7.10.1 refresh. Compare indexed and fallback fields to known values including number formatting, original casing, absent and inactive keys. Test UUID and multi-key intersections, a wrong-row decoy, mixed search, cross-org UUID exclusion, both URLs and gateway/direct page traversal.
- **Refusals and errors**: `TembaTest` plus the Django client, substitute only the external OIDC backend factory; assert member success, no staff bypass, 401/403/405, invalid filter and pagination 400s, and unchanged persistence. Exercise 503 at the transport boundary, checking logs and Sentry output for all four required opaque identifiers and generated-correlation behavior. Remove the two existing coverage exclusions on `get` and fallback `to_representation`.
- **Regression**: extend `test_usecases.py` including its exact result assertion (an empty definition set now means `fields: {}`), do not weaken pagination or WhatsApp assertions. Check the existing `APITest.test_contacts` and the CI `api`, `channels`, `core`, `others` groups plus `./code_check.py`. Record SDD Full, product fidelity, tests, no migration and changelog in the eventual review description.

## Compatibility and rollout

**FR-008 changes observable HTTP behavior but is not expected to break the existing chats-webapp listing.** Its [client](https://github.com/weni-ai/chats-webapp/blob/6983986efd6e816141e28dcf6ecaae9ebeadd6e9/src/services/api/resources/flows/flowsTrigger.js) handles rejected HTTP requests uniformly (R2). Keep 401 for missing/invalid credentials; return the same 403 for authenticated non-members (formerly 401), unknown projects (404), malformed or missing scope. This preserves credential handling and avoids revealing project existence, but it remains a public behavior change that must be covered by the upstream contract decision.

The pinned schema allows 401/403, but it does not declare `400`/`503`, and its “additive/unchanged” description conflicts with replacing the raw ES `fields` array. Known-client searches are evidence, not proof of backward compatibility. Implementation stays blocked until an upstream amendment defines a compatibility transition or a versioned breaking release, declares the failure responses and is re-pinned here. Then announce the approved migration path to both owners and document the resulting release impact in `WENI-CHANGELOG.md`. No new Courier or Mailroom version is otherwise required.

Ship Flows before enabling the Live Desk flag. Verify a real staging batch, same-origin `next`, CORS, gateway request-line limits (500 UUIDs alone exceed 20 KB), the stated peak and p95. Use the engine's smaller default batches if needed; do not change the pinned API. Roll back the service version with the flag off if verification fails. Old Flows ignores new parameters and exposes the array; the engine must fail closed. No data rollback or reindex is required.

## Complexity Tracking

- **V — product provenance**: the engineering spec records `vtex/vtex-cx-engage-specs` instead of the constitution's `vtex-cx-engine-specs` and a commit instead of the required prior product tag. No feature tag was found upstream on 2026-12-18. The immutable pin and byte-identical contract justify design work, not an unconditional compliance claim. Product owners must confirm approved provenance and tag the product; reconcile the repository name and original ordering with maintainers before advancing. Treat an unresolved MUST as CRITICAL in analysis.
- **IV/VI — contract compatibility**: AD-005 and the pinned OpenAPI describe an additive delta with legacy behavior unchanged, but the existing response contains a raw `fields` array that this design replaces, and the proposed `400`/`503` responses are absent from the operation. Announcement to known clients is insufficient. Obtain an approved upstream amendment, choose a compatible transition or versioned breaking path, re-pin and rerun analysis before implementation.
- **XII — legacy constraints**: FR-007 rules out changing legacy page sizes. Keep the existing bounded ten-row fallback and its existing per-row URN access; new field reads must not add per-row queries. Track legacy pagination and URN batching separately. No new abstraction to work around either issue.
- **XIII — correlation**: no global request-ID middleware. Use a caller UUID when valid or generate one locally; a generated identifier cannot restore an upstream trace. No global telemetry changes.
