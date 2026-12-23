# Contract: Generic Email Claim (`gmail_api_enabled`)

**Feature**: `028-email-gmail-api-flag` | **Date**: 2026-12-18 | **SemVer Impact**: MINOR (additive)

## 1. Admin HTTP Form Contract (`channels.types.email.claim`)

- **Route name**: `channels.types.email.claim`
- **Methods**: `GET` (render form), `POST` (create `EM` channel)
- **Authorization**: Authenticated user with `channels.channel_claim` permission on the active org (`OrgPermsMixin` via `ClaimViewMixin`). Unauthorized or unauthenticated callers are redirected to login and no channel is created.

### POST Form Body

All fields are optional. Undeclared form keys are discarded silently without error.

| Field | Wire Type | Allowed Values | Stored in `Channel.config` |
|-------|-----------|----------------|----------------------------|
| `username` | string | any | string (existing) |
| `password` | string | any | string (existing) |
| `smtp_host` | string | any | string (existing) |
| `smtp_port` | integer | valid int or blank | int if provided (existing) |
| `imap_host` | string | any | string (existing) |
| `imap_port` | integer | valid int or blank | int if provided (existing) |
| `access_token` | string | any | string (existing) |
| `refresh_token` | string | any | string (existing) |
| `gmail_api_enabled` | string (`ChoiceField`) | `"true"`, `"false"`, `"True"`, `"False"`, or omitted/blank (`""`) | boolean `True` if `"true"` or `"True"`, else `False` |

`POST /api/v2/internals/channel/` (`weni-rp-apps`) submits its JSON `data` through this form. A JSON `true` or `false` arrives as `"True"` or `"False"`. That endpoint returns a form error as HTTP `400` with `{"errors": {...}}`.

### Responses

- **Valid POST**: Creates one `EM` `Channel` in the caller's org and redirects to the channel read/success URL (existing `SmartFormView` behavior).
- **Invalid `gmail_api_enabled` value** (anything other than exact `"true"`, `"false"`, `"True"`, `"False"`, or blank/omitted — e.g. `"yes"`, `"1"`, `"TRUE"`, `"on"`):
  - Returns HTTP `200` re-rendering the claim form with a validation error on `gmail_api_enabled`.
  - Creates no `Channel`.
- **Unauthorized POST** (user without `channels.channel_claim` on the org):
  - Redirects to login (`assertLoginRedirect`).
  - Creates no `Channel`.

## 2. `EM` Channel Configuration Contract (Flows → Courier & email-proxy)

- **Key**: `config["gmail_api_enabled"]`
- **Type**: JSON boolean (`true` / `false`)
- **Presence**:
  - Present on `EM` channels created via `channels.types.email.claim` after this release.
  - Absent on `EM` channels created before this release and on all Outlook `EM` channels (`outlook_start` / `outlook_callback`).
- **Consumer requirements**:
  - Consumers (Courier and email-proxy) MUST ignore unknown keys in `EM` channel configuration (verify before release; if either service rejects unknown keys, deploy the updated consumer first).
  - Consumers MUST treat an absent `gmail_api_enabled` key as `false`.

## 3. Unchanged Interfaces & Cross-Reference Update

- **Unchanged**:
  - `channels.types.email.outlook_start` and `channels.types.email.outlook_callback` URLs, request payloads, and Outlook `Channel.config` keys.
  - Courier inbound webhook `POST /c/em/{uuid}/receive`.
  - All DRF (`temba/api`) and FastAPI (`temba/fastapi_app`) endpoints.
- **Documentation update required**:
  - Update line 41 of `specs/013-outlook-email-consent/contracts/outlook-email-channel.md` so its description of the generic claim POST body includes `gmail_api_enabled` (currently says the generic claim body is unchanged with only the eight original fields).
