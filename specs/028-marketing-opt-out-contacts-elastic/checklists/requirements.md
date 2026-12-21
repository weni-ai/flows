# Engineering Spec Quality Checklist: Marketing opt-out fields and filters on contacts_elastic

**Purpose**: Validate the engineering spec before planning or implementation
**Created**: 2026-12-18
**Feature**: [spec.md](../spec.md)

## Inheritance

- [x] Exactly one Product Spec is referenced
- [x] Pinned version is an immutable commit or tag, not a bare URL or ID
- [x] The inheritance section matches the format required by the constitution, field for field
- [x] Architecture doc is either `none` or pinned by commit/tag
- [x] Inherited binding decisions are listed
- [x] The spec does not redefine problem, scope rationale, user journeys or success criteria
- [x] Divergences is `none`, or links to an amendment in the product repository

## Technical Completeness

- [x] Scope in this repository is bounded, and what other repos own is named
- [x] Current state references real paths in this codebase
- [x] Technical approach names the components affected and the flow between them
- [x] Every changed public interface appears in Contracts with its SemVer impact
- [x] Backward compatibility or a deprecation path is stated for each breaking change
- [x] Data model and migration reversibility are covered, or the feature persists nothing
- [x] Peak load is declared as a peak, with its window
- [x] Observability states what is logged, with which context, and which correlation identifier
- [x] Failure handling states timeouts, retriable failures, bounds and idempotency
- [x] The trust boundary and the server-side authorization check are identified

## Verifiability

- [x] Every success or acceptance criterion maps to a test in this repository
- [x] Flow coverage covers complete use cases, not only isolated methods
- [x] Failure paths are covered, not only the success path
- [x] Rollout and rollback are described, and rollback is safe

## Constitution

- [x] Every principle this feature touches has a row in Constitution Alignment
- [x] Every departure from a MUST is justified in the spec, not left to the code
- [x] No obligation of the constitution is left as an unfilled placeholder

## Notes

Validation on 2026-12-18, second pass. All items pass.

- First pass found one issue: the SC-001 row of Test Strategy paraphrased the Product Spec's measurement text. It now references SC-001 without restating it.
- Inheritance fields match Principle V. Product Spec and architecture are pinned to commit `6257175de48ea862c37fa56aeab2e861b518698a` of `vtex/vtex-cx-engage-specs`. The local copies were compared byte for byte with that commit. The repository has no tags; that departure is justified in Constitution Alignment, Principle V.
- The Product Spec has one success criterion (SC-001), served mainly by `contacts.json`, which this change leaves untouched. The spec maps Flows' part of SC-001 to an integration test, and maps the binding obligations of AD-005 item 1 and the pinned contract to tests in a separate table. It does not add success criteria.
- "Data Model and Migrations" was removed from the spec because the feature persists nothing (FR-010). Constitution Alignment, Principle XXI, records that there is no migration.
- The `fields` key changes shape, from the raw indexer array to an object keyed by field key. Contracts lists it as a minor change. Principle IV records the justification: it implements the pinned contract, the array was never documented, and no consumer of the array was found.
- Departures recorded in Constitution Alignment: the untagged Product Spec (V), the pre-existing unbounded `page_size` and the fallback path's per-row URN query (XII), and the missing Flows request-id middleware (XIII).
- No `[NEEDS CLARIFICATION]` markers. Divergences is `none`.
- Peak load (50 req/s over 5 minutes) is a design ceiling because current traffic could not be measured. Rollout makes validating it a step before the Live Desk flag reaches all projects.
