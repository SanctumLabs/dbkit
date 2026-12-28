"""
Async Session module contains implementation logic for a database session
"""

import functools
from typing import Any, cast

from sqlalchemy.ext.asyncio import (
    AsyncSession as BaseAsyncSession,
    AsyncSessionTransaction,
    async_sessionmaker,
)

from sanctumlabs_dbkit.sql.session.session import Session
from sanctumlabs_dbkit.sql.session.types import FuncT


# pylint: disable-next=abstract-method
class AsyncSession(BaseAsyncSession):
    """
    Session that subclasses SQLAlchemy Base Session class adding more functionality around a database session
    """

    # Back async sessions with the library's Session so its commit and flush hooks apply
    sync_session_class = Session

    def begin(self, nested: bool = False) -> AsyncSessionTransaction:
        """Begins an async session transaction"""
        if nested or self.in_transaction():
            return super().begin_nested()
        return super().begin()

    def transaction(self, func: FuncT) -> FuncT:
        """
        A decorator to wrap a function within a transaction.

        If we are already within a transaction, a nested transaction will be started.

        Example:

        ```python
        from sanctumlabs_dbkit.sql.session import AsyncSessionLocal

        session = SessionLocal()

        @session.transaction
        async def create_user(payload) -> User:
            user = User(**payload)
            session.add(user)

            return user

        await create_user({"first_name": "Bob"})
        """

        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            async with self.begin():
                return await func(*args, **kwargs)

        return cast(FuncT, wrapper)


def async_transaction(func: FuncT) -> FuncT:
    """
    A decorator to wrap an instance method within a transaction.

    If we are already within a transaction, a nested transaction will be started.

    Example:
    AsyncSessionLocal = async_sessionmaker(class_=AsyncSession)
    """

    @functools.wraps(func)
    async def wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
        if not self.session or not isinstance(self.session, AsyncSession):
            # pylint: disable=broad-exception-raised
            raise Exception(
                "The @transaction decorator requires that an instance variable `session` be set to an instance of "
                "AsyncSession."
            )

        async with self.session.begin():
            return await func(self, *args, **kwargs)

    return cast(FuncT, wrapper)


# pylint: disable-next=invalid-name
AsyncSessionLocal = async_sessionmaker(class_=AsyncSession)
