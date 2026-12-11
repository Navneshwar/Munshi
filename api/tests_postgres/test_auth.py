import time
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import DEFAULT_SHOP_ID, SessionLocal
from app.main import app

SECRET = "test-secret-with-at-least-32-characters-long"
URL = "https://example.supabase.co"
PUBLIC = {"/api/health", "/api/auth/config"}


@pytest.fixture(autouse=True)
def auth_on(monkeypatch):
    for k, v in {"AUTH_ENABLED": "true", "SUPABASE_JWT_SECRET": SECRET, "SUPABASE_URL": URL}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("AUTH_OWNER_EMAIL", raising=False)
    db = SessionLocal()
    with db.begin():  # throwaway database only: start each test with no members
        db.execute(text("DELETE FROM audit_events WHERE actor_id IS NOT NULL"))
        db.execute(text("DELETE FROM shop_memberships"))
        db.execute(text("DELETE FROM users"))
    db.close()
    yield


def token(email, sub=None, **override):
    claims = {"sub": sub or f"sub-{email}", "email": email, "aud": "authenticated", "iss": f"{URL}/auth/v1",
              "exp": int(time.time()) + 600}
    claims.update(override)
    return jwt.encode({k: v for k, v in claims.items() if v is not None}, SECRET, "HS256")


def hdr(email, **kw):
    return {"Authorization": f"Bearer {token(email, **kw)}"}


client = TestClient(app)


def test_every_route_needs_a_session_except_public_ones():
    for route in app.routes:
        path = getattr(route, "path", "")
        if not path.startswith("/api") or path in PUBLIC:
            continue
        for method in route.methods - {"HEAD", "OPTIONS"}:
            url = path.replace("{request_id}", "1")
            for name in route.param_convertors if hasattr(route, "param_convertors") else {}:
                url = url.replace("{" + name + "}", str(uuid.uuid4()))
            assert client.request(method, url).status_code == 401, f"{method} {path} is open"


def test_public_routes():
    assert client.get("/api/health").json() == {"ok": True}  # no shop id or key status without a session
    assert "keys" in client.get("/api/health", headers=hdr("owner@x.com")).json()
    assert client.get("/api/auth/config").json()["enabled"] is True


@pytest.mark.parametrize("bad", [
    lambda: token("a@x.com", exp=int(time.time()) - 10),
    lambda: token("a@x.com", aud="other"),
    lambda: token("a@x.com", iss="https://evil.example/auth/v1"),
    lambda: jwt.encode({"aud": "authenticated", "iss": f"{URL}/auth/v1", "exp": int(time.time()) + 60}, SECRET, "HS256"),
    lambda: jwt.encode({"sub": "s", "aud": "authenticated"}, "wrong-secret-wrong-secret-wrong-secret", "HS256"),
    lambda: jwt.api_jwt.PyJWT().encode({"sub": "s", "aud": "authenticated", "exp": int(time.time()) + 60}, None, "none"),
    lambda: "garbage",
])
def test_bad_tokens_are_rejected(bad):
    assert client.get("/api/products", headers={"Authorization": f"Bearer {bad()}"}).status_code == 401


def test_every_new_person_gets_their_own_empty_shop():
    a, b = hdr("a@x.com"), hdr("b@x.com")
    assert client.get("/api/auth/me", headers=a).json()["role"] == "owner"
    assert client.get("/api/customers", headers=a).json() == []  # no demo data by default
    assert client.post("/api/customers", json={"name": "Murugan"}, headers=a).status_code == 201
    assert [c["name"] for c in client.get("/api/customers", headers=a).json()] == ["Murugan"]
    assert client.get("/api/customers", headers=b).json() == []  # b cannot see a's data
    assert client.get("/api/auth/me", headers=a).json()["user_id"] != client.get("/api/auth/me", headers=b).json()["user_id"]


