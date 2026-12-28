"""Repository model constraints and the shared type variable used by repository APIs."""

from typing import (
    TypeVar,
)

from sanctumlabs_dbkit.sql.models import AbstractBaseModel, BaseOutboxEvent

RepositoryBaseModel = AbstractBaseModel | BaseOutboxEvent

T = TypeVar("T", bound=RepositoryBaseModel)
