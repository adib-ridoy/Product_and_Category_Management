from collections.abc import Generator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.repositories import CategoryRepository, ProductRepository
from app.services.category import CategoryService


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_category_service(
    session: Annotated[Session, Depends(get_db)],
) -> CategoryService:
    categories = CategoryRepository(session)
    products = ProductRepository(session)
    return CategoryService(session, categories, products)
