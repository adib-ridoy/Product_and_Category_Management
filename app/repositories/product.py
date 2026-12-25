from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.models import Category, Product


class ProductRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, product: Product) -> Product:
        self._session.add(product)
        self._session.flush()
        return product

    def list_filtered(
        self,
        *,
        name: str | None = None,
        category_id: int | None = None,
        is_active: bool | None = None,
    ) -> list[Product]:
        statement = select(Product)

        if name is not None and name.strip():
            escaped_name = (
                name.strip()
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
            )
            statement = statement.where(
                Product.name.ilike(f"%{escaped_name}%", escape="\\")
            )
        if category_id is not None:
            categories = (
                select(Category.id)
                .where(Category.id == category_id)
                .cte(name="category_descendants", recursive=True)
            )
            categories = categories.union(
                select(Category.id).join(
                    categories, Category.parent_id == categories.c.id
                )
            )
            statement = statement.where(
                Product.category_id.in_(select(categories.c.id))
            )
        if is_active is not None:
            statement = statement.where(Product.is_active.is_(is_active))

        statement = statement.order_by(Product.id)
        return list(self._session.scalars(statement).all())

    def get_by_id(self, product_id: int) -> Product | None:
        return self._session.get(Product, product_id)

    def get_by_sku(self, sku: str) -> Product | None:
        statement = select(Product).where(
            func.lower(Product.sku) == sku.strip().lower()
        )
        return self._session.scalar(statement)

    def has_products_in_category(self, category_id: int) -> bool:
        statement = select(
            exists().where(Product.category_id == category_id)
        )
        return bool(self._session.scalar(statement))

    def update(self, product: Product) -> Product:
        self._session.add(product)
        self._session.flush()
        return product

    def delete(self, product: Product) -> None:
        self._session.delete(product)
        self._session.flush()
