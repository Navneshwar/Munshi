import hashlib
import json
import uuid
from contextlib import nullcontext
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import text
from sqlalchemy.orm import Session

from ...actions import Conflict, NotFound
from ..payments.service import customer_outstanding


def customer_credit(db: Session, customer_id: UUID) -> dict:
    shop = db.info.get("shop_id")
    customer = db.execute(text("SELECT id FROM customers WHERE shop_id=:shop AND id=:id AND status='active'"),
                          {"shop": shop, "id": customer_id}).scalar_one_or_none()
    if not customer:
        raise NotFound("active customer not found")
    policy = db.execute(text("""SELECT id,policy_type,limit_amount,period_timezone,effective_from,effective_to,status
        FROM customer_credit_policies WHERE shop_id=:shop AND customer_id=:customer AND status='active'
          AND effective_from<=now() AND (effective_to IS NULL OR effective_to>now())
        ORDER BY effective_from DESC LIMIT 1"""), {"shop": shop, "customer": customer_id}).mappings().first()
    return {"customer_id": customer_id, "policy": dict(policy) if policy else None,
            **customer_outstanding(db, customer_id)}


def set_policy(db: Session, *, customer_id: UUID, policy_type: str, limit_amount: Decimal,
               period_timezone: str, idempotency_key: str, owner_approved: bool,
               transactional: bool = True) -> dict:
    if not owner_approved:
        raise Conflict("owner approval is required to change a credit policy")
    if policy_type not in {"none", "weekly", "monthly"}:
        raise ValueError("policy type must be none, weekly, or monthly")
    if limit_amount < 0 or not period_timezone.strip() or not idempotency_key.strip():
        raise ValueError("credit limit, timezone, and idempotency key are required")
    try:
        ZoneInfo(period_timezone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError("credit policy timezone must be a valid IANA timezone") from exc
    shop = db.info.get("shop_id")
    payload = {"customer_id": customer_id, "policy_type": policy_type,
               "limit_amount": limit_amount, "period_timezone": period_timezone}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
    with db.begin() if transactional else nullcontext():
        existing = db.execute(text("""INSERT INTO idempotency_records
            (id,shop_id,idempotency_key,operation_type,request_hash,status)
            VALUES(:id,:shop,:key,'credit.policy',:hash,'processing')
            ON CONFLICT(shop_id,idempotency_key) DO NOTHING RETURNING id"""),
            {"id": uuid.uuid4(), "shop": shop, "key": idempotency_key, "hash": digest}).scalar_one_or_none()
        if not existing:
            prior = db.execute(text("SELECT operation_type,request_hash,status,result_ref FROM idempotency_records WHERE shop_id=:shop AND idempotency_key=:key FOR UPDATE"),
                               {"shop": shop, "key": idempotency_key}).mappings().one()
            if prior["operation_type"] != "credit.policy" or prior["request_hash"] != digest:
                raise Conflict("idempotency key was already used for a different request")
            if prior["status"] != "completed" or not prior["result_ref"]:
                raise Conflict("matching credit update is still processing")
            policy_id = UUID(prior["result_ref"])
        else:
            if not db.execute(text("SELECT id FROM customers WHERE shop_id=:shop AND id=:id AND status='active' FOR UPDATE"),
                              {"shop": shop, "id": customer_id}).scalar_one_or_none():
                raise NotFound("active customer not found")
            start = datetime.now(timezone.utc)
            db.execute(text("""UPDATE customer_credit_policies SET effective_to=:start
                WHERE shop_id=:shop AND customer_id=:customer AND status='active'
                  AND effective_to IS NULL AND effective_from<:start"""),
                {"start": start, "shop": shop, "customer": customer_id})
            policy_id = uuid.uuid4()
            db.execute(text("""INSERT INTO customer_credit_policies
                (id,shop_id,customer_id,policy_type,limit_amount,period_timezone,effective_from,status)
                VALUES(:id,:shop,:customer,:type,:limit,:timezone,:start,'active')"""),
                {"id": policy_id, "shop": shop, "customer": customer_id, "type": policy_type,
                 "limit": limit_amount, "timezone": period_timezone.strip(), "start": start})
            db.execute(text("""INSERT INTO audit_events(id,shop_id,actor_id,event_type,entity_type,entity_id,description)
                VALUES(:id,:shop,:actor,'credit.policy_changed','customer_credit_policy',:entity,'Customer credit policy changed')"""),
                {"id": uuid.uuid4(), "shop": shop, "actor": db.info.get("user_id"), "entity": policy_id})
            db.execute(text("""UPDATE idempotency_records SET status='completed',result_ref=:result
                WHERE shop_id=:shop AND idempotency_key=:key"""),
                {"result": str(policy_id), "shop": shop, "key": idempotency_key})
    policy = db.execute(text("SELECT id,customer_id,policy_type,limit_amount,period_timezone,effective_from,effective_to,status FROM customer_credit_policies WHERE shop_id=:shop AND id=:id"),
                        {"shop": shop, "id": policy_id}).mappings().one()
    return dict(policy)
