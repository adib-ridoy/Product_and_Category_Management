from decimal import Decimal
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.schemas import (
    CategoryCreate,
    CategoryRead,
    CategoryUpdate,
    ProductCreate,
    ProductRead,
    ProductUpdate,
)


def _product_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "name": "Orange Juice",
        "sku": "DRINK-001",
        "price": "4.50",
        "quantity": 12,
        "is_active": True,
        "category_id": 1,
    }
    return payload | overrides


def test_category_schemas_trim_and_reject_blank_names() -> None:
    assert CategoryCreate(name="  Beverages  ").name == "Beverages"

    with pytest.raises(ValidationError):
        CategoryCreate(name="   ")

    assert CategoryRead.model_validate(
        SimpleNamespace(id=1, name="Beverages", parent_id=None)
    ).name == "Beverages"


def test_category_parent_optional_on_create_and_patch() -> None:
    assert CategoryCreate(name="Drinks").parent_id is None
    assert CategoryCreate(name="Juice", parent_id=1).parent_id == 1
    omitted = CategoryUpdate(name="Juice")
    detached = CategoryUpdate(parent_id=None)
    assert "parent_id" not in omitted.model_fields_set
    assert "parent_id" in detached.model_fields_set
    assert detached.parent_id is None
    assert CategoryUpdate(parent_id=1).parent_id == 1


@pytest.mark.parametrize("parent_id", [0, -1, "1", True, 1.5])
def test_category_schemas_reject_invalid_parent_id(
    parent_id: object,
) -> None:
    with pytest.raises(ValidationError):
        CategoryCreate.model_validate(
            {"name": "Juice", "parent_id": parent_id}
        )
    with pytest.raises(ValidationError):
        CategoryUpdate.model_validate({"parent_id": parent_id})


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"name": None},
        {"name": None, "parent_id": None},
        {"name": "   "},
        {"unexpected": "value"},
    ],
)
def test_category_update_rejects_empty_or_invalid_patch(
    payload: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        CategoryUpdate.model_validate(payload)


def test_product_create_trims_strings_and_accepts_valid_values() -> None:
    product = ProductCreate.model_validate(
        _product_payload(name=" Orange Juice ", sku=" DRINK-001 ")
    )

    assert product.name == "Orange Juice"
    assert product.sku == "DRINK-001"
    assert product.price == Decimal("4.50")
    assert product.quantity == 12


def test_product_create_accepts_zero_price_and_quantity() -> None:
    product = ProductCreate.model_validate(
        _product_payload(price="0.00", quantity=0)
    )

    assert product.price == Decimal("0.00")
    assert product.quantity == 0


@pytest.mark.parametrize("quantity", [-1, 1.5, "2", True])
def test_product_create_rejects_invalid_quantity(quantity: object) -> None:
    with pytest.raises(ValidationError):
        ProductCreate.model_validate(_product_payload(quantity=quantity))


@pytest.mark.parametrize("category_id", [0, -1, "1", True])
def test_product_create_rejects_invalid_category_id(
    category_id: object,
) -> None:
    with pytest.raises(ValidationError):
        ProductCreate.model_validate(_product_payload(category_id=category_id))


@pytest.mark.parametrize("is_active", [0, "true", None])
def test_product_create_rejects_non_boolean_status(is_active: object) -> None:
    with pytest.raises(ValidationError):
        ProductCreate.model_validate(_product_payload(is_active=is_active))


@pytest.mark.parametrize(
    "price",
    ["-0.01", "1.234", "1e2", 1.25, "100000000.00"],
)
def test_product_create_rejects_invalid_price(price: object) -> None:
    with pytest.raises(ValidationError):
        ProductCreate.model_validate(_product_payload(price=price))


def test_product_create_requires_all_fields() -> None:
    with pytest.raises(ValidationError):
        ProductCreate(name="Orange Juice")


@pytest.mark.parametrize(
    "payload",
    [{}, {"price": None}, {"quantity": -1}, {"unexpected": "value"}],
)
def test_product_update_rejects_empty_or_invalid_patch(
    payload: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        ProductUpdate.model_validate(payload)


def test_product_read_serializes_price_with_two_decimal_places() -> None:
    product = ProductRead.model_validate(
        SimpleNamespace(
            id=1,
            name="Orange Juice",
            sku="DRINK-001",
            price=Decimal("4.5"),
            quantity=12,
            is_active=True,
            category_id=1,
        )
    )

    assert product.model_dump(mode="json")["price"] == "4.50"


def test_product_price_schema_documents_string_input() -> None:
    price_schema = ProductCreate.model_json_schema()["properties"]["price"]

    assert price_schema["type"] == "string"


def test_patch_schemas_document_optional_non_null_fields() -> None:
    category_name = CategoryUpdate.model_json_schema()["properties"]["name"]
    category_parent = CategoryUpdate.model_json_schema()["properties"][
        "parent_id"
    ]
    product_price = ProductUpdate.model_json_schema()["properties"]["price"]

    assert category_name["type"] == "string"
    assert {item["type"] for item in category_parent["anyOf"]} == {
        "integer",
        "null",
    }
    assert product_price["type"] == "string"
