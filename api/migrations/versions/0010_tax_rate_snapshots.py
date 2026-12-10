"""Preserve the percentage rate used on each sales and purchase line."""
from alembic import op
import sqlalchemy as sa

revision = "0010_tax_rate_snapshots"
down_revision = "0009_product_tax_rate"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("sales_bill_lines", "purchase_bill_lines"):
        op.add_column(table, sa.Column("tax_rate_snapshot", sa.Numeric(5, 2), nullable=True))
        op.create_check_constraint(
            f"ck_{table}_tax_rate_snapshot", table,
            "tax_rate_snapshot IS NULL OR (tax_rate_snapshot >= 0 AND tax_rate_snapshot <= 100)",
        )


def downgrade() -> None:
    for table in ("purchase_bill_lines", "sales_bill_lines"):
        op.drop_constraint(f"ck_{table}_tax_rate_snapshot", table, type_="check")
        op.drop_column(table, "tax_rate_snapshot")
