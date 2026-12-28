# Upgrading

## 3.0.0: outbox timestamps are `timestamptz`

`BaseOutboxEvent.created` and `BaseOutboxEvent.sent_time` are now `TIMESTAMP WITH TIME ZONE` (`TZDateTime`), like the
`created_at`, `updated_at` and `deleted_at` columns of `BaseModel`. Before, they were `TIMESTAMP WITHOUT TIME ZONE`
while `created` defaulted to a timezone-aware value, which asyncpg rejects, so outbox events could not be saved through
an `AsyncSession` (#490). Both columns now read back as timezone-aware datetimes.

`TZDateTime` now also treats a naive value as UTC when writing it, as it already did when reading. Before, psycopg2 wrote
a naive value in the database session's time zone while asyncpg wrote it as UTC.

### Migrating an existing outbox table

Every table built on `BaseOutboxEvent` needs its two columns altered. Alembic autogenerate detects the type change and
emits `op.alter_column(...)` calls, but not the time zone setting below, so edit the generated migration.

PostgreSQL reads the existing naive values in the time zone of the session that runs the `ALTER`, so set that session to
the time zone the rows were written in:

```python
def upgrade() -> None:
    # The zone the existing rows were written in. See "Finding the time zone" below.
    op.execute("SET LOCAL TIME ZONE 'UTC'")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute(
        "ALTER TABLE outbox_events"
        " ALTER COLUMN created TYPE timestamptz,"
        " ALTER COLUMN sent_time TYPE timestamptz"
    )


def downgrade() -> None:
    op.execute("SET LOCAL TIME ZONE 'UTC'")
    op.execute(
        "ALTER TABLE outbox_events"
        " ALTER COLUMN created TYPE timestamp,"
        " ALTER COLUMN sent_time TYPE timestamp"
    )
```

`SET LOCAL` needs the migration to run in a transaction, which Alembic does on PostgreSQL by default.

**Finding the time zone.** With psycopg2, the old code stored `created` as the wall-clock time in the time zone of the
session that wrote it. Run `SHOW TimeZone;` from the application's own connection, or check its sources: a `timezone`
connection option or `PGTZ` in the application, `ALTER ROLE ... SET timezone` or `ALTER DATABASE ... SET timezone`
(`SELECT * FROM pg_db_role_setting;`), and the server's `timezone` setting. Managed PostgreSQL services and the official
Docker image default to UTC. If rows were written with more than one time zone, one statement cannot convert them all
correctly.

**Locking.** The `ALTER` takes an `ACCESS EXCLUSIVE` lock on the table. When the session time zone is UTC, PostgreSQL
changes only the column type and does not rewrite the table, so the lock is brief. With any other time zone, or with a
`USING` clause, it rewrites the whole table and holds the lock while it does, which blocks producers and the relay for a
large outbox. Deleting rows that have already been sent before migrating keeps that short. `lock_timeout` makes the
migration fail rather than queue behind a long transaction and block everyone else.
