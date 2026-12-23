# Tasks: `gmail_api_enabled` on the generic email claim

**Input**: Design documents from `/specs/028-email-gmail-api-flag/`
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/email-claim.md`, `quickstart.md`

**Tests**: Required by `spec.md` (Test Strategy, AC-1 through AC-7) and Constitution Principle XIV (Tests Exercise Flows). All tests exercise the real `channels.types.email.claim` POST endpoint via `TembaTest`.

**Organization**: Tasks are grouped by user story mapped from the acceptance criteria in `spec.md` so each increment is independently testable.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (`[US1]`, `[US2]`)
- Exact file paths are included in every task description

## Path Conventions

- Backend Django app code and tests live under `temba/channels/types/email/`
- Changelog lives at repository root in `WENI-CHANGELOG.md`
- Cross-referenced contract doc lives in `specs/013-outlook-email-consent/contracts/outlook-email-channel.md`

---

## Phase 1: Setup (Baseline Verification)

**Purpose**: Confirm the existing email channel test suite passes before making changes.

- [X] T001 Verify baseline email channel tests pass by running `poetry run coverage run manage.py test temba.channels.types.email --keepdb --noinput` against `temba/channels/types/email/tests.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before any user story can be implemented.

*No foundational tasks required*: `Channel.config` JSON storage, `ClaimView` / `ClaimViewMixin` (`OrgPermsMixin` with `channels.channel_claim`), `ComponentFormMixin`, and `templates/channels/types/email/claim.haml` already exist, and no database migration is needed.

**Checkpoint**: Foundation ready — User Story 1 can begin immediately after T001.

---

## Phase 3: User Story 1 - Accept and persist `gmail_api_enabled` on generic email claim (Priority: P1) 🎯 MVP

**Goal**: Allow admins submitting `channels.types.email.claim` to optionally pass `gmail_api_enabled` (`true` or `false`), persist it as a boolean in `Channel.config["gmail_api_enabled"]` (defaulting to `False` when omitted/blank), and reject any other value with a form validation error and no channel created (AC-1, AC-2, AC-3, AC-4).

**Independent Test**: Run `poetry run coverage run manage.py test temba.channels.types.email.tests.EmailTypeTest --keepdb --noinput` and verify `test_claim`, `test_claim_gmail_api_enabled_true`, `test_claim_gmail_api_enabled_false`, and `test_claim_rejects_other_gmail_api_enabled_values` all pass.

### Implementation for User Story 1

- [X] T002 [US1] Add named wire-value constants `GMAIL_API_ENABLED_TRUE = "true"` and `GMAIL_API_ENABLED_FALSE = "false"` in `temba/channels/types/email/views.py`
- [X] T003 [US1] Add optional `gmail_api_enabled` `forms.ChoiceField` (`choices=((GMAIL_API_ENABLED_TRUE, GMAIL_API_ENABLED_TRUE), (GMAIL_API_ENABLED_FALSE, GMAIL_API_ENABLED_FALSE))`, `initial=GMAIL_API_ENABLED_FALSE`, `required=False`, `label="gmail_api_enabled"`) and `clean_gmail_api_enabled(self)` returning `self.cleaned_data["gmail_api_enabled"] == GMAIL_API_ENABLED_TRUE` on `ClaimView.Form` in `temba/channels/types/email/views.py` (leave `ClaimView.form_valid` unchanged)

### Tests for User Story 1

- [X] T004 [US1] Update expected config dict in `EmailTypeTest.test_claim` to include `"gmail_api_enabled": False` while keeping all 8 existing fields intact (AC-3, AC-5) in `temba/channels/types/email/tests.py`
- [X] T005 [US1] Add `test_claim_gmail_api_enabled_true` (AC-1) and `test_claim_gmail_api_enabled_false` (AC-2) to `EmailTypeTest` in `temba/channels/types/email/tests.py`
- [X] T006 [US1] Add `test_claim_rejects_other_gmail_api_enabled_values` testing `yes`, `1`, `True`, `on`, and `TRUE` (asserting HTTP 200, form error on `gmail_api_enabled`, and no `EM` channel created) (AC-4) to `EmailTypeTest` in `temba/channels/types/email/tests.py`

**Checkpoint**: User Story 1 is fully implemented and independently testable via `EmailTypeTest`.

---

## Phase 4: User Story 2 - Preserve isolation for existing channels, Outlook flow, and org permissions (Priority: P2)

**Goal**: Prove that claiming a channel with `gmail_api_enabled` does not alter any pre-existing `EM` channel, leaves the Outlook consent flow (`outlook.py`) untouched without `gmail_api_enabled`, and enforces `channels.channel_claim` org permission refusal for unauthorized users (AC-5, AC-6, AC-7).

