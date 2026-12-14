# Engineering Specification: WA seller room pending schema

**Repository**: Flows (`rapidpro`) — backend

**Feature Branch**: `027-wa-seller-room-pending` (spec directory; this command did not create a git branch)

**Created**: 2026-12-14

**Status**: Draft

**Cycle**: SDD Lite (`/speckit.specify`, then implementation from this spec). `plan.md` and `tasks.md` are not produced.

**Input**: Expand-only schema for the Mailroom slice of WhatsApp Coexistence. Mailroom reads and writes `wa_seller_room_pending`. Flows does not handle `seller_msg_event`.

## Inheritance from Product Spec

- Product Spec: WhatsApp Coexistence com atendimento pelo vendedor — https://github.com/weni-ai/vtex-cx-experience-specs/blob/f43c28db9e910f8029f7528159283653c0cec5f9/specs/023-wa-coexistence-seller/spec.md
- Pinned version: f43c28db9e910f8029f7528159283653c0cec5f9
- Architecture doc: none
- Inherited binding decisions: BD-001 and FR-019 (a seller message with no open attendance opens the attendance; while Live Desk is down the AI stays silent and the room opens when Live Desk returns, with the messages of that period); BD-002 (with the attendance open, the AI does not answer that shopper); BD-003 (a message sent from the app is never sent back to the shopper); BD-004 (this version closes the attendance after the sector inactivity time with no message from any side, including when the last message came from the app and when no agent is assigned); BD-005 (this version shows the seller message with no author); BD-007 (after close, the AI receives the attendance conversation on the next shopper message). BD-006, BD-008, BD-009, and BD-010 are not part of this slice.
- Scope of this spec: the expand-only schema Mailroom reads and writes for the gap while Live Desk has not accepted the room, and the partial index the inactivity scan uses. Table `wa_seller_room_pending`. Partial index `tickets_ticket_seller_attendance` on `tickets_ticket`. Flows does not handle `seller_msg_event`, does not call Live Desk, does not call the brain, and does not insert the handover.
- Divergences: none

## Scope in This Repository

**This repository implements**:

- Model `WASellerRoomPending` in `temba/wa_conversation_handovers/models.py`, so Django owns the migration the same way it owns `WAConversationHandover`.
- Expand-only migration that creates `wa_seller_room_pending` and the partial unique index `uq_wa_seller_room_pending`.
- Expand-only migration that creates partial index `tickets_ticket_seller_attendance`.
- Tests that the migration applies, that the unique index and the upsert statement Mailroom runs behave as specified, and that both indexes exist.

**Out of scope here**:

- Webhook, Coexistence tag, and reconnection. Courier and Integrations.
- Connect drawer, product feature flag, and funnel measurement (SC-003). Integrations.
- `seller_msg_event`, opening or closing the Live Desk room, the brain skip, the handover text, and any author on the room. Mailroom, spec `specs/007-handle-seller-echo/spec.md` on branch `007-handle-seller-echo` in `weni-ai/mailroom`.
- `wa_conversation_handover` columns, constraints, and the trim task. Mailroom inserts and updates the pending history row against `uq_wa_conv_handover_pending` and does not set `consumed_on` on that path.
- `msgs_msg`. The echo row stays direction `O`, status `S`, visibility `V`, `external_id` equal to the echo id, metadata `{"origin":"whatsapp_business_app"}`. The metadata column stays `text`.
- Regenerating `mailroom_test.dump` (`manage.py mailroom_db`) and copying it into the Mailroom repository. That happens after this migration, in that repository.
- A trim task for resolved gap rows. Retention of this table is a later change.

**Depends on**: nothing else has to be deployed before this migration. Mailroom is the only writer and the only reader. Its release that reads `wa_seller_room_pending` ships after this migration. The previous Mailroom binary ignores the table, the unique index, and the config key `seller_attendance`.

## Current State

Observed in this repository on 2026-12-14. Django is `3.2.25` (`poetry.lock`). `DEFAULT_AUTO_FIELD` in `temba/settings_common.py` is `django.db.models.AutoField`. The handover app overrides that.

