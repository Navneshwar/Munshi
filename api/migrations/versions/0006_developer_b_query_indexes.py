"""Add query indexes for inventory, sales, payments and credit lookups.

Revision ID: 0006_developer_b_query_indexes
Revises: 0005_target_ddl_schema
"""
from alembic import op
import sqlalchemy as sa

revision = "0006_developer_b_query_indexes"
down_revision = "0005_target_ddl_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_stock_batches_allocate", "stock_batches",
        ["shop_id", "product_id", "location_id", "expiry_date", "received_at", "id"],
        postgresql_where=sa.text("status = 'active' AND remaining_quantity > 0"),
    )
    op.create_index(
        "ix_stock_movements_shop_created", "stock_movements",
        ["shop_id", sa.text("created_at DESC"), sa.text("id DESC")],
    )
    op.create_index(
        "ix_sales_bills_shop_date", "sales_bills",
        ["shop_id", sa.text("bill_date DESC"), sa.text("id DESC")],
    )
    op.create_index("ix_payment_allocations_shop_payment", "payment_allocations", ["shop_id", "payment_id"])
    op.create_index("ix_payment_allocations_shop_sales_bill", "payment_allocations", ["shop_id", "sales_bill_id"])
    op.create_index("ix_payment_allocations_shop_purchase_bill", "payment_allocations", ["shop_id", "purchase_bill_id"])
    op.create_index(
        "ix_credit_policies_shop_customer_effective", "customer_credit_policies",
        ["shop_id", "customer_id", "effective_from"],
        postgresql_where=sa.text("status = 'active'"),
    )


def downgrade() -> None:
    op.drop_index("ix_credit_policies_shop_customer_effective", table_name="customer_credit_policies")
    op.drop_index("ix_payment_allocations_shop_purchase_bill", table_name="payment_allocations")
    op.drop_index("ix_payment_allocations_shop_sales_bill", table_name="payment_allocations")
    op.drop_index("ix_payment_allocations_shop_payment", table_name="payment_allocations")
    op.drop_index("ix_sales_bills_shop_date", table_name="sales_bills")
    op.drop_index("ix_stock_movements_shop_created", table_name="stock_movements")
    op.drop_index("ix_stock_batches_allocate", table_name="stock_batches")
