"""Product HSN, wholesale prices and immutable invoice classifications."""
from alembic import op

revision = "0014_hsn_wholesale"
down_revision = "0013_shop_profile_rules_consent"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE products ADD COLUMN hsn_code text CHECK (hsn_code ~ '^[0-9]{6}$')")
    op.execute("ALTER TABLE products ADD COLUMN wholesale_price numeric(14,2) CHECK (wholesale_price >= 0)")
    for table in ("sales_bill_lines", "purchase_bill_lines"):
        op.execute(f"ALTER TABLE {table} ADD COLUMN hsn_code_snapshot text CHECK (hsn_code_snapshot ~ '^[0-9]{{6}}$')")
    op.execute("ALTER TABLE sales_bill_lines ADD COLUMN price_tier text NOT NULL DEFAULT 'retail' CHECK (price_tier IN ('retail','wholesale'))")


def downgrade():
    op.execute("ALTER TABLE sales_bill_lines DROP COLUMN price_tier")
    for table in ("sales_bill_lines", "purchase_bill_lines"):
        op.execute(f"ALTER TABLE {table} DROP COLUMN hsn_code_snapshot")
    op.execute("ALTER TABLE products DROP COLUMN wholesale_price, DROP COLUMN hsn_code")
