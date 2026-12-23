import pytest
from sqlalchemy.orm import Session

from app.repositories import CategoryRepository, ProductRepository
from app.schemas import CategoryUpdate, ProductCreate, ProductUpdate
from app.services import CategoryService, ProductService, ServiceError


def _services(
    session: Session,
) -> tuple[CategoryService, ProductService]:
    categories = CategoryRepository(session)
    products = ProductRepository(session)
    return (
        CategoryService(session, categories, products),
        ProductService(session, products, categories),
    )


def _product_data(category_id: int, **overrides: object) -> ProductCreate:
    data: dict[str, object] = {
        "name": "Orange Juice",
        "sku": "DRINK-001",
        "price": "4.50",
        "quantity": 12,
        "is_active": True,
        "category_id": category_id,
    }
    return ProductCreate.model_validate(data | overrides)


def test_category_service_manages_empty_category(db_session: Session) -> None:
    categories, _ = _services(db_session)
    category = categories.create_category("Beverages")
    updated = categories.update_category(
        category.id,
        CategoryUpdate(name="Drinks"),
    )

    assert categories.get_category(category.id).name == "Drinks"
    assert updated.name == "Drinks"
    categories.delete_category(category.id)

    with pytest.raises(ServiceError) as error:
        categories.get_category(category.id)
    assert error.value.code == "CATEGORY_NOT_FOUND"
    assert error.value.status_code == 404


def test_category_service_rejects_duplicate_names(db_session: Session) -> None:
    categories, _ = _services(db_session)
    category = categories.create_category("Beverages")

    with pytest.raises(ServiceError) as error:
        categories.create_category("beverages")
    assert error.value.code == "CATEGORY_NAME_CONFLICT"
    assert error.value.status_code == 409

    with pytest.raises(ServiceError) as error:
        categories.update_category(
            categories.create_category("Drinks").id,
            CategoryUpdate(name=category.name.lower()),
        )
    assert error.value.code == "CATEGORY_NAME_CONFLICT"


def test_category_service_prevents_deleting_category_with_products(
    db_session: Session,
) -> None:
    categories, products = _services(db_session)
    category = categories.create_category("Beverages")
    products.create_product(_product_data(category.id))

    with pytest.raises(ServiceError) as error:
        categories.delete_category(category.id)

    assert error.value.code == "CATEGORY_IN_USE"
    assert error.value.status_code == 409
    assert categories.get_category(category.id).name == "Beverages"


def test_product_service_checks_category_and_sku(db_session: Session) -> None:
    categories, products = _services(db_session)
    category = categories.create_category("Beverages")
    product = products.create_product(_product_data(category.id))

    with pytest.raises(ServiceError) as error:
        products.create_product(
            _product_data(category.id, sku="drink-001")
        )
    assert error.value.code == "SKU_CONFLICT"
    assert error.value.status_code == 409

    with pytest.raises(ServiceError) as error:
        products.create_product(_product_data(999))
    assert error.value.code == "INVALID_CATEGORY"
    assert error.value.status_code == 422

    assert products.get_product(product.id).sku == "DRINK-001"


def test_product_service_updates_and_deletes_product(
    db_session: Session,
) -> None:
    categories, products = _services(db_session)
    category = categories.create_category("Beverages")
    other_category = categories.create_category("Snacks")
    product = products.create_product(_product_data(category.id))

    updated = products.update_product(
        product.id,
        ProductUpdate(quantity=0, category_id=other_category.id),
    )
    assert updated.quantity == 0
    assert updated.category_id == other_category.id

    with pytest.raises(ServiceError) as error:
        products.update_product(
            product.id,
            ProductUpdate(category_id=999),
        )
    assert error.value.code == "INVALID_CATEGORY"

    products.delete_product(product.id)
    with pytest.raises(ServiceError) as error:
        products.get_product(product.id)
    assert error.value.code == "PRODUCT_NOT_FOUND"


def test_product_service_rejects_sku_conflict_on_update(
    db_session: Session,
) -> None:
    categories, products = _services(db_session)
    category = categories.create_category("Beverages")
    first = products.create_product(_product_data(category.id))
    second = products.create_product(
        _product_data(category.id, sku="DRINK-002")
    )

    with pytest.raises(ServiceError) as error:
        products.update_product(
            second.id,
            ProductUpdate(sku=first.sku.lower()),
        )

    assert error.value.code == "SKU_CONFLICT"
