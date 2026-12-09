<!--
Sync Impact Report:
- Version change: 3.1.0 → 3.2.0
- Bump rationale: MINOR. The root and backend bases add four principles and expand the requirements of existing ones. No principle is removed or redefined. New principles are appended as XVIII–XXI so existing spec citations of Principles I–XVII stay valid.
- Modified principles:
  - I. Version Control and Review: pull requests MUST stay below 2,000 changed lines, excluding machine-generated artifacts
  - III. Observability: errors MUST NOT be silently swallowed
  - IV. Versioned Contracts: migration rules moved to XXI (single source of truth); IV now references it
  - IX. Never Trust the Client: queue messages and Celery payloads are external input; no interpolation into queries, commands, templates, file paths, or outbound URLs; webhook and token authenticity, expiry, and replay checks
  - X. Fail Gracefully and Predictably: atomic multi-step writes; no external side effects before commit
  - XII. Scalability and Peak Load: bounded and indexed queries, no N+1, no OS processes in request handlers, asynchronous bulk work, scoped cache keys with TTL and invalidation
  - XIV. Tests Exercise Flows: flow tests go through the real entry point, authorization, and persistence; refusal paths for scoped operations
  - XV. Explicit Over Clever: comment rules moved to XVIII; literal rule scoped to domain or operational meaning
  - XVII. Explicit, Scoped Authorization: closed HTTP methods; org scope enforced in the data access layer; server-owned fields not writable; workers and consumers re-verify scope
- Added sections:
  - XVIII. Code Clarity and Language
  - XIX. Proportional Design
  - XX. Verification Integrity
  - XXI. Backward-Compatible Data Evolution
- Modified sections:
  - Governance / Compliance Review: Constitution Check covers the new principles and the expanded rules
- Removed sections: none
- Follow-up TODOs:
  - TODO(SENTRY_PII): `temba/settings_common.py` initializes Sentry with `send_default_pii=True`, which conflicts with Observability and Diagnosable Errors. A later change MUST stop attaching personal data and MUST send only opaque identifiers. Out of scope for this constitution update.
  - TODO(SPECKIT_PRESET): the `vtex-cx-engineering` preset (1.1.0) is installed in the working tree under `.specify/presets/` and registered in `.specify/presets/.registry`, but it is not committed. Its spec template carries the origin sections, Test Strategy, and Constitution Alignment that SDD Lite relies on. It MUST be committed in a separate change so every contributor's `/speckit.specify` uses it.
  - TODO(DRF_PERMISSIONS): `REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"]` in `temba/settings_common.py` is `IsAuthenticated`. Views also set `permission_classes` to `IsAuthenticated`, `AllowAny`, or an empty list. A later change MUST replace them with explicit resource permissions. An endpoint that must stay open MUST use a dedicated named permission whose check replaces user identity, and MUST record the justification in the engineering spec. Out of scope for this constitution update.

Provenance:
- Source: weni-ai/vtex-cx-engineering-constitutions (main @ ac3fddf)
- Domains: backend
-->

# Flows Constitution

## Core Principles

### I. Version Control and Review

All code MUST enter `main` through a pull request. A merge MUST require at least one approved review and a green run of `.github/workflows/ci.yml`. Direct pushes to `main` MUST be blocked by platform branch protection.

A pull request MUST stay below 2,000 changed lines (additions plus deletions), excluding machine-generated artifacts. In this repository those are `poetry.lock` and compiled `locale/*/LC_MESSAGES/*.mo` catalogs; Django migrations and `.po` sources are reviewed code and count toward the limit. A larger change MUST be split into smaller, reviewable pull requests (stacked or sequential), each leaving `main` in a working state.

**Rationale:** The policy is only real when the platform enforces it. Peer review and a protected `main` keep history auditable and stop unreviewed changes from reaching production. Keeping pull requests under 2,000 changed lines preserves human and automated review quality, avoids silent skips from diff-size limits, reduces merge conflicts, and makes regressions easier to isolate and revert.

