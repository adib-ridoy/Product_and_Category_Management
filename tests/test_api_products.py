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


def test_zero_values_and_inactive_product_round_trip(
    client: TestClient,
) -> None:
    category = client.post("/api/v1/categories", json={"name": "Drinks"})
    assert category.status_code == 201
    category_id = category.json()["id"]
    created = client.post(
        "/api/v1/products",
        json={
            "name": "Sample",
            "sku": "ZERO-001",
            "price": "0.00",
            "quantity": 0,
            "is_active": False,
            "category_id": category_id,
        },
    )
    assert created.status_code == 201
    product = created.json()
    assert product["price"] == "0.00"
    assert product["quantity"] == 0
    assert product["is_active"] is False
    retrieved = client.get(f"/api/v1/products/{product['id']}")
    assert retrieved.status_code == 200
    assert retrieved.json() == product

    restricted = client.delete(f"/api/v1/categories/{category_id}")
    assert restricted.status_code == 409
    assert restricted.json()["error"]["code"] == "CATEGORY_IN_USE"


@pytest.mark.parametrize(
    ("field", "value"),
    [("price", "-0.01"), ("quantity", -1), ("quantity", 1.5)],
)
def test_invalid_product_values_do_not_change_database(
    client: TestClient,
    field: str,
    value: str | int | float,
) -> None:
    category = client.post("/api/v1/categories", json={"name": "Drinks"})
    assert category.status_code == 201
    payload = {
        "name": "Sample",
        "sku": "ITEM-001",
        "price": "1.00",
        "quantity": 2,
        "is_active": True,
        "category_id": category.json()["id"],
    }
    created = client.post("/api/v1/products", json=payload)
    assert created.status_code == 201
    original = created.json()
    product_url = f"/api/v1/products/{original['id']}"

    invalid_create = client.post(
        "/api/v1/products",
        json={**payload, "sku": "ITEM-002", field: value},
    )
    invalid_update = client.patch(product_url, json={field: value})
    for response in (invalid_create, invalid_update):
        assert response.status_code == 422
        error = response.json()["error"]
        assert error["code"] == "VALIDATION_ERROR"
        assert any(
            detail["field"][:2] == ["body", field]
            for detail in error["details"]
        )
    assert client.get(product_url).json() == original
    assert client.get("/api/v1/summary").json()["total_products"] == 1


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
    assert duplicate.json() == {
        "error": {
            "code": "SKU_CONFLICT",
            "message": "A product with this SKU already exists.",
            "details": [],
        }
    }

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
        assert response.json() == {
            "error": {
                "code": "PRODUCT_NOT_FOUND",
                "message": "Product not found.",
                "details": [],
            }
        }


def test_product_search_and_combined_filters(client: TestClient) -> None:
    drinks = client.post("/api/v1/categories", json={"name": "Drinks"})
    fruit = client.post("/api/v1/categories", json={"name": "Fruit"})
    assert drinks.status_code == fruit.status_code == 201
    drinks_id, fruit_id = drinks.json()["id"], fruit.json()["id"]
    products = [
        ("100% Orange Juice", "D1", drinks_id, True),
        ("Orange Soda", "D2", drinks_id, False),
        ("Orange", "F1", fruit_id, True),
        ("Apple Juice", "D3", drinks_id, True),
        ("Orange_Juice", "D4", drinks_id, True),
    ]
    for name, sku, category_id, is_active in products:
        response = client.post(
            "/api/v1/products",
            json={
                "name": name,
                "sku": sku,
                "price": "1.25",
                "quantity": 1,
                "is_active": is_active,
                "category_id": category_id,
            },
        )
        assert response.status_code == 201

    def skus(params: dict[str, str | int]) -> list[str]:
        response = client.get("/api/v1/products", params=params)
        assert response.status_code == 200
        return [product["sku"] for product in response.json()]

    assert skus({"name": "oRaNgE"}) == ["D1", "D2", "F1", "D4"]
    assert skus({"category_id": drinks_id}) == ["D1", "D2", "D3", "D4"]
    assert skus({"is_active": "false"}) == ["D2"]
    assert skus({
        "name": "orange",
        "category_id": drinks_id,
        "is_active": "true",
    }) == ["D1", "D4"]
    assert skus({"name": "%"}) == ["D1"]
    assert skus({"name": "_"}) == ["D4"]
    assert skus({"category_id": 999}) == []
    assert skus({"name": "not found"}) == []


