"""Shop profile, shop rules (default reorder level, "ask above" quantity) and customer phone consent."""
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import text

from app.db import SessionLocal
from app.postgres_api import (ContactIn, ContactPatch, SettingsBody, _inventory, create_customer, get_settings,
                              update_customer, update_settings)


@pytest.fixture
def shop_db():
    db = SessionLocal()
    shop, other, product, actor = uuid4(), uuid4(), uuid4(), uuid4()
    with db.begin():
        db.execute(text("INSERT INTO shops(id,name) VALUES(:shop,'Settings shop'),(:other,'Other shop')"), {"shop": shop, "other": other})
        db.execute(text("INSERT INTO users(id,display_name,email) VALUES(:id,'Settings owner',:email)"), {"id": actor, "email": f"settings-{actor}@example.test"})
        db.execute(text("INSERT INTO products(id,shop_id,name,base_unit) VALUES(:product,:shop,'Anchor bolt','pcs')"), {"product": product, "shop": shop})
    db.info.update(shop_id=shop, user_id=actor, role="owner")
    yield db, other, product
    db.close()


def test_profile_and_rules_are_saved_for_this_shop_only(shop_db):
    db, other, _ = shop_db
    saved = update_settings(SettingsBody(shop_name="Murugan Hardware", phone="98400 12345", address="Main road, Salem",
                                         gstin="33abcde1234f1z5", owner_whatsapp="919840012345",
                                         default_reorder_level=5, confirm_quantity_above=20), db)
    assert saved["shop_name"] == "Murugan Hardware"
    assert saved["gstin"] == "33ABCDE1234F1Z5"
    assert saved["default_reorder_level"] == Decimal("5")
    assert saved["confirm_quantity_above"] == 20
    assert get_settings(db)["address"] == "Main road, Salem"
    assert db.execute(text("SELECT name,gstin FROM shops WHERE id=:id"), {"id": other}).one() == ("Other shop", None)
    # A blank field clears it; other fields stay.
    assert update_settings(SettingsBody(address=""), db)["address"] is None
    assert get_settings(db)["phone"] == "98400 12345"


def test_invalid_settings_are_rejected(shop_db):
    db, _, _ = shop_db
    for bad in ({"gstin": "123"}, {"phone": "call me"}, {"confirm_quantity_above": 0}, {"default_reorder_level": -1}, {"shop_name": ""}):
        with pytest.raises(ValidationError):
            SettingsBody(**bad)
    with pytest.raises(HTTPException) as error:
        update_settings(SettingsBody(confirm_quantity_above=None), db)
    assert error.value.status_code == 422


def test_default_reorder_level_applies_only_without_own_level(shop_db):
    db, _, product = shop_db
    update_settings(SettingsBody(default_reorder_level=6), db)
    item = next(row for row in _inventory(db) if row["id"] == product)
    assert item["reorder_level"] == Decimal("6")
    db.execute(text("INSERT INTO inventory_reorder_thresholds(shop_id,product_id,minimum_quantity) VALUES(:shop,:product,2)"),
               {"shop": db.info["shop_id"], "product": product})
    db.commit()
    item = next(row for row in _inventory(db) if row["id"] == product)
    assert item["reorder_level"] == Decimal("2")


def test_customer_phone_consent_is_recorded_and_withdrawn(shop_db):
    db, _, _ = shop_db
    without = create_customer(ContactIn(name="Ravi", phone="9840000001"), db)
    assert without["phone_consent_at"] is None
    customer = create_customer(ContactIn(name="Kumar", phone="9840000002", phone_consent=True), db)
    assert customer["phone_consent_at"] is not None
    assert update_customer(customer["id"], ContactPatch(name="Kumar", phone_consent=False), db)["phone_consent_at"] is None


def test_voice_readback_asks_about_quantity_above_the_shop_rule(shop_db):
    from app.voice_mutations import propose_operations
    db, _, product = shop_db
    update_settings(SettingsBody(confirm_quantity_above=20), db)
    db.info["voice_language"] = "tanglish"
    receive = lambda qty: propose_operations(db, {"operations": [{"action": "inventory_receive",
        "parameters": {"product_id": str(product), "quantity": qty, "unit": "pcs", "location": "godown"}}]})
    big = receive("30")
    assert big["reply_en"].startswith("Check the quantity: 30 is more than 20.")
    assert big["reply_ta"].startswith("30-a?")
    assert "Check the quantity" not in receive("20")["reply_en"]


def test_full_backup_is_one_excel_file_with_a_sheet_per_table(shop_db):
    import io
    from openpyxl import load_workbook
    from app.postgres_api import REPORT_EXPORTS, export_data
    db, _, _ = shop_db
    response = export_data("all", "xlsx", db)
    workbook = load_workbook(io.BytesIO(response.body))
    assert workbook.sheetnames == ["products", "customers", "suppliers", *REPORT_EXPORTS]
    assert workbook["products"].max_row == 2  # header + Anchor bolt
    with pytest.raises(HTTPException):
        export_data("all", "csv", db)
