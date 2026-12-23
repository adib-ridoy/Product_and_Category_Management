from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Category


class CategoryRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, category: Category) -> Category:
        self._session.add(category)
        self._session.flush()
        return category

    def list_all(self) -> list[Category]:
        statement = select(Category).order_by(Category.id)
        return list(self._session.scalars(statement).all())

    def get_by_id(self, category_id: int) -> Category | None:
        return self._session.get(Category, category_id)

    def get_by_name(self, name: str) -> Category | None:
        statement = select(Category).where(
            func.lower(Category.name) == name.strip().lower()
        )
        return self._session.scalar(statement)

    def update(self, category: Category) -> Category:
        self._session.add(category)
        self._session.flush()
        return category

    def delete(self, category: Category) -> None:
        self._session.delete(category)
        self._session.flush()
