import os
import sqlite3
from collections.abc import Iterator
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine, URL, make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.models import Category


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--postgres",
        action="store_true",
        help="Run database tests against an isolated PostgreSQL database.",
    )


def _validated_postgres_url(raw_url: str | None, application_url: str) -> URL:
    if not raw_url:
        raise pytest.UsageError(
            "--postgres requires an explicit TEST_DATABASE_URL."
        )
    try:
        url = make_url(raw_url)
        app_url = make_url(application_url)
    except ArgumentError:
        raise pytest.UsageError(
            "Invalid database URL configuration."
        ) from None

    if url.drivername != "postgresql+psycopg":
        raise pytest.UsageError(
            "TEST_DATABASE_URL must use postgresql+psycopg."
        )
    if "dbname" in url.query:
        raise pytest.UsageError(
            "TEST_DATABASE_URL must not override its database in the query."
        )
    if not url.database or not url.database.endswith(("_test", "_pytest")):
        raise pytest.UsageError(
            "TEST_DATABASE_URL must name a database ending in _test or "
            "_pytest."
        )
    if url.database == app_url.database:
        raise pytest.UsageError(
            "TEST_DATABASE_URL must use a different database from "
            "DATABASE_URL."
        )
    return url


@pytest.fixture(scope="session")
def postgres_engine(pytestconfig: pytest.Config) -> Iterator[Engine | None]:
    if not pytestconfig.getoption("--postgres"):
        yield None
        return

    url = _validated_postgres_url(
        os.environ.get("TEST_DATABASE_URL"),
        get_settings().database_url,
    )
    engine = create_engine(url)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_session(postgres_engine: Engine | None) -> Iterator[Session]:
    if postgres_engine is not None:
        schema = f"pytest_{uuid4().hex}"
        quoted_schema = postgres_engine.dialect.identifier_preparer.quote(
            schema
        )
        with postgres_engine.connect() as connection:
            transaction = connection.begin()
            try:
                actual_database = connection.execute(
                    text("SELECT current_database()")
                ).scalar_one()
                if actual_database != postgres_engine.url.database:
                    raise pytest.UsageError(
                        "Connected PostgreSQL database does not match "
                        "TEST_DATABASE_URL."
                    )
                connection.exec_driver_sql(f"CREATE SCHEMA {quoted_schema}")
                connection.exec_driver_sql(
                    f"SET LOCAL search_path TO {quoted_schema}"
                )
                Category.metadata.create_all(connection)
                with Session(
                    bind=connection,
                    join_transaction_mode="create_savepoint",
                ) as session:
                    yield session
            finally:
                if not transaction.is_active:
                    raise RuntimeError(
                        "The PostgreSQL test transaction was closed early."
                    )
                transaction.rollback()
        with postgres_engine.connect() as connection:
            exists = connection.execute(
                text("SELECT EXISTS (SELECT 1 FROM pg_namespace "
                     "WHERE nspname = :schema)"),
                {"schema": schema},
            ).scalar_one()
            if exists:
                raise RuntimeError("The test schema was not rolled back.")
        return

    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(test_engine, "connect")
    def enable_foreign_keys(
        connection: sqlite3.Connection,
        _connection_record: object,
    ) -> None:
        connection.execute("PRAGMA foreign_keys=ON")

    Category.metadata.create_all(test_engine)
    try:
        with Session(test_engine) as session:
            yield session
    finally:
        test_engine.dispose()
