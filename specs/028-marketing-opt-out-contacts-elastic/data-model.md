# Phase 1: Read model for contacts_elastic

[Plan](plan.md) · [HTTP contract](contracts/README.md) · [Indexer evidence](research.md#r3-index-terms-select-original-values-render-fr-001005)

## Existing records and relationships

- **Project → Org → user roles.** `weni.internal.models.Project` extends `Org`. Unique `project_uuid` identifies the project; `project.org` is its parent. `Org.has_user` requires an explicit role. Only the permission supplies `request.org`, never a client `org_id`. The parent `proj_uuid` mirror is not a unique project identifier.
- **Org → ContactField (many).** Load active user definitions only, with `uuid`, `key`, `value_type` and `field_type`. The request owns one materialized list and a lookup by key. Reusing a key in another org gives no access to that org's UUID or values.
- **Org → Contact (many).** `id` is the numeric sort key, `uuid` the API identity, `modified_on` the fallback order. `fields` is nullable JSONB keyed by **field UUID string**. URNs and groups retain their existing serialization. A fallback row with no URNs still occupies a `null` list slot.
- **Contact → indexed document.** `rp-indexer` writes active contacts to `contacts` with `org_id` routing. Each `_source.fields` element contains `field` (definition UUID), original value keys such as `text`, `number`, `datetime`, `state`, `district`, `ward`, and possibly index-only location metadata. Missing/null arrays are empty. `uuid` at the document root is a **contact** UUID, never a field identifier.

## Request-scoped values

1. Validate identity, project and membership before any search or contact read. Missing/invalid bearer → 401; invalid, missing, conflicting or unauthorized project scope → 403.
2. Treat `name` and `number` as existing strings without changing whitespace or number normalization. No truthy text search and neither new parameter present selects the fallback; ignore pagination there as before.
3. When `uuid` occurs, validate **each** occurrence, reject blanks, canonicalize UUIDs to lowercase hyphenated strings and deduplicate in first-seen order. Enforce `MAX_UUID_FILTER = 500` after deduplication. A valid foreign or absent UUID cannot widen the query.
4. Parse the already URL-decoded `fields` string once. Require a JSON object with 1–`MAX_FIELDS_FILTER_KEYS` (10) keys and nonblank **strings**, without converting numbers or booleans. Keep keys literal, normalize values with `strip().lower()` only for search. Unresolved, inactive or system keys produce an empty page, not a validation error.
5. For search, positive integer `page_number` defaults to 1; `page_size` defaults to the distinct UUID count if supplied, otherwise 10. With either new filter enforce `MAX_FILTERED_PAGE_SIZE = 500` and `page_number × page_size ≤ ES_MAX_RESULT_WINDOW = 10,000`. Invalid search parameters → 400 before ES.

## Projection and invariants

For one active definition with key `marketing_opt_in` and UUID `F`, PostgreSQL `{"F":{"text":"FALSE"}}` corresponds to `_source.fields = [{"field":"F","text":"FALSE"}]`. The normalized term is `false`; the output is `{"marketing_opt_in":"FALSE"}`. `F` is shorthand for the actual UUID.

- Restrict every ES search by `request.org.id` and every fallback queryset by `request.org`. Within the org use OR among contact UUIDs and AND across filters. Pair each definition UUID and value in the **same nested row**. Two requested keys need two independent nested matches.
- Index one hit's nested values by `field`, then iterate active definitions, never arbitrary source keys. Replace only `fields` on `hit.to_dict()`. Missing values produce `null`; zero definitions yield `{}`. Inactive fallback contacts yield `{}` like `ContactReadSerializer`. No arrays, system fields or index-only helper keys leak into the object.
- Both paths use `Contact.get_field_serialized`'s conversion: missing → `None`; number → `format_number(Decimal(value))` with legacy `decimal` fallback; otherwise the `ContactField.ENGINE_TYPES` property. A text term is not a formatted number or a typed range. Never normalize response strings.
- Search order: preserve relevance with `name` or `number`, otherwise `id` descending. Slice from `(page_number − 1) × page_size`. Page metadata and both link positions derive from one page calculation. No join to live contact values on the ES path.
- CPU per hit is linear in indexed entries plus active definitions; the response itself contains one value per active definition per contact. No per-hit SQL, new shared cache or per-request persistence.

## Lifecycle

FR-010 introduces no state transition, table, index mapping, task, backfill or migration. Existing writers and indexer polling determine freshness: a database listing and an indexed search may temporarily disagree. The endpoint neither reconciles nor writes preferences. Rollback changes the HTTP representation only.
