from datetime import UTC, datetime
from typing import Any, cast

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from sanctumlabs_dbkit.sql.repository.async_repository import AsyncWriteRepository
from sanctumlabs_dbkit.sql.session.async_session import AsyncSession, async_transaction


@pytest.mark.asyncio
async def test_async_transaction_decorator_executes_and_awaits() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    session_maker = async_sessionmaker(class_=AsyncSession, bind=engine)
    async with session_maker() as session:

        class Dummy:
            def __init__(self, session: AsyncSession) -> None:
                self.session = session

            @async_transaction
            async def do_work(self) -> str:
                return "done"

        dummy = Dummy(session)
        result = await dummy.do_work()
        assert result == "done"


@pytest.mark.asyncio
async def test_async_transaction_raises_when_no_session() -> None:
    class Dummy:
        def __init__(self, session: AsyncSession | None) -> None:
            self.session = session

        @async_transaction
        async def do_work(self) -> str:
            return "done"

    dummy = Dummy(None)
    with pytest.raises(Exception, match="requires that an instance variable `session`"):
        await dummy.do_work()


@pytest.mark.asyncio
async def test_async_session_transaction_decorator_accepts_function() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    session_maker = async_sessionmaker(class_=AsyncSession, bind=engine)
    async with session_maker() as session:

        @session.transaction
        async def my_task() -> int:
            return 123

        assert await my_task() == 123


@pytest.mark.asyncio
async def test_delete_sets_timezone_aware() -> None:
    # Make a fake model and repo with overridden find()
    # Use a plain fake model and force the repository to treat it as soft-deletable
    class FakeModel:
        pk = "id"
        created_at = None
        deleted_at: datetime | None = None

        @classmethod
        def not_deleted_value(cls) -> None:
            return None

    class DummyRepo(AsyncWriteRepository):
        async def find(self, pk: Any, include_deleted: bool = False) -> Any:
            inst = FakeModel()
            return inst

    repo = DummyRepo(model=cast(Any, FakeModel), session=cast(Any, None))
    # Force soft-deletion support for testing
    setattr(repo, "_supports_soft_deletion", lambda model: True)

    # Ensure delete mutates a persistent instance
    persistent = FakeModel()

    async def persistent_find(pk: Any, include_deleted: bool = False) -> Any:
        return persistent

    setattr(repo, "find", persistent_find)
    await repo.delete("x")
    assert persistent.deleted_at is not None
    assert persistent.deleted_at.tzinfo == UTC
