"""Add customer/supplier foundations, purchasing and import/export tables.

Revision ID: 0004_people_purchasing_imports
Revises: 0003_money_precision
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_people_purchasing_imports"
down_revision = "0003_money_precision"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("customers") as batch_op:
        batch_op.add_column(sa.Column("email", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("address", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("customer_type", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("status", sa.String(length=20), nullable=False, server_default="active"))
        batch_op.add_column(sa.Column("notes", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")))
        batch_op.add_column(sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")))
        batch_op.create_check_constraint("customer_status_valid", "status IN ('active', 'inactive')")

    with op.batch_alter_table("suppliers") as batch_op:
        batch_op.add_column(sa.Column("contact_person", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("phone", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("email", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("address", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("tax_business_identifier", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("payment_terms", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("credit_period_days", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("credit_limit", sa.Numeric(14, 2), nullable=True))
        batch_op.add_column(sa.Column("status", sa.String(length=20), nullable=False, server_default="active"))
        batch_op.add_column(sa.Column("notes", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")))
        batch_op.add_column(sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")))
        batch_op.create_check_constraint("supplier_credit_days_nonnegative", "credit_period_days IS NULL OR credit_period_days >= 0")
        batch_op.create_check_constraint("supplier_credit_limit_nonnegative", "credit_limit IS NULL OR credit_limit >= 0")
        batch_op.create_check_constraint("supplier_status_valid", "status IN ('active', 'inactive')")

    with op.batch_alter_table("customer_requests") as batch_op:
        batch_op.add_column(sa.Column("quantity", sa.Numeric(14, 3), nullable=True))
        batch_op.add_column(sa.Column("unit", sa.String(length=40), nullable=True))
        batch_op.add_column(sa.Column("notes", sa.String(), nullable=True))

    op.create_table(
        "customer_credit_policies",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("customer_id", sa.Integer(), nullable=False),
        sa.Column("policy_type", sa.String(length=20), nullable=False),
        sa.Column("limit_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("period_timezone", sa.String(length=64), nullable=False),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("policy_type IN ('none', 'weekly', 'monthly')", name="customer_credit_policy_type_valid"),
        sa.CheckConstraint("limit_amount >= 0", name="customer_credit_limit_nonnegative"),
        sa.CheckConstraint("effective_to IS NULL OR effective_to > effective_from", name="customer_credit_dates_valid"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_customer_credit_policies_customer_effective", "customer_credit_policies", ["customer_id", "effective_from"])

    op.create_table(
        "customer_interactions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("customer_id", sa.Integer(), nullable=False),
        sa.Column("interaction_type", sa.String(length=40), nullable=False),
        sa.Column("channel", sa.String(length=40), nullable=True),
        sa.Column("summary", sa.String(length=2000), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_customer_interactions_customer_created", "customer_interactions", ["customer_id", "created_at"])

    op.create_table(
        "supplier_products",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("supplier_product_name", sa.String(length=200), nullable=True),
        sa.Column("supplier_product_code", sa.String(length=100), nullable=True),
        sa.Column("quoted_price", sa.Numeric(14, 2), nullable=True),
        sa.Column("currency_code", sa.String(length=3), nullable=False),
        sa.Column("moq", sa.Numeric(14, 3), nullable=True),
        sa.Column("lead_time_days", sa.Integer(), nullable=True),
        sa.Column("availability_status", sa.String(length=40), nullable=True),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quoted_price IS NULL OR quoted_price >= 0", name="supplier_product_price_nonnegative"),
        sa.CheckConstraint("moq IS NULL OR moq > 0", name="supplier_product_moq_positive"),
        sa.CheckConstraint("lead_time_days IS NULL OR lead_time_days >= 0", name="supplier_product_lead_time_nonnegative"),
        sa.ForeignKeyConstraint(["product_id"], ["items.id"]),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("supplier_id", "product_id", name="uq_supplier_products_supplier_product"),
    )
    op.create_index("ix_supplier_products_product", "supplier_products", ["product_id"])

    op.create_table(
        "supplier_product_price_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("supplier_product_id", sa.Integer(), nullable=False),
        sa.Column("price", sa.Numeric(14, 2), nullable=False),
        sa.Column("unit", sa.String(length=40), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("source_ref", sa.String(length=500), nullable=True),
        sa.Column("verification_status", sa.String(length=30), nullable=False),
        sa.CheckConstraint("price >= 0", name="supplier_quote_price_nonnegative"),
        sa.ForeignKeyConstraint(["supplier_product_id"], ["supplier_products.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_supplier_quote_history_mapping_observed", "supplier_product_price_history", ["supplier_product_id", "observed_at"])

    op.create_table(
        "purchase_bills",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=False),
        sa.Column("bill_number", sa.String(length=100), nullable=True),
        sa.Column("bill_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("currency_code", sa.String(length=3), nullable=False),
        sa.Column("subtotal", sa.Numeric(14, 2), nullable=False),
        sa.Column("discount_total", sa.Numeric(14, 2), nullable=False),
        sa.Column("tax_total", sa.Numeric(14, 2), nullable=False),
        sa.Column("grand_total", sa.Numeric(14, 2), nullable=False),
        sa.Column("payment_terms_snapshot", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("source_document_ref", sa.String(length=1000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('draft', 'posted', 'cancelled', 'reversed')", name="purchase_bill_status_valid"),
        sa.CheckConstraint("subtotal >= 0 AND discount_total >= 0 AND tax_total >= 0 AND grand_total >= 0", name="purchase_bill_totals_nonnegative"),
        sa.CheckConstraint("due_date IS NULL OR due_date >= bill_date", name="purchase_bill_due_date_valid"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("uq_purchase_bill_supplier_number", "purchase_bills", ["supplier_id", "bill_number"], unique=True,
                    postgresql_where=sa.text("bill_number IS NOT NULL"), sqlite_where=sa.text("bill_number IS NOT NULL"))

    op.create_table(
        "purchase_bill_lines",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("purchase_bill_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("supplier_product_id", sa.Integer(), nullable=True),
        sa.Column("description_snapshot", sa.String(length=500), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("unit", sa.String(length=40), nullable=False),
        sa.Column("unit_cost", sa.Numeric(14, 4), nullable=False),
        sa.Column("discount", sa.Numeric(14, 2), nullable=False),
        sa.Column("tax", sa.Numeric(14, 2), nullable=False),
        sa.Column("line_total", sa.Numeric(14, 2), nullable=False),
        sa.Column("received_quantity", sa.Numeric(14, 3), nullable=False),
        sa.CheckConstraint("quantity > 0 AND received_quantity >= 0 AND received_quantity <= quantity", name="purchase_line_quantities_valid"),
        sa.CheckConstraint("unit_cost >= 0 AND discount >= 0 AND tax >= 0 AND line_total >= 0", name="purchase_line_amounts_nonnegative"),
        sa.ForeignKeyConstraint(["product_id"], ["items.id"]),
        sa.ForeignKeyConstraint(["purchase_bill_id"], ["purchase_bills.id"]),
        sa.ForeignKeyConstraint(["supplier_product_id"], ["supplier_products.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_purchase_bill_lines_bill", "purchase_bill_lines", ["purchase_bill_id"])

    op.create_table(
        "purchase_adjustments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("purchase_bill_id", sa.Integer(), nullable=False),
        sa.Column("adjustment_type", sa.String(length=40), nullable=False),
        sa.Column("direction", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("reason", sa.String(length=1000), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("direction IN ('increase', 'decrease')", name="purchase_adjustment_direction_valid"),
        sa.CheckConstraint("status IN ('draft', 'posted', 'reversed')", name="purchase_adjustment_status_valid"),
        sa.CheckConstraint("amount > 0", name="purchase_adjustment_amount_positive"),
        sa.ForeignKeyConstraint(["purchase_bill_id"], ["purchase_bills.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_purchase_adjustments_bill", "purchase_adjustments", ["purchase_bill_id"])

    op.create_table(
        "import_jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("module", sa.String(length=40), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("format", sa.String(length=10), nullable=False),
        sa.Column("contract_version", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("row_counts", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("format IN ('csv', 'xlsx')", name="import_format_valid"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_import_jobs_module_created", "import_jobs", ["module", "created_at"])
    op.create_table(
        "import_rows",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("import_job_id", sa.Integer(), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("raw_data", sa.JSON(), nullable=False),
        sa.Column("normalized_data", sa.JSON(), nullable=True),
        sa.Column("validation_status", sa.String(length=30), nullable=False),
        sa.Column("errors", sa.JSON(), nullable=True),
        sa.Column("committed_entity_type", sa.String(length=40), nullable=True),
        sa.Column("committed_entity_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("row_number > 0", name="import_row_number_positive"),
        sa.ForeignKeyConstraint(["import_job_id"], ["import_jobs.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("import_job_id", "row_number", name="uq_import_rows_job_number"),
    )
    op.create_index("ix_import_rows_job_status", "import_rows", ["import_job_id", "validation_status"])
    op.create_table(
        "export_jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("module", sa.String(length=40), nullable=False),
        sa.Column("format", sa.String(length=10), nullable=False),
        sa.Column("view_config", sa.JSON(), nullable=True),
        sa.Column("filters", sa.JSON(), nullable=True),
        sa.Column("sort", sa.JSON(), nullable=True),
        sa.Column("visible_columns", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("artifact_ref", sa.String(length=1000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("format IN ('csv', 'xlsx')", name="export_format_valid"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_export_jobs_module_created", "export_jobs", ["module", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_export_jobs_module_created", table_name="export_jobs")
    op.drop_table("export_jobs")
    op.drop_index("ix_import_rows_job_status", table_name="import_rows")
    op.drop_table("import_rows")
    op.drop_index("ix_import_jobs_module_created", table_name="import_jobs")
    op.drop_table("import_jobs")
    op.drop_index("ix_purchase_adjustments_bill", table_name="purchase_adjustments")
    op.drop_table("purchase_adjustments")
    op.drop_index("ix_purchase_bill_lines_bill", table_name="purchase_bill_lines")
    op.drop_table("purchase_bill_lines")
    op.drop_index("uq_purchase_bill_supplier_number", table_name="purchase_bills")
    op.drop_table("purchase_bills")
    op.drop_index("ix_supplier_quote_history_mapping_observed", table_name="supplier_product_price_history")
    op.drop_table("supplier_product_price_history")
    op.drop_index("ix_supplier_products_product", table_name="supplier_products")
    op.drop_table("supplier_products")
    op.drop_index("ix_customer_interactions_customer_created", table_name="customer_interactions")
    op.drop_table("customer_interactions")
    op.drop_index("ix_customer_credit_policies_customer_effective", table_name="customer_credit_policies")
    op.drop_table("customer_credit_policies")
    with op.batch_alter_table("customer_requests") as batch_op:
        batch_op.drop_column("notes")
        batch_op.drop_column("unit")
        batch_op.drop_column("quantity")
    with op.batch_alter_table("suppliers") as batch_op:
        batch_op.drop_constraint("supplier_status_valid", type_="check")
        batch_op.drop_constraint("supplier_credit_limit_nonnegative", type_="check")
        batch_op.drop_constraint("supplier_credit_days_nonnegative", type_="check")
        for name in ("updated_at", "created_at", "notes", "status", "credit_limit", "credit_period_days",
                     "payment_terms", "tax_business_identifier", "address", "email", "phone", "contact_person"):
            batch_op.drop_column(name)
    with op.batch_alter_table("customers") as batch_op:
        batch_op.drop_constraint("customer_status_valid", type_="check")
        for name in ("updated_at", "created_at", "notes", "status", "customer_type", "address", "email"):
            batch_op.drop_column(name)
