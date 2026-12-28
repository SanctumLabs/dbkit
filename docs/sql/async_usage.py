"""Async usage example. Run it with `make run-examples` against the PostgreSQL in docker-compose.yml.

Set ASYNC_DATABASE_URL to use another database. It needs an async driver such as asyncpg, which is a dev
dependency. The example drops and recreates its tables.
"""

import asyncio
import os
from dataclasses import dataclass
from typing import Optional

from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import Mapped

from sanctumlabs_dbkit.exceptions import ModelNotFoundError
from sanctumlabs_dbkit.sql.callbacks import on_commit_async
from sanctumlabs_dbkit.sql.mixins import Base
from sanctumlabs_dbkit.sql.models import BaseModel
from sanctumlabs_dbkit.sql.repository import AsyncRepository
from sanctumlabs_dbkit.sql.session import (
    AsyncSession,
    AsyncSessionLocal,
    async_transaction,
)


# Defining a model
class Customer(BaseModel):
    name: Mapped[str]
    email: Mapped[Optional[str]]


# Using the @async_transaction decorator on a service that holds a `session`
class CustomerService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.customers = AsyncRepository(model=Customer, session=session)

    @async_transaction
    async def register(self, name: str, email: str) -> Customer:
        return await self.customers.create(name=name, email=email)


@dataclass
class AdminUser:
    user_uuid: str


async def main() -> None:
    # Creating an async engine and session

    database_url = os.environ.get(
        "ASYNC_DATABASE_URL",
        "postgresql+asyncpg://sanctumlabs:sanctumlabs@localhost:5432/dbkit-sql",
    )
    engine = create_async_engine(database_url)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)

    AsyncSessionLocal.configure(bind=engine, expire_on_commit=False)

    async with AsyncSessionLocal() as session:
        customers = AsyncRepository(model=Customer, session=session)

        # Creating a model and committing explicitly

        alice = await customers.create(name="Alice", email="alice@example.com")
        await session.commit()

        # Committing implicitly with a transaction block

        async with session.begin():
            bob = await customers.create(name="Bob", email="bob@example.com")

        # Committing with the decorators

        @session.transaction
        async def register_carol() -> Customer:
            return await customers.create(name="Carol", email="carol@example.com")

        await register_carol()
        await CustomerService(session).register("Dave", "dave@example.com")

        # Adding a hook that runs after the outermost transaction commits

        def on_commit_callback(committed: AsyncSession) -> None:
            print("The transaction was committed.")

        on_commit_async(session, on_commit_callback)
        alice.name = "Alice Smith"
        await session.commit()

        # Reading models

        assert await customers.find(alice.uuid) is alice
        print([c.name for c in await customers.list(limit=10)])
        print(len(await customers.all()))
        # 4

        # Soft deleting a model

        await customers.delete(bob.uuid)
        await session.commit()

        assert await customers.find(bob.uuid) is None
        assert await customers.find(bob.uuid, include_deleted=True) is not None

        try:
            await customers.find_or_raise(bob.uuid)
        except ModelNotFoundError:
            print("Bob was deleted.")

        # Tracking who changed a model: set `auth` on the AsyncSession

        setattr(
            session, "auth", AdminUser(user_uuid="685f423f-2cb1-48d1-a36b-c78fe28f9a14")
        )
        alice.email = "alice.smith@example.com"
        await session.commit()
        assert alice.updated_by == "685f423f-2cb1-48d1-a36b-c78fe28f9a14"

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
