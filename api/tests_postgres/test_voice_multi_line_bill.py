"""Several sales in one sentence become one draft bill with one read-back (nothing completed yet)."""
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.db import SessionLocal
from app.postgres_api import InterpretBody, interpret


@pytest.fixture
def shop_db():
    db = SessionLocal()
    shop, actor = uuid4(), uuid4()
    with db.begin():
        db.execute(text("INSERT INTO shops(id,name) VALUES(:shop,'Multi-line shop')"), {"shop": shop})
        db.execute(text("INSERT INTO users(id,display_name,email) VALUES(:id,'Owner',:email)"), {"id": actor, "email": f"ml-{actor}@example.test"})
        for name, price in (("Fan Belt A38", 320), ("GI Clamp", 40)):
            db.execute(text("""INSERT INTO products(id,shop_id,name,brand,base_unit,current_selling_price,hsn_code)
                VALUES(:id,:shop,:name,'OEM','pcs',:price,'731815')"""), {"id": uuid4(), "shop": shop, "name": name, "price": price})
    db.info.update(shop_id=shop, user_id=actor, role="owner")
    yield db, shop
    db.close()


def test_two_sales_in_one_sentence_make_one_bill_with_two_lines(shop_db):
    db, shop = shop_db
    reply = interpret(InterpretBody(text="3 Fan Belt A38 vithom. 2 GI Clamp vithom."), idempotency_key=f"ml-{uuid4()}", db=db)
    assert reply["proposal"]["type"] == "bill"
    assert [(line["item_label"], line["qty"]) for line in reply["proposal"]["lines"]] == [("Fan Belt A38", 3), ("GI Clamp", 2)]
    lines = db.execute(text("""SELECT count(*) FROM sales_bill_lines l JOIN sales_bills b ON b.id=l.sales_bill_id
        WHERE b.shop_id=:shop AND b.bill_status='draft'"""), {"shop": shop}).scalar_one()
    assert lines == 2  # a draft only: stock changes when the owner confirms


def test_an_unknown_item_in_the_list_makes_no_bill(shop_db):
    db, shop = shop_db
    reply = interpret(InterpretBody(text="3 Fan Belt A38 vithom. 2 Unicorn Bolt vithom."), idempotency_key=f"ml-{uuid4()}", db=db)
    assert not reply.get("proposal")
    assert db.execute(text("SELECT count(*) FROM sales_bills WHERE shop_id=:shop"), {"shop": shop}).scalar_one() == 0
