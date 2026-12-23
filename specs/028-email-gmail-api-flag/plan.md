# Implementation Plan: `gmail_api_enabled` on the generic email claim

**Branch**: `028-email-gmail-api-flag` | **Date**: 2026-12-18 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/028-email-gmail-api-flag/spec.md`

## Summary

> Amended 2026-12-23: `"True"` and `"False"` are also accepted, because the internal channel API form-encodes JSON booleans. See D-3 and AC-8 in `spec.md`.

Add an optional `gmail_api_enabled` field to `ClaimView.Form` in `temba/channels/types/email/views.py` using a `forms.ChoiceField` restricted to exact lowercase `"true"` and `"false"` (named constants), with `clean_gmail_api_enabled` converting `"true"` → `True` and `"false"` or blank/omitted → `False`. `ClaimView.form_valid` remains unchanged and stores the boolean in `Channel.config["gmail_api_enabled"]`. Existing channels and the Outlook consent flow are untouched. Regression tests in `temba/channels/types/email/tests.py` cover all acceptance criteria (AC-1 through AC-7) through the real `channels.types.email.claim` POST endpoint.

## Technical Context

**Language/Version**: Python `>=3.10,<3.12` (CI uses Python 3.11), managed with Poetry

**Primary Dependencies**: Django `^3.2`, smartmin (`SmartFormView`), existing `temba.channels` (`ClaimViewMixin`, `Channel`) and `temba.utils.views` (`ComponentFormMixin`)

**Storage**: PostgreSQL/PostGIS — existing `Channel.config` JSON column (no schema change, no migration)

**Testing**: Django test runner via `poetry run coverage run manage.py test` using `TembaTest`; static checks via `./code_check.py` (Black `--line-length=119`, flake8, isort, missing-migrations check)

**Target Platform**: Linux server (Flows web service)

**Project Type**: Backend Django web service (`temba/` apps)

**Performance Goals**: Same as existing `channels.types.email.claim` admin endpoint; zero additional DB queries, zero external calls, zero loops

**Constraints**: Exact lowercase `"true"`/`"false"` boundary validation; reject any other value with form error and no channel creation; no changes to Outlook flow (`outlook.py`) or existing `EM` channels; no new `locale/` entries; no `# pragma: no cover` or `# noqa`

**Scale/Scope**: Admin-driven claim form submission bounded by concurrent org admins; single `Channel.create` write per valid POST; 4 files modified in repository (`views.py`, `tests.py`, `WENI-CHANGELOG.md`, and `specs/013-outlook-email-consent/contracts/outlook-email-channel.md`)

## Constitution Check

*GATE: Evaluated before Phase 0 research and re-checked after Phase 1 design. Both passes: **PASS** (no violations).*

