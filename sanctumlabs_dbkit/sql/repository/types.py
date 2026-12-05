"""Repository model constraints and the shared type variable used by repository APIs."""

from typing import (
    TypeVar,
    Union,
)

from sanctumlabs_dbkit.sql.models import AbstractBaseModel, BaseOutboxEvent

RepositoryBaseModel = Union[AbstractBaseModel, BaseOutboxEvent]

T = TypeVar("T", bound=RepositoryBaseModel)