def test_product_filter_includes_descendants_and_tracks_moves(
    client: TestClient,
) -> None:
    def create_category(name: str, parent_id: int | None = None) -> int:
        response = client.post(
            "/api/v1/categories", json={"name": name, "parent_id": parent_id}
        )
        assert response.status_code == 201
        return response.json()["id"]

    drinks = create_category("Drinks")
    juice = create_category("Juice", drinks)
    orange = create_category("Orange", juice)
    water = create_category("Water", drinks)
    snacks = create_category("Snacks")
    for sku, name, category_id, active in (
        ("ROOT", "Orange drink", drinks, True),
        ("CHILD", "Orange juice", juice, False),
        ("DEEP", "Orange juice", orange, True),
        ("SIBLING", "Water", water, True),
        ("OTHER", "Orange snack", snacks, True),
    ):
        response = client.post(
            "/api/v1/products",
            json={
                "name": name,
                "sku": sku,
                "price": "1.00",
                "quantity": 1,
                "is_active": active,
                "category_id": category_id,
            },
        )
        assert response.status_code == 201

    def skus(params: dict[str, str | int]) -> list[str]:
        response = client.get("/api/v1/products", params=params)
        assert response.status_code == 200
        return [item["sku"] for item in response.json()]

    assert skus({"category_id": drinks}) == [
        "ROOT", "CHILD", "DEEP", "SIBLING"
    ]
    assert skus({"category_id": juice}) == ["CHILD", "DEEP"]
    assert skus({"category_id": orange}) == ["DEEP"]
    assert skus({
        "category_id": drinks,
        "name": "ORANGE",
        "is_active": "true",
    }) == ["ROOT", "DEEP"]
    assert skus({
        "category_id": drinks,
        "name": "orange",
        "is_active": "false",
    }) == ["CHILD"]
    assert skus({"category_id": 999999}) == []
    assert client.get("/api/v1/summary").json() == {
        "total_products": 5,
        "total_categories": 5,
    }

    moved = client.patch(
        f"/api/v1/categories/{juice}", json={"parent_id": snacks}
    )
    assert moved.status_code == 200
    assert skus({"category_id": drinks}) == ["ROOT", "SIBLING"]
    assert skus({"category_id": snacks}) == ["CHILD", "DEEP", "OTHER"]
    assert client.get("/api/v1/summary").json() == {
        "total_products": 5,
        "total_categories": 5,
    }


@pytest.mark.parametrize(
    "params",
    [
        {"category_id": "0"},
        {"category_id": "-1"},
        {"category_id": "abc"},
        {"is_active": "invalid"},
        {"is_active": "1"},
    ],
)
def test_product_filters_reject_invalid_values(
    client: TestClient,
    params: dict[str, str],
) -> None:
    response = client.get("/api/v1/products", params=params)
    assert response.status_code == 422


@pytest.mark.parametrize(
    ("method", "url", "payload", "location"),
    [
        ("POST", "/api/v1/products", {}, ["body", "name"]),
        ("PATCH", "/api/v1/products/1", {}, ["body"]),
        ("GET", "/api/v1/products/0", None, ["path", "product_id"]),
        (
            "GET",
            "/api/v1/products?is_active=invalid",
            None,
            ["query", "is_active"],
        ),
    ],
)
def test_validation_errors_use_consistent_envelope(
    client: TestClient,
    method: str,
    url: str,
    payload: dict[str, object] | None,
    location: list[str],
) -> None:
    response = client.request(method, url, json=payload)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["message"] == "Request validation failed."
    assert any(detail["field"] == location for detail in error["details"])


def test_http_errors_use_consistent_envelope(client: TestClient) -> None:
    missing = client.get("/api/v1/no-such-route")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"

    method_not_allowed = client.put("/api/v1/products")
    assert method_not_allowed.status_code == 405
    assert method_not_allowed.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert "POST" in method_not_allowed.headers["allow"]


def test_invalid_json_does_not_expose_request_body(client: TestClient) -> None:
    response = client.post(
        "/api/v1/products",
        content='{"private":',
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert "private" not in response.text


def test_unexpected_error_is_logged_and_not_exposed(
    caplog: pytest.LogCaptureFixture,
) -> None:
    from app.api.dependencies import get_summary_repository

    def fail() -> None:
        raise RuntimeError("private diagnostic")

    app.dependency_overrides[get_summary_repository] = fail
    try:
        with TestClient(app, raise_server_exceptions=False) as test_client:
            response = test_client.get("/api/v1/summary")
    finally:
        del app.dependency_overrides[get_summary_repository]

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "INTERNAL_SERVER_ERROR",
            "message": "An unexpected error occurred.",
            "details": [],
        }
    }
    assert "private diagnostic" not in response.text
    assert "private diagnostic" in caplog.text


def test_summary_counts_categories_and_all_products(
    client: TestClient,
) -> None:
    response = client.get("/api/v1/summary")
    assert response.status_code == 200
    assert response.json() == {"total_products": 0, "total_categories": 0}

    drinks = client.post("/api/v1/categories", json={"name": "Drinks"})
    fruit = client.post("/api/v1/categories", json={"name": "Fruit"})
    assert drinks.status_code == fruit.status_code == 201
    drinks_id = drinks.json()["id"]
    fruit_id = fruit.json()["id"]
    product_ids = []
    for sku, active in (("ACTIVE", True), ("INACTIVE", False)):
        product = client.post(
            "/api/v1/products",
            json={
                "name": sku,
                "sku": sku,
                "price": "1.00",
                "quantity": 1,
                "is_active": active,
                "category_id": drinks_id,
            },
        )
        assert product.status_code == 201
        product_ids.append(product.json()["id"])

    assert client.get("/api/v1/summary").json() == {
        "total_products": 2,
        "total_categories": 2,
    }

    deleted = client.delete(f"/api/v1/products/{product_ids[0]}")
    assert deleted.status_code == 204
    assert client.delete(f"/api/v1/categories/{fruit_id}").status_code == 204
    assert client.get("/api/v1/summary").json() == {
        "total_products": 1,
        "total_categories": 1,
    }
