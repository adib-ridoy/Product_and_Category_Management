from collections.abc import Callable

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Product
from app.repositories import CategoryRepository, ProductRepository
from app.schemas import ProductCreate, ProductUpdate
from app.services.errors import ServiceError, is_postgres_constraint


class ProductService:
    def __init__(
        self,
        session: Session,
        products: ProductRepository,
        categories: CategoryRepository,
    ) -> None:
        self._session = session
        self._products = products
        self._categories = categories

    def list_products(
        self,
        *,
        name: str | None = None,
        category_id: int | None = None,
        is_active: bool | None = None,
    ) -> list[Product]:
        return self._products.list_filtered(
            name=name,
            category_id=category_id,
            is_active=is_active,
        )

    def get_product(self, product_id: int) -> Product:
        product = self._products.get_by_id(product_id)
        if product is None:
            raise ServiceError(
                "PRODUCT_NOT_FOUND",
                "Product not found.",
                404,
            )
        return product

    def create_product(self, data: ProductCreate) -> Product:
        self._require_category(data.category_id)
        if self._products.get_by_sku(data.sku) is not None:
            raise ServiceError(
                "SKU_CONFLICT",
                "A product with this SKU already exists.",
                409,
            )

        product = Product(
            name=data.name,
            sku=data.sku,
            price=data.price,
            quantity=data.quantity,
            is_active=data.is_active,
            category_id=data.category_id,
        )
        self._commit_or_raise_sku_conflict(
            lambda: self._products.create(product)
        )
        return product

    def update_product(
        self,
        product_id: int,
        update: ProductUpdate,
    ) -> Product:
        product = self.get_product(product_id)

        if update.sku is not None:
            duplicate = self._products.get_by_sku(update.sku)
            if duplicate is not None and duplicate.id != product.id:
                raise ServiceError(
                    "SKU_CONFLICT",
                    "A product with this SKU already exists.",
                    409,
                )
        if update.category_id is not None:
            self._require_category(update.category_id)

        if update.name is not None:
            product.name = update.name
        if update.sku is not None:
            product.sku = update.sku
        if update.price is not None:
            product.price = update.price
        if update.quantity is not None:
            product.quantity = update.quantity
        if update.is_active is not None:
            product.is_active = update.is_active
        if update.category_id is not None:
            product.category_id = update.category_id

        self._commit_or_raise_sku_conflict(
            lambda: self._products.update(product)
        )
        return product

    def delete_product(self, product_id: int) -> None:
        product = self.get_product(product_id)
        self._products.delete(product)
        self._session.commit()

    def _require_category(self, category_id: int) -> None:
        if self._categories.get_by_id(category_id) is None:
            raise ServiceError(
                "INVALID_CATEGORY",
                "The specified category does not exist.",
                422,
            )

    def _commit_or_raise_sku_conflict(
        self,
        operation: Callable[[], object],
    ) -> None:
        try:
            operation()
            self._session.commit()
        except IntegrityError as error:
            self._session.rollback()
            if is_postgres_constraint(error, "23505", "uq_products_sku_ci"):
                raise ServiceError(
                    "SKU_CONFLICT",
                    "A product with this SKU already exists.",
                    409,
                ) from error
            if is_postgres_constraint(
                error,
                "23503",
                "products_category_id_fkey",
            ):
                raise ServiceError(
                    "INVALID_CATEGORY",
                    "The specified category does not exist.",
                    422,
                ) from error
            raise
