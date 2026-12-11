import os
import uuid
from datetime import datetime, timezone

from fastapi import Request
from sqlalchemy import URL, create_engine, text

from sqlalchemy.orm import DeclarativeBase, sessionmaker

from . import auth

if os.environ.get("DATABASE_URL"):
    DATABASE_URL = os.environ["DATABASE_URL"]
elif os.environ.get("DB_HOST"):
    DATABASE_URL = URL.create(
        "postgresql+psycopg",
        username=os.environ.get("POSTGRES_USER", "munshi"),
        password=os.environ.get("POSTGRES_PASSWORD", "munshi-dev-only"),
        host=os.environ["DB_HOST"],
        port=int(os.environ.get("DB_PORT", "5432")),
        database=os.environ.get("POSTGRES_DB", "munshi"),
    ).render_as_string(hide_password=False)
else:
    DATABASE_URL = "postgresql+psycopg://munshi:munshi-dev-only@localhost:5432/munshi"

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite:") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(engine, expire_on_commit=False)
DEFAULT_SHOP_ID = uuid.UUID(os.environ.get("MUNSHI_SHOP_ID", "00000000-0000-4000-8000-000000000001"))


class Base(DeclarativeBase):
    pass


def now() -> datetime:
    # SQLite stores naive datetimes, so we keep everything as naive UTC.
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_db(request: Request):
    db = SessionLocal()
    try:
        if engine.dialect.name == "postgresql":
            db.execute(text("""
                INSERT INTO shops (id, name) VALUES (:id, :name)
                ON CONFLICT (id) DO NOTHING
            """), {"id": DEFAULT_SHOP_ID, "name": os.environ.get("MUNSHI_SHOP_NAME", "Munshi Shop")})
            db.execute(text("""
                INSERT INTO stock_locations(shop_id,name,location_type)
                VALUES (:id,'Showcase','showcase'),(:id,'Godown','storage')
                ON CONFLICT (shop_id,name) DO NOTHING
            """), {"id": DEFAULT_SHOP_ID})
            db.commit()
        db.info["shop_id"] = DEFAULT_SHOP_ID
        if auth.enabled() and engine.dialect.name == "postgresql":
            db.info.update(auth.authenticate(db, request))
        yield db
    finally:
        db.close()
