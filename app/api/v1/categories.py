from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response, status

from app.api.dependencies import get_category_service
from app.schemas import CategoryCreate, CategoryRead, CategoryUpdate
from app.services.category import CategoryService


router = APIRouter(prefix="/categories", tags=["categories"])


@router.post(
    "",
    response_model=CategoryRead,
    status_code=status.HTTP_201_CREATED,
)
def create_category(
    data: CategoryCreate,
    service: Annotated[CategoryService, Depends(get_category_service)],
) -> CategoryRead:
    category = service.create_category(data.name, parent_id=data.parent_id)
    return CategoryRead.model_validate(category)


@router.get("", response_model=list[CategoryRead])
def list_categories(
    service: Annotated[CategoryService, Depends(get_category_service)],
) -> list[CategoryRead]:
    return [
        CategoryRead.model_validate(category)
        for category in service.list_categories()
    ]


@router.get("/{category_id}", response_model=CategoryRead)
def get_category(
    category_id: Annotated[int, Path(gt=0)],
    service: Annotated[CategoryService, Depends(get_category_service)],
) -> CategoryRead:
    category = service.get_category(category_id)
    return CategoryRead.model_validate(category)


@router.patch("/{category_id}", response_model=CategoryRead)
def update_category(
    category_id: Annotated[int, Path(gt=0)],
    data: CategoryUpdate,
    service: Annotated[CategoryService, Depends(get_category_service)],
) -> CategoryRead:
    category = service.update_category(category_id, data)
    return CategoryRead.model_validate(category)


@router.delete(
    "/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_category(
    category_id: Annotated[int, Path(gt=0)],
    service: Annotated[CategoryService, Depends(get_category_service)],
) -> Response:
    service.delete_category(category_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
