"""Shared query and soft-deletion behavior for sync and async repositories."""

from typing import Generic, Type

try:
    from typing import TypeGuard
except Exception:
    from typing_extensions import TypeGuard

from sqlalchemy import Select, select

from sanctumlabs_dbkit.sql.models import AbstractBaseModel
from sanctumlabs_dbkit.sql.repository.types import T


class RepositoryQueryMixin(Generic[T]):
    """Provide shared model queries and soft-deletion filtering."""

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
