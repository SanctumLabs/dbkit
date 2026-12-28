from datetime import datetime, timedelta, timezone

from sqlalchemy import Column, MetaData, Table, create_engine, select, text
from tests.sql import Card, User
from sanctumlabs_dbkit.sql.repository import Repository
from sanctumlabs_dbkit.sql.session import Session
from sanctumlabs_dbkit.sql.mixins import TZDateTime


def test_soft_deleted_mixin_subclasses_can_override_deleted_at(
    database_session: Session,
) -> None:
    card_reader_repo = Repository(model=Card, session=database_session)

    card_reader = card_reader_repo.find("f0bbf5dd-0b9e-45a3-8bbf-412cd7fadf89")

    assert isinstance(card_reader, Card)
    assert card_reader.deleted_at is None


def test_soft_deleted_mixin_defaults_to_timestamp_deleted_at(
    database_session: Session,
) -> None:
    user_repo = Repository(model=User, session=database_session)

    user = user_repo.find_or_raise("45a09352-4af5-4e46-a20e-29640cfd73dd")

    assert user.deleted_at == datetime(1970, 1, 1, 0, 0, 1, 0, timezone.utc)


def test_tz_datetime_preserves_non_utc_instants_in_sqlite() -> None:
    engine = create_engine("sqlite:///:memory:")
    metadata = MetaData()
    table = Table(
        "tz_datetime_test",
        metadata,
        Column("value", TZDateTime(timezone=True)),
    )
    metadata.create_all(engine)
    original = datetime(2026, 12, 5, 15, 0, tzinfo=timezone(timedelta(hours=-5)))

    with engine.begin() as connection:
        connection.execute(table.insert().values(value=original))
        restored = connection.execute(select(table.c.value)).scalar_one()

    assert restored == original.astimezone(timezone.utc)
    assert restored.tzinfo == timezone.utc


def test_tz_datetime_treats_naive_values_as_utc_whatever_the_session_time_zone(
    database_session: Session,
) -> None:
    database_session.execute(text("SET TIME ZONE 'Africa/Nairobi'"))

    card = Card(number="11111", deleted_at=datetime(2026, 12, 28, 12, 0))
    database_session.add(card)
    database_session.commit()
    database_session.expire_all()

    assert database_session.get_one(Card, card.uuid).deleted_at == datetime(
        2026, 12, 28, 12, 0, tzinfo=timezone.utc
    )
