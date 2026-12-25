from collections.abc import Callable

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Category
from app.repositories import CategoryRepository, ProductRepository
from app.schemas import CategoryUpdate
from app.services.errors import ServiceError, is_postgres_constraint


class CategoryService:
    def __init__(
        self,
        session: Session,
        categories: CategoryRepository,
        products: ProductRepository,
    ) -> None:
        self._session = session
        self._categories = categories
        self._products = products

    def list_categories(self) -> list[Category]:
        return self._categories.list_all()

    def get_category(self, category_id: int) -> Category:
        category = self._categories.get_by_id(category_id)
        if category is None:
            raise ServiceError(
                "CATEGORY_NOT_FOUND",
                "Category not found.",
                404,
            )
        return category

    def create_category(
        self, name: str, *, parent_id: int | None = None
    ) -> Category:
        self._validate_parent(parent_id)
        if self._categories.get_by_name(name, parent_id) is not None:
            raise ServiceError(
                "CATEGORY_NAME_CONFLICT",
                "A category with this name already exists.",
                409,
            )

        category = Category(name=name, parent_id=parent_id)
        self._commit_or_raise_conflict(
            lambda: self._categories.create(category),
            self._name_constraint(parent_id),
            "CATEGORY_NAME_CONFLICT",
            "A category with this name already exists.",
        )
        return category

    def update_category(
        self,
        category_id: int,
        update: CategoryUpdate,
    ) -> Category:
        category = self.get_category(category_id)
        name = update.name if update.name is not None else category.name
        parent_id = (
            update.parent_id
            if "parent_id" in update.model_fields_set
            else category.parent_id
        )
        if "parent_id" in update.model_fields_set:
            self._validate_parent(parent_id, category.id)
        duplicate = self._categories.get_by_name(
            name, parent_id
        )
        if duplicate is not None and duplicate.id != category.id:
            raise ServiceError(
                "CATEGORY_NAME_CONFLICT",
                "A category with this name already exists.",
                409,
            )

        category.name = name
        category.parent_id = parent_id
        self._commit_or_raise_conflict(
            lambda: self._categories.update(category),
            self._name_constraint(parent_id),
            "CATEGORY_NAME_CONFLICT",
            "A category with this name already exists.",
        )
        return category

    def _validate_parent(
        self,
        parent_id: int | None,
        category_id: int | None = None,
    ) -> None:
        visited: set[int] = set()
        while parent_id is not None:
            if parent_id == category_id or parent_id in visited:
                raise ServiceError(
                    "INVALID_CATEGORY_PARENT",
                    "The parent would create a category cycle.",
                    422,
                )
            visited.add(parent_id)
            parent = self._categories.get_by_id(parent_id)
            if parent is None:
                raise ServiceError(
                    "INVALID_CATEGORY_PARENT",
                    "The specified parent category does not exist.",
                    422,
                )
            parent_id = parent.parent_id

    @staticmethod
    def _name_constraint(parent_id: int | None) -> str:
        return (
            "uq_categories_name_ci"
            if parent_id is None
            else "uq_categories_parent_name_ci"
        )

    def delete_category(self, category_id: int) -> None:
        category = self.get_category(category_id)
        if self._products.has_products_in_category(category_id):
            raise ServiceError(
                "CATEGORY_IN_USE",
                "A category containing products cannot be deleted.",
                409,
            )
        if self._categories.has_children(category_id):
            raise ServiceError(
                "CATEGORY_IN_USE",
                "A category containing subcategories cannot be deleted.",
                409,
            )

        try:
            self._categories.delete(category)
            self._session.commit()
        except IntegrityError as error:
            self._session.rollback()
            if is_postgres_constraint(
                error,
                "23001",
                "products_category_id_fkey",
            ):
                raise ServiceError(
                    "CATEGORY_IN_USE",
                    "A category containing products cannot be deleted.",
                    409,
                ) from error
            if is_postgres_constraint(
                error,
                "23001",
                "categories_parent_id_fkey",
            ):
                raise ServiceError(
                    "CATEGORY_IN_USE",
                    "A category containing subcategories cannot be deleted.",
                    409,
                ) from error
            raise

    def _commit_or_raise_conflict(
        self,
        operation: Callable[[], object],
        constraint_name: str,
        code: str,
        message: str,
    ) -> None:
        try:
            operation()
            self._session.commit()
        except IntegrityError as error:
            self._session.rollback()
            if is_postgres_constraint(error, "23505", constraint_name):
                raise ServiceError(code, message, 409) from error
            if is_postgres_constraint(
                error, "23503", "categories_parent_id_fkey"
            ):
                raise ServiceError(
                    "INVALID_CATEGORY_PARENT",
                    "The specified parent category does not exist.",
                    422,
                ) from error
            raise
