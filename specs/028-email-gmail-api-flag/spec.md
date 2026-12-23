# Engineering Spec: `gmail_api_enabled` on the generic email claim

**Repository**: weni-ai/flows — backend

**Branch**: `main` (no feature branch is created by this spec; the `before_specify` git hook is not registered)

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "Add the optional configuration field `gmail_api_enabled` to the email channel claim form (`channels.types.email.claim`), accepting only the values `true` or `false`. The generic claim currently accepts `username`, `password`, `smtp_host`, `smtp_port`, `imap_host`, `imap_port`, `access_token`, and `refresh_token`, all optional. Only declared fields are saved to the channel configuration; any other submitted name is discarded without an error. When the field is not provided, the channel is saved with `false`. Any other value is rejected with a validation error and no channel is created. Existing channels are not changed. The Outlook connection flow is not affected. Out of scope: the logic that uses the flag when sending and receiving messages (Gmail API in email-proxy or Courier)."

**Cycle**: SDD Full is recommended, not SDD Lite. Principle IV lists channel configuration consumed by Courier as a public contract, and `.specify/memory/constitution.md` names that trigger for SDD Full. The developer chooses `/speckit-plan` or `/speckit-implement` in the completion step. The sections below are written so that either cycle can start from them.

## Origin Without Product Spec

- Product Spec: none
- Problem: The generic email claim (`channels.types.email.claim`, `ClaimView` in `temba/channels/types/email/views.py`) has no field that records whether an email channel should use the Gmail API. An administrator who wants that flag stored on a channel cannot set it through the claim, and a submitted `gmail_api_enabled` would be dropped without an error.
- Acceptance criteria:
  - AC-1: A claim POST with `gmail_api_enabled=true` creates one `EM` channel whose `config["gmail_api_enabled"]` is the boolean `True`.
  - AC-2: A claim POST with `gmail_api_enabled=false` creates one `EM` channel whose `config["gmail_api_enabled"]` is the boolean `False`.
  - AC-3: A claim POST without `gmail_api_enabled` creates one `EM` channel whose `config["gmail_api_enabled"]` is the boolean `False`.
  - AC-4: A claim POST with any value other than `true`, `false`, or their form-encoded JSON boolean forms `True` and `False` (for example `yes`, `1`, `on`, `TRUE`) returns the claim form again with a validation error on `gmail_api_enabled`, and creates no `EM` channel.
  - AC-5: The existing claim fields (`username`, `password`, `smtp_host`, `smtp_port`, `imap_host`, `imap_port`, `access_token`, `refresh_token`) are saved exactly as today, and the Outlook flow (`outlook_start`, `outlook_callback`) creates and updates channels with the same configuration keys as today, with no `gmail_api_enabled` key added.
  - AC-6: Claiming a channel does not change any existing channel. A pre-existing `EM` channel keeps its configuration byte-for-byte.
  - AC-7: A user without `channels.channel_claim` on the org who posts `gmail_api_enabled=true` to the claim is refused and no channel is created.
  - AC-8: `POST /api/v2/internals/channel/` with a JSON boolean `gmail_api_enabled` in `data` creates one `EM` channel that stores the same boolean.
  - AC-9: A claim rejected by form validation writes one warning with the org id, user id, correlation id, and names of the invalid fields. It never contains a submitted value or an error message.

## Scope in This Repository

**This repository delivers**:

- A new optional `gmail_api_enabled` field on `ClaimView.Form` in `temba/channels/types/email/views.py`, with boundary validation to `true` or `false`, and conversion to a boolean.
- The boolean is stored in `Channel.config` for channels created through the generic claim.
- Regression coverage in `temba/channels/types/email/tests.py`.
- A `feat:` bullet in `WENI-CHANGELOG.md` under the version that ships (the claim form is an admin-facing change).
- A one-line update to the claim body description in `specs/013-outlook-email-consent/contracts/outlook-email-channel.md`, which currently states that the generic claim body is unchanged.

**Belongs to another repository or a later change**:

