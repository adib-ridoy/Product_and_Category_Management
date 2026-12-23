from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Category, Product


class SummaryRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_counts(self) -> tuple[int, int]:
        products = select(func.count()).select_from(Product).scalar_subquery()
        categories = (
            select(func.count()).select_from(Category).scalar_subquery()
        )
        product_count, category_count = self._session.execute(
            select(products, categories)
        ).one()
        return product_count, category_count
