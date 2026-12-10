"""Copy the legacy SQLite database into an Alembic-upgraded PostgreSQL database.

Run only after `alembic upgrade head`. The source is read-only and remains unchanged.
"""
import argparse
from pathlib import Path

from sqlalchemy import MetaData, create_engine, inspect, select, text
from sqlalchemy.engine import Engine

from .db import Base, DATABASE_URL
from . import models  # noqa: F401
from .modules.catalogue.service import normalize_alias


def _existing_rows(engine: Engine, table_names: list[str]) -> dict[str, int]:
    counts = {}
    with engine.connect() as connection:
        for name in table_names:
            counts[name] = connection.execute(text(f'SELECT count(*) FROM "{name}"')).scalar_one()
    return counts


def migrate(source_path: Path, target_url: str = DATABASE_URL) -> dict[str, int]:
    source_path = source_path.resolve()
    if not source_path.is_file():
        raise FileNotFoundError(f"legacy SQLite file not found: {source_path}")
    source_engine = create_engine(f"sqlite:///{source_path.as_posix()}")
    target_engine = create_engine(target_url, pool_pre_ping=True)
    try:
        if target_engine.dialect.name != "postgresql":
            raise RuntimeError("migration target must be PostgreSQL")
        source_metadata = MetaData()
        source_metadata.reflect(source_engine)
        source_tables = set(source_metadata.tables)
        target_tables = set(inspect(target_engine).get_table_names()) - {"alembic_version"}
        overlap = sorted(source_tables & target_tables)
        if not overlap:
            raise RuntimeError("target schema is not initialized; run `alembic upgrade head` first")
        counts = _existing_rows(target_engine, sorted(target_tables))
        populated = {name: count for name, count in counts.items() if count}
        if populated:
            raise RuntimeError(f"target database contains records; refusing to merge or overwrite: {populated}")

        copied: dict[str, int] = {}
        with target_engine.begin() as connection:
            for target_table in Base.metadata.sorted_tables:
                name = target_table.name
                if name not in source_tables or name not in target_tables:
                    continue
                source_table = source_metadata.tables[name]
                target_columns = {column.name for column in target_table.columns}
                source_columns = [column.name for column in source_table.columns if column.name in target_columns]
                with source_engine.connect() as source_connection:
                    rows = source_connection.execute(select(source_table)).mappings().all()
                payload = [{column: row[column] for column in source_columns} for row in rows]
                if name == "item_aliases":
                    for row in payload:
                        row["normalized_alias"] = normalize_alias(row["alias"])
                        row["language"] = None
                        row["source"] = "legacy"
                if payload:
                    connection.execute(target_table.insert(), payload)
                copied[name] = len(payload)
                if "id" in target_columns and payload:
                    connection.execute(text(
                        "SELECT setval(pg_get_serial_sequence(:table_name, 'id'), "
                        "(SELECT max(id) FROM \"" + name + "\"), true)"
                    ), {"table_name": name})
        return copied
    finally:
        source_engine.dispose()
        target_engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="path to the legacy SQLite database file")
    args = parser.parse_args()
    print(migrate(args.source))


if __name__ == "__main__":
    main()
