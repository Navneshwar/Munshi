"""Add cash/credit bill type to sales bills.

A cash bill is paid when it is completed; a credit bill stays unpaid and counts
toward the customer's outstanding. Existing bills were all left unpaid, so they
become 'credit'.

Revision ID: 0008_sales_bill_type
Revises: 0007_inventory_thresholds
"""
from alembic import op
import sqlalchemy as sa

revision = "0008_sales_bill_type"
down_revision = "0007_inventory_thresholds"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("sales_bills", sa.Column("bill_type", sa.Text(), nullable=False, server_default="credit"))
    op.create_check_constraint("ck_sales_bills_bill_type", "sales_bills", "bill_type IN ('cash','credit')")


def downgrade() -> None:
    op.drop_constraint("ck_sales_bills_bill_type", "sales_bills", type_="check")
    op.drop_column("sales_bills", "bill_type")
