"""Add shop-wide reorder thresholds owned by Inventory.

The target DDL has no reorder-level field. Keep this Inventory-owned and avoid
changing Catalogue's products table. A zero threshold disables low-stock alerts.

Revision ID: 0007_inventory_thresholds
Revises: 0006_developer_b_query_indexes
"""
from alembic import op
import sqlalchemy as sa

revision = "0007_inventory_thresholds"
down_revision = "0006_developer_b_query_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inventory_reorder_thresholds",
        sa.Column("id", sa.Uuid(), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("shop_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("minimum_quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("minimum_quantity >= 0", name="ck_inventory_reorder_threshold_nonnegative"),
        sa.ForeignKeyConstraint(["shop_id"], ["shops.id"]),
        sa.ForeignKeyConstraint(["shop_id", "product_id"], ["products.shop_id", "products.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("shop_id", "product_id", name="uq_inventory_reorder_threshold_shop_product"),
    )


def downgrade() -> None:
    op.drop_table("inventory_reorder_thresholds")
