import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import configure_mappers
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Category, Product


def test_category_and_product_models_are_registered() -> None:
    configure_mappers()

    assert set(Base.metadata.tables) == {"categories", "products"}
    assert Category.products.property.back_populates == "category"
    assert Product.category.property.back_populates == "products"


def test_models_declare_required_fields_and_integrity_rules() -> None:
    category_table = Category.__table__
    product_table = Product.__table__

    assert not category_table.c.name.nullable
    assert not product_table.c.name.nullable
    assert not product_table.c.sku.nullable
    assert not product_table.c.is_active.nullable
    assert not product_table.c.category_id.nullable
    assert product_table.c.price.type.precision == 10
    assert product_table.c.price.type.scale == 2
    assert product_table.c.quantity.type.python_type is int

    unique_indexes = {
        index.name: index
        for table in (category_table, product_table)
        for index in table.indexes
    }
    assert unique_indexes["uq_categories_name_ci"].unique
    assert unique_indexes["uq_products_sku_ci"].unique
    assert "categories.name" in str(
        unique_indexes["uq_categories_name_ci"].expressions[0]
    )
    assert "products.sku" in str(
        unique_indexes["uq_products_sku_ci"].expressions[0]
    )
    assert {
        constraint.name for constraint in product_table.constraints
    } >= {
        "ck_products_price_non_negative",
        "ck_products_quantity_non_negative",
    }
    assert (
        next(iter(product_table.c.category_id.foreign_keys)).ondelete
        == "RESTRICT"
    )


def test_category_hierarchy_enforces_sibling_names_and_restricts_delete(
    db_session: Session,
) -> None:
    drinks = Category(name="Drinks")
    food = Category(name="Food")
    juice = Category(name="Juice", parent=drinks)
    db_session.add_all([drinks, food, juice])
    db_session.flush()

    assert juice.parent_id == drinks.id
    assert juice in drinks.children
    db_session.add(Category(name="juice", parent=food))
    db_session.flush()

    for duplicate in (
        Category(name="DRINKS"),
        Category(name="JUICE", parent_id=drinks.id),
    ):
        with pytest.raises(IntegrityError):
            with db_session.begin_nested():
                db_session.add(duplicate)
                db_session.flush()

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.delete(drinks)
            db_session.flush()

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(Category(name="Missing parent", parent_id=999999))
            db_session.flush()
