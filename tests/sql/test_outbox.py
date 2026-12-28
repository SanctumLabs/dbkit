import asyncio
import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import make_url, select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from tests.sql import OutboxEvent
from sanctumlabs_dbkit.sql.session import Session

NAIROBI = timezone(timedelta(hours=3))


def _event(**kwargs: object) -> OutboxEvent:
    return OutboxEvent(
        destination="orders",
        event_type="order_created",
        correlation_id="correlation",
        partition_key="partition",
        payload=b"{}",
        **kwargs,
    )


def test_outbox_timestamp_columns_are_timezone_aware(database_session: Session) -> None:
    rows = database_session.execute(
        text(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_name = :table AND column_name IN ('created', 'sent_time')"
        ),
        {"table": OutboxEvent.__tablename__},
    ).all()

    assert dict(rows) == {
        "created": "timestamp with time zone",
        "sent_time": "timestamp with time zone",
    }


def test_outbox_created_defaults_to_now_in_utc(database_session: Session) -> None:
    database_session.execute(text("SET TIME ZONE 'Africa/Nairobi'"))
    before = datetime.now(timezone.utc)

    event = _event()
    database_session.add(event)
    database_session.commit()
    database_session.expire_all()

    created = database_session.execute(
        select(OutboxEvent.created).where(OutboxEvent.id == event.id)
    ).scalar_one()

    assert created.tzinfo is not None
    assert before <= created <= datetime.now(timezone.utc)


def test_outbox_sent_time_keeps_the_instant_of_aware_and_naive_values(
    database_session: Session,
) -> None:
    database_session.execute(text("SET TIME ZONE 'Africa/Nairobi'"))
    aware = _event(sent_time=datetime(2026, 12, 28, 15, 0, tzinfo=NAIROBI))
    naive = _event(sent_time=datetime(2026, 12, 28, 12, 0))
    database_session.add_all([aware, naive])
    database_session.commit()
    database_session.expire_all()

    expected = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
    assert database_session.get_one(OutboxEvent, aware.id).sent_time == expected
    assert database_session.get_one(OutboxEvent, naive.id).sent_time == expected


def test_outbox_event_can_be_saved_through_an_async_session(
    database_session: Session,
) -> None:
    # database_session creates the tables; the event is then saved through asyncpg (#490).
    async_url = make_url(
        os.environ.get(
            "DATABASE_URL",
            "postgresql+psycopg2://sanctumlabs:sanctumlabs@localhost:5432/dbkit-sql",
        )
    ).set(drivername="postgresql+asyncpg")

    async def save() -> int:
        engine = create_async_engine(async_url)
        try:
            async with AsyncSession(engine) as session:
                event = _event(sent_time=datetime(2026, 12, 28, 15, 0, tzinfo=NAIROBI))
                session.add(event)
                await session.flush()
                event_id = event.id
                assert event_id is not None
                await session.commit()
                return event_id
        finally:
            await engine.dispose()

    event_id = asyncio.run(save())

    stored = database_session.get_one(OutboxEvent, event_id)
    assert stored.sent_time == datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
