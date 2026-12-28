import json
import os
from collections.abc import Generator
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

import pytest
from pydantic import BaseModel as PydanticBaseModel
from sqlalchemy import create_engine

from sanctumlabs_dbkit.sql import SessionLocal
from sanctumlabs_dbkit.sql.models import Base
from sanctumlabs_dbkit.sql.session import Session
from tests.sql import Business, Card, User


def pydantic_json_serializer(value: Any) -> str:
    def default(obj: Any) -> Any:
        if isinstance(obj, PydanticBaseModel):
            return obj.model_dump(mode="json")

        if isinstance(obj, Decimal):
            if obj == obj.to_integral_value():
                return int(obj)

            return float(obj)

        raise TypeError(
            f"Object of type {obj.__class__.__name__} is not JSON serializable"
        )

    return json.dumps(value, default=default)


@pytest.fixture
def database_session() -> Generator[Session, Any, None]:
    database_url = os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg2://sanctumlabs:sanctumlabs@localhost:5432/dbkit-sql",
    )

    engine = create_engine(database_url, json_serializer=pydantic_json_serializer)

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    SessionLocal.configure(bind=engine)

    session = SessionLocal()

    try:
        session.add_all(
            [
                User(
                    uuid=UUID("45a09352-4af5-4e46-a20e-29640cfd73dd"),
                    first_name="John",
                    last_name="Doe",
                    email="j.doe@sanctumlabs.com",
                ),
                User(
                    uuid=UUID("5b6b1ad2-3c4d-4e5f-8a9b-0c1d2e3f4a5b"),
                    first_name="Jane",
                    last_name="Doe",
                    email="jane.doe@sanctumlabs.com",
                    is_admin=True,
                ),
                User(
                    uuid=UUID("9c809286-9aa8-4863-bb03-645c3bc065ce"),
                    first_name="Mr",
                    last_name="Robot",
                    email="mr.robot@sanctumlabs.com",
                    deleted_at=datetime.now(UTC),
                ),
                Business(name="SanctumLabs"),
                Business(name="RusticW olf", is_active=False),
                Card(
                    uuid=UUID("f0bbf5dd-0b9e-45a3-8bbf-412cd7fadf89"),
                    number="12345",
                ),
                Card(
                    uuid=UUID("89fbad38-aedb-491a-a579-ed0a69a9e7d6"),
                    number="67890",
                    deleted_at=datetime.now(UTC),
                ),
            ]
        )
        session.commit()

        yield session
    finally:
        session.close()

    Base.metadata.drop_all(bind=engine)
