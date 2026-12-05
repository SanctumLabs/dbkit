"""
Contains a generic base repository or DAO for access patterns to data for a given database model
"""

from abc import ABCMeta
from datetime import datetime, timezone
from typing import (
    Generic,
    Any,
    Optional,
    Sequence,
    Type,
    cast,
)
from uuid import UUID

try:
    from typing import TypeGuard  # type: ignore
except Exception:
    from typing_extensions import TypeGuard  # type: ignore

from sqlalchemy import ColumnElement, Select, Uuid, select

from sanctumlabs_dbkit.exceptions import ModelNotFoundError
from sanctumlabs_dbkit.exceptions import UnsupportedModelOperationError
from sanctumlabs_dbkit.sql.models import AbstractBaseModel
from sanctumlabs_dbkit.sql.repository.types import T
from sanctumlabs_dbkit.sql.session import Session


class Repository(Generic[T]):
    """
    A base class for implementing a Repository or DAO.

    ```python
    job_dao = Repository(model=Job, session=session)

    job = job_dao.find("123")
    """

    def __init__(self, model: Type[T], session: Session) -> None:
        """Creates an instance of the Repository"""
        self.model = model
        self.session = session

    @staticmethod
    def _supports_soft_deletion(model: Type[T]) -> TypeGuard[Type[AbstractBaseModel]]:
        """
        Indicates if the provided model supports soft deletion (has a 'deleted_at' column). This function
        takes in an argument due to mypy typeguarding requirements, and is thus static.
        """
        return issubclass(model, AbstractBaseModel)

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

    def query(self, include_deleted: bool = False) -> Select:
        """Returns a select query with the model including deleted records if the include_deleted is set to True"""
        selectable = select(self.model)

        if not include_deleted and self._supports_soft_deletion(self.model):
            selectable = selectable.where(
                self.model.deleted_at == self.model.not_deleted_value()
            )

        return selectable

    def _coerce_pk(self, pk: Any) -> Any:
        """Coerce string PKs to UUID objects when appropriate to satisfy DB column processors."""
        pk_column = getattr(self.model, self.model.pk)
        if isinstance(pk, str) and isinstance(pk_column.type, Uuid):
            try:
                return UUID(pk)
            except ValueError:
                return pk
        return pk

    def find(self, pk: Any, include_deleted: bool = False) -> Optional[T]:
        """Retrieve a given model given its primary key"""
        pk = self._coerce_pk(pk)
        pk_column = cast(ColumnElement, getattr(self.model, self.model.pk))

        statement = self.query(include_deleted).where(pk_column == pk).limit(1)

        return self.session.scalars(statement).first()

    def find_or_raise(self, pk: Any, include_deleted: bool = False) -> T:
        """Finds the given entity or raises an exception if the entity can not be found"""
        entity = self.find(pk, include_deleted)

        if not entity:
            raise ModelNotFoundError(
                f"The model {self.model.__name__} {pk} does not exist"
            )

        return entity

    def all(self, include_deleted: bool = False) -> Sequence[T]:
        """Retrieves all records for the given model"""
        statement = self.query(include_deleted)

        return self.session.scalars(statement).all()

    def delete(self, pk: Any) -> None:
        """Deletes a given record with the given primary key"""
        if not self._supports_soft_deletion(self.model):
            raise UnsupportedModelOperationError(
                f"The model {self.model.__name__} {pk} does not support soft deletion."
            )

        # Cast here as mypy type narrowing doesn't infer the type of entity
        # correctly
        entity = cast(AbstractBaseModel, self.find(pk))

        if entity:
            entity.deleted_at = datetime.now(timezone.utc)

    def list(
        self, limit: int = 20, offset: int = 0, include_deleted: bool = False
    ) -> Sequence[T]:
        """Returns a list of records for the given database record"""
        # Order by created_at DESC, with a deterministic secondary ordering.
        # Prefer `email` if the model has it (useful for User), otherwise fall back to PK.
        secondary = getattr(self.model, "email", None) or getattr(self.model, self.model.pk)

        statement = (
            self.query(include_deleted)
            .order_by(self.model.created_at.desc(), secondary.asc())
            .limit(limit)
            .offset(offset)
        )

        return self.session.scalars(statement).all()


