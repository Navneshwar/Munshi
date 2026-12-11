"""Make Brand / Company part of product identity and snapshot it on bills."""
from alembic import op
import sqlalchemy as sa

revision = "0011_product_brand_identity"
down_revision = "0010_tax_rate_snapshots"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A nullable key preserves all existing products. New/edited complete product
    # identities receive a key from the API; legacy rows are checked by the API
    # until they are edited and assigned one.
    op.add_column("products", sa.Column("identity_key", sa.String(length=64), nullable=True))
    op.create_index(
        "uq_products_shop_identity_key",
        "products",
        ["shop_id", "identity_key"],
        unique=True,
        postgresql_where=sa.text("identity_key IS NOT NULL"),
    )

    # Aliases can legitimately overlap between different brands. Resolution
    # returns an ambiguity when an alias points to more than one product.
    op.execute(
        "ALTER TABLE product_aliases "
        "DROP CONSTRAINT IF EXISTS product_aliases_shop_id_normalized_alias_key"
    )
    op.create_index(
        "uq_product_aliases_product_normalized",
        "product_aliases",
        ["shop_id", "product_id", "normalized_alias"],
        unique=True,
    )

    op.add_column("sales_bill_lines", sa.Column("brand_snapshot", sa.Text(), nullable=True))
    op.add_column("purchase_bill_lines", sa.Column("product_name_snapshot", sa.Text(), nullable=True))
    op.add_column("purchase_bill_lines", sa.Column("brand_snapshot", sa.Text(), nullable=True))

    # Backfill existing history from the linked catalogue record once. After
    # this migration, new transactions store the snapshots at creation time.
    op.execute("""
        UPDATE sales_bill_lines AS line
        SET brand_snapshot = product.brand
        FROM products AS product
        WHERE product.shop_id = line.shop_id AND product.id = line.product_id
    """)
    op.execute("""
        UPDATE purchase_bill_lines AS line
        SET product_name_snapshot = product.name,
            brand_snapshot = product.brand
        FROM products AS product
        WHERE product.shop_id = line.shop_id AND product.id = line.product_id
    """)
    op.alter_column("purchase_bill_lines", "product_name_snapshot", nullable=False)


def downgrade() -> None:
    op.alter_column("purchase_bill_lines", "product_name_snapshot", nullable=True)
    op.drop_column("purchase_bill_lines", "brand_snapshot")
    op.drop_column("purchase_bill_lines", "product_name_snapshot")
    op.drop_column("sales_bill_lines", "brand_snapshot")
    op.drop_index("uq_product_aliases_product_normalized", table_name="product_aliases")
    op.create_unique_constraint(
        "product_aliases_shop_id_normalized_alias_key",
        "product_aliases",
        ["shop_id", "normalized_alias"],
    )
    op.drop_index("uq_products_shop_identity_key", table_name="products")
    op.drop_column("products", "identity_key")