- `WAConversationHandover` (`temba/wa_conversation_handovers/models.py`, table `wa_conversation_handover`) is the existing Mailroom-written WhatsApp table that Django migrates and Flows does not fill from a view. `org`, `channel`, and `contact` use `on_delete=models.PROTECT`. `occurred_on` is a required `DateTimeField`. `created_on` is `DateTimeField(default=timezone.now)`. `consumed_on` is null until Mailroom consumes the row. Partial unique constraint `uq_wa_conv_handover_pending` is `UniqueConstraint(fields=["channel", "contact"], condition=Q(consumed_on=None), name="uq_wa_conv_handover_pending")` in migration `temba/wa_conversation_handovers/migrations/0001_initial.py`.
- `WAConversationHandoversConfig.default_auto_field` is `django.db.models.BigAutoField` (`temba/wa_conversation_handovers/apps.py`), so a new model in this app gets `bigserial` without a declared `id`. The app is already in `INSTALLED_APPS` (`temba/settings_common.py`).
- `trim_wa_conversation_handovers_task` (`temba/wa_conversation_handovers/tasks.py`) deletes old `wa_conversation_handover` rows only. There is no admin module and no view in this app.
- `Ticket` (`temba/tickets/models.py`, table `tickets_ticket`) has `status` `O` / `C` (`STATUS_OPEN = "O"`), `last_activity_on`, and `config = models.JSONField(null=True)`, which PostgreSQL stores as `jsonb`. `ticketer` is `ForeignKey(Ticketer, on_delete=models.PROTECT)`. Existing indexes are `tickets_org_status`, `tickets_org_assignee_status`, `tickets_contact_open` (`condition=Q(status="O")`), and `tickets_ticketer_external_id`. None of them filters on `config`. Head migration: `temba/tickets/migrations/0026_topic_queue_uuid.py`.
- `Ticketer` (`temba/tickets/models.py`) is table `tickets_ticketer`. `Ticketer.create` is the test helper that inserts one.
- `Msg.metadata` (`temba/msgs/models.py`) is `JSONAsTextField`, and `db_type` returns `text` (`temba/utils/models.py`). Direction `O`, status `S`, and visibility `V` already exist on `Msg`. This spec does not migrate that table.
- Constraint tests for the handover unique index live in `WAConversationHandoverModelTest` (`temba/wa_conversation_handovers/tests.py`): `IntegrityError` inside `transaction.atomic()`, on `TembaTest`.
- `./code_check.py` runs `manage.py makemigrations`, Black (`--line-length=119`), flake8, and isort, then fails if `git diff temba locale` is non-empty. CI (`.github/workflows/ci.yml`) runs that check on the `api` job and runs `temba.wa_conversation_handovers` and `temba.tickets` in the `others` group.

## Technical Approach

### Components Affected

| Component | Change | Why |
|-----------|--------|-----|
| `temba/wa_conversation_handovers/models.py` | modified | `WASellerRoomPending` so Django owns `wa_seller_room_pending` and `uq_wa_seller_room_pending`. |
| `temba/wa_conversation_handovers/migrations/0002_wa_seller_room_pending.py` | new | Create the table, the partial unique index, and the database default on `created_on`. |
| `temba/tickets/migrations/0027_ticket_seller_attendance.py` | new | Partial index `tickets_ticket_seller_attendance`. `Ticket` in `models.py` stays as it is. |
| `temba/wa_conversation_handovers/tests.py` | modified | Schema, uniqueness, upsert, and index tests. |

No change to `temba/settings_common.py`, `apps.py`, views, signals, admin, `msgs`, or `wa_conversation_handover`.

### Flow

This release has no request path in Flows. Deploy applies the two migrations. After that, Mailroom is the only process that inserts or updates the row.

Mailroom's unresolved upsert, which this migration has to make valid:

```sql
INSERT INTO wa_seller_room_pending(org_id, channel_id, contact_id, ticketer_id, room_uuid, occurred_on, created_on)
VALUES($1, $2, $3, $4, $5, $6, NOW())
ON CONFLICT (channel_id, contact_id) WHERE resolved_on IS NULL
DO UPDATE SET
  occurred_on = LEAST(wa_seller_room_pending.occurred_on, EXCLUDED.occurred_on),
  room_uuid = COALESCE(wa_seller_room_pending.room_uuid, EXCLUDED.room_uuid),
  ticketer_id = EXCLUDED.ticketer_id
```

