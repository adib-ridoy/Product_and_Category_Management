"""Add category hierarchy and sibling-scoped names.

Revision ID: 71e34c85a512
Revises: bdea02da5848
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "71e34c85a512"
down_revision: Union[str, Sequence[str], None] = "bdea02da5848"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "categories",
        sa.Column("parent_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "categories_parent_id_fkey",
        "categories",
        "categories",
        ["parent_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.drop_index("uq_categories_name_ci", table_name="categories")
    op.create_index(
        "uq_categories_name_ci",
        "categories",
        [sa.text("lower(name)")],
        unique=True,
        postgresql_where=sa.text("parent_id IS NULL"),
    )
    op.create_index(
        "uq_categories_parent_name_ci",
        "categories",
        ["parent_id", sa.text("lower(name)")],
        unique=True,
        postgresql_where=sa.text("parent_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.create_index(
        "uq_categories_name_ci_global",
        "categories",
        [sa.text("lower(name)")],
        unique=True,
    )
    op.drop_index("uq_categories_parent_name_ci", table_name="categories")
    op.drop_index("uq_categories_name_ci", table_name="categories")
    op.drop_constraint(
        "categories_parent_id_fkey", "categories", type_="foreignkey"
    )
    op.drop_column("categories", "parent_id")
    op.execute(
        "ALTER INDEX uq_categories_name_ci_global "
        "RENAME TO uq_categories_name_ci"
    )
