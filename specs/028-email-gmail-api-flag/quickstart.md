# Quickstart Validation Guide: `gmail_api_enabled` on the generic email claim

**Feature**: `028-email-gmail-api-flag` | **Date**: 2026-12-18

## Prerequisites

- Poetry environment installed and database/Redis services running (standard local Flows test setup).
- On branch `028-email-gmail-api-flag`.
- Implementation complete per [plan.md](plan.md), [data-model.md](data-model.md), and [contracts/email-claim.md](contracts/email-claim.md).

## Validation Commands

### 1. Run email channel type tests (fast feedback)

```sh
poetry run coverage run manage.py test temba.channels.types.email --keepdb --noinput
```

**Expected outcome**: All tests in `EmailTypeTest` (and any other test classes in `temba.channels.types.email`) pass with 0 failures and 0 errors, including:
- `test_claim` (AC-3, AC-5): omitted `gmail_api_enabled` stores `False`; all 8 existing fields saved unchanged.
- `test_claim_gmail_api_enabled_true` (AC-1): `gmail_api_enabled=true` stores `True`.
- `test_claim_gmail_api_enabled_false` (AC-2): `gmail_api_enabled=false` stores `False`.
- `test_claim_rejects_other_gmail_api_enabled_values` (AC-4): `yes`, `1`, `0`, `on`, `TRUE`, `FALSE` return HTTP 200 with a form error on `gmail_api_enabled` and create no `EM` channel.
- `test_internal_api_claim_accepts_json_boolean` and `test_claim_accepts_json_booleans_for_gmail_api_enabled` (AC-8): JSON booleans are accepted and stored as booleans.
- `test_claim_rejection_logs_field_names_only` and `test_internal_api_claim_rejection_is_logged` (AC-9): a rejected claim logs field names and opaque ids, never values.
- Existing Outlook tests (AC-5): pass without modification and without `gmail_api_enabled` in Outlook channel config.
- `test_claim_does_not_change_existing_channels` (AC-6): pre-existing `EM` channel keeps its config byte-for-byte after a new claim.
- `test_claim_refused_without_channel_claim` (AC-7): viewer without `channels.channel_claim` posting `gmail_api_enabled=true` receives a login redirect and creates no `EM` channel.

### 2. Run the full `channels` CI test group

```sh
poetry run coverage run manage.py test temba.channels --keepdb --noinput
```

**Expected outcome**: All `temba.channels` tests pass with 0 failures.

### 3. Run repository lint, formatting, and migration checks

```sh
./code_check.py
```

**Expected outcome**: Exits 0 — Black (`--line-length=119`), flake8, isort, and Django missing-migrations check all pass cleanly.

### 4. Manual verification checklist before PR

- [ ] `WENI-CHANGELOG.md` contains a `feat:` bullet under the shipping version.
- [ ] `specs/013-outlook-email-consent/contracts/outlook-email-channel.md` reflects `gmail_api_enabled` in the generic claim POST body description.
- [ ] Diff is strictly limited to `temba/channels/types/email/views.py`, `temba/channels/types/email/tests.py`, `WENI-CHANGELOG.md`, and `specs/013-outlook-email-consent/contracts/outlook-email-channel.md` (plus `specs/028-email-gmail-api-flag/` docs).
- [ ] Release gate: Confirm with Courier and email-proxy maintainers that both services ignore unknown boolean keys in `EM` channel `config`.
