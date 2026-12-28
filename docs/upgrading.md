# Upgrading

## 3.0.0: outbox timestamps are `timestamptz`

`BaseOutboxEvent.created` and `BaseOutboxEvent.sent_time` are now `TIMESTAMP WITH TIME ZONE` (`TZDateTime`), like the
`created_at`, `updated_at` and `deleted_at` columns of `BaseModel`. Before, they were `TIMESTAMP WITHOUT TIME ZONE`
while `created` defaulted to a timezone-aware value, which asyncpg rejects, so outbox events could not be saved through
an `AsyncSession` (#490). Both columns now read back as timezone-aware datetimes.

`TZDateTime` now also treats a naive value as UTC when writing it, as it already did when reading. Before, psycopg2 wrote
a naive value in the database session's time zone while asyncpg wrote it as UTC.

### Migrating an existing outbox table

Every table built on `BaseOutboxEvent` needs both columns altered. Alembic autogenerate detects the type change and
emits `op.alter_column(...)` calls, but it cannot know what time zone the existing values are in, so edit the generated
migration.

PostgreSQL converts a `timestamp` value to `timestamptz` by reading it in a time zone: the one named in a
`USING ... AT TIME ZONE` clause, or otherwise the time zone of the session running the `ALTER`. Use the zone each
column's values were actually written in. **The two columns can differ**, so find each one separately.

#### Finding each column's time zone

`created` was always written by the library as a timezone-aware value, which psycopg2 stored as the wall-clock time in
the time zone of the database session that wrote it. That zone is what `SHOW TimeZone;` returns on the application's
own connection. It comes from a `timezone` connection option or `PGTZ` in the application, `ALTER ROLE ... SET timezone`
or `ALTER DATABASE ... SET timezone` (`SELECT * FROM pg_db_role_setting;`), or the server's `timezone` setting.
Managed PostgreSQL services and the official Docker image default to UTC. To confirm it from the data, compare the
newest row with the current UTC time just after the application writes an event:

```sql
SELECT max(created) AS newest_created, now() AT TIME ZONE 'UTC' AS utc_now FROM outbox_events;
```

`sent_time` holds whatever the application assigned, so check the code that sets it:

| The application set `sent_time` to | Stored as |
|---|---|
| a timezone-aware value, such as `datetime.now(timezone.utc)` | the session time zone, like `created` |
| a naive UTC value, such as `datetime.utcnow()` | UTC |
| a naive local value, such as `datetime.now()` | the application server's local time zone |

To confirm it from the data, compare it with `created`. A relay usually sends an event within seconds or minutes, so a
gap of a whole number of hours means the two columns are in different zones; the gap is the difference between them:

```sql
SELECT id, created, sent_time, sent_time - created AS gap
FROM outbox_events WHERE sent_time IS NOT NULL ORDER BY id DESC LIMIT 20;
```

If the time zone changed while the application was writing rows, no single statement converts all of them correctly.

#### When both columns are in the same zone

Set the session to that zone and alter both columns without a `USING` clause:

```python
def upgrade() -> None:
    op.execute("SET LOCAL TIME ZONE 'UTC'")  # the zone both columns were written in
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute(
        "ALTER TABLE outbox_events"
        " ALTER COLUMN created TYPE timestamptz,"
        " ALTER COLUMN sent_time TYPE timestamptz"
    )
```

#### When the columns are in different zones

Give each column its own zone:

```python
def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute(
        "ALTER TABLE outbox_events"
        " ALTER COLUMN created TYPE timestamptz USING created AT TIME ZONE 'Africa/Nairobi',"
        " ALTER COLUMN sent_time TYPE timestamptz USING sent_time AT TIME ZONE 'UTC'"
    )
```

#### Downgrade

```python
def downgrade() -> None:
    op.execute("SET LOCAL TIME ZONE 'UTC'")
    op.execute(
        "ALTER TABLE outbox_events"
        " ALTER COLUMN created TYPE timestamp,"
        " ALTER COLUMN sent_time TYPE timestamp"
    )
```

This stores both columns as UTC wall-clock times, which is what 2.x wrote with a UTC session.

`SET LOCAL` needs the migration to run in a transaction, which Alembic does on PostgreSQL by default.

#### Locking

The `ALTER` takes an `ACCESS EXCLUSIVE` lock on the table, which blocks producers and the relay. When the session time
zone is UTC and there is no `USING` clause, PostgreSQL changes only the column types and does not rewrite the table, so
the lock is brief. Any other session time zone, or any `USING` clause, rewrites the whole table and holds the lock
while it does. Deleting rows that have already been sent before migrating keeps that short. `lock_timeout` makes the
migration fail rather than queue behind a long transaction and block everyone else.
