from __future__ import annotations

from sqlalchemy import Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    products: Mapped[list[Product]] = relationship(
        back_populates="category",
        passive_deletes="all",
    )


Index("uq_categories_name_ci", func.lower(Category.name), unique=True)
