# AGENTS.md

## What this is

`sanctumlabs_dbkit` is a Python library on top of SQLAlchemy 2.x. It adds common database plumbing: declarative base models with
UUID primary keys, timestamps, soft deletion and `updated_by` auditing; generic sync and async repositories; session
transaction helpers and `on_commit` hooks; and pydantic-model JSON column types. It is published to PyPI as
`sanctumlabs_dbkit`. Only the SQL side exists: `sanctumlabs_dbkit/nosql` and `sanctumlabs_dbkit/document` are empty packages.

## Layout

```
sanctumlabs_dbkit/
  sql/
    __init__.py        session event hooks (on_commit processing, updated_by on flush); re-exports
    models.py          AbstractBaseModel, BaseModel (UUID pk), BaseOutboxEvent (bigint identity pk)
    mixins.py          Base, timestamp / soft-delete / audit / table-name / pk mixins, TZDateTime
    session/           Session + SessionLocal, AsyncSession + AsyncSessionLocal, @transaction decorators
    repository/        Repository, Read/WriteRepository and Async* equivalents; soft-delete aware queries
    types.py           PydanticModel(List) and MutablePydanticModel(List) column types
    callbacks.py       on_commit / on_commit_async
    utils.py           get_changes, has_changed, has_any_changed
    alembic.py         render_item for alembic autogenerate of the pydantic column types
  exceptions.py, protocols.py, utils.py
tests/                 pytest suite; tests/sql/* need PostgreSQL (async ones via asyncpg), tests/test_async_* use aiosqlite
docs/sql/usage.py      sync usage example (psycopg2)
docs/sql/async_usage.py  async usage example (asyncpg, a dev dependency)
```

## Setup

Python `^3.12` (`.tool-versions` pins 3.12.3; also verified on 3.13) and Poetry.

```shell
poetry install
```

The tests in `tests/sql/` need PostgreSQL at `postgresql+psycopg2://sanctumlabs:sanctumlabs@localhost:5432/dbkit-sql`
(override with `DATABASE_URL`). `docker-compose.yml` defines a matching `postgres:16.2-alpine` service named `db`. The suite
was verified against a local PostgreSQL 16 with that user and database.

## Commands

All of these are run in CI by `.github/workflows/{build,lint,tests}.yml` except `test-cover` and `run-examples`.

| Task | Command |
|---|---|
| Tests | `make test` (one file: `make test test=sql/test_types.py`) |
| Tests + coverage | `make test-cover` |
| Flake8 | `make lint-flake8` (runs the pre-commit flake8 hook) |
| mypy | `make lint-mypy` |
| ty | `make lint-ty` |
| Pylint | `make lint-pylint` (fail-under is 10.0, so any message fails) |
| Usage examples | `make run-examples` (needs the PostgreSQL above; drops and recreates the example tables) |
| Build sdist + wheel | `make build` (installs the poetry-dynamic-versioning plugin; version comes from git tags) |

`make lint` runs `black .` first, which **rewrites files**, and then the checks above. To check without
changing anything, run the individual `lint-*` targets.

## Release

This is automated, with no manual steps. After `Build` succeeds on `main`, the `Release` workflow runs semantic-release
(`.releaserc`: branches `main`, plus `develop` as prerelease; tags `v${version}`). The same workflow then looks up the
tag on the built commit and, if that version is not on PyPI yet, runs `make publish-pypi` with the `PYPI_TOKEN` secret.
`publish.yml` only fires for tags pushed by a person, because tags that semantic-release pushes with `GITHUB_TOKEN` don't
start other workflows. The version comes from the git tag via poetry-dynamic-versioning, or from `VERSION=vX.Y.Z` when
that is set (CI's checkout has no tags); the `version` in `pyproject.toml` is a placeholder.

## Conventions

- Conventional Commits, because semantic-release derives versions from them: `fix(scope): ...`, `feat: ...`, `build(deps): ...`.
  Use a lower-case subject, a header of at most 100 characters and body lines of at most 100 characters.
- Branch from `main` and open PRs into `main`. Use the PR template in `.github/PULL_REQUEST_TEMPLATE.md`. `@BrianLusina` owns all code
  (CODEOWNERS). Dependabot opens weekly pip update PRs.
- Keep sync and async APIs in step: a change to `repository.py` or `session/session.py` usually needs the same change in
  the async module. Put repository logic that does no I/O (statement building, pk coercion, errors) in
  `repository/_base.py` so both share it; `tests/sql/test_repository_contract.py` runs one suite against all eight classes.
- Session hooks listen on the `Session` class; `AsyncSession` is backed by that `Session` via `sync_session_class`.

## Known gaps

- No NoSQL or document-store support despite the package names.
- The usage examples in `docs/` are not run in CI, so they can drift from the API again; run `make run-examples`
  after changing a public API.
- `make lint-ruff` reports about 90 findings and is not enforced by GitHub CI, though the GitLab mirror pipeline runs it (#475).
- Open cleanups: #474 (unused `uuid` / `orjson` dependencies).
- The `Unit Tests` CI job fails at the Codecov upload step even when every test passes; it needs a Codecov token (#478).
- The Bitbucket/GitLab mirror sync and Slack jobs need secrets that are configured outside this repository.
