"""Add catalogue identity fields without replacing legacy item identifiers.

Revision ID: 0002_catalogue_fields
Revises: 0001_legacy_schema
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_catalogue_fields"
down_revision = "0001_legacy_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('active', 'inactive')", name="category_status_valid"),
        sa.ForeignKeyConstraint(["parent_id"], ["categories.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_categories_parent_name", "categories", ["parent_id", "name"])

    with op.batch_alter_table("items") as batch_op:
        batch_op.add_column(sa.Column("manufacturer_name", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("variant", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("product_code", sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column("category_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("size_value", sa.Numeric(14, 4), nullable=True))
        batch_op.add_column(sa.Column("size_unit", sa.String(length=40), nullable=True))
        batch_op.add_column(sa.Column("description", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("status", sa.String(length=20), nullable=False, server_default="active"))
        batch_op.create_foreign_key("fk_items_category_id_categories", "categories", ["category_id"], ["id"])
        batch_op.alter_column("price_inr", type_=sa.Numeric(14, 2), existing_type=sa.Integer(), nullable=True)
        batch_op.alter_column("status", server_default=None)

    op.create_index(
        "uq_items_product_code",
        "items",
        ["product_code"],
        unique=True,
        postgresql_where=sa.text("product_code IS NOT NULL"),
        sqlite_where=sa.text("product_code IS NOT NULL"),
    )

    with op.batch_alter_table("item_aliases") as batch_op:
        batch_op.add_column(sa.Column("normalized_alias", sa.String(length=300), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("language", sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column("source", sa.String(length=30), nullable=False, server_default="owner"))

    op.execute("UPDATE item_aliases SET normalized_alias = lower(trim(alias)) WHERE normalized_alias = ''")
    with op.batch_alter_table("item_aliases") as batch_op:
        batch_op.alter_column("normalized_alias", server_default=None)
        batch_op.alter_column("source", server_default=None)
    op.create_index("ix_item_aliases_normalized_alias", "item_aliases", ["normalized_alias"])

    op.create_table(
        "product_price_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("old_price", sa.Numeric(14, 2), nullable=True),
        sa.Column("new_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=40), nullable=True),
        sa.CheckConstraint("new_price >= 0", name="product_new_price_nonnegative"),
        sa.CheckConstraint("old_price IS NULL OR old_price >= 0", name="product_old_price_nonnegative"),
        sa.ForeignKeyConstraint(["product_id"], ["items.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_product_price_history_product_effective",
        "product_price_history",
        ["product_id", "effective_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_product_price_history_product_effective", table_name="product_price_history")
    op.drop_table("product_price_history")
    op.drop_index("uq_items_product_code", table_name="items")
    op.drop_index("ix_item_aliases_normalized_alias", table_name="item_aliases")
    with op.batch_alter_table("item_aliases") as batch_op:
        batch_op.drop_column("source")
        batch_op.drop_column("language")
        batch_op.drop_column("normalized_alias")
    with op.batch_alter_table("items") as batch_op:
        batch_op.alter_column("price_inr", type_=sa.Integer(), existing_type=sa.Numeric(14, 2), nullable=True)
        batch_op.drop_constraint("fk_items_category_id_categories", type_="foreignkey")
        batch_op.drop_column("status")
        batch_op.drop_column("description")
        batch_op.drop_column("size_unit")
        batch_op.drop_column("size_value")
        batch_op.drop_column("category_id")
        batch_op.drop_column("product_code")
        batch_op.drop_column("variant")
        batch_op.drop_column("manufacturer_name")
    op.drop_index("ix_categories_parent_name", table_name="categories")
    op.drop_table("categories")
