import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Category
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


def test_category_service_respects_siblings_and_child_deletion(
    db_session: Session,
) -> None:
    categories, _ = _services(db_session)
    first = categories.create_category("Drinks")
    second = categories.create_category("Food")
    child = Category(name="Juice", parent=first)
    other_child = Category(name="Juice", parent=second)
    db_session.add_all([child, other_child])
    db_session.commit()

    categories.update_category(child.id, CategoryUpdate(name="JUICE"))
    assert categories.create_category("Juice").parent_id is None

    with pytest.raises(ServiceError) as error:
        categories.delete_category(first.id)
    assert error.value.code == "CATEGORY_IN_USE"
    assert error.value.status_code == 409
    assert categories.get_category(child.id).parent_id == first.id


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


class _PostgresConstraintError(Exception):
    def __init__(self, sqlstate: str, constraint: str) -> None:
        super().__init__("database constraint violation")
        self.sqlstate = sqlstate
        self.diag = _Diagnostics(constraint)


class _Diagnostics:
    def __init__(self, constraint: str) -> None:
        self.constraint_name = constraint


@pytest.mark.parametrize(
    ("sqlstate", "constraint", "expected_code", "status"),
    [
        ("23505", "uq_products_sku_ci", "SKU_CONFLICT", 409),
        ("23503", "products_category_id_fkey", "INVALID_CATEGORY", 422),
    ],
)
def test_product_service_translates_database_constraint_failures(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    sqlstate: str,
    constraint: str,
    expected_code: str,
    status: int,
) -> None:
    categories, products = _services(db_session)
    category = categories.create_category("Drinks")
    data = _product_data(category.id)

    def fail_create(*args: object) -> None:
        raise IntegrityError(
            "INSERT",
            {},
            _PostgresConstraintError(sqlstate, constraint),
        )

    monkeypatch.setattr(ProductRepository, "create", fail_create)
    with pytest.raises(ServiceError) as error:
        products.create_product(data)

    assert error.value.code == expected_code
    assert error.value.status_code == status
    assert db_session.is_active


def test_category_delete_translates_database_foreign_key_failure(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    categories, _ = _services(db_session)
    category = categories.create_category("Drinks")

    def fail_delete(*args: object) -> None:
        raise IntegrityError(
            "DELETE",
            {},
            _PostgresConstraintError("23001", "products_category_id_fkey"),
        )

    monkeypatch.setattr(CategoryRepository, "delete", fail_delete)
    with pytest.raises(ServiceError) as error:
        categories.delete_category(category.id)

    assert error.value.code == "CATEGORY_IN_USE"
    assert error.value.status_code == 409
    assert db_session.is_active


def test_category_delete_translates_child_foreign_key_failure(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    categories, _ = _services(db_session)
    category = categories.create_category("Drinks")

    def fail_delete(*args: object) -> None:
        raise IntegrityError(
            "DELETE",
            {},
            _PostgresConstraintError("23001", "categories_parent_id_fkey"),
        )

    monkeypatch.setattr(CategoryRepository, "delete", fail_delete)
    with pytest.raises(ServiceError) as error:
        categories.delete_category(category.id)
    assert error.value.code == "CATEGORY_IN_USE"
    assert error.value.status_code == 409


def test_category_name_conflict_uses_database_diagnostics(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    categories, _ = _services(db_session)

    def fail_create(*args: object) -> None:
        raise IntegrityError(
            "INSERT",
            {},
            _PostgresConstraintError("23505", "uq_categories_name_ci"),
        )

    monkeypatch.setattr(CategoryRepository, "create", fail_create)
    with pytest.raises(ServiceError) as error:
        categories.create_category("Drinks")
    assert error.value.code == "CATEGORY_NAME_CONFLICT"
    assert error.value.status_code == 409
    assert db_session.is_active


@pytest.mark.parametrize(
    ("sqlstate", "constraint", "expected_code", "status"),
    [
        (
            "23505",
            "uq_categories_parent_name_ci",
            "CATEGORY_NAME_CONFLICT",
            409,
        ),
        (
            "23503",
            "categories_parent_id_fkey",
            "INVALID_CATEGORY_PARENT",
            422,
        ),
    ],
)
def test_category_create_translates_parent_constraint_failures(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    sqlstate: str,
    constraint: str,
    expected_code: str,
    status: int,
) -> None:
    categories, _ = _services(db_session)
    parent = categories.create_category("Drinks")

    def fail_create(*args: object) -> None:
        raise IntegrityError(
            "INSERT",
            {},
            _PostgresConstraintError(sqlstate, constraint),
        )

    monkeypatch.setattr(CategoryRepository, "create", fail_create)
    with pytest.raises(ServiceError) as error:
        categories.create_category("Juice", parent_id=parent.id)

    assert error.value.code == expected_code
    assert error.value.status_code == status
    assert db_session.is_active


def test_unrelated_integrity_error_is_not_misclassified(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    categories, products = _services(db_session)
    category = categories.create_category("Drinks")

    def fail_create(*args: object) -> None:
        raise IntegrityError(
            "INSERT",
            {},
            _PostgresConstraintError("23514", "uq_products_sku_ci"),
        )

    monkeypatch.setattr(ProductRepository, "create", fail_create)
    with pytest.raises(IntegrityError):
        products.create_product(_product_data(category.id))
    assert db_session.is_active
