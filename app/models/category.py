from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.product import Product


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT"),
        nullable=True,
    )
    parent: Mapped[Category | None] = relationship(
        back_populates="children",
        remote_side=[id],
    )
    children: Mapped[list[Category]] = relationship(
        back_populates="parent",
        passive_deletes="all",
    )
    products: Mapped[list[Product]] = relationship(
        back_populates="category",
        passive_deletes="all",
    )


Index(
    "uq_categories_name_ci",
    func.lower(Category.name),
    unique=True,
    postgresql_where=Category.parent_id.is_(None),
    sqlite_where=Category.parent_id.is_(None),
)
Index(
    "uq_categories_parent_name_ci",
    Category.parent_id,
    func.lower(Category.name),
    unique=True,
    postgresql_where=Category.parent_id.is_not(None),
    sqlite_where=Category.parent_id.is_not(None),
)
