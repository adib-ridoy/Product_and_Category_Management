from collections.abc import AsyncIterator, Awaitable, Callable, Iterator

import httpx
import pytest
from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.api.errors import (
    http_error_handler,
    service_error_handler,
    validation_error_handler,
)
from app.main import app


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("handler", "expected_type"),
    [
        (service_error_handler, "ServiceError"),
        (validation_error_handler, "RequestValidationError"),
        (http_error_handler, "HTTPException"),
    ],
)
async def test_error_handlers_reject_unexpected_exception_types(
    handler: Callable[[Request, Exception], Awaitable[JSONResponse]],
    expected_type: str,
) -> None:
    with pytest.raises(TypeError, match=f"Expected {expected_type}."):
        await handler(Request({"type": "http"}), ValueError("unexpected"))


@pytest.fixture
async def httpx_client(
    db_session: Session,
) -> AsyncIterator[httpx.AsyncClient]:
    def override_get_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            yield client
    finally:
        del app.dependency_overrides[get_db]


@pytest.mark.anyio
async def test_httpx_crud_search_filters_and_counts(
    httpx_client: httpx.AsyncClient,
) -> None:
    summary = await httpx_client.get("/api/v1/summary")
    assert summary.json() == {"total_products": 0, "total_categories": 0}

    drinks = await httpx_client.post(
        "/api/v1/categories", json={"name": "Drinks"}
    )
    fruit = await httpx_client.post(
        "/api/v1/categories", json={"name": "Fruit"}
    )
    assert drinks.status_code == fruit.status_code == 201
    drinks_id = drinks.json()["id"]
    fruit_id = fruit.json()["id"]

    renamed = await httpx_client.patch(
        f"/api/v1/categories/{drinks_id}",
        json={"name": "Beverages"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Beverages"
    assert (await httpx_client.get(
        f"/api/v1/categories/{drinks_id}"
    )).json() == renamed.json()
    assert len((await httpx_client.get("/api/v1/categories")).json()) == 2

    base_product = {
        "name": "Orange Juice",
        "sku": "JUICE-001",
        "price": "4.50",
        "quantity": 12,
        "is_active": True,
        "category_id": drinks_id,
    }
    active = await httpx_client.post(
        "/api/v1/products", json=base_product
    )
    inactive = await httpx_client.post(
        "/api/v1/products",
        json={**base_product, "sku": "JUICE-002", "is_active": False},
    )
    assert active.status_code == inactive.status_code == 201
    active_id = active.json()["id"]
    inactive_id = inactive.json()["id"]
    product_url = f"/api/v1/products/{active_id}"
    assert (await httpx_client.get(product_url)).json() == active.json()

    filtered = await httpx_client.get(
        "/api/v1/products",
        params={
            "name": "ORANGE",
            "category_id": drinks_id,
            "is_active": "false",
        },
    )
    assert filtered.status_code == 200
    assert [product["id"] for product in filtered.json()] == [inactive_id]

    updated = await httpx_client.patch(
        product_url,
        json={"category_id": fruit_id, "quantity": 3},
    )
    assert updated.status_code == 200
    assert updated.json()["category_id"] == fruit_id
    assert updated.json()["quantity"] == 3
    assert (await httpx_client.get("/api/v1/summary")).json() == {
        "total_products": 2,
        "total_categories": 2,
    }

    deleted = await httpx_client.delete(product_url)
    assert deleted.status_code == 204
    assert deleted.content == b""
    assert (await httpx_client.get(product_url)).status_code == 404
    assert (await httpx_client.delete(
        f"/api/v1/products/{inactive_id}"
    )).status_code == 204
    assert (await httpx_client.delete(
        f"/api/v1/categories/{fruit_id}"
    )).status_code == 204
    assert (await httpx_client.get("/api/v1/summary")).json() == {
        "total_products": 0,
        "total_categories": 1,
    }


@pytest.mark.anyio
async def test_httpx_validation_and_business_errors(
    httpx_client: httpx.AsyncClient,
) -> None:
    category = await httpx_client.post(
        "/api/v1/categories", json={"name": "Drinks"}
    )
    assert category.status_code == 201
    category_id = category.json()["id"]
    product = {
        "name": "Orange Juice",
        "sku": "JUICE-001",
        "price": "4.50",
        "quantity": 12,
        "is_active": True,
        "category_id": category_id,
    }
    created = await httpx_client.post("/api/v1/products", json=product)
    assert created.status_code == 201

    duplicate = await httpx_client.post(
        "/api/v1/products", json={**product, "sku": "juice-001"}
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "SKU_CONFLICT"

    missing = await httpx_client.post(
        "/api/v1/products",
        json={**product, "sku": "OTHER", "category_id": 999},
    )
    assert missing.status_code == 422
    assert missing.json()["error"]["code"] == "INVALID_CATEGORY"

    invalid = await httpx_client.post(
        "/api/v1/products",
        json={**product, "sku": "OTHER", "quantity": -1},
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "VALIDATION_ERROR"

    prohibited = await httpx_client.delete(
        f"/api/v1/categories/{category_id}"
    )
    assert prohibited.status_code == 409
    assert prohibited.json()["error"]["code"] == "CATEGORY_IN_USE"
    assert (await httpx_client.get("/api/v1/summary")).json() == {
        "total_products": 1,
        "total_categories": 1,
    }