`$1`–`$6` are bound parameters. `resolved_on` is omitted, so a new row stays unresolved. `ON CONFLICT` matches `uq_wa_seller_room_pending`. The update keeps the earlier `occurred_on`. A null `room_uuid` in the insert does not clear a `room_uuid` already stored. A later non-null value fills a stored null. `ticketer_id` becomes the value from the insert. `org_id`, `channel_id`, `contact_id`, and `created_on` stay on conflict.

An unresolved row is unique per `channel_id` and `contact_id`. Setting `resolved_on` removes that row from the partial index, so a later unresolved row for the same channel and contact is allowed. Gap messages stay on `msgs_msg` with `created_on` at or after `occurred_on`. This table has no message text and no attachment column.

The inactivity cron in Mailroom selects open tickets with `config->>'seller_attendance' = 'whatsapp_business_app'`. `tickets_ticket_seller_attendance` is that predicate plus `status = 'O'`, on `last_activity_on`. Flows does not write the key and does not run the cron.

### Rejected Alternatives

- A new Django app for one model. `temba/wa_conversation_handovers` already owns the Mailroom-written WhatsApp table, is already installed, and already uses `BigAutoField`.
- A PostgreSQL `uuid` column for `room_uuid`. Mailroom binds a string, or NULL when it does not have a room id yet.
- Message text or attachments on the pending row. Messages stay on `msgs_msg`.
- A view, signal, or admin path that writes the row. Mailroom is the only writer. A second writer races the upsert.
- `models.Index` on `Ticket` with `Q(config__seller_attendance="whatsapp_business_app")`. Django 3.2 compiles that lookup with `->` and a JSON string (`'"whatsapp_business_app"'`). Mailroom queries `->>` and the bare text. Those predicates do not match, so the cron would not use the index. The index is raw SQL, and it is not declared on `Ticket.Meta.indexes`, so `makemigrations` does not emit a second index.
- Changing `wa_conversation_handover` or `msgs_msg`. The pending unique index and the text metadata column already match what Mailroom updates.
- Regenerating `mailroom_test.dump` in this change. The dump is produced after this migration and copied in the Mailroom repository.
- Extending `trim_wa_conversation_handovers_task`. That task deletes handover context. Resolved gap rows are not in this release's retention rule.

## Contracts

| Interface | Change | Version impact | Backward compatible |
|-----------|--------|----------------|---------------------|
| Table `wa_seller_room_pending` and unique index `uq_wa_seller_room_pending` | added | minor | yes. New table. The deployed Flows process and the previous Mailroom binary do not read or write it. |
| Index `tickets_ticket_seller_attendance` on `tickets_ticket (last_activity_on)` | added | minor | yes. Reads and writes of tickets that do not match the predicate are unchanged. The previous Mailroom binary does not query the key. |
| `tickets_ticket.config` key `seller_attendance` | no column change | patch | yes. `config` is already `jsonb` and nullable. Old writers ignore the key. This repository does not write it. |

**Consumers affected**: Mailroom (`weni-ai/mailroom`, branch `007-handle-seller-echo`) is the only reader and writer. Courier keeps writing `msgs_msg` as it does today. No HTTP endpoint, FastAPI route, channel config field, or RabbitMQ payload changes in this repository. No deprecation path: nothing already published is removed or renamed.

`wa_conversation_handover` and `msgs_msg` are unchanged. `uq_wa_conv_handover_pending` stays the conflict target Mailroom already uses for the pending history row.

## Data Model and Migrations

