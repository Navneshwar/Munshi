"""Ask Munshi's query_shop: one read-only SELECT that only ever sees the current shop."""
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import text

from app import ask_sql
from app.db import SessionLocal


@pytest.fixture
def two_shops():
    db = SessionLocal()
    mine, other = uuid4(), uuid4()
    with db.begin():
        db.execute(text("INSERT INTO shops(id,name) VALUES(:a,'Mine'),(:b,'Other')"), {"a": mine, "b": other})
        for shop, name in ((mine, "Fan Belt A38"), (other, "Secret Item")):
            db.execute(text("INSERT INTO products(id,shop_id,name,base_unit) VALUES(:id,:shop,:name,'pcs')"),
                       {"id": uuid4(), "shop": shop, "name": name})
    db.info.update(shop_id=mine, role="owner")
    yield db
    db.close()


def test_a_query_sees_only_this_shop(two_shops):
    result = ask_sql.run(two_shops, "SELECT name FROM products ORDER BY name")
    assert result["rows"] == [["Fan Belt A38"]]


def test_the_model_cannot_lift_the_shop_filter(two_shops):
    for query in ("SELECT name FROM public.products", "WITH x AS (SELECT * FROM public.products) SELECT * FROM x"):
        with pytest.raises(HTTPException):
            ask_sql.run(two_shops, query)
    own_cte = ask_sql.run(two_shops, "WITH mine AS (SELECT name FROM products) SELECT count(*) FROM mine")
    assert own_cte["rows"] == [[1]]


@pytest.mark.parametrize("query", [
    "DELETE FROM products", "UPDATE products SET name = 'x'", "SELECT * INTO copy FROM products",
    "SELECT 1; DROP TABLE products", "SELECT * FROM users", "SELECT * FROM shop_memberships",
    "SELECT pg_sleep(5)", "SELECT current_setting('server_version')",
])
def test_writes_other_tables_and_system_calls_are_refused(two_shops, query):
    with pytest.raises(HTTPException):
        ask_sql.run(two_shops, query)


def test_the_transaction_is_read_only(two_shops):
    ask_sql.run(two_shops, "SELECT count(*) FROM products")
    with pytest.raises(Exception, match="read-only"):
        two_shops.execute(text("UPDATE products SET name='x'"))