**Independent Test**: Run `poetry run coverage run manage.py test temba.channels.types.email --keepdb --noinput` and verify `test_claim_does_not_change_existing_channels`, `test_claim_refused_without_channel_claim`, and all existing Outlook tests pass without modification.

### Tests for User Story 2

- [X] T007 [US2] Add `test_claim_does_not_change_existing_channels` creating a pre-existing `EM` channel, claiming a new channel, reloading the pre-existing channel, and asserting its `config` is unchanged byte-for-byte (AC-6) in `temba/channels/types/email/tests.py`
- [X] T008 [US2] Add `test_claim_refused_without_channel_claim` posting `gmail_api_enabled=true` as viewer `self.user` and asserting `assertLoginRedirect` and no `EM` channel created (AC-7) in `temba/channels/types/email/tests.py`
- [X] T009 [US2] Run `poetry run coverage run manage.py test temba.channels.types.email --keepdb --noinput` to confirm existing Outlook tests (`test_outlook_consent_creates_channel_for_work_and_outlook_com`, `test_outlook_personal_account_reads_mailbox_from_id_token`, `test_outlook_replaces_tokens_when_reconnect_is_needed`) and all new tests in `temba/channels/types/email/tests.py` pass (AC-5, AC-6, AC-7)

**Checkpoint**: User Stories 1 and 2 are both complete and verified.

---

## Phase 5: Polish & Cross-Cutting Concerns

**Purpose**: Changelog maintenance, contract cross-reference sync, and full CI-equivalent verification.

- [X] T010 [P] Add a `feat:` bullet describing optional `gmail_api_enabled` on the generic email claim under the shipping version in `WENI-CHANGELOG.md`
- [X] T011 [P] Update the generic email claim POST body description to include `gmail_api_enabled` in `specs/013-outlook-email-consent/contracts/outlook-email-channel.md`
- [X] T012 Run the full `channels` CI test group (`poetry run coverage run manage.py test temba.channels --keepdb --noinput`) and static/migration checks (`./code_check.py`) per `specs/028-email-gmail-api-flag/quickstart.md`
- [X] T013 Accept form-encoded JSON booleans (`True`, `False`) from `POST /api/v2/internals/channel/` in `temba/channels/types/email/views.py`, with regression tests in `temba/channels/types/email/tests.py` (AC-4, AC-8). Supersedes the `True` rejection in T006
- [X] T014 Log rejected claims with opaque ids and invalid field names only in `ClaimView.form_invalid` in `temba/channels/types/email/views.py`, with tests in `temba/channels/types/email/tests.py` (AC-9)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately.
- **Phase 2 (Foundational)**: No tasks required.
- **Phase 3 (User Story 1 — P1)**: Starts after T001. T002 → T003 (same file `views.py`), then T004 → T005 → T006 (same file `tests.py`).
- **Phase 4 (User Story 2 — P2)**: Starts after Phase 3 (appends tests to `temba/channels/types/email/tests.py`). T007 → T008 → T009.
- **Phase 5 (Polish)**: Starts after Phase 4. T010 and T011 can run in parallel (different files), followed by final verification T012.

### Parallel Opportunities

- **Phase 5**: `T010` (`WENI-CHANGELOG.md`) and `T011` (`specs/013-outlook-email-consent/contracts/outlook-email-channel.md`) touch independent files and can be executed in parallel.

```bash
# Parallel Polish tasks:
Task: "T010 Add feat: bullet under shipping version in WENI-CHANGELOG.md"
Task: "T011 Update generic email claim POST body description in specs/013-outlook-email-consent/contracts/outlook-email-channel.md"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: T001 (baseline green check).
2. Complete Phase 3: T002–T006 (field + validation + AC-1..AC-4 flow tests).
3. **STOP and VALIDATE**: Run `poetry run coverage run manage.py test temba.channels.types.email --keepdb --noinput`.

### Full Delivery

1. Complete Phase 4: T007–T009 (isolation, Outlook regression, and permission refusal tests AC-5..AC-7).
2. Complete Phase 5: T010–T012 (changelog, spec 013 contract update, full `temba.channels` suite + `./code_check.py`).
3. Confirm release gate from `specs/028-email-gmail-api-flag/quickstart.md` (Courier and email-proxy ignore unknown boolean keys in `EM` channel `config`).

---

## Notes

- Keep changes strictly contained to `temba/channels/types/email/views.py`, `temba/channels/types/email/tests.py`, `WENI-CHANGELOG.md`, and `specs/013-outlook-email-consent/contracts/outlook-email-channel.md` (Constitution Principle XVI).
- Do not add `# pragma: no cover`, `# noqa`, or skipped tests (Constitution Principle XX).
- Suggested atomic commit message: `feat: accept gmail_api_enabled on email claim` (45 chars, Constitution Principle VII).