### II. Security and Secrets

Secrets MUST never be committed to the repository. Secrets MUST be supplied by an external secrets manager or the runtime environment and injected where `temba/settings_common.py` and `temba/settings.py.prod` read configuration. Access MUST follow least privilege by default. Channel credentials MUST flow through Temba channel config, not through source or logs. Dependencies MUST be declared in `pyproject.toml` and locked in `poetry.lock`, MUST come only from trusted sources, and MUST be checked for known vulnerabilities. A new dependency that affects authentication or cryptography MUST be named in the engineering plan.

**Rationale:** Leaked credentials and untrusted dependencies are among the most common and most damaging breaches. Flows stores channel credentials, org data, and contact identifiers, so prevention is far cheaper than remediation.

### III. Observability

Logs MUST be structured and MUST never contain secrets or sensitive personal data. Errors MUST be traceable across Flows, Courier, Mailroom, and RabbitMQ consumers through a correlation or trace identifier. Log context MAY include opaque org, channel, and request-type identifiers. Errors MUST NOT be silently swallowed: a caught exception MUST either be handled explicitly as part of expected control flow or recorded with structured context. A bare `except:` or `except Exception: pass` that hides a failure MUST NOT be introduced.

**Rationale:** Structured, privacy-safe telemetry is what makes incidents diagnosable without creating a new data-exposure risk. Flows orchestrates conversational automation; a silent failure degrades both automated and human-agent flows, and a catch-all handler makes that failure disappear without a trace.

### IV. Versioned Contracts

Any change to a public interface MUST be versioned with SemVer. In this repository that covers Django REST Framework endpoints under `temba/api`, the FastAPI surface in `temba/fastapi_app`, channel configuration consumed by Courier, and event payloads published or consumed by RabbitMQ consumers. Changes MUST be backward compatible or MUST ship with an announced deprecation path. Silent breaking changes MUST NOT be introduced. Schema and data migrations follow Principle XXI. A release-impacting change MUST document the required Courier and Mailroom versions, consistent with the release train in `README.md`.

**Rationale:** Courier, Mailroom, and other Weni platform consumers depend on stable contracts. Explicit versioning and deprecation give them a predictable path to adapt. Flows sits between those services; an ambiguous or silent break becomes a cross-service outage.

### V. Specification Traceability

An engineering spec either derives from a product spec or originates in engineering. Both are regular paths of the process; neither requires a justification, and either may follow the SDD Full or the SDD Lite cycle defined in Specification-Driven Delivery. Engineering specs live under `specs/NNN-<short-name>/spec.md`.

When the change has a product spec, the engineering spec MUST derive from exactly one approved product spec and MUST reference it through an immutable, pinned version (commit or tag). A mutable URL or ID alone MUST NOT be used. The product spec lives in `vtex-cx-engine-specs` and MUST exist and be tagged before its engineering spec is created. An engineering spec MUST NOT redefine the "what" it inherits: problem, scope, success criteria, and binding decisions belong to the product spec. A technical architecture document SHOULD be produced for non-trivial features; when it exists it MUST be linked from the engineering spec, also pinned by commit or tag, but its absence MUST NOT block the engineering spec.

An engineering spec derived from a product spec MUST open with an inheritance section in exactly this format:

```
## Inheritance from Product Spec
- Product Spec: <title> — <URL>
- Pinned version: <commit/tag>
- Architecture doc: <none | URL + commit/tag>
- Inherited binding decisions: <short list>
- Scope of this spec: <slice implemented by this repo>
- Divergences: <none | link to amendment>
```

Binding decisions from the product spec MUST be implemented verbatim. The product spec defines what; this repository owns how to build it.

An engineering spec without a product spec — a hotfix, a fix, or technical debt in Flows — states its own "what" and MUST open with an origin section in exactly this format:

```
## Origin Without Product Spec
- Product Spec: none
- Problem: <what is wrong or missing, in one or two sentences>
- Acceptance criteria: <observable outcomes that prove the change is done>
```

The problem and acceptance criteria of that section are what the change is verified against, and each acceptance criterion MUST map to a test in this repository.

**Rationale:** Traceability from intent to technical execution keeps decisions auditable and lets any change be traced back to the need that justified it. When the change is born in product, the product spec is that origin, and pinning its version guarantees that every team implements the same version of the feature. When the change is born in engineering, the engineering spec itself is the origin, and its problem and acceptance criteria are what the change is verified against. Keeping the architecture doc optional avoids blocking delivery on ceremony when the design is trivial. A fixed opening format for each path keeps the origin machine-checkable and uniform across repositories.

### VI. No Silent Divergence

When a technical need contradicts something inherited from the product spec — scope, success criteria, or a binding decision — the divergence MUST NOT be implemented silently in code. It MUST be raised as an amendment in `vtex-cx-engine-specs` and recorded in the `Divergences` field of the engineering spec's inheritance section, linking to that amendment. Once the amendment is approved and produces a new tag, the engineering spec's `Pinned version` MUST be updated to it. A technical difference that contradicts nothing inherited is not a divergence but an implementation decision, and MUST live in the engineering spec. This principle applies only to engineering specs derived from a product spec; a spec without one inherits nothing it could diverge from.

**Rationale:** In a federated model the product spec is the single source of truth. A silent code deviation makes intent and implementation drift apart with no audit trail.

### VII. Commit Messages

Commits MUST follow Conventional Commits: `<type>: <description>`. Allowed types are `feat`, `fix`, `docs`, `refactor`, `test`, and `chore`. The description MUST be imperative, specific, and no longer than 50 characters. Commits MUST be atomic: one logical change per commit.

**Rationale:** Conventional commits enable automated changelog generation and semantic versioning. Atomic commits simplify bisecting, reverting, and reviewing.

### VIII. Changelog Maintenance

Every user-facing change MUST be recorded in `WENI-CHANGELOG.md` under the version that ships it, before that version is released. Version bumps MUST follow SemVer and the Flows release train documented in `README.md`. A security-relevant change MUST be identifiable as such in the entry. Upstream RapidPro history in `CHANGELOG.md` MUST NOT be rewritten to record Weni-only changes.

Exception: this repository is a service, not a public library, and its consumers already read `WENI-CHANGELOG.md` as version headings (`3.x.y`) with bullets prefixed by a Conventional Commit type (`feat`, `fix`, `chore`). Keep a Changelog section headings (Added, Changed, Deprecated, Removed, Fixed, Security) are not used. The type prefix plus the description MUST still communicate the same categories, and a security change MUST say so in the bullet.

**Rationale:** A maintained changelog communicates impact to platform consumers and is the release note for this repository. The exception keeps that record in the file and shape the release process already uses, without dropping the obligation to list every user-facing change.

### IX. Never Trust the Client

Everything that reaches the server from outside — the web UI, a channel webhook, a third-party callback, a RabbitMQ message, a Celery task payload, or another API — MUST be treated as potentially malicious, incomplete, or incorrect until it is validated. Every external input MUST be validated for type, format, range, and business rules at the server boundary before use. That boundary is a Django REST Framework serializer, a FastAPI request model, or the equivalent parser on a webhook or consumer. Views MUST stay thin: validation happens at the boundary, and business logic lives in channel type modules or `temba/<app>/usecases/`.

External input MUST NOT be interpolated directly into raw SQL, shell commands, templates, file paths, or outbound URLs. Raw SQL MUST use query parameters; outbound requests built from input MUST target a validated or allow-listed host.

Inbound webhooks, callbacks, and tokens MUST be verified for authenticity, expiry, and replay protection before any side effect. The verification algorithm MUST be fixed by the server — for example, `jwt.decode` MUST receive an explicit `algorithms` list — and secrets and signatures MUST be compared in constant time (`hmac.compare_digest`).