def test_owner_email_limits_who_can_open_a_shop(monkeypatch):
    monkeypatch.setenv("AUTH_OWNER_EMAIL", "boss@x.com")
    assert client.get("/api/auth/me", headers=hdr("other@x.com")).status_code == 403
    assert client.get("/api/auth/me", headers=hdr("Boss@x.com")).json()["role"] == "owner"


def test_unverified_email_cannot_log_in():
    r = client.get("/api/auth/me", headers=hdr("a@x.com", user_metadata={"email_verified": False}))
    assert r.status_code == 403


def test_staff_can_work_but_not_do_owner_things():
    owner = hdr("owner@x.com")
    client.get("/api/auth/me", headers=owner)
    assert client.post("/api/team/invite", json={"email": "Staff@x.com"}, headers=owner).json()["status"] == "invited"
    staff = hdr("staff@x.com")
    assert client.get("/api/auth/me", headers=staff).json()["role"] == "staff"
    assert client.get("/api/products", headers=staff).status_code == 200
    client.post("/api/customers", json={"name": "Shop customer"}, headers=owner)
    assert [c["name"] for c in client.get("/api/customers", headers=staff).json()] == ["Shop customer"]  # same shop
    assert client.get("/api/customers", headers=hdr("outsider@x.com")).json() == []
    for method, url in [("PATCH", "/api/settings"), ("POST", "/api/sample-data"), ("GET", "/api/data/exports/products"),
                        ("GET", "/api/team"), ("POST", "/api/team/invite"),
                        ("DELETE", f"/api/customers/{uuid.uuid4()}"), ("PATCH", f"/api/items/{uuid.uuid4()}"),
                        ("POST", f"/api/catalogue/products/{uuid.uuid4()}/price"), ("PUT", f"/api/credit/customers/{uuid.uuid4()}/policy")]:
        assert client.request(method, url, headers=staff, json={}).status_code == 403, f"{method} {url}"
    sensitive = [
        ("POST", f"/api/purchases/{uuid.uuid4()}/post?owner_approved=true", {}),
        ("POST", f"/api/purchases/{uuid.uuid4()}/cancel?owner_approved=true", {}),
        ("POST", f"/api/bills/{uuid.uuid4()}/complete?owner_approved=true", {}),
        ("POST", "/api/receive", {"item_id": str(uuid.uuid4()), "qty": 1, "location": "godown",
                                    "idempotency_key": "staff-receipt", "owner_approved": True}),
        ("POST", f"/api/inventory/receive?product_id={uuid.uuid4()}&quantity=1&owner_approved=true", {}),
        ("POST", "/api/payments", {"counterparty_type": "customer", "customer_id": str(uuid.uuid4()),
                                     "direction": "in", "amount": 1, "method": "cash",
                                     "paid_at": "2026-12-11T12:00:00+05:30", "owner_approved": True}),
        ("POST", f"/api/payments/{uuid.uuid4()}/allocations", {"allocations": [{"bill_id": str(uuid.uuid4()), "amount": 1}],
                                                                "owner_approved": True}),
        ("POST", f"/api/suppliers/{uuid.uuid4()}/products", {"product_id": str(uuid.uuid4())}),
        ("POST", f"/api/suppliers/product-mappings/{uuid.uuid4()}/quotes", {"price": 1, "unit": "pcs"}),
    ]
    for method, url, body in sensitive:
        response = client.request(method, url, headers={**staff, "Idempotency-Key": "staff-sensitive"}, json=body)
        assert response.status_code == 403, f"{method} {url}: {response.status_code} {response.text}"