- Using `gmail_api_enabled` to choose the Gmail API path when sending and receiving messages. That lives in email-proxy and Courier. Out of scope for this spec.

**Contract needed from Courier and email-proxy**: they MUST accept an `EM` channel config that contains an unknown boolean key, or they MUST be upgraded before this release. This is an assumption to verify before release (see Assumptions).

## Current State

- `temba/channels/types/email/views.py:20-30`: `ClaimView.Form` declares eight optional fields (`username`, `password`, `smtp_host`, `smtp_port`, `imap_host`, `imap_port`, `access_token`, `refresh_token`), all with `required=False`.
- `temba/channels/types/email/views.py:32-47`: `ClaimView.form_valid` builds `config` from `cleaned_data` with `{key: value for key, value in cleaned_data.items() if value is not None}`. Only declared fields are saved, which is why an undeclared name is silently discarded.
- `temba/channels/views.py:341-353`: `ClaimViewMixin` gives the permission `channels.channel_claim` through `OrgPermsMixin`, and passes `request` and `channel_type` into the form.
- `temba/utils/views.py:61-94`: `ComponentFormMixin.customize_form_field` replaces `Select` widgets with `SelectWidget`, and replaces `TextInput` widgets with `InputWidget`.
- `templates/channels/types/email/claim.haml`: the page extends `channels/channel_claim_form.html`, which renders the generic form. The Outlook form is a separate `<form>` that posts only `username` to `outlook_start`.
- `temba/channels/types/email/outlook.py:401-413` (`_channel_config`) writes the Outlook config and does not go through `ClaimView`. It is not changed by this spec.
- `temba/channels/types/email/tests.py:66-109` (`EmailTypeTest.test_claim`) posts the generic claim and asserts the exact saved config. That assertion is the test seam for AC-1 to AC-3.
- `temba/channels/types/email/tests.py:170-190` and `:600-620`: the Outlook tests assert exact Outlook config dicts. They must pass without edits (AC-5).
- Nearest analogous feature: the Outlook flow (spec 013) added config keys to the same `EM` channel type without changing the generic claim. No existing boolean claim field exists in this app.

## Technical Approach

**Components affected**: `ClaimView.Form` (validation at the server boundary) and `ClaimView.form_valid` (unchanged logic, it saves whatever the form cleans). No other module changes.

**Flow through this service**:

1. The admin POSTs the claim form. `OrgPermsMixin` checks `channels.channel_claim` on the request user's org (existing behavior).
2. Django form validation runs `gmail_api_enabled` as a `ChoiceField` subclass with choices `true` and `false`, `required=False`. Its `to_python` maps `True` and `False` to those choices before validation.
3. `clean_gmail_api_enabled` converts the cleaned string to a boolean: `"true"` becomes `True`, and `"false"` or an empty value becomes `False`.
4. `form_valid` saves `config` as today. A `False` value is kept because the existing filter removes only `None`.
5. Values outside `true` / `false` / `True` / `False` never reach `clean_gmail_api_enabled`. The form is invalid, `form_invalid` re-renders the page with status 200, and `Channel.create` is not called.

**Implementation shape**:

- Two named constants in `temba/channels/types/email/views.py`: `GMAIL_API_ENABLED_TRUE = "true"` and `GMAIL_API_ENABLED_FALSE = "false"`. The wire values carry domain meaning, so they are named (Principle XV).
- `GmailApiEnabledField(forms.ChoiceField)` maps `"True"` and `"False"` to the two constants in `to_python`, so the advertised choices stay `true` and `false`.
- `gmail_api_enabled = GmailApiEnabledField(choices=((GMAIL_API_ENABLED_TRUE, GMAIL_API_ENABLED_TRUE), (GMAIL_API_ENABLED_FALSE, GMAIL_API_ENABLED_FALSE)), initial=GMAIL_API_ENABLED_FALSE, required=False, label="gmail_api_enabled")`.
- `clean_gmail_api_enabled(self)` returns `self.cleaned_data["gmail_api_enabled"] == GMAIL_API_ENABLED_TRUE`.