Authorization MUST be enforced on the server for every request that reads or mutates org, channel, contact, or flow state, regardless of any check already performed by the client.

**Rationale:** Clients and external producers run outside the server's control and can be inspected, modified, replayed, or bypassed. Validating at the boundary, parameterizing queries and outbound targets, and verifying cryptographic authenticity before side effects prevent the injection, SSRF, replay, and privilege-escalation attacks that client-side checks can never stop.

### X. Fail Gracefully and Predictably

Calls to external dependencies MUST have explicit timeouts and MUST NOT block indefinitely. In this repository that includes Courier, Mailroom, channel provider APIs, Elasticsearch, Redis, and PostgreSQL. Failures MUST be handled explicitly and surfaced as consistent, well-defined error responses. Unhandled crashes, stack traces, and leaked internal details MUST NOT be returned to callers.

Multi-step writes that must succeed or fail together MUST run atomically. HTTP requests already run inside a transaction through `ATOMIC_REQUESTS`; Celery tasks, RabbitMQ consumers, and management commands do not, and MUST wrap such writes in `transaction.atomic`. An external side effect triggered by a write — dispatching a Celery task, calling Mailroom or Courier, or publishing to RabbitMQ — MUST NOT fire before the transaction commits; `transaction.on_commit` is the mechanism.

**Rationale:** Failure is a certainty. Timeouts, atomic writes, and predictable error boundaries keep a partial outage contained and observable instead of letting one dependency corrupt state, take down Flows, or expose internals.

### XI. Bounded Retry Over REST

When data is propagated between services over a REST call — including calls from Flows to Courier, Mailroom, or an external channel API — a failure in that call MUST be retried rather than dropped. A retry MUST be attempted only when the failure could plausibly succeed on another attempt (connection error, request timeout, HTTP 5xx, or HTTP 429) and MUST NOT be attempted on a 4xx that reflects a defect in the request itself. A retry MUST only be applied to an operation that is idempotent or protected by a deduplication key; when the operation is neither, it MUST be made idempotent rather than left without retry. Every retry policy MUST define a maximum number of attempts and a backoff strategy. Unbounded retry MUST NOT be used. When the attempts are exhausted, the failure MUST be logged and MUST remain recoverable. It MUST NOT be silently discarded.

**Rationale:** Propagation between services fails for transient reasons far more often than for permanent ones. Bounds keep retry from amplifying an outage, and an observable exhausted case is what stops data from disappearing between two services that each believe they succeeded.

### XII. Scalability and Peak Load

Flows web and worker processes MUST be stateless so they can scale horizontally. State that outlives a single request MUST NOT be kept in process memory or on local disk. It MUST live in a shared store: PostgreSQL/PostGIS, Redis, or Elasticsearch. The peak load a change is expected to sustain MUST be declared in its engineering spec, stated as peak and not as average.

Collection queries and list endpoints MUST be bounded through pagination or explicit caps, and MUST be indexed on hot org-scope and filter paths. N+1 query loops MUST NOT be introduced; related rows are loaded with `select_related` or `prefetch_related`. OS processes MUST NOT be spawned inside request handlers. Long-running bulk imports, synchronizations, and fan-out work SHOULD run asynchronously and idempotently in Celery rather than blocking request handling. A Redis cache key for org-scoped data MUST include the org identifier (and the user identifier when the value is user-specific), MUST define an explicit TTL, and MUST be invalidated or versioned by every write path that mutates the underlying data.

**Rationale:** Capacity is a design input. Sizing for average traffic fails exactly when demand matters most. Stateless processes are what make adding instances a valid answer to load. Bounded queries, background offloading, and org-scoped caches are what let those instances sustain the declared peak without exhausting connections, leaking cached data across orgs, or serving stale state.

### XIII. Diagnosable Errors