def test_sensitive_actions_require_explicit_owner_approval():
    owner = hdr("approval-owner@x.com")
    client.get("/api/auth/me", headers=owner)
    assert client.post(f"/api/purchases/{uuid.uuid4()}/post?owner_approved=false", headers=owner).status_code == 409
    assert client.post(f"/api/purchases/{uuid.uuid4()}/cancel?owner_approved=false", headers=owner).status_code == 409
    assert client.post(f"/api/bills/{uuid.uuid4()}/complete?owner_approved=false", headers=owner).status_code == 409
    assert client.post("/api/receive", headers=owner, json={
        "item_id": str(uuid.uuid4()), "qty": 1, "location": "godown", "owner_approved": False,
    }).status_code == 409
    assert client.post("/api/payments", headers={**owner, "Idempotency-Key": "unapproved-payment"}, json={
        "counterparty_type": "customer", "customer_id": str(uuid.uuid4()), "direction": "in",
        "amount": 1, "method": "cash", "paid_at": "2026-12-11T12:00:00+05:30", "owner_approved": False,
    }).status_code == 409


def test_removed_staff_loses_the_owners_data_and_owner_cannot_be_removed():
    owner = hdr("owner@x.com")
    owner_id = client.get("/api/auth/me", headers=owner).json()["user_id"]
    client.post("/api/customers", json={"name": "Shop customer"}, headers=owner)
    client.post("/api/team/invite", json={"email": "staff@x.com"}, headers=owner)
    staff_id = client.get("/api/auth/me", headers=hdr("staff@x.com")).json()["user_id"]
    assert client.delete(f"/api/team/{owner_id}", headers=owner).status_code == 409
    assert client.delete(f"/api/team/{staff_id}", headers=owner).status_code == 200
    assert client.get("/api/customers", headers=hdr("staff@x.com")).json() == []  # now only an empty shop of their own


def test_demo_button_fills_only_the_callers_empty_shop_and_never_overwrites():
    a, b = hdr("a@x.com"), hdr("b@x.com")
    assert client.get("/api/products", headers=a).json() == []
    assert client.post("/api/sample-data", headers=a).status_code == 200
    assert len(client.get("/api/products", headers=a).json()) > 0
    assert client.get("/api/products", headers=b).json() == []  # other shops stay empty
    before = len(client.get("/api/products", headers=a).json())
    client.post("/api/sample-data", headers=a)  # pressing again never duplicates
    assert len(client.get("/api/products", headers=a).json()) == before


def _import(owner, csv_text):
    r = client.post("/api/data/imports/products/preview?file_name=items.csv", content=csv_text.encode(), headers=owner)
    assert r.status_code == 200, r.text
    return r.json()


def test_csv_import_can_set_opening_stock():
    owner = hdr("stock@x.com")
    csv_text = ("name,brand,base_unit,opening_stock\n"
                "PVC pipe,Supreme,pcs,12\nElbow,Supreme,pcs,\nTape,Anchor,pcs,0\n").replace("\n", "\n")
    preview = _import(owner, csv_text)
    assert preview["status"] == "ready"
    assert client.post(f"/api/data/imports/{preview['id']}/commit", headers=owner).status_code == 200
    client.post(f"/api/data/imports/{preview['id']}/commit", headers=owner)  # a repeat must not double the stock
    stock = {i["name"]: (i["showcase"], i["godown"]) for i in client.get("/api/items", headers=owner).json()}
    assert stock["PVC pipe"] == (12, 0) and stock["Elbow"] == (0, 0) and stock["Tape"] == (0, 0)
    assert "opening_stock" not in client.get("/api/items", headers=hdr("other@x.com")).text  # other shops untouched


def test_csv_import_rejects_a_bad_opening_stock_and_saves_nothing():
    owner = hdr("stock2@x.com")
    for bad in ("abc", "-5"):
        preview = _import(owner, f"name,brand,base_unit,opening_stock\nPipe,Supreme,pcs,{bad}\n")
        assert preview["status"] == "invalid" and "opening_stock" in preview["rows"][0]["errors"][0]
        assert client.post(f"/api/data/imports/{preview['id']}/commit", headers=owner).status_code == 409
    assert client.get("/api/items", headers=owner).json() == []
