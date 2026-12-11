"""Opt-in integration smoke suite for the shop-scoped PostgreSQL API.

Run this as a script against a disposable database after ``alembic upgrade head``:
``python tests/postgres_runtime_smoke.py``. It is intentionally not pytest-collected,
because the regular conftest selects the SQLite prototype for unit tests.
"""
from __future__ import annotations

import os
from datetime import date, datetime, timezone

from fastapi.testclient import TestClient

from app.main import app


def expect(response, status: int = 200):
    assert response.status_code == status, (response.status_code, response.text)
    return response.json()


def main() -> None:
    client = TestClient(app)
    assert expect(client.get("/api/health"))["database"] == "postgresql"
    if os.getenv("MUNSHI_POSTGRES_SMOKE_SAMPLE_ONLY") == "1":
        first = expect(client.post("/api/sample-data"))
        assert first["status"] == "loaded" and first["counts"]["items"] == 29
        second = expect(client.post("/api/sample-data"))
        assert second["status"] == "already_loaded" and second["counts"] == first["counts"]
        assert len(expect(client.get("/api/items"))) == 29
        print("PostgreSQL Sample Store first/repeat load checks passed")
        return

    supplier = expect(client.post("/api/suppliers", json={"name": "Smoke Supplier", "phone": "919700000000"}), 201)
    customer = expect(client.post("/api/customers", json={"name": "Smoke Customer", "phone": "919800000000"}), 201)
    category = expect(client.post("/api/catalogue/categories", json={"name": "Smoke Hardware"}), 201)
    catalogue_product = expect(client.post("/api/catalogue/products", json={
        "name": "Smoke Catalogue Bolt", "brand": "SmokeBrand", "base_unit": "pcs", "category_id": category["id"],
        "current_selling_price": 3.25, "aliases": ["smoke bolt"],
    }), 201)
    assert catalogue_product["category_id"] == category["id"]
    expect(client.post(f"/api/catalogue/products/{catalogue_product['id']}/price", json={"price": 3.5}))
    assert len(expect(client.get(f"/api/catalogue/products/{catalogue_product['id']}/price-history"))) == 2
    assert expect(client.get("/api/catalogue/products/resolve?q=smoke%20bolt"))["status"] == "matched"
    product = expect(client.post("/api/items", json={
        "name": "Smoke PVC Pipe", "brand": "SmokeBrand", "size": "3/4 inch", "unit": "length", "price_inr": 10,
        "reorder_level": 2, "supplier_id": supplier["id"], "aliases": ["smoke pipe"], "godown": 3,
    }), 201)
    assert product["size"] == "0.75 inch" and product["supplier_id"] == supplier["id"]
    stock = next(row for row in expect(client.get("/api/inventory")) if row["id"] == product["id"])
    assert stock["size"] == "0.75 inch" and stock["price_inr"] == 10 and stock["supplier"] == "Smoke Supplier"
    expect(client.post("/api/receive", json={"item_id": product["id"], "qty": 4, "location": "showcase", "owner_approved": True}))

    # Request snapshots are value-aware; receipt wakes a waiting callback without inventing quantity.
    requested = expect(client.post("/api/requests", json={
        "customer_id": customer["id"], "item_id": product["id"], "count": 2,
    }), 201)
    assert requested["value_inr"] == 20 and requested["status"] == "waiting"
    empty = expect(client.post("/api/items", json={"name": "Smoke Empty Filter", "brand": "SmokeBrand", "price_inr": 5}), 201)
    waiting = expect(client.post("/api/requests", json={
        "customer_id": customer["id"], "item_id": empty["id"], "count": 3,
    }), 201)
    assert waiting["value_inr"] == 15
    receipt = expect(client.post("/api/receive", json={"item_id": empty["id"], "qty": 1, "location": "godown", "owner_approved": True,
        "idempotency_key": "smoke-empty-item-receipt"}))
    assert receipt["callbacks"][0]["id"] == waiting["id"]
    assert receipt["callbacks"][0]["status"] == "arrived"
    repeated_receipt = expect(client.post("/api/receive", json={"item_id": empty["id"], "qty": 1, "location": "godown", "owner_approved": True,
        "idempotency_key": "smoke-empty-item-receipt"}))
    assert repeated_receipt["balances"]["godown"] == 1 and not repeated_receipt["callbacks"]

    # Drafts reserve nothing; completion consumes Showcase only and is safe to retry.
    draft = expect(client.post("/api/bills", json={"idempotency_key": "smoke-bill", "customer_id": customer["id"],
        "lines": [{"item_id": product["id"], "qty": 2}]}), 200)
    before = expect(client.get("/api/inventory"))
    row_before = next(item for item in before if item["id"] == product["id"])
    assert row_before["showcase"] == 4 and row_before["godown"] == 3
    expect(client.post(f"/api/bills/{draft['id']}/complete?owner_approved=true"))
    expect(client.post(f"/api/bills/{draft['id']}/complete?owner_approved=true"))
    after = next(item for item in expect(client.get("/api/inventory")) if item["id"] == product["id"])
    assert after["showcase"] == 2 and after["godown"] == 3
    assert expect(client.get(f"/api/credit/customers/{customer['id']}"))["outstanding"] == 20
    policy = expect(client.put(f"/api/credit/customers/{customer['id']}/policy",
        headers={"Idempotency-Key": "smoke-credit-policy"}, json={
            "policy_type": "monthly", "limit_amount": 500, "period_timezone": "Asia/Kolkata",
            "owner_approved": True,
        }))
    assert policy["policy_type"] == "monthly"
    customer_payment = expect(client.post("/api/payments", headers={"Idempotency-Key": "smoke-customer-payment"}, json={
        "counterparty_type": "customer", "customer_id": customer["id"], "direction": "in",
        "amount": 20, "method": "cash", "paid_at": datetime.now(timezone.utc).isoformat(),
        "owner_approved": True,
    }))
    expect(client.post(f"/api/payments/{customer_payment['id']}/allocations",
        headers={"Idempotency-Key": "smoke-customer-payment-allocation"}, json={
            "allocations": [{"bill_id": draft["id"], "amount": 20}], "owner_approved": True,
        }))
    assert expect(client.get(f"/api/payments/customers/{customer['id']}/outstanding"))["outstanding"] == 0
    assert expect(client.get(f"/api/bills/{draft['id']}"))["payment_status"] == "paid"
    abandoned_draft = expect(client.post("/api/bills", json={"idempotency_key": "smoke-cancel-draft",
        "lines": [{"item_id": product["id"], "qty": 1}]}))
    cancelled_draft = expect(client.post(f"/api/bills/{abandoned_draft['id']}/cancel"))
    assert cancelled_draft["status"] == "cancelled"
    too_large = expect(client.post("/api/bills", json={"idempotency_key": "smoke-insufficient",
        "lines": [{"item_id": product["id"], "qty": 99}]}), 200)
    expect(client.post(f"/api/bills/{too_large['id']}/complete?owner_approved=true"), 409)

    # A transfer is only a proposal until confirmed, and retrying the key does not move twice.
    transfer = expect(client.post("/api/inventory/transfers", json={"item_id": product["id"], "qty": 1,
        "from": "godown", "to": "showcase"}))
    assert transfer["confirmation_required"] is True
    transfer_id = transfer["proposal"]["id"]
    confirm_payload = {"proposal_id": transfer_id, "idempotency_key": "smoke-transfer"}
    expect(client.post("/api/confirm", json=confirm_payload))
    expect(client.post("/api/confirm", json=confirm_payload))
    moved = next(item for item in expect(client.get("/api/inventory")) if item["id"] == product["id"])
    assert moved["showcase"] == 3 and moved["godown"] == 2

    # Talk uses the same product resolver and confirmation engine as structured actions.
    lookup = expect(client.post("/api/interpret", json={"text": "How many smoke pvc pipe in stock?"}))
    assert lookup["intent"] == "ask_stock" and lookup["item"]["id"] == product["id"]
    voice_headers = {"Idempotency-Key": "smoke-voice-sale-request"}
    voice_sale = expect(client.post("/api/interpret", headers=voice_headers, json={"text": "Sold 1 smoke pvc pipe"}))
    assert voice_sale["intent"] == "sale" and voice_sale["confirmation_required"] is True
    replayed_voice_sale = expect(client.post("/api/interpret", headers=voice_headers, json={"text": "Sold 1 smoke pvc pipe"}))
    assert replayed_voice_sale == voice_sale
    expect(client.post("/api/interpret", headers=voice_headers, json={"text": "Sold 2 smoke pvc pipe"}), 409)
    voice_confirm = {"proposal_id": voice_sale["proposal"]["id"], "idempotency_key": "smoke-voice-sale"}
    expect(client.post("/api/confirm", json=voice_confirm))
    expect(client.post("/api/confirm", json=voice_confirm))
    after_voice_sale = next(item for item in expect(client.get("/api/inventory")) if item["id"] == product["id"])
    assert after_voice_sale["showcase"] == 2 and after_voice_sale["godown"] == 2

    purchase_product = expect(client.post("/api/items", json={"name": "Smoke Purchase Product", "brand": "SmokeBrand"}), 201)
    purchase_draft = expect(client.post("/api/purchases", json={"supplier_id": supplier["id"], "bill_date": date.today().isoformat(),
        "lines": [{"product_id": purchase_product["id"], "quantity": 1, "unit": "pcs", "unit_cost": 2.5}]}), 201)
    cancelled_draft = expect(client.post(f"/api/purchases/{purchase_draft['id']}/cancel?owner_approved=true"))
    assert cancelled_draft["status"] == "cancelled"
    purchase = expect(client.post("/api/purchases", json={"supplier_id": supplier["id"], "bill_date": date.today().isoformat(),
        "payment_terms_snapshot": "cash",
        "lines": [{"product_id": purchase_product["id"], "quantity": 5, "unit": "pcs", "unit_cost": 2.5}]}), 201)
    posted_purchase = expect(client.post(f"/api/purchases/{purchase['id']}/post?owner_approved=true&payment_method=bank%20transfer"))
    expect(client.post(f"/api/purchases/{purchase['id']}/cancel?owner_approved=true"), 409)
    expect(client.post(f"/api/purchases/{purchase['id']}/post?owner_approved=true"))
    assert posted_purchase["lines"][0]["received_quantity"] == 0
    supplier_payment_history = expect(client.get(f"/api/payments/purchase-bills/{purchase['id']}"))
    assert len(supplier_payment_history) == 1
    assert supplier_payment_history[0]["method"] == "bank transfer"
    assert supplier_payment_history[0]["allocated_amount"] == purchase["grand_total"]
    expect(client.post("/api/receive", json={"product_id": purchase_product["id"], "qty": 5, "owner_approved": True,
        "location": "godown", "purchase_bill_line_id": posted_purchase["lines"][0]["id"],
        "idempotency_key": "smoke-purchase-receipt"}))
    received = next(item for item in expect(client.get("/api/inventory")) if item["id"] == purchase_product["id"])
    assert received["godown"] == 5
    assert expect(client.get(f"/api/payments/suppliers/{supplier['id']}/outstanding"))["outstanding"] == 0

    # Data summaries use recorded demand and known price, rather than placeholder zeroes.
    expect(client.patch(f"/api/requests/{requested['id']}/status", json={"status": "arrived"}))
    called = expect(client.post(f"/api/requests/{requested['id']}/called"))
    assert called["status"] == "called"
    assert expect(client.get(f"/api/requests/{requested['id']}"))["history"]
    assert expect(client.get("/api/briefing"))["sales_today_inr"] >= 20
    insights = expect(client.get("/api/insights"))
    assert insights["called_back_count"] >= 1 and insights["called_back_value_inr"] >= 20

    preview = expect(client.post("/api/data/imports/products/preview?file_name=smoke.csv",
        content=b"name,brand,base_unit,current_selling_price\r\nSmoke Imported,SmokeBrand,pcs,7\r\n",
        headers={"Content-Type": "text/csv"}))
    assert preview["status"] == "ready" and preview["counts"]["valid"] == 1
    expect(client.post(f"/api/data/imports/{preview['id']}/commit"))
    exported = client.get("/api/data/exports/products?format=xlsx")
    assert exported.status_code == 200 and exported.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    # Sample Store must refuse to write into a shop already containing real records.
    expect(client.post("/api/sample-data"), 409)
    print("PostgreSQL API smoke checks passed")


if __name__ == "__main__":
    main()
