"""Store legacy bill amounts as decimal currency values.

Revision ID: 0003_money_precision
Revises: 0002_catalogue_fields
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_money_precision"
down_revision = "0002_catalogue_fields"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("bills") as batch_op:
        batch_op.alter_column("total_inr", existing_type=sa.Integer(), type_=sa.Numeric(14, 2), nullable=False)
    with op.batch_alter_table("bill_lines") as batch_op:
        batch_op.alter_column("unit_price_inr", existing_type=sa.Integer(), type_=sa.Numeric(14, 2), nullable=False)
        batch_op.alter_column("amount_inr", existing_type=sa.Integer(), type_=sa.Numeric(14, 2), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("bill_lines") as batch_op:
        batch_op.alter_column("amount_inr", existing_type=sa.Numeric(14, 2), type_=sa.Integer(), nullable=False)
        batch_op.alter_column("unit_price_inr", existing_type=sa.Numeric(14, 2), type_=sa.Integer(), nullable=False)
    with op.batch_alter_table("bills") as batch_op:
        batch_op.alter_column("total_inr", existing_type=sa.Numeric(14, 2), type_=sa.Integer(), nullable=False)
