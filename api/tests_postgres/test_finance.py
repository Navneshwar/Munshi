"""PostgreSQL regressions for finance date filters and shop isolation."""
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.db import SessionLocal
from app.modules.finance.service import summary


@pytest.fixture
def finance_db():
    db = SessionLocal()
    shop_id = uuid4()
    db.execute(text("INSERT INTO shops(id,name) VALUES(:shop,'Finance regression shop')"), {"shop": shop_id})
    db.info["shop_id"] = shop_id
    try:
        yield db, shop_id
    finally:
        db.rollback()
        db.close()


def _sale(db, shop_id, number, bill_date, subtotal, tax=0):
    bill_date = datetime.fromisoformat(bill_date.replace("Z", "+00:00"))
    db.execute(text("""INSERT INTO sales_bills
        (id,shop_id,bill_number,bill_date,subtotal,discount_total,tax_total,grand_total,bill_status,bill_type)
        VALUES(:id,:shop,:number,:bill_date,:subtotal,0,:tax,:total,'posted','credit')"""),
        {"id": uuid4(), "shop": shop_id, "number": number, "bill_date": bill_date,
         "subtotal": subtotal, "tax": tax, "total": Decimal(subtotal) + Decimal(tax)})


def test_empty_financial_records_support_monthly_and_all_time(finance_db):
    db, shop_id = finance_db
    monthly = summary(db, 2026, 12)
    all_time = summary(db, 2026, 12, all_time=True)

    for result in (monthly, all_time):
        assert result["opening_set"] is False
        assert result["capital_balance"] == Decimal("0")
        assert result["cash_inflows"] == Decimal("0")
        assert result["cash_outflows"] == Decimal("0")
        assert result["sales_before_tax"] == Decimal("0")
        assert result["expenses"] == Decimal("0")
        assert result["profit_on_known_costs"] == Decimal("0")


def test_nullable_opening_date_filters_include_shop_activity(finance_db):
    db, shop_id = finance_db
    customer_id = uuid4()
    db.execute(text("INSERT INTO customers(id,shop_id,name) VALUES(:id,:shop,'Finance customer')"),
               {"id": customer_id, "shop": shop_id})
    db.execute(text("""INSERT INTO payments
        (id,shop_id,counterparty_type,customer_id,direction,amount,method,paid_at)
        VALUES(:id,:shop,'customer',:customer,'in',125,'cash','2026-12-05T12:00:00Z')"""),
        {"id": uuid4(), "shop": shop_id, "customer": customer_id})
    _sale(db, shop_id, "FIN-NULL-001", "2026-12-06T12:00:00Z", 250, 10)

    all_time = summary(db, 2026, 12, all_time=True)
    monthly = summary(db, 2026, 12)

    assert all_time["opening_set"] is False
    assert all_time["capital_balance"] == Decimal("125.00")
    assert all_time["sales_before_tax"] == Decimal("250.00")
    assert all_time["sales_tax"] == Decimal("10.00")
    assert monthly["capital_balance"] == Decimal("125.00")
    assert monthly["sales_before_tax"] == Decimal("250.00")


def test_monthly_and_all_time_pnl_respect_opening_date_and_shop_scope(finance_db):
    db, shop_id = finance_db
    other_shop_id, other_customer_id = uuid4(), uuid4()
    db.execute(text("INSERT INTO shops(id,name) VALUES(:shop,'Other finance shop')"), {"shop": other_shop_id})
    db.execute(text("INSERT INTO customers(id,shop_id,name) VALUES(:id,:shop,'Other customer')"),
               {"id": other_customer_id, "shop": other_shop_id})
    opening_at = datetime(2026, 11, 1, tzinfo=timezone.utc)
    db.execute(text("""INSERT INTO capital_entries(shop_id,entry_type,amount,reason,occurred_at)
        VALUES(:shop,'opening',1000,'Opening corpus',:opened),
              (:shop,'expense',10,'November expense','2026-11-10T12:00:00Z'),
              (:shop,'contribution',100,'Owner funds','2026-12-05T12:00:00Z'),
              (:shop,'withdrawal',15,'Owner withdrawal','2026-12-06T12:00:00Z'),
              (:shop,'expense',20,'December expense','2026-12-10T12:00:00Z'),
              (:shop,'expense',60,'Before opening','2026-10-10T12:00:00Z')"""),
        {"shop": shop_id, "opened": opening_at})
    customer_id, supplier_id = uuid4(), uuid4()
    db.execute(text("INSERT INTO customers(id,shop_id,name) VALUES(:id,:shop,'Local customer')"),
               {"id": customer_id, "shop": shop_id})
    db.execute(text("INSERT INTO suppliers(id,shop_id,name) VALUES(:id,:shop,'Local supplier')"),
               {"id": supplier_id, "shop": shop_id})
    db.execute(text("""INSERT INTO payments
        (shop_id,counterparty_type,customer_id,supplier_id,direction,amount,method,paid_at)
        VALUES(:shop,'customer',:customer,NULL,'in',200,'cash','2026-12-08T12:00:00Z'),
              (:shop,'supplier',NULL,:supplier,'out',30,'cash','2026-12-09T12:00:00Z'),
              (:shop,'customer',:customer,NULL,'in',500,'cash','2026-10-15T12:00:00Z'),
              (:other,'customer',:other_customer,NULL,'in',888,'cash','2026-12-08T12:00:00Z')"""),
        {"shop": shop_id, "customer": customer_id, "supplier": supplier_id,
         "other": other_shop_id, "other_customer": other_customer_id})
    _sale(db, shop_id, "FIN-OLD", "2026-10-15T12:00:00Z", 400, 20)
    _sale(db, shop_id, "FIN-NOV", "2026-11-15T12:00:00Z", 100, 5)
    _sale(db, shop_id, "FIN-DEC", "2026-12-10T12:00:00Z", 200, 10)
    _sale(db, other_shop_id, "OTHER-FIN", "2026-12-10T12:00:00Z", 9999, 0)

    overall = summary(db, 2026, 12, all_time=True)
    december = summary(db, 2026, 12)

    assert overall["capital_balance"] == Decimal("1225.00")
    assert overall["cash_inflows"] == Decimal("300.00")
    assert overall["cash_outflows"] == Decimal("75.00")
    assert overall["sales_before_tax"] == Decimal("300.00")
    assert overall["sales_tax"] == Decimal("15.00")
    assert overall["expenses"] == Decimal("30.00")
    assert overall["profit_on_known_costs"] == Decimal("270.00")
    assert december["capital_balance"] == overall["capital_balance"]
    assert december["sales_before_tax"] == Decimal("200.00")
    assert december["sales_tax"] == Decimal("10.00")
    assert december["expenses"] == Decimal("20.00")
    assert december["profit_on_known_costs"] == Decimal("180.00")
