"""create categories and products

Revision ID: bdea02da5848
Revises: 
Create Date: 2026-12-22 17:23:31.091848

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'bdea02da5848'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "products",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("sku", sa.String(), nullable=False),
        sa.Column("price", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "price >= 0",
            name="ck_products_price_non_negative",
        ),
        sa.CheckConstraint(
            "quantity >= 0",
            name="ck_products_quantity_non_negative",
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_categories_name_ci",
        "categories",
        [sa.text("lower(name)")],
        unique=True,
    )
    op.create_index(
        "uq_products_sku_ci",
        "products",
        [sa.text("lower(sku)")],
        unique=True,
    )


def downgrade() -> None:
    op.drop_table("products")
    op.drop_table("categories")