- **`WASellerRoomPending`** (`db_table = "wa_seller_room_pending"`): one unresolved row per channel and contact while Live Desk has not accepted the room. No message text.

  | Column | Model | Database |
  |--------|--------|----------|
  | `id` | app `default_auto_field` (`BigAutoField`) | `bigserial` primary key |
  | `org_id` | `ForeignKey(Org, on_delete=PROTECT, related_name="wa_seller_room_pendings")` | `int NOT NULL`, same `ON DELETE` as `wa_conversation_handover.org_id` |
  | `channel_id` | `ForeignKey(Channel, on_delete=PROTECT, related_name="wa_seller_room_pendings")` | `int NOT NULL`, same `ON DELETE` as `wa_conversation_handover.channel_id` |
  | `contact_id` | `ForeignKey("contacts.Contact", on_delete=PROTECT, related_name="wa_seller_room_pendings")` | `int NOT NULL`, same `ON DELETE` as `wa_conversation_handover.contact_id` |
  | `ticketer_id` | `ForeignKey("tickets.Ticketer", on_delete=PROTECT, related_name="wa_seller_room_pendings")` | `int NOT NULL`, same `ON DELETE` as `tickets_ticket.ticketer_id` |
  | `room_uuid` | `CharField(max_length=255, null=True, blank=True)` | `varchar(255) NULL`. A string column. Null until Mailroom has a room id. |
  | `occurred_on` | `DateTimeField()` | `timestamptz NOT NULL`. Earliest failed attempt. |
  | `resolved_on` | `DateTimeField(null=True, blank=True)` | `timestamptz NULL`. Null until the ticket exists and the gap posts have succeeded. |
  | `created_on` | `DateTimeField(default=timezone.now)` | `timestamptz NOT NULL DEFAULT now()` |

  ```python
  models.UniqueConstraint(
      fields=["channel", "contact"],
      condition=Q(resolved_on=None),
      name="uq_wa_seller_room_pending",
  )
  ```

  That constraint is the index:

  ```sql
  CREATE UNIQUE INDEX uq_wa_seller_room_pending
    ON wa_seller_room_pending (channel_id, contact_id)
    WHERE resolved_on IS NULL
  ```

  Django also creates its ordinary foreign-key indexes. No further index is added on this table.

- **`tickets_ticket`**: no new column. Partial index:

  ```sql
  CREATE INDEX tickets_ticket_seller_attendance
    ON tickets_ticket (last_activity_on)
    WHERE status = 'O' AND config->>'seller_attendance' = 'whatsapp_business_app'
  ```

  `'O'` is `Ticket.STATUS_OPEN`. The migration does not import the model. A comment in the migration file cites that constant.

**Migrations**:

- `0002_wa_seller_room_pending` depends on `wa_conversation_handovers.0001_initial` and on the current heads of `orgs`, `channels`, `contacts`, and `tickets` that `makemigrations` records for the foreign keys. It creates the model and the unique constraint, then:

  ```sql
  ALTER TABLE wa_seller_room_pending ALTER COLUMN created_on SET DEFAULT now()
  ```

  Django 3.2 does not emit a database default from `default=timezone.now`. The `ALTER` is what makes the column match `DEFAULT now()`. Mailroom's insert still passes `NOW()` in the column list. Generate this migration with Django 3.2.25 from `poetry.lock`.

- `0027_ticket_seller_attendance` depends on `tickets.0026_topic_queue_uuid`. It does not depend on `0002`. `atomic = False`. The forward SQL is `CREATE INDEX CONCURRENTLY tickets_ticket_seller_attendance ...` with the predicate above. `CONCURRENTLY` cannot run inside a transaction. The stored index is the same column list and predicate as the `CREATE INDEX` in Data Model. `CONCURRENTLY` is only the build mode. A failed concurrent build can leave an invalid index; drop that index, then rerun the migration. Do not use `IF NOT EXISTS`, which would skip an invalid index.

- Both migrations are expand-only. The previously deployed Flows process does not reference the new table or the new index, and it still reads and writes `tickets_ticket`, `msgs_msg`, and `wa_conversation_handover`. The previously deployed Mailroom binary does the same. Adding the table and the indexes does not require a data backfill.

- Django's reverse of `0002` drops `wa_seller_room_pending`. The reverse of `0027` is `DROP INDEX CONCURRENTLY IF EXISTS tickets_ticket_seller_attendance`. Those reverses are not the rollback of this release. Dropping the table or the indexes is a later contract, after no deployed Mailroom reads them.

`./code_check.py` must leave `temba/` clean. The model and `0002` describe the same table and the same unique constraint. The ticket index stays only in `0027`, so `makemigrations` does not try to add it to `Ticket`.

## Non-Functional Requirements

### Peak Load

Peak is 50 `seller_msg_event` tasks per second per org during a seasonal sales window, which is the peak the Mailroom spec for this same product pin declares for that path. The product spec does not fix a platform-wide size for the first flag wave, so this spec does not invent one.

Flows does not execute that path. The schema sustains it as follows. An outage upserts one unresolved row per channel and contact; it does not insert one row per message. The conflict target is `uq_wa_seller_room_pending`. The inactivity read is one pass per minute, on the instance that holds Mailroom's lock, through `tickets_ticket_seller_attendance`. That index contains open tickets whose config key is `whatsapp_business_app`, so the cron is not a scan of every open ticket. Ticket writes that do not match the predicate do not enter the index.

