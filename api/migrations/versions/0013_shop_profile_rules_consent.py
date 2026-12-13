"""Shop profile (phone, address, GSTIN, owner WhatsApp), shop rules and customer phone consent."""
from alembic import op

revision = "0013_shop_profile_rules_consent"
down_revision = "0012_capital_ledger"
branch_labels = None
depends_on = None

# IF NOT EXISTS: 0005 loads target_schema_v2.sql, which already has these columns on a fresh database.
SHOP_COLUMNS = (
    "phone text", "address text", "gstin text", "owner_whatsapp text",
    "default_reorder_level numeric(14,3) NOT NULL DEFAULT 0 CHECK (default_reorder_level >= 0)",
    "confirm_quantity_above integer NOT NULL DEFAULT 50 CHECK (confirm_quantity_above > 0)",
)


def upgrade() -> None:
    for column in SHOP_COLUMNS:
        op.execute(f"ALTER TABLE shops ADD COLUMN IF NOT EXISTS {column}")
    op.execute("ALTER TABLE customers ADD COLUMN IF NOT EXISTS phone_consent_at timestamptz")


def downgrade() -> None:
    op.execute("ALTER TABLE customers DROP COLUMN IF EXISTS phone_consent_at")
    for column in SHOP_COLUMNS:
        op.execute(f"ALTER TABLE shops DROP COLUMN IF EXISTS {column.split()[0]}")
