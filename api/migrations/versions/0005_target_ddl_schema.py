"""Replace the prototype schema with the approved UUID/shop-scoped DDL.

This is intentionally destructive by user instruction: existing table data is discarded.
Revision ID: 0005_target_ddl_schema
Revises: 0004_people_purchasing_imports
"""
from pathlib import Path
import re

from alembic import op
import sqlalchemy as sa

revision = "0005_target_ddl_schema"
down_revision = "0004_people_purchasing_imports"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    names = bind.execute(sa.text(
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
    )).scalars().all()
    for name in names:
        quoted = '"' + name.replace('"', '""') + '"'
        op.execute(sa.text(f"DROP TABLE public.{quoted} CASCADE"))

    ddl_path = Path(__file__).parents[1] / "target_schema_v2.sql"
    ddl = re.sub(r"--[^\n]*", "", ddl_path.read_text(encoding="utf-8"))
    for statement in ddl.split(";"):
        if statement.strip():
            op.execute(sa.text(statement))


def downgrade() -> None:
    raise RuntimeError("The destructive target-schema replacement has no automatic downgrade")
