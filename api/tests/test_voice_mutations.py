from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.voice_mutations import ProductChange, execute_product_change, propose_product_change


def test_product_changes_validate_positive_amounts_and_unknown_fields():
    for fields in ({"current_selling_price": -1}, {"reorder_level": -2}, {"shop_id": str(uuid4())}):
        with pytest.raises(ValueError):
            ProductChange(record_id=uuid4(), **fields)


def test_confirmation_rejects_another_actor_before_business_service():
    db = SimpleNamespace(info={"shop_id": uuid4(), "user_id": uuid4()})
    with pytest.raises(HTTPException) as denied:
        execute_product_change(db, {"actor": str(uuid4())})
    assert denied.value.status_code == 403


def test_proposal_does_not_update_product(monkeypatch):
    from app import postgres_api as api
    db = Mock(info={"shop_id": uuid4(), "user_id": uuid4()})
    product = uuid4()
    monkeypatch.setattr(api, "catalogue_product_detail", lambda *a: {"id": product, "name": "Belt", "current_selling_price": 300})
    monkeypatch.setattr(api, "_reorder_level", lambda *a: 5)
    monkeypatch.setattr(api, "_save_proposal", lambda *a: {"id": uuid4()})
    update = Mock()
    monkeypatch.setattr(api, "_update_product", update)
    result = propose_product_change(db, {"record_id": str(product), "current_selling_price": "320"})
    assert result["confirmation_required"] is True
    update.assert_not_called()


def test_merged_route_approval_arguments_are_explicit(monkeypatch):
    from app import postgres_api as api
    from app.voice_mutations import _contracts
    complete, post, receive = Mock(), Mock(), Mock()
    monkeypatch.setattr(api, "complete_sales_bill", complete)
    monkeypatch.setattr(api, "post_purchase_bill", post)
    monkeypatch.setattr(api, "legacy_receive", receive)
    contracts = _contracts()
    record = uuid4()
    contracts["bill_complete"][2]("session", record, None)
    complete.assert_called_once_with(record, owner_approved=True, db="session")
    contracts["purchase_post"][2]("session", record, SimpleNamespace(payment_method="cash"))
    post.assert_called_once_with(record, owner_approved=True, payment_method="cash", db="session")
    body = contracts["inventory_receive"][0](product_id=record, quantity=1, unit="pcs")
    assert body.owner_approved is False
    contracts["inventory_receive"][2]("session", None, body)
    assert receive.call_args.args[0].owner_approved is True


def test_read_only_batch_does_not_create_mutation_proposal(monkeypatch):
    from app import postgres_api as api
    from app import voice_mutations as mutations
    save = Mock()
    monkeypatch.setattr(api, "_save_proposal", save)
    monkeypatch.setattr(mutations, "_read_operation", lambda *a: [{"name": "Belt", "total": 12}])
    result = mutations.propose_operations(SimpleNamespace(info={}), {"operations": [
        {"action": "read", "parameters": {"tool": "stock", "arguments": {"query": "Belt"}}},
        {"action": "read", "parameters": {"tool": "stock", "arguments": {"query": "Bolt"}}},
    ]})
    assert "total: 12" in result["reply_en"]
    assert "confirmation_required" not in result
    save.assert_not_called()
