"""
Contains a generic base repository or DAO for access patterns to data for a given database model
"""

from abc import ABCMeta
from typing import (
    Generic,
    Any,
    Optional,
    Sequence,
    Type,
)

from sanctumlabs_dbkit.sql.repository._base import RepositoryQueryMixin
from sanctumlabs_dbkit.sql.repository.types import T
from sanctumlabs_dbkit.sql.session import Session


class BaseRepository(RepositoryQueryMixin[T], Generic[T], metaclass=ABCMeta):
    """
    A base class for implementing a Repository or DAO. This

    ```python
    job_dao = Repository(model=Job, session=session)

    job = job_dao.find("123")
    """

    def __init__(self, model: Type[T], session: Session) -> None:
        """Creates an instance of the Repository"""
        self.model = model
        self.session = session

    def find(self, pk: Any, include_deleted: bool = False) -> Optional[T]:
        """Retrieve a given model given its primary key"""
        statement = self._find_statement(pk, include_deleted)

        return self.session.scalars(statement).first()


class WriteRepository(BaseRepository[T]):
    """
    A base class for implementing write operations on a Repository or DAO.

    ```python
    job_dao = WriteRepository(model=Job, session=session)

    job = job_dao.create("123")
    """

    def create(self, refresh: bool = False, **kwargs: Any) -> T:
        """Creates a new entity

        Args:
            refresh (bool, optional): whether to refresh the model with the data in the return. Defaults to False.

        Returns:
            T: The created model instance
        """
        model_instance = self.model(**kwargs)
        self.session.add(model_instance)

        if refresh:
            self.session.flush()
            self.session.refresh(model_instance)

        return model_instance

    def delete(self, pk: Any) -> None:
        """Deletes a given record with the given primary key"""
        self._check_soft_deletion(pk)
        self._mark_deleted(self.find(pk))


class ReadRepository(BaseRepository[T]):
    """
    A base class for implementing read operations on a Repository or DAO.

    ```python
    job_dao = WriteRepository(model=Job, session=session)

    job = job_dao.find("123")
    """

    def find_or_raise(self, pk: Any, include_deleted: bool = False) -> T:
        """Finds the given entity or raises an exception if the entity can not be found"""
        return self._found_or_raise(self.find(pk, include_deleted), pk)

    def all(self, include_deleted: bool = False) -> Sequence[T]:
        """Retrieves all records for the given model"""
        statement = self.query(include_deleted)

        return self.session.scalars(statement).all()

    def list(
        self, limit: int = 20, offset: int = 0, include_deleted: bool = False
    ) -> Sequence[T]:
        """Returns a list of records for the given database record"""
        statement = self._list_statement(limit, offset, include_deleted)

        return self.session.scalars(statement).all()


class Repository(ReadRepository[T], WriteRepository[T]):
    """
    A base class for implementing a Repository or DAO with both read and write operations.

    ```python
    job_dao = Repository(model=Job, session=session)

    job = job_dao.find("123")
    """
