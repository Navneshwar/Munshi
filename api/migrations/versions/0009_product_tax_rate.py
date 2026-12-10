"""Add a GST rate (percent) to products.

Sales lines take tax from this rate; NULL means the rate is unknown and no tax is added.

Revision ID: 0009_product_tax_rate
Revises: 0008_sales_bill_type
"""
from alembic import op
import sqlalchemy as sa

revision = "0009_product_tax_rate"
down_revision = "0008_sales_bill_type"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("products", sa.Column("tax_rate", sa.Numeric(5, 2), nullable=True))
    op.create_check_constraint("ck_products_tax_rate", "products", "tax_rate IS NULL OR (tax_rate >= 0 AND tax_rate <= 100)")


def downgrade() -> None:
    op.drop_constraint("ck_products_tax_rate", "products", type_="check")
    op.drop_column("products", "tax_rate")
