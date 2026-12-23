# Data Model: `gmail_api_enabled` on the generic email claim

**Feature**: `028-email-gmail-api-flag` | **Date**: 2026-12-18

## Schema & Migration Impact

- **Database migrations**: None.
- **Model changes**: None (`temba.channels.models.Channel` is unchanged).
- **Storage**: The new key is persisted inside the existing `Channel.config` JSON field for `EM` channels created through `ClaimView`.

## Entity: `Channel` (`channel_type="EM"`) — `config` JSON payload

### Generic Email Claim (`channels.types.email.claim`)

| Key | Type | Required on POST | Default when omitted/blank | Notes |
|-----|------|------------------|----------------------------|-------|
| `username` | `str` | No | `""` | Existing field; also used for `Channel.name` and `Channel.address` |
| `password` | `str` | No | `""` | Existing field |
| `smtp_host` | `str` | No | `""` | Existing field |
| `smtp_port` | `int` | No | omitted (`None` filtered out) | Existing field |
| `imap_host` | `str` | No | `""` | Existing field |
| `imap_port` | `int` | No | omitted (`None` filtered out) | Existing field |
| `access_token` | `str` | No | `""` | Existing field |
| `refresh_token` | `str` | No | `""` | Existing field |
| `gmail_api_enabled` | `bool` | No | `False` | **New**. Accepts only wire strings `"true"`, `"false"`, and form-encoded JSON booleans `"True"`, `"False"` (or blank/omitted → `False`). Stored as JSON boolean `true` or `false`. |
| `loc` | `str` | N/A (system) | `""` | Existing system-added key |
| `callback_domain` | `str` | N/A (system) | `settings.HOSTNAME` | Existing system-added key (`Channel.CONFIG_CALLBACK_DOMAIN`) |

### Validation Rules (`ClaimView.Form`)

- Allowed POST values for `gmail_api_enabled`:
  - `"true"` or `"True"` → stored as boolean `True`
  - `"false"` or `"False"` → stored as boolean `False`
  - omitted or `""` → stored as boolean `False`
- Rejected POST values:
  - Any other string (e.g., `"yes"`, `"1"`, `"0"`, `"TRUE"`, `"on"`, `"false "`) → form validation error on `gmail_api_enabled`; `Channel.create` is not called.
- Undeclared POST keys:
  - Ignored silently without error (existing Django form behavior).

### Unchanged Variants

- **Pre-existing `EM` channels**: Not modified or backfilled. Their `config` does not contain `gmail_api_enabled`.
- **Outlook `EM` channels** (`outlook_start` / `outlook_callback`): Created and updated via `temba/channels/types/email/outlook.py:_channel_config`. Their `config` does not contain `gmail_api_enabled`.
- **Consumer default rule**: Downstream consumers (Courier, email-proxy) MUST treat absence of `gmail_api_enabled` as `false`.

## State Transitions & Rollback Compatibility

- **Rollout**: Forward-compatible; old `EM` rows remain valid without the key.
- **Rollback**: Reverting this change leaves `gmail_api_enabled` in `Channel.config` for channels created while deployed; previous Flows code never reads the key and ignores it safely.
