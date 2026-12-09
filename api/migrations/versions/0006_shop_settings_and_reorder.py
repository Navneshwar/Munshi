"""Add shop profile settings and product replenishment threshold fields.

Revision ID: 0006_shop_settings_and_reorder
Revises: 0005_target_ddl_schema
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0006_shop_settings_and_reorder"
down_revision = "0005_target_ddl_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    shop_columns = {column["name"] for column in sa.inspect(bind).get_columns("shops")}
    product_columns = {column["name"] for column in sa.inspect(bind).get_columns("products")}
    if "phone" not in shop_columns:
        op.add_column("shops", sa.Column("phone", sa.Text(), nullable=True))
    if "address" not in shop_columns:
        op.add_column("shops", sa.Column("address", sa.Text(), nullable=True))
    if "preferred_language" not in shop_columns:
        op.add_column("shops", sa.Column("preferred_language", sa.Text(), nullable=False, server_default="Tamil"))
    if "units" not in shop_columns:
        op.add_column("shops", sa.Column("units", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")))
    if "reorder_level" not in product_columns:
        op.add_column("products", sa.Column("reorder_level", sa.Numeric(14, 3), nullable=False, server_default="0"))
    constraints = {constraint["name"] for constraint in sa.inspect(bind).get_check_constraints("products")}
    if "ck_products_reorder_level_nonnegative" not in constraints:
        op.create_check_constraint("ck_products_reorder_level_nonnegative", "products", "reorder_level >= 0")


def downgrade() -> None:
    # Keep these additive fields in place when rolling the revision pointer back.
    # The updated 0005 baseline also contains them, and older application code ignores them.
    pass
