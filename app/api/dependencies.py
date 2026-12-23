from collections.abc import Generator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.repositories import (
    CategoryRepository,
    ProductRepository,
    SummaryRepository,
)
from app.services.category import CategoryService
from app.services.product import ProductService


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


def get_product_service(
    session: Annotated[Session, Depends(get_db)],
) -> ProductService:
    products = ProductRepository(session)
    categories = CategoryRepository(session)
    return ProductService(session, products, categories)


def get_summary_repository(
    session: Annotated[Session, Depends(get_db)],
) -> SummaryRepository:
    return SummaryRepository(session)
