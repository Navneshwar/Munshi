"""Add owner capital, expense and opening balance entries."""
from alembic import op
import sqlalchemy as sa

revision = "0012_capital_ledger"
down_revision = "0011_product_brand_identity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 0005 loads the current target DDL, which already includes this table.
    # Existing installations still need the original creation path below.
    if sa.inspect(op.get_bind()).has_table("capital_entries"):
        required = {'id', 'shop_id', 'entry_type', 'amount', 'reason', 'category', 'occurred_at', 'actor_id', 'created_at'}
        columns = {column['name'] for column in sa.inspect(op.get_bind()).get_columns('capital_entries')}
        if not required.issubset(columns):
            raise RuntimeError('Existing capital_entries does not match the required ledger contract')
        op.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_capital_entries_shop_opening ON capital_entries(shop_id) WHERE entry_type='opening'")
        op.execute("CREATE INDEX IF NOT EXISTS ix_capital_entries_shop_occurred ON capital_entries(shop_id,occurred_at)")
        return
    op.create_table(
        "capital_entries",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("shop_id", sa.Uuid(), sa.ForeignKey("shops.id"), nullable=False),
        sa.Column("entry_type", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("entry_type IN ('opening','contribution','withdrawal','expense')", name="capital_entry_type_valid"),
        sa.CheckConstraint("amount >= 0 AND (entry_type='opening' OR amount > 0)", name="capital_entry_amount_valid"),
        sa.UniqueConstraint("shop_id", "id", name="uq_capital_entries_shop_id"),
    )
    op.create_index("uq_capital_entries_shop_opening", "capital_entries", ["shop_id"], unique=True,
                    postgresql_where=sa.text("entry_type='opening'"))
    op.create_index("ix_capital_entries_shop_occurred", "capital_entries", ["shop_id", "occurred_at"])


def downgrade() -> None:
    op.drop_index("ix_capital_entries_shop_occurred", table_name="capital_entries")
    op.drop_index("uq_capital_entries_shop_opening", table_name="capital_entries")
    op.drop_table("capital_entries")