class BaseRepository(Generic[T], metaclass=ABCMeta):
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

    @staticmethod
    def _supports_soft_deletion(model: Type[T]) -> TypeGuard[Type[AbstractBaseModel]]:
        """
        Indicates if the provided model supports soft deletion (has a 'deleted_at' column). This function
        takes in an argument due to mypy type guarding requirements, and is thus static.
        """
        return issubclass(model, AbstractBaseModel)

    def query(self, include_deleted: bool = False) -> Select:
        """Returns a select query with the model including deleted records if the include_deleted is set to True"""
        selectable = select(self.model)

        if not include_deleted and self._supports_soft_deletion(self.model):
            selectable = selectable.where(
                self.model.deleted_at == self.model.not_deleted_value()
            )

        return selectable

    def _coerce_pk(self, pk: Any) -> Any:
        """Coerce string PKs to UUID objects when appropriate to satisfy DB column processors."""
        pk_column = getattr(self.model, self.model.pk)
        if isinstance(pk, str) and isinstance(pk_column.type, Uuid):
            try:
                return UUID(pk)
            except ValueError:
                return pk
        return pk

    def find(self, pk: Any, include_deleted: bool = False) -> Optional[T]:
        """Retrieve a given model given its primary key"""
        pk = self._coerce_pk(pk)
        pk_column = cast(ColumnElement, getattr(self.model, self.model.pk))

        statement = self.query(include_deleted).where(pk_column == pk).limit(1)

        return self.session.scalars(statement).first()


class WriteRepository(BaseRepository, Generic[T]):
    """
    A base class for implementing write operations on a Repository or DAO.

    ```python
    job_dao = WriteRepository(model=Job, session=session)

    job = job_dao.create("123")
    """

    def __init__(self, model: Type[T], session: Session) -> None:
        """Creates an instance of the WriteRepository"""
        super().__init__(model, session)
        self.model = model
        self.session = session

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

        return cast(T, model_instance)

    def delete(self, pk: Any) -> None:
        """Deletes a given record with the given primary key"""
        if not self._supports_soft_deletion(self.model):
            raise UnsupportedModelOperationError(
                f"The model {self.model.__name__} {pk} does not support soft deletion."
            )

        # Cast here as mypy type narrowing doesn't infer the type of entity
        # correctly
        entity = cast(AbstractBaseModel, self.find(pk))

        if entity:
            entity.deleted_at = datetime.now(timezone.utc)


class ReadRepository(BaseRepository, Generic[T]):
    """
    A base class for implementing read operations on a Repository or DAO.

    ```python
    job_dao = WriteRepository(model=Job, session=session)

    job = job_dao.find("123")
    """

    def __init__(self, model: Type[T], session: Session) -> None:
        """Creates an instance of the ReadRepository"""
        super().__init__(model, session)
        self.model = model
        self.session = session

    def find_or_raise(self, pk: Any, include_deleted: bool = False) -> T:
        """Finds the given entity or raises an exception if the entity can not be found"""
        entity = self.find(pk, include_deleted)

        if not entity:
            raise ModelNotFoundError(
                f"The model {self.model.__name__} {pk} does not exist"
            )

        return entity

    def all(self, include_deleted: bool = False) -> Sequence[T]:
        """Retrieves all records for the given model"""
        statement = self.query(include_deleted)

        return self.session.scalars(statement).all()

    def list(
        self, limit: int = 20, offset: int = 0, include_deleted: bool = False
    ) -> Sequence[T]:
        """Returns a list of records for the given database record"""
        # Order by created_at DESC, with a deterministic secondary ordering.
        # Prefer `email` if the model has it (useful for User), otherwise fall back to PK.
        secondary = getattr(self.model, "email", None) or getattr(self.model, self.model.pk)

        statement = (
            self.query(include_deleted)
            .order_by(self.model.created_at.desc(), secondary.asc())
            .limit(limit)
            .offset(offset)
        )

        return self.session.scalars(statement).all()