| Principle / Gate | Pre-Research | Post-Design | Evidence |
|------------------|--------------|-------------|----------|
| I. Version Control & Review (<2,000 lines, PR to `main`, CI green) | PASS | PASS | Branch `028-email-gmail-api-flag`; ~100 lines total diff; CI `channels` group + `./code_check.py` required. |
| II. Security & Secrets (no secrets, no new deps) | PASS | PASS | Boolean flag only; no credentials, no `pyproject.toml` changes. |
| III. Observability (no PII, no swallowed errors) | PASS | PASS | Invalid values handled by Django form validation; one warning per rejected claim with opaque ids and field names only (amended 2026-12-23, AC-9); no `except` blocks. |
| IV. Versioned Contracts (SemVer, backward compat, Courier/email-proxy note) | PASS | PASS | Two MINOR additive contracts documented in `contracts/email-claim.md`; consumer compatibility assumption recorded as release gate. |
| V. Specification Traceability (origin format, AC → test mapping) | PASS | PASS | `spec.md` opens with `## Origin Without Product Spec`; AC-1..AC-7 each map 1:1 to a flow test. |
| VI. No Silent Divergence | N/A | N/A | No Product Spec (originated in engineering). |
| VII. Commit Messages (Conventional Commits, <=50 chars) | PASS | PASS | Target: `feat: accept gmail_api_enabled on email claim` (45 chars). |
| VIII. Changelog Maintenance (`WENI-CHANGELOG.md`) | PASS | PASS | `feat:` bullet planned under shipping version in `WENI-CHANGELOG.md`. |
| IX. Never Trust the Client (boundary validation, no interpolation) | PASS | PASS | `forms.ChoiceField` validates at the HTTP POST boundary before `clean_gmail_api_enabled` and `form_valid`. |
| X. Fail Gracefully & Predictably (timeouts, atomic writes) | PASS | PASS | No external call; invalid input returns HTTP 200 form error; `Channel.create` runs inside `ATOMIC_REQUESTS`. |
| XI. Bounded Retry Over REST | N/A | N/A | No outbound REST calls. |
| XII. Scalability & Peak Load (stateless, peak declared, bounded queries) | PASS | PASS | Stateless; peak declared in `spec.md`; zero extra queries or cache state. |
| XIII. Diagnosable Errors (Sentry opaque IDs, no PII) | PASS | PASS | No Sentry changes; flag is not PII. |
| XIV. Tests Exercise Flows (real entry point, success/failure/refusal) | PASS | PASS | All AC-1..AC-7 tests POST to `reverse("channels.types.email.claim")` via `TembaTest`, including viewer refusal (AC-7). |
| XV. Explicit Over Clever (named constants) | PASS | PASS | `GMAIL_API_ENABLED_TRUE = "true"` and `GMAIL_API_ENABLED_FALSE = "false"` named in `views.py`. |
| XVI. Contained Changes | PASS | PASS | Limited to `views.py`, `tests.py`, `WENI-CHANGELOG.md`, and one line in `specs/013-outlook-email-consent/contracts/outlook-email-channel.md`. Outlook code untouched. |
| XVII. Explicit, Scoped Authorization | PASS | PASS | Existing `OrgPermsMixin` (`channels.channel_claim`) on `ClaimViewMixin` enforced unchanged; org derived from `self.request.user.get_org()`. No DRF/FastAPI routes touched. |
| XVIII. Code Clarity & Language (English, no dead code) | PASS | PASS | English identifiers/docs; untranslated config key label `gmail_api_enabled` (D-5). |
| XIX. Proportional Design (simplest design, single source of truth) | PASS | PASS | One `ChoiceField` + one `clean_gmail_api_enabled` method; `form_valid` unchanged; no new abstractions. |
| XX. Verification Integrity (real DB/view/perms, no suppressions) | PASS | PASS | Real view, form, permissions, and DB; no mocks of subject/auth; no `# pragma: no cover` or `# noqa`. |
| XXI. Backward-Compatible Data Evolution | PASS | PASS | No schema change or migration; existing rows untouched; rollback leaves harmless key ignored by old code. |
| Backend Standards (channel layout, `code_check.py`, `locale/`) | PASS | PASS | Existing `temba/channels/types/email/` layout preserved; no new translated copy so no `locale/` edits needed. |

## Project Structure

### Documentation (this feature)

```text
specs/028-email-gmail-api-flag/
├── spec.md              # Engineering specification
├── plan.md              # This file (/speckit-plan output)
├── research.md          # Phase 0 research & decisions
├── data-model.md        # Phase 1 Channel.config data model & validation rules
├── quickstart.md        # Phase 1 runnable validation guide
├── contracts/
│   └── email-claim.md   # Phase 1 HTTP form & EM channel config contracts
├── checklists/
│   └── requirements.md  # Spec quality checklist
└── tasks.md             # Phase 2 output (/speckit-tasks - not created by /speckit-plan)
```

### Source Code (repository root)

```text
temba/
└── channels/
    └── types/
        └── email/
            ├── views.py           # Modify: add constants, ChoiceField, clean_gmail_api_enabled on ClaimView.Form
            ├── tests.py           # Modify: update test_claim + add AC-1, AC-2, AC-4, AC-6, AC-7 tests
            └── outlook.py         # Untouched (verified by existing Outlook tests)

WENI-CHANGELOG.md                  # Modify: add feat: bullet under shipping version
specs/013-outlook-email-consent/
└── contracts/
    └── outlook-email-channel.md   # Modify: update generic claim POST body line to include gmail_api_enabled
```

**Structure Decision**: Use the existing `temba/channels/types/email/` channel type package structure without introducing new modules, templates, or migrations.

## Complexity Tracking

No Constitution Check violations. No complexity justification required.
