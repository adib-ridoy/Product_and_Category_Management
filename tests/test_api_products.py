from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.main import app


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    def override_get_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        del app.dependency_overrides[get_db]


def test_product_crud_and_category_reassignment(client: TestClient) -> None:
    first = client.post("/api/v1/categories", json={"name": "Beverages"})
    second = client.post("/api/v1/categories", json={"name": "Juices"})
    assert first.status_code == second.status_code == 201
    first_id, second_id = first.json()["id"], second.json()["id"]
    assert client.get("/api/v1/products").json() == []

    created = client.post(
        "/api/v1/products",
        json={
            "name": " Orange Juice ",
            "sku": " DRINK-001 ",
            "price": "4.50",
            "quantity": 12,
            "is_active": True,
            "category_id": first_id,
        },
    )
    assert created.status_code == 201
    product = created.json()
    assert product == {
        "id": product["id"],
        "name": "Orange Juice",
        "sku": "DRINK-001",
        "price": "4.50",
        "quantity": 12,
        "is_active": True,
        "category_id": first_id,
    }
    product_url = f"/api/v1/products/{product['id']}"
    assert client.get("/api/v1/products").json() == [product]
    assert client.get(product_url).json() == product

    updated = client.patch(
        product_url,
        json={
            "category_id": second_id,
            "quantity": 0,
            "price": "0",
            "is_active": False,
        },
    )
    assert updated.status_code == 200
    assert updated.json() == {
        **product,
        "category_id": second_id,
        "quantity": 0,
        "price": "0.00",
        "is_active": False,
    }
    assert client.delete(f"/api/v1/categories/{second_id}").status_code == 409
    deleted = client.delete(product_url)
    assert deleted.status_code == 204
    assert deleted.content == b""
    assert client.get(product_url).status_code == 404


def test_product_errors_and_validation(client: TestClient) -> None:
    category = client.post("/api/v1/categories", json={"name": "Beverages"})
    category_id = category.json()["id"]
    payload = {
        "name": "Orange Juice",
        "sku": "DRINK-001",
        "price": "4.50",
        "quantity": 12,
        "is_active": True,
        "category_id": category_id,
    }
    created = client.post("/api/v1/products", json=payload)
    assert created.status_code == 201
    product_url = f"/api/v1/products/{created.json()['id']}"

    duplicate = client.post(
        "/api/v1/products", json={**payload, "sku": "drink-001"}
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "SKU_CONFLICT"

    second = client.post(
        "/api/v1/products", json={**payload, "sku": "DRINK-002"}
    )
    assert second.status_code == 201
    duplicate_update = client.patch(
        f"/api/v1/products/{second.json()['id']}",
        json={"sku": "drink-001"},
    )
    assert duplicate_update.status_code == 409
    assert duplicate_update.json()["error"]["code"] == "SKU_CONFLICT"

    missing_category = client.post(
        "/api/v1/products",
        json={**payload, "sku": "OTHER", "category_id": 999},
    )
    assert missing_category.status_code == 422
    assert missing_category.json()["error"]["code"] == "INVALID_CATEGORY"

    invalid_assignment = client.patch(product_url, json={"category_id": 999})
    assert invalid_assignment.status_code == 422
    assert invalid_assignment.json()["error"]["code"] == "INVALID_CATEGORY"
    assert client.get(product_url).json()["category_id"] == category_id

    assert client.patch(product_url, json={"quantity": -1}).status_code == 422
    assert client.patch(product_url, json={"quantity": 1.5}).status_code == 422
    assert client.patch(product_url, json={}).status_code == 422
    assert client.get("/api/v1/products/0").status_code == 422
    missing_update = client.patch(
        "/api/v1/products/999", json={"quantity": 1}
    )
    assert missing_update.status_code == 404
    assert missing_update.json()["error"]["code"] == "PRODUCT_NOT_FOUND"
    for method in (client.get, client.delete):
        response = method("/api/v1/products/999")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "PRODUCT_NOT_FOUND"
