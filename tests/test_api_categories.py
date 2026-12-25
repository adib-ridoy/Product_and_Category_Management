from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.main import app
from app.models import Product
from app.repositories import CategoryRepository, ProductRepository


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    def override_get_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_category_crud_endpoints(client: TestClient) -> None:
    created = client.post(
        "/api/v1/categories",
        json={"name": "  Beverages  "},
    )
    assert created.status_code == 201
    category = created.json()
    assert category == {"id": 1, "name": "Beverages", "parent_id": None}

    assert client.get("/api/v1/categories").json() == [category]
    retrieved = client.get(f"/api/v1/categories/{category['id']}")
    assert retrieved.json() == category

    updated = client.patch(
        f"/api/v1/categories/{category['id']}",
        json={"name": "Drinks"},
    )
    assert updated.status_code == 200
    assert updated.json() == {
        "id": category["id"],
        "name": "Drinks",
        "parent_id": None,
    }

    deleted = client.delete(f"/api/v1/categories/{category['id']}")
    assert deleted.status_code == 204
    assert deleted.content == b""


def test_category_parent_create_move_and_detach(client: TestClient) -> None:
    first = client.post(
        "/api/v1/categories", json={"name": "Drinks", "parent_id": None}
    ).json()
    second = client.post("/api/v1/categories", json={"name": "Food"}).json()
    child_response = client.post(
        "/api/v1/categories", json={"name": "Juice", "parent_id": first["id"]}
    )
    assert child_response.status_code == 201
    child = child_response.json()
    assert child["parent_id"] == first["id"]
    grandchild = client.post(
        "/api/v1/categories",
        json={"name": "Orange", "parent_id": child["id"]},
    ).json()
    child_url = f"/api/v1/categories/{child['id']}"
    assert client.get("/api/v1/categories").json() == [
        first,
        second,
        child,
        grandchild,
    ]

    renamed = client.patch(child_url, json={"name": "Fresh Juice"})
    assert renamed.status_code == 200
    assert renamed.json()["parent_id"] == first["id"]
    moved = client.patch(child_url, json={"parent_id": second["id"]})
    assert moved.status_code == 200
    assert moved.json()["parent_id"] == second["id"]
    assert client.get(
        f"/api/v1/categories/{grandchild['id']}"
    ).json()["parent_id"] == child["id"]
    detached = client.patch(child_url, json={"parent_id": None})
    assert detached.status_code == 200
    assert detached.json()["parent_id"] is None


def test_category_parent_validation_and_name_conflicts(
    client: TestClient,
) -> None:
    first = client.post("/api/v1/categories", json={"name": "Drinks"}).json()
    second = client.post("/api/v1/categories", json={"name": "Food"}).json()
    child = client.post(
        "/api/v1/categories",
        json={"name": "Juice", "parent_id": first["id"]},
    ).json()
    other = client.post(
        "/api/v1/categories",
        json={"name": "juice", "parent_id": second["id"]},
    )
    assert other.status_code == 201
    grandchild = client.post(
        "/api/v1/categories",
        json={"name": "Orange", "parent_id": child["id"]},
    ).json()

    duplicate = client.post(
        "/api/v1/categories",
        json={"name": "JUICE", "parent_id": first["id"]},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "CATEGORY_NAME_CONFLICT"
    conflict = client.patch(
        f"/api/v1/categories/{child['id']}", json={"parent_id": second["id"]}
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "CATEGORY_NAME_CONFLICT"

    for category_id, parent_id in (
        (first["id"], first["id"]),
        (first["id"], child["id"]),
        (first["id"], grandchild["id"]),
        (child["id"], 999999),
    ):
        response = client.patch(
            f"/api/v1/categories/{category_id}",
            json={"parent_id": parent_id},
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "INVALID_CATEGORY_PARENT"
    missing_parent = client.post(
        "/api/v1/categories", json={"name": "Missing", "parent_id": 999999}
    )
    assert missing_parent.status_code == 422
    assert missing_parent.json()["error"]["code"] == "INVALID_CATEGORY_PARENT"
    assert client.get(
        f"/api/v1/categories/{child['id']}"
    ).json()["parent_id"] == first["id"]
    assert (
        client.get(f"/api/v1/categories/{first['id']}").json()["parent_id"]
        is None
    )


def test_category_endpoints_return_consistent_service_errors(
    client: TestClient,
) -> None:
    created = client.post(
        "/api/v1/categories",
        json={"name": "Beverages"},
    )
    category_id = created.json()["id"]

    duplicate = client.post(
        "/api/v1/categories",
        json={"name": "beverages"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "CATEGORY_NAME_CONFLICT"

    missing = client.get("/api/v1/categories/999")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "CATEGORY_NOT_FOUND"

    invalid_id = client.get("/api/v1/categories/0")
    assert invalid_id.status_code == 422

    assert category_id == 1


def test_category_delete_endpoint_rejects_category_with_products(
    client: TestClient,
    db_session: Session,
) -> None:
    created = client.post(
        "/api/v1/categories",
        json={"name": "Beverages"},
    )
    category_id = created.json()["id"]
    category = CategoryRepository(db_session).get_by_id(category_id)
    assert category is not None
    ProductRepository(db_session).create(
        Product(
            name="Orange Juice",
            sku="DRINK-001",
            price=1,
            quantity=2,
            is_active=True,
            category_id=category_id,
        )
    )
    db_session.commit()

    response = client.delete(f"/api/v1/categories/{category_id}")

    assert response.status_code == 409
    assert response.json() == {
        "error": {
            "code": "CATEGORY_IN_USE",
            "message": "A category containing products cannot be deleted.",
            "details": [],
        }
    }


def test_category_delete_endpoint_rejects_category_with_children(
    client: TestClient,
) -> None:
    parent = client.post("/api/v1/categories", json={"name": "Drinks"}).json()
    child = client.post(
        "/api/v1/categories",
        json={"name": "Juice", "parent_id": parent["id"]},
    ).json()

    response = client.delete(f"/api/v1/categories/{parent['id']}")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CATEGORY_IN_USE"
    assert client.get(f"/api/v1/categories/{child['id']}").json() == child
    assert (
        client.delete(f"/api/v1/categories/{child['id']}").status_code == 204
    )
    assert (
        client.delete(f"/api/v1/categories/{parent['id']}").status_code == 204
    )
