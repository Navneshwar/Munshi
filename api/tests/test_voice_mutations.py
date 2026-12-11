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
