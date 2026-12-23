from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import Category, Product
from app.repositories import CategoryRepository, ProductRepository


def test_category_repository_crud_and_case_insensitive_lookup(
    db_session: Session,
) -> None:
    repository = CategoryRepository(db_session)
    category = repository.create(Category(name="Beverages"))

    assert category.id is not None
    assert repository.get_by_id(category.id) is category
    assert repository.get_by_name(" beverages ") is category
    assert repository.list_all() == [category]

    category.name = "Soft Drinks"
    repository.update(category)
    assert repository.get_by_name("soft drinks") is category

    repository.delete(category)
    assert repository.get_by_id(category.id) is None


def test_product_repository_crud_and_combined_filters(
    db_session: Session,
) -> None:
    categories = CategoryRepository(db_session)
    drinks = categories.create(Category(name="Drinks"))
    produce = categories.create(Category(name="Produce"))
    repository = ProductRepository(db_session)

    orange_juice = repository.create(
        Product(
            name="100% Orange Juice",
            sku="DRINK-001",
            price=Decimal("4.50"),
            quantity=12,
            is_active=True,
            category_id=drinks.id,
        )
    )
    repository.create(
        Product(
            name="Orange Soda",
            sku="DRINK-002",
            price=Decimal("2.00"),
            quantity=8,
            is_active=False,
            category_id=drinks.id,
        )
    )
    repository.create(
        Product(
            name="Orange",
            sku="FRUIT-001",
            price=Decimal("1.25"),
            quantity=20,
            is_active=True,
            category_id=produce.id,
        )
    )

    assert repository.has_products_in_category(drinks.id)
    assert repository.get_by_id(orange_juice.id) is orange_juice
    assert repository.get_by_sku(" drink-001 ") is orange_juice
    assert repository.list_filtered(
        name="ORANGE",
        category_id=drinks.id,
        is_active=True,
    ) == [orange_juice]
    assert repository.list_filtered(name="%") == [orange_juice]

    orange_juice.quantity = 10
    repository.update(orange_juice)
    assert repository.get_by_id(orange_juice.id).quantity == 10

    repository.delete(orange_juice)
    assert repository.get_by_id(orange_juice.id) is None
