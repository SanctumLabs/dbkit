"""Behaviour shared by every sync and async repository class.

Each test runs against every class that exposes the method under test, so the sync and async
implementations (and the combined and split read/write classes) are held to one contract.
"""

import inspect
import os
import re
from collections.abc import AsyncGenerator, Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
import pytest_asyncio
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from sanctumlabs_dbkit.exceptions import (
    ModelNotFoundError,
    UnsupportedModelOperationError,
)
from sanctumlabs_dbkit.sql.models import BaseOutboxEvent
from sanctumlabs_dbkit.sql.repository import (
    AsyncBaseRepository,
    AsyncReadRepository,
    AsyncRepository,
    AsyncWriteRepository,
    BaseRepository,
    ReadRepository,
    Repository,
    WriteRepository,
)
from sanctumlabs_dbkit.sql.session import AsyncSession, Session
from tests.sql import Card, User


class ContractOutboxEvent(BaseOutboxEvent):
    """An outbox model: bigint primary key, `created_at` synonym and no soft deletion"""

    __tablename__ = "contract_outbox_event"


JOHN = "45a09352-4af5-4e46-a20e-29640cfd73dd"
JANE = "5b6b1ad2-3c4d-4e5f-8a9b-0c1d2e3f4a5b"
ROBOT = "9c809286-9aa8-4863-bb03-645c3bc065ce"
DELETED_CARD = "89fbad38-aedb-491a-a579-ed0a69a9e7d6"
MISSING = "ad228d65-c97e-4b46-b842-ae9b05be42cd"

ASYNC_TYPES = {
    AsyncRepository,
    AsyncBaseRepository,
    AsyncReadRepository,
    AsyncWriteRepository,
}

FIND_TYPES: list[Any] = [
    Repository,
    BaseRepository,
    ReadRepository,
    WriteRepository,
    AsyncRepository,
    AsyncBaseRepository,
    AsyncReadRepository,
    AsyncWriteRepository,
]
READ_TYPES: list[Any] = [
    Repository,
    ReadRepository,
    AsyncRepository,
    AsyncReadRepository,
]
WRITE_TYPES: list[Any] = [
    Repository,
    WriteRepository,
    AsyncRepository,
    AsyncWriteRepository,
]


def _ids(types: Sequence[Any]) -> list[Any]:
    return [pytest.param(t, id=t.__name__) for t in types]


async def resolve(value: Any) -> Any:
    """Await the result of an async repository call; pass a sync result through"""
    if inspect.isawaitable(value):
        return await value
    return value


@pytest_asyncio.fixture
async def async_database_session(
    database_session: Session,
) -> AsyncGenerator[AsyncSession, None]:
    """An async session on the same database the sync fixture seeded"""
    url = make_url(
        os.environ.get(
            "DATABASE_URL",
            "postgresql+psycopg2://sanctumlabs:sanctumlabs@localhost:5432/dbkit-sql",
        )
    ).set(drivername="postgresql+asyncpg")
    engine = create_async_engine(url)
    session = AsyncSession(bind=engine, expire_on_commit=False)

    try:
        yield session
    finally:
        await session.close()
        await engine.dispose()


@pytest.fixture
def session(request: pytest.FixtureRequest, repository_type: Any) -> Any:
    """The session matching the repository under test, resolved before the test body runs"""
    if repository_type in ASYNC_TYPES:
        return request.getfixturevalue("async_database_session")
    return request.getfixturevalue("database_session")


@pytest.fixture
def make_repo(session: Any) -> Any:
    def make(repository_type: Any, model: Any = User) -> Any:
        return repository_type(model=model, session=session)

    return make


@pytest.mark.parametrize("repository_type", _ids(FIND_TYPES))
class TestFind:
    @pytest.mark.asyncio
    async def test_finds_by_string_or_uuid_pk(
        self, make_repo: Any, repository_type: Any
    ) -> None:
        repo = make_repo(repository_type)

        by_str = await resolve(repo.find(JOHN))
        by_uuid = await resolve(repo.find(UUID(JOHN)))

        assert isinstance(by_str, User)
        assert by_str.email == "j.doe@sanctumlabs.com"
        assert by_uuid is by_str

    @pytest.mark.asyncio
    async def test_returns_none_for_missing_or_malformed_pk(
        self, make_repo: Any, repository_type: Any
    ) -> None:
        repo = make_repo(repository_type)

        assert await resolve(repo.find(MISSING)) is None
        assert await resolve(repo.find(UUID(MISSING))) is None

    @pytest.mark.asyncio
    async def test_hides_soft_deleted_unless_included(
        self, make_repo: Any, repository_type: Any
    ) -> None:
        users = make_repo(repository_type)
        cards = make_repo(repository_type, Card)

        assert await resolve(users.find(ROBOT)) is None
        robot = await resolve(users.find(ROBOT, include_deleted=True))
        assert robot.email == "mr.robot@sanctumlabs.com"

        # Card uses NULL rather than a sentinel timestamp for "not deleted"
        assert await resolve(cards.find(DELETED_CARD)) is None
        card = await resolve(cards.find(DELETED_CARD, include_deleted=True))
        assert card.number == "67890"

    @pytest.mark.asyncio
    async def test_finds_models_without_soft_deletion(
        self, make_repo: Any, repository_type: Any, session: Any
    ) -> None:
        event = _outbox_event()
        session.add(event)
        await resolve(session.flush())

        repo = make_repo(repository_type, ContractOutboxEvent)

        assert await resolve(repo.find(event.id)) is event
        assert await resolve(repo.find(event.id + 1000)) is None


