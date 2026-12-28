"""Shared, I/O-free behaviour for the sync and async repositories.

Everything here builds statements, coerces values or raises errors. Executing statements is left to
the sync and async classes, which differ only in whether they await the session.
"""

from datetime import datetime, timezone
from typing import Any, Generic, Optional, Type, TypeGuard, cast
from uuid import UUID

from sqlalchemy import ColumnElement, Select, Uuid, select

from sanctumlabs_dbkit.exceptions import (
    ModelNotFoundError,
    UnsupportedModelOperationError,
)
from sanctumlabs_dbkit.sql.models import AbstractBaseModel
from sanctumlabs_dbkit.sql.repository.types import T


# pylint: disable=too-few-public-methods
class RepositoryQueryMixin(Generic[T]):
    """Provide shared model queries, primary-key handling and soft-deletion rules."""

    model: Type[T]

    @staticmethod
    def _supports_soft_deletion(model: Type[T]) -> TypeGuard[Type[AbstractBaseModel]]:
        """Return whether model supports the library's soft-deletion contract."""
        return issubclass(model, AbstractBaseModel)

    def query(self, include_deleted: bool = False) -> Select:
        """Select model rows, excluding soft-deleted rows unless requested."""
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

    def _find_statement(self, pk: Any, include_deleted: bool) -> Select:
        """Select the single row with the given primary key."""
        pk = self._coerce_pk(pk)
        pk_column = cast(ColumnElement, getattr(self.model, self.model.pk))

        return self.query(include_deleted).where(pk_column == pk).limit(1)

    def _list_statement(self, limit: int, offset: int, include_deleted: bool) -> Select:
        """Select a page of rows, newest first, breaking ties on the primary key."""
        secondary = getattr(self.model, self.model.pk)

        return (
            self.query(include_deleted)
            .order_by(self.model.created_at.desc(), secondary.asc())
            .limit(limit)
            .offset(offset)
        )

    def _found_or_raise(self, entity: Optional[T], pk: Any) -> T:
        """Return entity, or raise ModelNotFoundError when it is missing."""
        if not entity:
            raise ModelNotFoundError(
                f"The model {self.model.__name__} {pk} does not exist"
            )

        return entity

    def _check_soft_deletion(self, pk: Any) -> None:
        """Raise UnsupportedModelOperationError when the model cannot be soft deleted."""
        if not self._supports_soft_deletion(self.model):
            raise UnsupportedModelOperationError(
                f"The model {self.model.__name__} {pk} does not support soft deletion."
            )

    @staticmethod
    def _mark_deleted(entity: Optional[T]) -> None:
        """Soft delete entity, if there is one."""
        if entity:
            cast(AbstractBaseModel, entity).deleted_at = datetime.now(timezone.utc)