### Observability

This change adds no log line, no metric, and no Sentry event. It creates no correlation identifier. Mailroom already logs `org_id`, `contact_id`, `channel_id`, and `msg_id` for the writes, and those opaque ids are the correlation for a row. This table stores no message text, no URN, and no phone number, so a migration error has nothing personal to leak. A migration failure is Django's migration exception in the deploy log.

### Failure Handling

Flows makes no outbound call in this change, so this repository adds no timeout and no retry loop. Each migration is the unit of work. `0002` runs in Django's schema transaction and rolls back if it fails. `0027` is non-atomic because `CREATE INDEX CONCURRENTLY` cannot run in a transaction; on failure, drop the invalid index and rerun. The deploy fails closed either way. Nothing in Flows retries it automatically.

The upsert is idempotent for one unresolved pair: a second insert with `ON CONFLICT` updates the same row. A plain second `INSERT` of an unresolved row for the same channel and contact raises `IntegrityError` and is not retried here. `LEAST` and `COALESCE` make a repeated upsert keep the earliest `occurred_on` and an already stored `room_uuid`. Mailroom's own retry bounds for Live Desk stay in the Mailroom spec. This release does not implement them.

### Security and Authorization

The trust boundary for the new row is the shared PostgreSQL database. Mailroom's database role already writes `wa_conversation_handover` and `tickets_ticket`. This change adds no database role and no secret. No webhook, HTTP route, Celery task, or RabbitMQ consumer in Flows reads or writes the row, so there is no new parser and no new permission class. `IsAuthenticated` and `AllowAny` are not introduced.

Mailroom re-checks that the contact and the channel belong to `org_id` before it writes. The foreign keys are `ON DELETE PROTECT`, so a row cannot point at a missing org, channel, contact, or ticketer, and deleting those rows is refused while a pending row still references them. The tests that execute the upsert use bound parameters.

## Test Strategy

| Success / acceptance criterion | How this repository proves it |
|--------------------------------|-------------------------------|
| SC-001: no AI reply to the shopper after the attendance opens, other than a reply already in flight | The behavior is proved in Mailroom (`TestSellerMsgEventOpensTicketWithoutBrainOrChannelSend`, `TestSellerMsgEventSecondDoesNotOpenAnotherTicket`, `TestSellerMsgEventLiveDeskDownSkipsBrainAndOpensOnRecovery`). This repository proves the row that test upserts while Live Desk is down: `WASellerRoomPendingTests` in `temba/wa_conversation_handovers/tests.py`. |
| SC-002: a message sent from the app is visible in the room within 10 seconds | Proved in Mailroom and Live Desk. This repository does not receive the message or post the room. `msgs_msg` is not migrated, which is what keeps the echo row Courier already stored. |
| SC-003: number connected in under 5 minutes | Proved in Integrations (the drawer and the 022 funnel). This repository does not connect numbers and adds no test for that clock. |

**Flow coverage**: `WASellerRoomPendingTests` (`TembaTest`) runs after the test database has applied every migration. It uses `self.create_channel`, `self.create_contact`, and `Ticketer.create`. No HTTP client is the entry point, because this slice has no view. The persistence entry points are the ORM, for the constraint, and `django.db.connection.cursor()`, for the upsert Mailroom runs.

- `test_migration_creates_table_and_indexes`: an unresolved row inserts. `pg_indexes.indexdef` for `uq_wa_seller_room_pending` is a unique index on `(channel_id, contact_id)` with `resolved_on IS NULL`. `pg_indexes.indexdef` for `tickets_ticket_seller_attendance` indexes `last_activity_on` and the predicate uses `->>`, key `seller_attendance`, value `whatsapp_business_app`, and `status` equal to `O`. A predicate that uses `->` with a JSON string fails this test.
- `test_second_unresolved_row_rejected`: a second unresolved row for the same channel and contact raises `IntegrityError` inside `transaction.atomic()`. An unresolved row for another channel, or another contact, inserts.
- `test_resolved_row_allows_new_unresolved`: after `resolved_on` is set, a new unresolved row for the same channel and contact inserts. The resolved row remains. One unresolved row is left.
- `test_upsert_keeps_earliest_occurred_on_and_room_uuid`: runs the insert above through the cursor with `%s` placeholders, which is that statement with bound parameters. A later `occurred_on` does not replace an earlier one. An earlier `occurred_on` replaces a later one. A null `room_uuid` does not clear a stored value. A non-null `room_uuid` fills a stored null. `ticketer_id` becomes the inserted value. `created_on` on conflict stays the original value.