@pytest.mark.parametrize("repository_type", _ids(READ_TYPES))
class TestRead:
    @pytest.mark.asyncio
    async def test_find_or_raise(self, make_repo: Any, repository_type: Any) -> None:
        repo = make_repo(repository_type)

        user = await resolve(repo.find_or_raise(JOHN))
        assert user.email == "j.doe@sanctumlabs.com"

        with pytest.raises(
            ModelNotFoundError, match=f"The model User {ROBOT} does not exist"
        ):
            await resolve(repo.find_or_raise(ROBOT))

        robot = await resolve(repo.find_or_raise(ROBOT, include_deleted=True))
        assert robot.email == "mr.robot@sanctumlabs.com"

        with pytest.raises(ModelNotFoundError):
            await resolve(repo.find_or_raise(MISSING))

    @pytest.mark.asyncio
    async def test_all(self, make_repo: Any, repository_type: Any) -> None:
        repo = make_repo(repository_type)

        live = await resolve(repo.all())
        everything = await resolve(repo.all(include_deleted=True))

        assert {u.email for u in live} == {
            "j.doe@sanctumlabs.com",
            "jane.doe@sanctumlabs.com",
        }
        assert {u.email for u in everything} == {
            "j.doe@sanctumlabs.com",
            "jane.doe@sanctumlabs.com",
            "mr.robot@sanctumlabs.com",
        }

    @pytest.mark.asyncio
    async def test_list_orders_newest_first_then_by_pk(
        self, make_repo: Any, repository_type: Any, session: Any
    ) -> None:
        tied = datetime(2030, 1, 1, tzinfo=UTC)
        newest = datetime(2031, 1, 1, tzinfo=UTC)
        pks = [
            UUID("ffffffff-0000-4000-8000-000000000000"),
            UUID("00000000-0000-4000-8000-000000000000"),
            UUID("88888888-0000-4000-8000-000000000000"),
        ]
        session.add_all([User(uuid=pk, created_at=tied) for pk in pks])
        session.add(User(uuid=UUID(int=1), created_at=newest))
        await resolve(session.flush())

        repo = make_repo(repository_type)
        listed = await resolve(repo.list(limit=4))

        assert [u.uuid for u in listed] == [UUID(int=1), *sorted(pks)]

        page = await resolve(repo.list(limit=2, offset=1))
        assert [u.uuid for u in page] == sorted(pks)[:2]

    @pytest.mark.asyncio
    async def test_list_defaults_and_soft_deletion(
        self, make_repo: Any, repository_type: Any, session: Any
    ) -> None:
        session.add_all([User(email=f"bulk{i}@sanctumlabs.com") for i in range(25)])
        await resolve(session.flush())

        repo = make_repo(repository_type)

        assert len(await resolve(repo.list())) == 20
        assert len(await resolve(repo.list(limit=100))) == 27
        assert len(await resolve(repo.list(limit=100, include_deleted=True))) == 28

    @pytest.mark.asyncio
    async def test_list_works_for_outbox_models(
        self, make_repo: Any, repository_type: Any, session: Any
    ) -> None:
        older, newer = _outbox_event(), _outbox_event()
        older.created = datetime(2030, 1, 1)
        newer.created = datetime(2031, 1, 1)
        session.add_all([older, newer])
        await resolve(session.flush())

        repo = make_repo(repository_type, ContractOutboxEvent)

        assert await resolve(repo.list()) == [newer, older]
        assert await resolve(repo.all()) is not None


@pytest.mark.parametrize("repository_type", _ids(WRITE_TYPES))
class TestWrite:
    @pytest.mark.asyncio
    async def test_create_adds_without_flushing(
        self, make_repo: Any, repository_type: Any, session: Any
    ) -> None:
        repo = make_repo(repository_type)

        user = await resolve(repo.create(email="new@sanctumlabs.com"))

        assert isinstance(user, User)
        assert user in session.new
        assert user.created_at is None

    @pytest.mark.asyncio
    async def test_create_with_refresh_loads_server_defaults(
        self, make_repo: Any, repository_type: Any, session: Any
    ) -> None:
        repo = make_repo(repository_type)

        user = await resolve(repo.create(refresh=True, email="new@sanctumlabs.com"))

        assert user not in session.new
        assert user.created_at is not None
        assert await resolve(repo.find(user.uuid)) is user

    @pytest.mark.asyncio
    async def test_delete_soft_deletes(
        self, make_repo: Any, repository_type: Any
    ) -> None:
        repo = make_repo(repository_type)
        before = datetime.now(UTC)

        assert await resolve(repo.delete(JOHN)) is None

        assert await resolve(repo.find(JOHN)) is None
        john = await resolve(repo.find(JOHN, include_deleted=True))
        assert john.deleted_at >= before
        assert john.deleted_at.tzinfo is not None

    @pytest.mark.asyncio
    async def test_delete_ignores_missing_and_already_deleted(
        self, make_repo: Any, repository_type: Any
    ) -> None:
        repo = make_repo(repository_type)
        robot = await resolve(repo.find(ROBOT, include_deleted=True))
        deleted_at = robot.deleted_at

        await resolve(repo.delete(MISSING))
        await resolve(repo.delete(ROBOT))

        assert robot.deleted_at == deleted_at

    @pytest.mark.asyncio
    async def test_delete_rejects_models_without_soft_deletion(
        self, make_repo: Any, repository_type: Any
    ) -> None:
        repo = make_repo(repository_type, ContractOutboxEvent)

        with pytest.raises(
            UnsupportedModelOperationError,
            match=re.escape(
                "The model ContractOutboxEvent 7 does not support soft deletion."
            ),
        ):
            await resolve(repo.delete(7))


