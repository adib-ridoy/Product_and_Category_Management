from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response, status

from app.api.dependencies import get_product_service
from app.schemas import ProductCreate, ProductRead, ProductUpdate
from app.services.product import ProductService


router = APIRouter(prefix="/products", tags=["products"])


@router.post(
    "",
    response_model=ProductRead,
    status_code=status.HTTP_201_CREATED,
)
def create_product(
    data: ProductCreate,
    service: Annotated[ProductService, Depends(get_product_service)],
) -> ProductRead:
    product = service.create_product(data)
    return ProductRead.model_validate(product)


@router.get("", response_model=list[ProductRead])
def list_products(
    service: Annotated[ProductService, Depends(get_product_service)],
) -> list[ProductRead]:
    return [
        ProductRead.model_validate(product)
        for product in service.list_products()
    ]


@router.get("/{product_id}", response_model=ProductRead)
def get_product(
    product_id: Annotated[int, Path(gt=0)],
    service: Annotated[ProductService, Depends(get_product_service)],
) -> ProductRead:
    product = service.get_product(product_id)
    return ProductRead.model_validate(product)


@router.patch("/{product_id}", response_model=ProductRead)
def update_product(
    product_id: Annotated[int, Path(gt=0)],
    data: ProductUpdate,
    service: Annotated[ProductService, Depends(get_product_service)],
) -> ProductRead:
    product = service.update_product(product_id, data)
    return ProductRead.model_validate(product)


@router.delete(
    "/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_product(
    product_id: Annotated[int, Path(gt=0)],
    service: Annotated[ProductService, Depends(get_product_service)],
) -> Response:
    service.delete_product(product_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