Every error reported to Sentry MUST carry enough context to be located and filtered without reproducing it: at minimum the project (org) identifier, the account identifier, the user identifier, and the correlation identifier of the request. Those identifiers MUST be opaque. Sensitive personal data — names, e-mail addresses, phone numbers, or government identifiers — MUST NOT be attached to an error report under any circumstance.

**Rationale:** An error without identifying context can be counted but not investigated. Opaque identifiers give the filter an investigation needs while keeping the report free of personal data.

### XIV. Tests Exercise Flows

Every flow MUST have at least one test covering the complete use case through its real entry point (the Django test client, the FastAPI test client, the consumer's message handler, or the Celery task), authorization, and persistence layer, from input to resulting effect. Tests that assert a single method in isolation are allowed and SHOULD be used for edge cases and input variations that are expensive to reach through the whole flow, but they MUST NOT be the only coverage a flow has. Every flow MUST cover its success path and its failure paths. An error path that no test exercises MUST NOT be considered covered. Whenever an operation is restricted by role or org scope, flow tests MUST also cover refusal paths proving that unauthenticated, unauthorized, and cross-org requests are rejected and leave persisted state unchanged.

Tests MUST use `TembaTest` (`temba/tests/base.py`) unless an existing neighboring test already uses another approved base. Channel type tests MUST follow the pattern of a comparable type, such as `temba/channels/types/weniwebchat/tests.py`. The local and CI command is `poetry run coverage run manage.py test`. The pull request gate is a green `.github/workflows/ci.yml` run (groups `api`, `channels`, `core`, and `others`) and a clean `./code_check.py`. A bug fix MUST include a regression test whenever technically feasible.

**Rationale:** A suite made only of isolated method tests can be green while the composition of routing, permissions, and queries is broken. Failure and refusal paths are the least exercised in development and the most expensive in production; exercising them through the real entry point proves both functional correctness and org isolation. The Django test runner and `code_check.py` are the gates this repository actually enforces.

### XV. Explicit Over Clever

Hidden side effects and implicit control flow MUST NOT be introduced to save lines. Any literal that carries domain or operational meaning — a threshold, a limit, a timeout, a retry count — MUST be a named constant rather than an inline value. A literal that carries no meaning beyond its own value, such as an index of 0 or an increment of 1, is exempt.

**Rationale:** Hidden side effects and unexplained magic numbers obscure operational limits and safe ranges from reviewers, whereas explicit control flow and named constants make behavior auditable at the call site.

### XVI. Contained Changes

A change MUST be limited to the context it was asked to address. Refactoring, renaming, reformatting, or behaviour adjustments outside that context MUST NOT ride along; each belongs to its own change. This principle governs the scope of a change as a whole. The requirement that each commit be atomic governs how that change is divided internally, and a change that stays within scope MAY still span several commits.

**Rationale:** A change that reaches beyond its stated scope is a change nobody reviewed on purpose. It hides the intended fix inside unrelated edits and turns a revert into a choice between losing the fix and keeping an unrelated regression.

### XVII. Explicit, Scoped Authorization

Every endpoint MUST declare an explicit permission that verifies the caller is allowed to perform that action on that specific resource. Identity alone MUST NOT be treated as authorization. Access MUST be denied by default: an endpoint that declares no permission, or declares an empty one, MUST be rejected rather than left open. Endpoints MUST expose only the HTTP methods or actions their contract requires; unintended verbs on a shared view or viewset MUST be closed, through `http_method_names` or by composing only the needed mixins. In the rare case an endpoint must be reachable without an authenticated user, it MUST use a permission dedicated to that endpoint, named for the reason it is open and implementing the check that replaces user identity (such as a webhook signature or an internal token), and the justification MUST be recorded in the engineering spec.

Every read, write, and related-resource reference on an org-scoped model MUST enforce the caller's org boundary in the data access layer: querysets MUST be filtered by the org resolved from the authenticated request, and serializer fields that reference other objects MUST resolve them within that org. An omitted or empty filter MUST NOT widen a query across orgs. Server-owned fields such as `org`, `created_by`, and role assignments MUST NOT be writable from external input. Celery tasks and RabbitMQ consumers MUST re-verify org scope and the current state of the objects they touch rather than trusting message payloads.

In Django REST Framework, `IsAuthenticated` and `AllowAny` MUST NOT be used under any circumstance: not in `permission_classes`, not in the `@permission_classes` decorator, not in `DEFAULT_PERMISSION_CLASSES`, not composed with other permissions through `&` or `|`, and not as a base class. A custom permission whose check unconditionally grants access is equivalent to `AllowAny` and is equally forbidden. `DEFAULT_PERMISSION_CLASSES` MUST be set explicitly, because when it is omitted the framework falls back to `AllowAny`. In this repository that setting is `REST_FRAMEWORK` in `temba/settings_common.py` and applies to every Django REST Framework view, including `temba/api`.

FastAPI routes in `temba/fastapi_app` MUST declare an explicit authorization dependency for the resource they touch. Verifying a token or session MUST NOT by itself authorize access to an org, channel, contact, or flow resource.

**Rationale:** `IsAuthenticated` only proves that a caller has a valid session, not that they may touch a given org or record, so it opens every resource to any logged-in user of any tenant. `AllowAny` removes the check entirely, and it is also what the framework applies when no default is configured, so an omission becomes a public endpoint. Forbidding both by name makes the rule mechanically checkable in review and CI, and forcing open endpoints through a dedicated, named permission keeps every exception visible and tied to the check that justifies it. Closed verbs, data-layer org filters, related-object ownership checks, and worker re-verification are what make tenant isolation hold across every entry point, not only at the view decorator.

### XVIII. Code Clarity and Language

All code, identifiers, comments, and technical documentation MUST be written in English. Domain terms or acronyms that only carry meaning in their original language MAY remain untranslated; translated user-facing strings in `locale/` are product copy, not code, and are governed by Flows Backend Standards. Code MUST prioritize clarity over brevity or cleverness so that what happens is evident where it is written. Comments MUST explain why a non-obvious decision was made — the constraint, the trade-off, or the external quirk behind it — and MUST NOT restate what the code already expresses; code that needs a comment to explain what it does SHOULD be rewritten to say it directly. Dead branches and commented-out code MUST NOT be committed.

**Rationale:** A shared language and self-explanatory code let any engineer read, review, and maintain Flows without hidden context. Comments that capture reasoning preserve constraints the code cannot express; narrative comments and dead code drift out of sync and mislead readers.

### XIX. Proportional Design

Every change MUST use the simplest design that satisfies the current specification within the established architecture of this repository: Django apps under `temba/<app>/`, channel types, use cases, Celery tasks, and RabbitMQ consumers. Abstractions, indirection layers, extension points, or configuration flags MUST NOT be introduced for hypothetical future needs when only a single concrete use case exists, unless an architectural boundary of the project requires them. Every decision encoded in code or configuration — a business rule, a shared default, an environment value — MUST have a single source of truth in the repository; environment values are read once in `temba/settings_common.py` (or the deployment settings that extend it) and referenced from `settings`. Incidental duplication MAY remain local when extracting it would create premature coupling. Root causes MUST be fixed rather than masked with workarounds, and redundant checks SHOULD NOT repeat invariants already enforced by types, serializers, model constraints, or an upstream boundary.

**Rationale:** Speculative abstractions, pass-through wrappers, and redundant defensive checks add cognitive and maintenance cost without solving a real problem today. A single source of truth for every encoded decision prevents behavioral and environment drift, and waiting for concrete use cases before abstracting keeps coupling low.

### XX. Verification Integrity

Automated checks and tests MUST verify real behavior and MUST fail when the behavior, contract, or guard they cover regresses. A test MUST NOT mock, stub, or bypass the subject, permission, org filter, or boundary contract it claims to prove.

The per-change suite — every test run by `.github/workflows/ci.yml` — MUST be deterministic and hermetic. Services provisioned by the CI harness itself (PostgreSQL, Redis, Elasticsearch, and the Mailroom started by the workflow) are inside the harness. External networks, third-party and channel provider APIs, and shared infrastructure outside the harness MUST be stubbed at the boundary, using the helpers in `temba/tests` (such as `mock_mailroom` and the request mocks) or `responses`, rather than called live. Suites that intentionally exercise real external dependencies (integration, end-to-end, contract) MAY reach them only when labeled as such, run in a dedicated stage separate from `.github/workflows/ci.yml`, and never target production resources.

Failing checks, lint rules, type checks, or coverage gates MUST NOT be silenced or skipped without an explicit justification written next to the suppression. New coverage exclusions (`# pragma: no cover` or equivalent) MUST NOT be added to hide an untested path, and `# noqa` or skipped tests MUST NOT be used to get `./code_check.py` or CI green.

**Rationale:** A green suite that mocks away the mechanism under test, passes through regressions, or disables quality gates creates false confidence where defects hide. Hermetic boundaries keep the per-change suite fast, reproducible, and independent of provider outages, while a separately labeled integration stage still proves the real wiring that stubs cannot.

### XXI. Backward-Compatible Data Evolution

Django schema and data migrations MUST be committed in the same change set as the model or code that requires them, and MUST remain backward-compatible with the currently deployed Flows version so a rollout can be rolled back without data loss or downtime. Courier and Mailroom read and write the same PostgreSQL database, so their deployed versions count as live readers too. Destructive schema changes — dropping, renaming, or tightening a column or table still read or written by live instances — MUST follow an expand-and-contract sequence across separate deployments. A coordinated major upgrade MAY skip that sequence only when its engineering spec explicitly approves the downtime and states the rollback plan.

**Rationale:** Application instances and database migrations rarely switch atomically during deploys or rollbacks, and Flows shares its schema with Courier and Mailroom. Keeping every schema step compatible with the previous running version is what lets a bad release be reverted immediately without breaking production traffic.

## Flows Backend Standards

These rules instantiate the principles above on the stack and layout of this repository.

- Runtime is Python `>=3.10,<3.12` (CI uses 3.11), Django `^3.2`, Django REST Framework, and FastAPI, managed with Poetry.
- Shared state lives in PostgreSQL/PostGIS, Redis, and Elasticsearch 7. Background work uses Celery. Cross-service events use RabbitMQ via `pika` in `temba/<app>/consumers/`.
- Application code lives under `temba/<app>/`. Use cases live under `temba/<app>/usecases/` when the app already uses that layer.
- A new channel type MUST live under `temba/channels/types/<channel_name>/` with at minimum `type.py`, `views.py`, `tests.py`, and `__init__.py`. The type class MUST extend the appropriate existing base and MUST register a Courier channel type code consistently with neighboring types.
- URN schemes and channel identifiers MUST stay consistent with Courier and the product spec.
- Python formatting MUST pass `./code_check.py`, which runs Black (`--line-length=119`), flake8, isort (`setup.cfg`), and checks for missing migrations.
- User-facing copy MUST follow the VTEX Content Guide. New locale strings MUST be added for the supported languages (EN source, ES, PT, and RO) in `locale/` when the change introduces them.
- Prefer extending an existing abstraction over introducing a parallel pattern (Principle XIX).
- Django REST Framework authorization MUST follow Principle XVII. `REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"]` in `temba/settings_common.py` MUST be set explicitly and MUST NOT be `IsAuthenticated` or `AllowAny`. An empty `permission_classes` MUST NOT be used. FastAPI routes in `temba/fastapi_app` MUST declare an explicit authorization dependency for the resource they touch.

## Specification-Driven Delivery

A change in this repository follows one of two cycles. Both start from an engineering spec written by `/speckit.specify`, with either origin from Principle V. The cycle MUST be chosen by the complexity of the change, not by its origin: a change with a product spec MAY follow SDD Lite, and a change without one MAY follow SDD Full.

- **SDD Full**: `/speckit.specify` → `/speckit.plan` → `/speckit.tasks` → `/speckit.analyze` → `/speckit.implement`. `/speckit.clarify` and `/speckit.checklist` MAY be used between steps. The feature directory carries `spec.md`, `plan.md`, and `tasks.md`.
- **SDD Lite**: `/speckit.specify` → implementation directly from `spec.md`. `plan.md`, `tasks.md`, and `/speckit.analyze` are not produced. `/speckit.implement` reads `tasks.md` and therefore belongs to SDD Full only.

SDD Full SHOULD be used when the change adds or alters a channel type, changes a public contract listed in Principle IV, ships a migration, needs coordination with Courier or Mailroom, or spans more than one app under `temba/`. SDD Lite SHOULD be used for a hotfix, a contained fix, or technical debt that touches none of those.

SDD Lite reduces artifacts, not obligations. A Lite spec MUST still open with the section Principle V requires for its origin, MUST fill its Test Strategy and Constitution Alignment sections, and MUST declare the peak load whenever Principle XII applies. The pull request MUST pass the same gates as SDD Full: green `.github/workflows/ci.yml`, clean `./code_check.py`, flow tests, and a `WENI-CHANGELOG.md` entry for a user-facing change. When a Lite change turns out to touch any SDD Full trigger above, it SHOULD be promoted to SDD Full by running `/speckit.plan` on the same spec.

**Rationale:** Ceremony should match risk. A plan and a task breakdown pay for themselves on contract, schema, and cross-service work, and only add latency to a one-file fix. Keeping the spec and the gates mandatory in both cycles is what stops the lighter path from becoming a way around the constitution.

## Governance

This constitution is the authoritative engineering policy for the Flows repository. Specifications, plans, tasks, and code reviews MUST enforce it. It supersedes informal practice when they conflict. Root engineering policy prevails over a domain specialization; a domain rule specializes the root and MUST NOT contradict it. An exception MUST be written in the article that needs it, with the reason.

**Amendment Process**:

1. Propose the change in a pull request that updates `.specify/memory/constitution.md`.
2. Record the semantic version bump and the rationale in the Sync Impact Report.
3. Obtain approval from Flows maintainers before merge.

**Versioning Policy**:

- MAJOR: remove or materially redefine a principle or governance rule.
- MINOR: add a principle or section, or expand requirements.
- PATCH: clarify wording or non-semantic guidance.

**Compliance Review**:

- The Constitution Check MUST cover version control and pull request size, secrets, observability and swallowed errors, versioned contracts, spec origin (product-spec inheritance or origin without product spec), silent divergence when a product spec exists, commits, changelog, input validation and webhook authenticity, explicit scoped authorization (closed verbs, data-layer org scope, worker re-verification), timeouts and atomic writes, bounded retry, statelessness, declared peak load and bounded queries, diagnosable errors, flow tests including refusal paths, explicit constants, contained scope, code clarity and language, proportional design, verification integrity, backward-compatible migrations, and channel layout when the change adds or alters a channel.
- In SDD Full, every plan MUST pass the Constitution Check before Phase 0 research and again after Phase 1 design.
- In SDD Lite, there is no plan: the Constitution Alignment section of `spec.md` is the Constitution Check and MUST be complete before implementation starts.
- `/speckit.analyze` MUST treat a conflict with a MUST in this constitution as CRITICAL.
- Every pull request MUST state the cycle it followed and show how tests, migrations, changelog, and either product-spec fidelity or the origin acceptance criteria were addressed.
- Reviewers MUST reject a change that bypasses required tests or a binding product decision.

**Version**: 3.2.0 | **Ratified**: 2026-07-21 | **Last Amended**: 2026-12-09