@pytest.mark.parametrize("repository_type", _ids(READ_TYPES + WRITE_TYPES))
@pytest.mark.asyncio
async def test_overridden_find_is_used_by_dependent_methods(
    make_repo: Any, repository_type: Any
) -> None:
    """Subclasses can override `find`; `find_or_raise` and `delete` go through it"""
    calls: list[Any] = []
    is_async = repository_type in ASYNC_TYPES

    def record(pk: Any, include_deleted: bool) -> User | None:
        calls.append((pk, include_deleted))
        return None

    if is_async:

        class Async(repository_type):  # type: ignore[misc]
            async def find(self, pk: Any, include_deleted: bool = False) -> Any:
                return record(pk, include_deleted)

        subclass: type = Async
    else:

        class Sync(repository_type):  # type: ignore[misc]
            def find(self, pk: Any, include_deleted: bool = False) -> Any:
                return record(pk, include_deleted)

        subclass = Sync

    repo = make_repo(subclass)

    if hasattr(repo, "find_or_raise"):
        with pytest.raises(ModelNotFoundError):
            await resolve(repo.find_or_raise(JOHN, include_deleted=True))
        assert calls.pop() == (JOHN, True)

    if hasattr(repo, "delete"):
        await resolve(repo.delete(JOHN))
        assert calls.pop() == (JOHN, False)


PUBLIC_METHODS = {
    "BaseRepository": {"find", "query"},
    "ReadRepository": {"find", "find_or_raise", "all", "list", "query"},
    "WriteRepository": {"find", "create", "delete", "query"},
    "Repository": {"find", "find_or_raise", "all", "list", "create", "delete", "query"},
}

SIGNATURES = {
    "find": "(self, pk: Any, include_deleted: bool = False) -> Optional[~T]",
    "find_or_raise": "(self, pk: Any, include_deleted: bool = False) -> ~T",
    "all": "(self, include_deleted: bool = False) -> Sequence[~T]",
    "list": "(self, limit: int = 20, offset: int = 0, include_deleted: bool = False) -> Sequence[~T]",
    "create": "(self, refresh: bool = False, **kwargs: Any) -> ~T",
    "delete": "(self, pk: Any) -> None",
    "query": "(self, include_deleted: bool = False) -> sqlalchemy.sql.selectable.Select",
}


@pytest.mark.parametrize("repository_type", _ids(FIND_TYPES))
def test_public_api(repository_type: Any) -> None:
    """Method names, signatures and sync/async-ness are part of the published API"""
    name = repository_type.__name__.removeprefix("Async")
    is_async = repository_type in ASYNC_TYPES

    public = {
        attr
        for attr in dir(repository_type)
        if not attr.startswith("_") and callable(getattr(repository_type, attr))
    }
    assert public == PUBLIC_METHODS[name]

    for method in public:
        function = getattr(repository_type, method)
        assert (
            str(inspect.signature(function))
            .replace("typing.", "")
            .replace("collections.abc.", "")
            == SIGNATURES[method]
        )
        expect_async = is_async and method != "query"
        assert inspect.iscoroutinefunction(function) is expect_async, method

    assert list(inspect.signature(repository_type).parameters) == ["model", "session"]


def _outbox_event() -> ContractOutboxEvent:
    # `created` is a naive TIMESTAMP column while its default is timezone-aware, which asyncpg
    # rejects, so pass a naive value explicitly.
    return ContractOutboxEvent(
        created=datetime(2029, 1, 1),
        destination="d",
        event_type="e",
        correlation_id="c",
        partition_key="p",
        payload=b"{}",
    )


@pytest.mark.parametrize(
    "combined, read, write, base",
    [
        (Repository, ReadRepository, WriteRepository, BaseRepository),
        (
            AsyncRepository,
            AsyncReadRepository,
            AsyncWriteRepository,
            AsyncBaseRepository,
        ),
    ],
)
def test_repository_combines_read_and_write(
    combined: Any, read: Any, write: Any, base: Any
) -> None:
    """The combined repository is built from the read and write repositories"""
    assert combined.__mro__[1:4] == (read, write, base)
    assert issubclass(read, base) and issubclass(write, base)
