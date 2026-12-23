# Research: `gmail_api_enabled` on the generic email claim

**Feature**: `028-email-gmail-api-flag` | **Date**: 2026-12-18

All technical unknowns from the specification are resolved below based on direct inspection of `temba/channels/types/email/views.py`, `temba/channels/views.py`, `temba/utils/views.py`, `temba/channels/types/email/outlook.py`, and `temba/channels/types/email/tests.py`.

## R-1: Form field type and boundary validation

> Amended 2026-12-23: `"True"` and `"False"` are also accepted, because the internal channel API form-encodes JSON booleans. See D-3 in `spec.md`.

- **Decision**: Declare `gmail_api_enabled` on `ClaimView.Form` in `temba/channels/types/email/views.py` as `forms.ChoiceField` with explicit named constants `GMAIL_API_ENABLED_TRUE = "true"` and `GMAIL_API_ENABLED_FALSE = "false"`, `choices=((GMAIL_API_ENABLED_TRUE, GMAIL_API_ENABLED_TRUE), (GMAIL_API_ENABLED_FALSE, GMAIL_API_ENABLED_FALSE))`, `initial=GMAIL_API_ENABLED_FALSE`, `required=False`, `label="gmail_api_enabled"`.
- **Rationale**:
  - `ChoiceField` validates at the Django form boundary before `clean_gmail_api_enabled` or `form_valid` runs (Principle IX).
  - With `required=False`, an omitted or empty (`""`) POST value passes `ChoiceField.validate` and reaches `clean_gmail_api_enabled`, where it converts to `False` (AC-3).
  - Any non-empty value other than exact lowercase `"true"` or `"false"` (such as `"yes"`, `"1"`, `"True"`, `"TRUE"`, `"on"`) fails `ChoiceField.valid_value` and produces a field-level validation error, causing `SmartFormView.form_invalid` to re-render the form with HTTP 200 and without calling `Channel.create` (AC-4).
  - Naming `"true"` and `"false"` as module constants satisfies Principle XV (wire values with domain meaning).
- **Alternatives considered**:
  - `forms.BooleanField`: Django's `CheckboxInput.value_from_datadict` / `BooleanField.to_python` coerces arbitrary truthy strings like `"yes"` and `"on"` to `True`, violating AC-4.
  - `forms.NullBooleanField`: Coerces unknown strings to `None` silently instead of raising a validation error, violating AC-4.
  - `forms.CharField` with manual validation in `form_valid`: Splits validation away from the form boundary and duplicates Django's built-in choice validation (Principles IX and XIX).
  - Case-insensitive matching (`value.lower()`): Loosens the contract beyond the specification's explicit requirement ("only the values `true` or `false`").

## R-2: Boolean conversion and persistence in `Channel.config`

- **Decision**: Implement `clean_gmail_api_enabled(self)` on `ClaimView.Form` returning `self.cleaned_data["gmail_api_enabled"] == GMAIL_API_ENABLED_TRUE`, leaving `ClaimView.form_valid` unchanged.
- **Rationale**:
  - `ClaimView.form_valid` builds `config = {key: value for key, value in cleaned_data.items() if value is not None}`.
  - Because `False is not None` is `True`, returning a Python `bool` (`True` or `False`) from `clean_gmail_api_enabled` stores `config["gmail_api_enabled"]` as a JSON boolean on every generic claim (AC-1, AC-2, AC-3) with zero changes to `form_valid` (Principle XVI, Principle XIX).
  - Undeclared POST fields are not in `form.cleaned_data` and continue to be silently ignored without error.
- **Alternatives considered**:
  - Converting `"true"` / `"false"` inside `form_valid`: Leaves string values in `form.cleaned_data` and scatters boundary parsing out of the form.
  - Storing string `"true"` / `"false"` in `Channel.config`: Violates AC-1 through AC-3, which require boolean `True` / `False`.

## R-3: Widget compatibility with `ComponentFormMixin`

- **Decision**: Rely on the existing `ComponentFormMixin.customize_form_field` in `temba/utils/views.py`.
- **Rationale**:
  - `ClaimViewMixin` inherits `ComponentFormMixin`.
  - `customize_form_field` inspects `isinstance(field.widget, (forms.widgets.Select,))` and replaces `ChoiceField`'s default `Select` widget with `SelectWidget(attrs)` while copying `field.choices`.
  - Setting `initial=GMAIL_API_ENABLED_FALSE` makes the rendered select default to `false` in the admin UI without adding template or JS changes.
- **Alternatives considered**:
  - Custom widget or template override in `templates/channels/types/email/claim.haml`: Unnecessary; the template extends `channels/channel_claim_form.html` and already renders all fields on `ClaimView.Form`.

## R-4: Field label and i18n (`locale/`)

- **Decision**: Use `label="gmail_api_enabled"` (untranslated technical identifier), not `_("gmail_api_enabled")`.
- **Rationale**:
  - Matches `spec.md` Implementation Decision D-5: `gmail_api_enabled` is an admin configuration key name (consistent with `smtp_host`, `imap_port`, `access_token`, etc.), not user-facing prose.
  - Avoids adding four new `locale/` entries (EN, ES, PT, RO) and `.mo` rebuilds for a literal config key name.
  - Note: Existing fields in `ClaimView.Form` wrap their identifier strings in `_("username")`, etc., which is pre-existing; per Principle XVI, existing fields are not touched.
- **Alternatives considered**:
  - Wrapping `label=_("gmail_api_enabled")`: Would require updating `locale/` catalogs for EN, ES, PT, and RO for an untranslatable config key.

## R-5: Isolation from Outlook flow and existing channels

- **Decision**: Do not touch `temba/channels/types/email/outlook.py`, `OutlookStart`, `OutlookCallback`, or any existing `Channel` rows.
- **Rationale**:
  - Outlook channel creation and update use `_channel_config` in `outlook.py` and never go through `ClaimView.Form`.
  - Existing `EmailTypeTest` Outlook tests assert exact config keys and will remain untouched and green (AC-5).
  - No data migration or backfill is performed, so pre-existing `EM` channels retain their exact `config` JSON (AC-6).
- **Alternatives considered**:
  - Adding `"gmail_api_enabled": False` to Outlook `_channel_config`: Explicitly prohibited by the specification (AC-5, D-7).

## R-6: Cross-service compatibility (Courier and email-proxy)

- **Decision**: Treat `gmail_api_enabled` as an additive MINOR contract change on `Channel.config` for `EM` channels; consumers must ignore unknown keys and treat absence of `gmail_api_enabled` as `false`.
- **Rationale**:
  - Courier and email-proxy live in separate repositories and cannot be verified directly from this workspace.
  - Documented as an explicit release-gate assumption in `spec.md` and `contracts/email-claim.md`: verify before release that both services tolerate the extra boolean key in `EM` channel config; if either rejects unknown keys, upgrade that service before deploying this change.
- **Alternatives considered**:
  - Blocking implementation until cross-repo PRs are merged: Unnecessary because this repository's change is self-contained and additive; release coordination handles deployment ordering.
