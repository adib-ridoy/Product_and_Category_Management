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

    def create_category(self, name: str) -> Category:
        if self._categories.get_by_name(name) is not None:
            raise ServiceError(
                "CATEGORY_NAME_CONFLICT",
                "A category with this name already exists.",
                409,
            )

        category = Category(name=name)
        self._commit_or_raise_conflict(
            lambda: self._categories.create(category),
            "uq_categories_name_ci",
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
        if update.name is None:
            raise ValueError(
                "A validated category update must include a name."
            )

        duplicate = self._categories.get_by_name(
            update.name, category.parent_id
        )
        if duplicate is not None and duplicate.id != category.id:
            raise ServiceError(
                "CATEGORY_NAME_CONFLICT",
                "A category with this name already exists.",
                409,
            )

        category.name = update.name
        self._commit_or_raise_conflict(
            lambda: self._categories.update(category),
            (
                "uq_categories_name_ci"
                if category.parent_id is None
                else "uq_categories_parent_name_ci"
            ),
            "CATEGORY_NAME_CONFLICT",
            "A category with this name already exists.",
        )
        return category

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
            raise
