from typing import Any, cast
from uuid import UUID

import pytest
from sqlalchemy import Uuid, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from sanctumlabs_dbkit.sql.repository import (
    AsyncBaseRepository,
    AsyncRepository,
    BaseRepository,
    Repository,
)


class PrimaryKeyTestBase(DeclarativeBase):
    pass


class UUIDPrimaryKeyModel(PrimaryKeyTestBase):
    __tablename__ = "uuid_primary_key_test"

    pk = "id"
    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)


class StringPrimaryKeyModel(PrimaryKeyTestBase):
    __tablename__ = "string_primary_key_test"

    pk = "id"
    id: Mapped[str] = mapped_column(String, primary_key=True)


REPOSITORY_TYPES = [
    pytest.param(Repository, id="repository"),
    pytest.param(BaseRepository, id="base-repository"),
    pytest.param(AsyncRepository, id="async-repository"),
    pytest.param(AsyncBaseRepository, id="async-base-repository"),
]


@pytest.mark.parametrize("repository_type", REPOSITORY_TYPES)
def test_pk_coercion_only_converts_uuid_primary_keys(
    repository_type: type[Any],
) -> None:
    pk = "45a09352-4af5-4e46-a20e-29640cfd73dd"
    uuid_repository = repository_type(UUIDPrimaryKeyModel, cast(Any, None))
    string_repository = repository_type(StringPrimaryKeyModel, cast(Any, None))

    assert uuid_repository._coerce_pk(pk) == UUID(pk)
    assert string_repository._coerce_pk(pk) == pk
