from importlib import import_module
from uuid import uuid4

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.operations import Operations
import pytest
from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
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


def test_hierarchy_migration_preserves_existing_data(
    db_session: Session,
    postgres_engine: Engine | None,
) -> None:
    if postgres_engine is None:
        pytest.skip("Run with --postgres to verify the migration.")

    connection = db_session.connection()
    schema = f"migration_{uuid4().hex}"
    quoted = connection.dialect.identifier_preparer.quote(schema)
    with connection.begin_nested() as transaction:
        connection.exec_driver_sql(f"CREATE SCHEMA {quoted}")
        connection.exec_driver_sql(f"SET LOCAL search_path TO {quoted}")
        context = MigrationContext.configure(connection)
        initial = import_module(
            "migrations.versions.bdea02da5848_create_categories_and_products"
        )
        hierarchy = import_module(
            "migrations.versions.71e34c85a512_add_category_hierarchy"
        )
        with Operations.context(context):
            initial.upgrade()
            connection.execute(
                text("INSERT INTO categories (name) VALUES ('Existing')")
            )
            hierarchy.upgrade()

            assert connection.execute(
                text("SELECT name, parent_id FROM categories")
            ).one() == ("Existing", None)
            assert compare_metadata(context, Category.metadata) == []
            parent_id = connection.execute(
                text("SELECT id FROM categories WHERE name = 'Existing'")
            ).scalar_one()
            connection.execute(
                text(
                    "INSERT INTO categories (name, parent_id) "
                    "VALUES ('Child', :parent)"
                ),
                {"parent": parent_id},
            )
            other_parent_id = connection.execute(
                text("INSERT INTO categories (name) VALUES ('Other') "
                     "RETURNING id")
            ).scalar_one()
            connection.execute(
                text(
                    "INSERT INTO categories (name, parent_id) "
                    "VALUES ('child', :parent)"
                ),
                {"parent": other_parent_id},
            )
            for statement, params in (
                (
                    "INSERT INTO categories (name) VALUES ('existing')",
                    {},
                ),
                (
                    "INSERT INTO categories (name, parent_id) "
                    "VALUES ('child', :parent)",
                    {"parent": parent_id},
                ),
                (
                    "DELETE FROM categories WHERE id = :parent",
                    {"parent": parent_id},
                ),
                (
                    "INSERT INTO categories (name, parent_id) "
                    "VALUES ('Invalid', 999999)",
                    {},
                ),
            ):
                with pytest.raises(IntegrityError):
                    with connection.begin_nested():
                        connection.execute(text(statement), params)

            with pytest.raises(IntegrityError):
                with connection.begin_nested():
                    hierarchy.downgrade()
            assert connection.execute(
                text(
                    "SELECT COUNT(*) FROM categories "
                    "WHERE parent_id IS NOT NULL"
                )
            ).scalar_one() == 2
            connection.execute(
                text("DELETE FROM categories WHERE parent_id = :parent"),
                {"parent": other_parent_id},
            )
            hierarchy.downgrade()
            assert connection.execute(
                text("SELECT COUNT(*) FROM categories")
            ).scalar_one() == 3

        transaction.rollback()