**Alternatives rejected**:

- `forms.BooleanField`: Django treats any string other than `"false"` or `"0"` as `True`, so `yes` or `on` would be accepted. It fails AC-4.
- `forms.NullBooleanField`: maps unknown values to `None` without an error. That is silent discard, which the request forbids.
- A free `CharField` with a manual check in `form_valid`: moves validation out of the form boundary and duplicates it (Principles IX and XIX).
- Storing the string `"true"` or `"false"`: the request requires a boolean in the configuration.
- Adding `gmail_api_enabled` to the Outlook `_channel_config`: the request says the Outlook flow is not affected. Outlook channels will not carry the key. Consumers treat absence as `false` (see Contracts).
- Case-insensitive matching (`TRUE`, `tRuE`): only the two exact strings produced by form-encoding a JSON boolean are needed (see D-3).
- Adding `True` and `False` to `choices`: the select and the internal form description would then show four options.

## Contracts

**Changed public interface 1: generic email claim POST body** (`channels.types.email.claim`, POST).

- Adds one optional field, `gmail_api_enabled`, with values `true` or `false`. Blank or absent means `false`. `True` and `False` are accepted as form-encoded JSON booleans. Any other value is a form error.
- SemVer impact: MINOR (additive).
- Backward compatible: yes. Requests that do not send the field behave as before, except that the channel now stores `false`.

**Changed public interface 2: `EM` channel configuration consumed by Courier and email-proxy.**

- New key `gmail_api_enabled`, boolean, written only for channels created through the generic claim after this release.
- Absent on existing channels and on all Outlook channels. Consumers MUST treat absence as `false`.
- SemVer impact: MINOR (additive config key).
- Backward compatible only if Courier and email-proxy ignore unknown config keys. This is the assumption in the Assumptions section. If either service rejects unknown keys, the release train MUST upgrade that service first, and the Rollout section records the required versions.

**Not changed**: Outlook start and callback URLs and payloads, the Courier HTTP contract for `em/<uuid>/receive`, and any DRF or FastAPI endpoint.

## Data Model and Migrations

No schema change and no migration. The value is stored in the existing `Channel.config` JSON column.

Rollout compatibility: the previously deployed version never reads `gmail_api_enabled` and never writes it. A rollback leaves the key in configurations created by this release, and the old code ignores it. Nothing is backfilled, so existing channels keep their configuration (AC-6).

## Non-Functional Requirements

**Peak load (Principle XII)**: this is an admin-driven form submission on the existing claim endpoint. The change adds no query, no request, no loop, and no external call. It adds one boolean to the configuration dict of the single `Channel.create` the request already performs. The peak is the current claim endpoint's peak, unchanged. The number of concurrent claims is bounded by the admins who submit the claim form.

**Observability (Principle III, XIII)**:

- A rejected claim writes one `WARNING` from `ClaimView.form_invalid` (amended 2026-12-23): `email claim rejected org_id=… user_id=… correlation_id=… fields=…`. It applies to every field of the generic email claim.
- The request body is never logged: it carries `password`, `access_token`, `refresh_token`, and an email address (Principles II and III). Error messages are not logged either, because `ChoiceField` errors echo the submitted value.
- No Sentry event is sent. A rejected value is expected control flow.
- The flag is not personal data and is not a Sentry tag.
- `correlation_id` comes from `X-Request-ID` or `X-Correlation-ID`, through the existing `outlook.correlation_identifier`. It is `None` for claims made through the internal channel API, because `weni-rp-apps` builds a new request without those headers.

**Failure handling (Principle X, XI)**:

- Invalid input returns the form with a validation error. It does not raise.
- A database failure during `Channel.create` follows the existing behavior. Claim is an HTTP request, so `ATOMIC_REQUESTS` covers it.
- No external dependency is called, so no timeout or retry applies. The change adds no retry and no side effect before commit.

**Trust boundary and authorization (Principles IX, XVII)**:

