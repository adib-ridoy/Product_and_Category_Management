import pytest
from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.models import Category
from conftest import _validated_postgres_url


APPLICATION_URL = "postgresql+psycopg://localhost/shop"


@pytest.mark.parametrize(
    "test_url",
    [
        None,
        "invalid",
        "sqlite:///shop_test",
        "postgresql+psycopg://localhost/shop",
        "postgresql+psycopg://localhost/shop_test_extra",
        "postgresql+psycopg://localhost/shop_test?dbname=shop",
    ],
)
def test_postgres_requires_explicit_disposable_database(
    test_url: str | None,
) -> None:
    with pytest.raises(pytest.UsageError):
        _validated_postgres_url(test_url, APPLICATION_URL)


def test_postgres_rejects_application_database_even_on_another_host() -> None:
    url = "postgresql+psycopg://different-host/shop_test"

    with pytest.raises(pytest.UsageError):
        _validated_postgres_url(
            url,
            "postgresql+psycopg://localhost/shop_test",
        )


def test_postgres_accepts_separate_test_database() -> None:
    url = "postgresql+psycopg://localhost/shop_test"

    validated = _validated_postgres_url(url, APPLICATION_URL)
    assert validated.database == "shop_test"


def test_postgres_commits_stay_in_isolated_schema(
    db_session: Session,
    postgres_engine: Engine | None,
) -> None:
    if postgres_engine is None:
        pytest.skip("Run with --postgres to verify PostgreSQL isolation.")

    schema = db_session.execute(text("SELECT current_schema()")).scalar_one()
    assert schema.startswith("pytest_")

    db_session.add(Category(name="Test category"))
    db_session.commit()
    assert db_session.scalar(select(Category.name)) == "Test category"
    with postgres_engine.connect() as connection:
        visible = connection.execute(
            text(
                "SELECT EXISTS (SELECT 1 FROM pg_namespace "
                "WHERE nspname = :schema)"
            ),
            {"schema": schema},
        ).scalar_one()
    assert not visible