**Failure paths covered**: duplicate unresolved insert (`IntegrityError`, row count unchanged); upsert that would move `occurred_on` forward; upsert that would clear `room_uuid`. There is no HTTP refusal path in this slice. Cross-org rejection of a task is Mailroom's test `TestSellerMsgEventRejectsCrossOrgContact`. The `PROTECT` foreign keys are what this database does when a referenced row is missing.

**Stubbed at the boundary**: nothing. The tests use the PostgreSQL test database Django creates. They do not call Live Desk, Courier, the brain, or the Mailroom process CI starts for other suites.

**Gates**: `poetry run coverage run manage.py test temba.wa_conversation_handovers`, clean `./code_check.py`, green `.github/workflows/ci.yml` (`others` runs this app; `api` runs `code_check.py`). No new `# pragma: no cover` and no skipped test.

## Rollout and Rollback

Ship this migration to production before the Mailroom release that reads `wa_seller_room_pending`. Until that binary is deployed, the table and the index are unused. There is no Flows feature flag. The product flag only controls the Connect drawer, which is outside this repository.

Rollback of the Flows application code does not require reversing the migrations. The previous Flows process ignores the new table and the new index. Rollback of the Mailroom binary does not require dropping them either: the previous binary ignores the table, the unique index, and `seller_attendance`.

Do not run the migration reverse, and do not drop the table or the indexes, as the rollback of this release. Dropping them is a later contract, after no deployed Mailroom reads them. Reversing `0027` while Mailroom is scanning the index, or reversing `0002` while Mailroom is upserting, removes the contract that binary uses.

`msgs_msg` and `wa_conversation_handover` are not rewritten, so rollback does not resend echoes and does not drop handover rows.

`WENI-CHANGELOG.md` is not updated. This release has no user-visible behavior in Flows. The Mailroom release that handles `seller_msg_event` records that behavior in its own changelog.

`mailroom_test.dump` is not regenerated here.

## Constitution Alignment