- Trust boundary: the POST body from the admin's browser. Validation happens at the `ChoiceField` boundary, before any use.
- Authorization: the existing `OrgPermsMixin` check for `channels.channel_claim` on the request user's org. The org is taken from the authenticated request, not from input.
- No new endpoint, verb, or permission. Principle XVII's DRF rules do not change because `ClaimView` is a `SmartFormView`, not a DRF view.

## Test Strategy

All tests go through the real entry point (`self.client.post(reverse("channels.types.email.claim"), ...)`) with `TembaTest` (Principle XIV). They live in `temba/channels/types/email/tests.py`, class `EmailTypeTest`.

| Criterion | Test | Before the change | After the change |
|-----------|------|-------------------|------------------|
| AC-1 | `test_claim_gmail_api_enabled_true` (new) | fails: no key saved | passes |
| AC-2 | `test_claim_gmail_api_enabled_false` (new) | fails: no key saved | passes |
| AC-3 | `test_claim` (existing, expected config gains `"gmail_api_enabled": False`) | fails: the expected dict has the new key | passes |
| AC-4 | `test_claim_rejects_other_gmail_api_enabled_values` (new): values `yes`, `1`, `0`, `on`, `TRUE`, `FALSE` | fails: accepted and dropped | passes: status 200, form error on the field, no `EM` channel |
| AC-5 | `test_claim` (existing fields), plus the existing Outlook tests `test_outlook_consent_creates_channel_for_work_and_outlook_com`, `test_outlook_personal_account_reads_mailbox_from_id_token`, `test_outlook_replaces_tokens_when_reconnect_is_needed`, which assert exact Outlook config | pass | pass without edits |
| AC-6 | `test_claim_does_not_change_existing_channels` (new): creates an `EM` channel with the current config, claims another channel, reloads the first, and asserts its config is equal to the original | passes | passes |
| AC-7 | `test_claim_refused_without_channel_claim` (new): `self.user` (viewer) posts `gmail_api_enabled=true`; assert `assertLoginRedirect` and no `EM` channel created | passes | passes |
| AC-8 | `test_internal_api_claim_accepts_json_boolean` and `test_claim_accepts_json_booleans_for_gmail_api_enabled` (new) | fail: `True` and `False` rejected | pass |
| AC-9 | `test_claim_rejection_logs_field_names_only` and `test_internal_api_claim_rejection_is_logged` (new) | fail: nothing logged | pass |

The only change to an existing assertion is adding `"gmail_api_enabled": False` to the expected config in `EmailTypeTest.test_claim`, which AC-3 requires. No other existing assertion changes. No test is skipped, and no `# pragma: no cover` is added.

**Commands**:

```sh
poetry run coverage run manage.py test temba.channels.types.email --keepdb --noinput
poetry run coverage run manage.py test temba.channels --keepdb --noinput   # the channels CI group
./code_check.py
```

## Rollout and Rollback

- Rollout: normal deployment. No feature flag is needed. The field is optional and additive, and existing admins are unaffected until they use it.
- Required versions: none, provided Courier and email-proxy ignore unknown config keys (to verify before release). If they do not, deploy them first.
- Changelog: a `feat:` bullet under the version that ships in `WENI-CHANGELOG.md`. The current top entry is `3.116.0`. Whether it is released decides between extending it and adding a new heading, and that is decided at release time.
- Rollback: revert the commit. Configurations created while the change was live keep the key, and the previous code ignores it. Nothing else is migrated.

## Constitution Alignment

