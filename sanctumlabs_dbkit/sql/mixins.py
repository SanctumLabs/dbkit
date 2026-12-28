"""
Contains mixins that can be included in classes to add more functionality
"""

from typing import Any, Optional
from datetime import datetime, timezone
from uuid import UUID, uuid4
from sqlalchemy import DateTime, Dialect, func, BIGINT, Identity
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, declared_attr
from sqlalchemy.dialects.postgresql import UUID as UUIDType
from sqlalchemy.types import TypeDecorator
import inflection


# pylint: disable=abstract-method,too-many-ancestors
class TZDateTime(TypeDecorator):
    """TypeDecorator that ensures datetimes returned from DB are timezone-aware (UTC).

    SQLite stores datetimes without timezone info; this decorator attaches UTC tzinfo when missing.
    Naive values are treated as UTC when written too, so every driver stores the same instant: otherwise
    psycopg2 reads a naive value in the database session's time zone while asyncpg treats it as UTC.
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(
        self, value: Optional[datetime], dialect: Dialect
    ) -> Optional[datetime]:
        if value is None:
            return None
        if value.utcoffset() is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def process_result_value(self, value: Any, dialect: Dialect) -> Any:
        if isinstance(value, datetime) and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


_NOT_DELETED: datetime = datetime(1970, 1, 1, 0, 0, 1, 0, timezone.utc)


# pylint: disable=too-few-public-methods
class Base(DeclarativeBase):
    """
    Base class for database models
    """


# pylint: disable=too-few-public-methods
class UUIDPrimaryKeyMixin:
    """
    Primary Key Mixin that sets a UUID column as a primary key with the type set to a UUID V4
    """

    uuid: Mapped[UUID] = mapped_column(
        UUIDType(as_uuid=True), primary_key=True, default=uuid4, nullable=False
    )


# pylint: disable=too-few-public-methods
class TimestampColumnsMixin:
    """
    Timestamp Column mixin that adds timestamp columns to a table
    """

    # pylint: disable=not-callable
    created_at: Mapped[Optional[datetime]] = mapped_column(
        TZDateTime(timezone=True), server_default=func.now(), index=True
    )
    # pylint: disable=not-callable
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        TZDateTime(timezone=True), onupdate=func.now(), index=True
    )


class SoftDeletedMixin:
    """
    A class var to indicate whether to use a timestamp (1970-01-01 00:00:01+00:00) for the 'not deleted' value of the
    'deleted_at' column for the model. Subclass models can override this and set to False to use a 'null' for 'not
    deleted' instead.
    Stores a timestamp of when a record was deleted
    """

    use_timestamp_as_not_deleted = True

    @classmethod
    def not_deleted_value(cls) -> Optional[datetime]:
        """Used to indicated whether a record has been deleted by returning the date of deletion"""
        return _NOT_DELETED if cls.use_timestamp_as_not_deleted else None

    @declared_attr
    def deleted_at(self) -> Mapped[Optional[datetime]]:
        """Returns the date of the deleted record"""
        return mapped_column(TZDateTime(timezone=True), default=self.not_deleted_value())


class AuditedMixin:
    """
    Mixin that contains audit information regarding database records, such as who updated a record
    """

    updated_by: Mapped[Optional[str]]


class TableNameMixin:
    """
    Mixin that creates the table names of a database
    """

    @declared_attr.directive
    def __tablename__(self) -> str:
        """Table names are snake case plural, for example shipping_records"""
        return inflection.pluralize(inflection.underscore(self.__name__))  # type: ignore[attr-defined]  # ty:ignore[missing-attribute]


class BigIntIdentityMixin:
    """
    A mixin to provide an auto-incrementing bigint primary key column.

    NOTE: usage of this mixin for primary key column purposes is discouraged and should only be used for special
          cases (e.g. outbox spooler). The UUIDPrimaryKeyMixin is what should typically be used instead (via the
          BaseModel class)
    """

    id: Mapped[Optional[int]] = mapped_column(
        Identity(start=1, cycle=False), primary_key=True, nullable=False, type_=BIGINT
    )

    pk: str = "id"
