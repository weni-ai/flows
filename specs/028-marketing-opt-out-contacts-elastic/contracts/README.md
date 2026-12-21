# GET contacts_elastic: Flows implementation notes

The binding [OpenAPI 3.1 contract](openapi.flows.yaml) is the unmodified [upstream 1.0.0 subset](https://github.com/vtex/vtex-cx-engage-specs/blob/6257175de48ea862c37fa56aeab2e861b518698a/specs/008-marketing-opt-out/contracts/openapi.flows.yaml), operation `flowsSearchContacts`. SHA-256: `07515277b250f7c1923a83cd82d13126e7fcce878a6b2406ff7a861416223e2b`. Amend upstream before replacing this file. The notes below identify legacy behavior and local validation not enumerated by the subset; they do not redefine `contacts.json` or `fields.json`.

## Requests

`GET /api/v2/contacts_elastic.json` and `GET /api/v2/contacts_elastic.json/` accept an OIDC **user** bearer and required query `project_uuid`. No project token. `name`, `number`, `page_size` and existing `page_number` retain their roles. Use exploded form `uuid` and one URL-encoded JSON object `fields`, never comma-separated UUIDs or `fields[key]`.

Example with synthetic identifiers, omitting the bearer:

```http
GET /api/v2/contacts_elastic.json?project_uuid=10000000-0000-4000-8000-000000000001&uuid=20000000-0000-4000-8000-000000000001&uuid=20000000-0000-4000-8000-000000000002&fields=%7B%22marketing_opt_in%22%3A%22false%22%7D HTTP/1.1
Host: flows.example.test
```

See [request validation and matching](../data-model.md#request-scoped-values) for bounds, defaults and case handling. Omitted, foreign and unindexed contacts never produce placeholders in a search. An unknown project field means no matches, including in combination with known keys.

## Successful responses

For the request above, if only the first contact matches and there is one other active unset field, an illustrative response (other existing source properties omitted) is:

```json
{
  "results": [{
    "uuid": "20000000-0000-4000-8000-000000000001",
    "urns": [{"scheme": "tel", "path": "0000000000"}],
    "fields": {"marketing_opt_in": "FALSE", "city": null}
  }],
  "next": null,
  "pagination": {"page_number": 1, "page_size": 2, "total_pages": 1, "links": {}}
}
```

- **200 search**: keep `pagination`, including optional `links.previous` and `links.next`. Top-level `next` equals `links.next` if present, otherwise `null`. Use absolute request/gateway URLs retaining the query pairs (including every UUID, blank value and JSON filter); change only page parameters. For zero matches on page one: `results: []`, `total_pages: 0`, `links: {}`, `next: null`.
- **200 initial listing**: with neither a nonempty name/number nor the new filters, keep the legacy bare list of the ten latest rows or fewer, including null slots for missing URNs. Add `fields` to each contact object; no envelope, `pagination` or `next`. The upstream `ElasticContactsPage` describes search, not this pre-existing exception.

## Failures

- **401**: no valid bearer; OIDC challenge. **403**: authenticated but no usable project membership, including missing, malformed, unknown and foreign projects. Use indistinguishable DRF denial objects for project failures; do not disclose existence. No 404 for this case.
- **400**: invalid filter or search pagination, `{"error":"<validation message>"}`. Keep `Invalid pagination parameters` for legacy pagination errors.
- **503**: ES unavailable, `{"error":"Contact search is unavailable"}`. No partial results or fallback. The 400/503 cases implement FR-003/004/006/009 beyond the auth and success examples in the upstream subset.

## Migration notice

Read `fields` as a key → string/null object, not as the former undocumented UUID array. Clients spanning the transition must tolerate both shapes, treat unavailable verification as unknown, and switch to keyed reads after deployment. Handle project rejection as 403 rather than relying on 401 or 404; reserve credential refresh for 401. See [rollout and rollback](../plan.md#compatibility-and-rollout).
