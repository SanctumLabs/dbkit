from dataclasses import dataclass
from typing import cast

import pytest
from sqlalchemy import Table
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import Mapped

from sanctumlabs_dbkit.sql.callbacks import on_commit_async
from sanctumlabs_dbkit.sql.models import BaseModel
from sanctumlabs_dbkit.sql.session import AsyncSession, AsyncSessionLocal


class AsyncGadget(BaseModel):
    name: Mapped[str | None]


@dataclass
class AuthUser:
    user_uuid: str


@pytest.mark.asyncio
async def test_async_session_runs_on_commit_hooks_with_the_async_session() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(
            lambda c: cast(Table, AsyncGadget.__table__).create(c)
        )

    AsyncSessionLocal.configure(bind=engine)
    calls: list[AsyncSession] = []

    async with AsyncSessionLocal() as session:
        on_commit_async(session, calls.append)
        session.add(AsyncGadget(name="a"))

        assert calls == []
        await session.commit()

    assert calls == [session]
    await engine.dispose()


@pytest.mark.asyncio
async def test_async_session_does_not_run_on_commit_hooks_after_rollback() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    AsyncSessionLocal.configure(bind=engine)
    calls: list[AsyncSession] = []

    async with AsyncSessionLocal() as session:
        await session.begin()
        on_commit_async(session, calls.append)
        await session.rollback()
        await session.commit()

    assert calls == []
    await engine.dispose()


@pytest.mark.asyncio
async def test_async_session_sets_updated_by_from_auth() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(
            lambda c: cast(Table, AsyncGadget.__table__).create(c)
        )

    AsyncSessionLocal.configure(bind=engine)

    async with AsyncSessionLocal() as session:
        setattr(
            session, "auth", AuthUser(user_uuid="685f423f-2cb1-48d1-a36b-c78fe28f9a14")
        )
        gadget = AsyncGadget(name="a")
        session.add(gadget)
        await session.commit()
        await session.refresh(gadget)

        assert gadget.updated_by == "685f423f-2cb1-48d1-a36b-c78fe28f9a14"

    await engine.dispose()
