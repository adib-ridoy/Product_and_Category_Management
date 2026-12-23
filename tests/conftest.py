import sqlite3
from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base


@pytest.fixture
def db_session() -> Iterator[Session]:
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

    Base.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        yield session

    test_engine.dispose()
