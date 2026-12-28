"""
Contains a generic base async repository or DAO for access patterns to data for a given database model
"""

from typing import (
    Generic,
    Any,
    Optional,
    Sequence,
    Type,
)

from sanctumlabs_dbkit.sql.session.async_session import AsyncSession
from sanctumlabs_dbkit.sql.repository._base import RepositoryQueryMixin
from sanctumlabs_dbkit.sql.repository.types import T


class AsyncBaseRepository(RepositoryQueryMixin[T], Generic[T]):
    """
    A base class for implementing an async Repository or DAO.

    ```python
    job_dao = AsyncRepository(model=Job, session=async_session)

    job = await job_dao.find("123")
    """

    def __init__(self, model: Type[T], session: AsyncSession) -> None:
        """Creates an instance of the Repository"""
        self.model = model
        self.session = session

    async def find(self, pk: Any, include_deleted: bool = False) -> Optional[T]:
        """Retrieve a given model given its primary key"""
        statement = self._find_statement(pk, include_deleted)
        scalars = await self.session.scalars(statement)

        return scalars.first()


class AsyncWriteRepository(AsyncBaseRepository[T]):
    """
    A base class for implementing an async write Repository or DAO for performing write operations.

    ```python
    job_repo = AsyncWriteRepository(model=Job, session=async_session)

    job = await job_repo.create(name="123")
    """

    async def create(self, refresh: bool = False, **kwargs: Any) -> T:
        """Creates a new entity

        Args:
            refresh (bool, optional): whether to refresh the model with the data in the return. Defaults to False.

        Returns:
            T: The created model instance
        """
        model_instance = self.model(**kwargs)
        self.session.add(model_instance)

        if refresh:
            await self.session.flush()
            await self.session.refresh(model_instance)

        return model_instance

    async def delete(self, pk: Any) -> None:
        """Deletes a given record with the given primary key"""
        self._check_soft_deletion(pk)
        self._mark_deleted(await self.find(pk))


class AsyncReadRepository(AsyncBaseRepository[T]):
    """
    A base class for implementing an async read Repository or DAO for performing read operations.

    ```python
    job_dao = AsyncReadRepository(model=Job, session=async_session)

    job = await job_dao.find("123")
    """

    async def find_or_raise(self, pk: Any, include_deleted: bool = False) -> T:
        """Finds the given entity or raises an exception if the entity can not be found"""
        return self._found_or_raise(await self.find(pk, include_deleted), pk)

    async def all(self, include_deleted: bool = False) -> Sequence[T]:
        """Retrieves all records for the given model"""
        scalars = await self.session.scalars(self.query(include_deleted))

        return scalars.all()

    async def list(
        self, limit: int = 20, offset: int = 0, include_deleted: bool = False
    ) -> Sequence[T]:
        """Returns a list of records for the given database record"""
        statement = self._list_statement(limit, offset, include_deleted)
        scalars = await self.session.scalars(statement)

        return scalars.all()


class AsyncRepository(AsyncReadRepository[T], AsyncWriteRepository[T]):
    """
    A base class for implementing an async Repository or DAO with both read and write operations.

    ```python
    job_dao = AsyncRepository(model=Job, session=async_session)

    job = await job_dao.find("123")
    """