| Principle | How this change complies |
|-----------|--------------------------|
| I. Version Control and Review | One PR, far below 2,000 changed lines. Green `.github/workflows/ci.yml` and a review are required. |
| II. Security and Secrets | No secret, no dependency. The flag is not a credential. |
| III. Observability | One warning per rejected claim, with opaque identifiers and field names only. No swallowed exception. |
| IV. Versioned Contracts | Two MINOR changes (claim body, `EM` config key), both additive and documented in Contracts. Compatibility with Courier and email-proxy is an assumption to verify. |
| V. Specification Traceability | Opens with `## Origin Without Product Spec`. Each acceptance criterion maps to a test. |
| VI. No Silent Divergence | Not applicable: there is no Product Spec. |
| VII. Commit Messages | Suggested commit: `feat: accept gmail_api_enabled on email claim` (45 characters). |
| VIII. Changelog Maintenance | User-facing (admin claim form), so a `feat:` bullet in `WENI-CHANGELOG.md` is required (Rollout). |
| IX. Never Trust the Client | The `ChoiceField` validates at the boundary. The value is never interpolated anywhere. |
| X. Fail Gracefully | No external call. Invalid input returns a form error. Channel creation stays in the request transaction. |
| XI. Bounded Retry | Not applicable: no propagation to another service. |
| XII. Scalability and Peak Load | Peak declared in Non-Functional Requirements. No new query or state. |
| XIII. Diagnosable Errors | No Sentry event is added or changed. The flag is not personal data. |
| XIV. Tests Exercise Flows | Success, validation-failure, and refusal paths are covered through the claim POST, with the viewer refusal case included (AC-7). |
| XV. Explicit Over Clever | The wire values are named constants. The conversion is an explicit `clean_` method. |
| XVI. Contained Changes | Changes are limited to `views.py`, `tests.py`, the changelog, and the spec 013 contract line. Outlook code is not touched. |
| XVII. Explicit, Scoped Authorization | No new endpoint or permission. The existing org-scoped `channels.channel_claim` check applies unchanged. |
| XVIII. Code Clarity and Language | Code, comments, and this spec are in English. The field label is the technical identifier and is not translated (see Implementation Decisions). |
| XIX. Proportional Design | One form field and one conversion method. No new abstraction, no new flag, no config indirection. |
| XX. Verification Integrity | Tests run the real view with the real form and the real database. Nothing mocks the permission, the validation, or the save. |
| XXI. Backward-Compatible Data Evolution | No schema change and no migration. Old code ignores the new key. |

Backend standards: the field adds no locale string (see Implementation Decisions), so no `locale/` change is needed.

## Implementation Decisions

- **D-1: `ChoiceField`, not `BooleanField` or `NullBooleanField`**: rejects every value outside the two allowed ones with a form error (AC-4). This is the rejection rule of the request.
- **D-2: blank means `false`**: a blank or absent value is treated as "not provided" and saved as `False` (AC-3). A blank value is what a client sends when it omits the select, so it is not a validation error.
- **D-3: exact match, plus JSON booleans** (amended 2026-12-23): `POST /api/v2/internals/channel/` (`weni-rp-apps`) form-encodes its JSON `data` into this form, so `true` arrives as `True`. The original lowercase-only rule rejected it with a 400. `True` and `False` are now accepted; `TRUE`, `1`, and other values are still rejected.
- **D-4: the form's `initial` is `false`**: the browser select shows `false` by default, so a user who does not touch it stores the explicit value `false`.
- **D-5: the label is the identifier, not a translated string**: `label="gmail_api_enabled"` is a configuration key, not product copy. Wrapping it in `_()` would introduce new `locale/` entries for four languages (Backend Standards) for no user benefit. Flagged for the developer to confirm.
- **D-6: conversion lives in the form, not in `form_valid`**: the existing `value is not None` filter then keeps `False`, so `form_valid` does not change.
- **D-7: Outlook is not touched**: `_channel_config` does not get the key. The request requires the Outlook flow to be unaffected. Absence means `false`.
- **D-8: log rejected claims by field name** (added 2026-12-23): the internal channel API returns a 400 whose reason did not appear in the Flows logs. Field names are enough to locate the problem without exposing credentials or personal data.

## Assumptions

- Courier and email-proxy ignore unknown keys in `EM` channel configuration. Not verified in this repository, because the consumers live in other repositories. This must be verified before release.
- Admin accounts with `channels.channel_claim` are the only users of the claim form. Correction, 2026-12-23: the internal channel API in `weni-rp-apps` also submits this form (AC-8).
- The Gmail API path itself, and the decision of whether an existing channel should switch to it, are later changes. Nothing in this spec migrates existing channels.