| Principle | How this spec complies | Exception + justification |
|-----------|------------------------|---------------------------|
| I. Version Control and Review | One pull request: the model, two migrations, and the tests. Well under 2,000 changed lines. Merge needs review and a green `.github/workflows/ci.yml`. | none |
| II. Security and Secrets | No new secret, dependency, or credential. The row has no message text. | none |
| III. Observability | No new log and no swallowed exception. A migration failure stays a migration failure in the deploy log. Mailroom's existing ids correlate the rows. | none |
| IV. Versioned Contracts | The new table and the new index are additive. No HTTP, FastAPI, channel-config, or RabbitMQ contract changes. Rollback of the binaries does not drop the schema. | none |
| V. Specification Traceability | Opens with `## Inheritance from Product Spec` in the constitution format. One product spec. Architecture doc is `none`. Cycle is SDD Lite, chosen for this change, not because a product spec is absent. | The constitution says the product spec is tagged before the engineering spec. `git describe --tags --exact-match` on `f43c28db9e910f8029f7528159283653c0cec5f9` finds no tag. The user pinned that commit. The local file `specs/023-wa-coexistence-seller/spec.md` is clean at that commit, and `HEAD` is that commit. Gate 0 of `/speckit.specify` says to pin the commit and say so when no tag matches. The pin in this spec is that full SHA. |
| VI. No Silent Divergence | `Divergences` is `none`. The schema matches the inherited gap (FR-019, BD-001) and the inherited inactivity close (BD-004). Flows not handling the event is the split of the slice, recorded under Scope. | none |
| VII. Commit Messages | Implementation commits use Conventional Commits, imperative, at most 50 characters, one logical change per commit. | none |
| VIII. Changelog Maintenance | No `WENI-CHANGELOG.md` entry. This release adds no user-visible Flows behavior. `CHANGELOG.md` is not rewritten. | none |
| IX. Never Trust the Client | No new external payload is parsed in Flows. The test upsert uses bound parameters. Foreign keys are `PROTECT`. | none |
| X. Fail Gracefully and Predictably | `0002` is transactional. `0027` is non-atomic only because `CREATE INDEX CONCURRENTLY` cannot run in a transaction, and a failed build is dropped and rerun. No external call is made before commit. | none |
| XI. Bounded Retry Over REST | This repository makes no REST call. | none |
| XII. Scalability and Peak Load | Peak is declared above as a per-org peak with its window. The unresolved lookup is the partial unique index. The cron lookup is the partial ticket index. No N+1 and no process-local state. | none |
| XIII. Diagnosable Errors | No new Sentry event. A migration failure carries Django's migration identity in the deploy log and does not attach names, phones, or message text. | none |
| XIV. Tests Exercise Flows | The tests cover the schema use cases through the ORM and the SQL statement, including the constraint failure and both upsert updates. There is no role-gated endpoint in this slice, so there is no unauthenticated or cross-org HTTP refusal to assert here. | none |
| XV. Explicit Over Clever | Index name, predicate, and the upsert statement are written out in the migration and pinned by the test. The config key is not copied into a Python constant, because Flows never writes it and a constant with no reader would be a second source. | none |
| XVI. Contained Changes | No webhook, drawer, flag, handover insert, message migration, or trim change. | none |
| XVII. Explicit, Scoped Authorization | No endpoint is added. No `IsAuthenticated`, `AllowAny`, or empty `permission_classes`. The write stays in Mailroom, which re-checks org scope before the insert. | none |
| XVIII. Code Clarity and Language | Model, migration, tests, and this spec are in English. `whatsapp_business_app` stays the metadata value Mailroom already stores. | none |
| XIX. Proportional Design | One model in the existing app, two migrations, no service class and no signal. The ticket index is raw SQL because that is the predicate Mailroom queries. | none |
| XX. Verification Integrity | Tests hit PostgreSQL. They do not mock the constraint or the upsert. No new `# pragma: no cover`, `# noqa`, or skipped test. | none |
| XXI. Backward-Compatible Data Evolution | Expand-only. Previous Flows and previous Mailroom keep working against the new schema. The ticket index is built with `CONCURRENTLY` so the build does not block ticket writes. Rollback of either binary leaves the table and the indexes in place. | none |
| SDD Lite | The developer asked for SDD Lite. This spec is the constitution check. Implementation reads this file. | The constitution says SDD Full should be used when a change ships a migration or needs Mailroom coordination. Both are true here. Lite stays because the change is the schema in this spec and no Flows behavior: no plan would add a design this file does not already fix. If implementation grows past the model, the two migrations, and `WASellerRoomPendingTests`, promote it with `/speckit.plan` on this same spec. |

## Implementation Decisions

- **Model location**: `WASellerRoomPending` in `temba/wa_conversation_handovers/models.py`. Same app ownership as `WAConversationHandover`. `related_name` is `wa_seller_room_pendings` on org, channel, contact, and ticketer.
- **Primary key**: `bigserial` via `WAConversationHandoversConfig.default_auto_field`. The model does not declare `id`, matching `WAConversationHandover`.
- **`room_uuid`**: `varchar(255) NULL`. Mailroom binds a string or NULL. The column is a character column, not a PostgreSQL `uuid` column.
- **`created_on` default**: Python `default=timezone.now`, plus `ALTER COLUMN created_on SET DEFAULT now()` in `0002`. The insert Mailroom runs passes `NOW()` and does not rely on the default. The default is there because the column contract includes it. On conflict, `created_on` is not assigned.
- **`ON DELETE`**: `PROTECT` on org, channel, and contact, matching `WAConversationHandover`. `PROTECT` on ticketer, matching `Ticket.ticketer`.
- **Ticket index build**: `CREATE INDEX CONCURRENTLY` in a non-atomic migration. The index definition matches the required predicate. `CONCURRENTLY` is the build mode that keeps ticket writes available on `tickets_ticket`.
- **Index not on the model**: `Ticket.Meta.indexes` does not list `tickets_ticket_seller_attendance`. Django 3.2's JSON lookup would record a different predicate, and the next `makemigrations` would try to "fix" it.
- **No Flows writer**: no signal, no view, no admin, no Celery task. `trim_wa_conversation_handovers_task` is unchanged.
- **Dump**: `manage.py mailroom_db` is not run in this change.
- **Cycle**: SDD Lite, as requested. The schema, the upsert, the index predicate, the tests, and the rollout are fixed in this spec.

## Divergences

none

## Open Questions

None.
