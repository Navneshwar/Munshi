"""Voice proposal adapters; business validation remains in existing services."""
from decimal import Decimal
from uuid import UUID
from typing import Literal

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field

from . import auth, replies
from .modules.payments.routes import PaymentIn, AllocationsIn
from .modules.credit.routes import CreditPolicyIn


# A quantity above the shop's "ask above" rule gets an extra spoken check in the read-back.
STOCK_QUANTITY_ACTIONS = {"inventory_receive", "inventory_transfer", "bill_create", "purchase_create"}


class PaymentParameters(PaymentIn):
    owner_approved: Literal[False] = False


class AllocationParameters(AllocationsIn):
    owner_approved: Literal[False] = False


class CreditParameters(CreditPolicyIn):
    owner_approved: Literal[False] = False


class PurchasePostParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    payment_method: str | None = Field(default=None, min_length=1, max_length=40)


class ReadParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: str = Field(min_length=1, max_length=80)
    arguments: dict = Field(default_factory=dict)


class ReceiptCorrectionParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantity: Decimal = Field(ge=0, max_digits=14, decimal_places=3)
    reason: str = Field(min_length=1, max_length=1000)


class ReversalParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=1000)


class OperationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["product_update", "customer_update", "supplier_update", "customer_deactivate", "supplier_deactivate",
        "reminder_create", "reminder_update", "reminder_complete", "reminder_cancel", "reminder_snooze",
        "request_update", "supplier_product_create", "supplier_quote_create", "product_create", "customer_create",
        "supplier_create", "bill_create", "bill_complete", "bill_cancel", "purchase_create", "purchase_post", "settings_update",
        "inventory_receive", "inventory_transfer", "request_create", "request_undo", "request_called",
        "payment_record", "payment_allocate", "credit_update", "category_create", "import_commit",
        "purchase_cancel", "finance_opening", "finance_entry", "read", "receipt_correct", "bill_void", "payment_reverse"]
    record_id: UUID | None = None
    parameters: dict = Field(default_factory=dict)
    depends_on: list[int] = Field(default_factory=list, max_length=10)


class OperationBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operations: list[OperationRequest] = Field(min_length=1, max_length=10)


class EmptyParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _contracts():
    from . import postgres_api as api
    from .modules.reminders import service, schemas
    from .modules.payments import service as payments
    from .modules.credit import service as credit
    from .modules.finance import service as finance
    from .modules.inventory import service as inventory
    from .modules.billing.reversals import void_unpaid
    from .modules.payments.reversals import reverse_unallocated
    from .modules.finance.routes import OpeningCapitalIn, CapitalEntryIn
    import uuid
    class VoiceReceipt(api.ReceiveBody):
        unit: str = Field(min_length=1, max_length=40)
        owner_approved: Literal[False] = False
    class VoiceTransfer(api.TransferBody):
        unit: str = Field(min_length=1, max_length=40)
    # Service methods that normally commit use an isolated Session joined to
    # the approval transaction via SAVEPOINT. They cannot commit its outer transaction.
    return {
        "bill_void": (ReversalParameters, "sales_bills", lambda db, id, b: void_unpaid(db, id,
            **b.model_dump(), owner_approved=True, idempotency_key=str(uuid.uuid4()))),
        "payment_reverse": (ReversalParameters, "payments", lambda db, id, b: reverse_unallocated(db, id,
            **b.model_dump(), owner_approved=True, idempotency_key=str(uuid.uuid4()))),
        "receipt_correct": (ReceiptCorrectionParameters, "stock_movements", lambda db, id, b: inventory.correct_receipt(
            db, id, **b.model_dump(), owner_approved=True, idempotency_key=str(uuid.uuid4()))),
        "product_update": (api.ProductPatch, "products", lambda db, id, b: api._update_product(id, b, db)),
        "product_create": (api.ProductIn, None, lambda db, id, b: api.create_product(b, db)),
        "customer_update": (api.ContactPatch, "customers", lambda db, id, b: api.update_customer(id, b, db)),
        "supplier_update": (api.ContactPatch, "suppliers", lambda db, id, b: api.update_supplier(id, b, db)),
        "customer_create": (api.ContactIn, None, lambda db, id, b: api.create_customer(b, db)),
        "supplier_create": (api.ContactIn, None, lambda db, id, b: api.create_supplier(b, db)),
        "customer_deactivate": (EmptyParameters, "customers", lambda db, id, b: api.disable_customer(id, db)),
        "supplier_deactivate": (EmptyParameters, "suppliers", lambda db, id, b: api.disable_supplier(id, db)),
        "reminder_create": (schemas.ReminderCreate, None, lambda db, id, b: service.create_reminder(db, **b.model_dump())),
        "reminder_update": (schemas.ReminderUpdate, "reminders", lambda db, id, b: service.update_reminder(db, id, **b.model_dump())),
        "reminder_complete": (EmptyParameters, "reminders", lambda db, id, b: service.transition_reminder(db, id, action="complete")),
        "reminder_cancel": (EmptyParameters, "reminders", lambda db, id, b: service.transition_reminder(db, id, action="cancel")),
        "reminder_snooze": (schemas.SnoozeReminder, "reminders", lambda db, id, b: service.transition_reminder(db, id, action="snooze", **b.model_dump())),
        "request_update": (api.RequestStatusBody, "customer_requests", lambda db, id, b: api.update_request_status(id, b, db)),
        "supplier_product_create": (api.SupplierProductIn, "suppliers", lambda db, id, b: api.create_supplier_product(id, b, db)),
        "supplier_quote_create": (api.PriceIn, "supplier_products", lambda db, id, b: api.add_supplier_quote(id, b, db)),
        "bill_create": (api.BillIn, None, lambda db, id, b: api.create_bill(b, db)),
        "bill_complete": (EmptyParameters, "sales_bills", lambda db, id, b: api.complete_sales_bill(id, owner_approved=True, db=db)),
        "bill_cancel": (EmptyParameters, "sales_bills", lambda db, id, b: api.cancel_sales_bill(id, db)),
        "purchase_create": (api.PurchaseIn, None, lambda db, id, b: api.create_purchase_bill(b, db)),
        "purchase_post": (PurchasePostParameters, "purchase_bills", lambda db, id, b: api.post_purchase_bill(id, owner_approved=True, payment_method=b.payment_method, db=db)),
        "purchase_cancel": (EmptyParameters, "purchase_bills", lambda db, id, b: api.cancel_purchase_bill(id, owner_approved=True, db=db)),
        "settings_update": (api.SettingsBody, None, lambda db, id, b: api.update_settings(b, db)),
        "inventory_receive": (VoiceReceipt, None, lambda db, id, b: api.legacy_receive(api.ReceiveBody(**b.model_dump(exclude={"unit", "owner_approved"}), owner_approved=True), db)),
        "inventory_transfer": (VoiceTransfer, None, _transfer),
        "request_create": (api.RequestIn, None, lambda db, id, b: api.create_request(b, db)),
        "request_undo": (EmptyParameters, "customer_requests", lambda db, id, b: api.undo_request(id, db)),
        "request_called": (EmptyParameters, "customer_requests", lambda db, id, b: api.mark_request_called(id, db)),
        "payment_record": (PaymentParameters, None, lambda db, id, b: payments.record_payment(db,
            **b.model_dump(exclude={"owner_approved"}), idempotency_key=str(uuid.uuid4()))),
        "payment_allocate": (AllocationParameters, "payments", lambda db, id, b: payments.allocate_payment(db,
            id, [a.model_dump() for a in b.allocations], str(uuid.uuid4()))),
        "credit_update": (CreditParameters, "customers", lambda db, id, b: credit.set_policy(db,
            customer_id=id, **b.model_dump(exclude={"owner_approved"}), owner_approved=True, idempotency_key=str(uuid.uuid4()))),
        "category_create": (api.CategoryIn, None, lambda db, id, b: api.create_category(b, db)),
        "import_commit": (EmptyParameters, "import_jobs", lambda db, id, b: api.commit_import(id, db)),
        "finance_opening": (OpeningCapitalIn, None, lambda db, id, b: finance.set_opening(db, **b.model_dump())),
        "finance_entry": (CapitalEntryIn, None, lambda db, id, b: finance.add_entry(db, **b.model_dump())),
        "read": (ReadParameters, None, _read_operation),
    }


def _read_operation(db, record_id, body):
    from .voice_conversation import execute_tool
    return execute_tool(db, body.tool, body.arguments)


def _read_text(value):
    if isinstance(value, list):
        lines = [_read_text(item) for item in value[:10]]
        if len(value) > 10:
            lines.append(f"Showing 10 of {len(value)} records.")
        return "\n".join(lines) if lines else "No matching records."
    if isinstance(value, dict):
        preferred = [key for key in ("name", "brand", "showcase", "godown", "total", "price_inr", "outstanding", "amount", "status") if key in value]
        keys = preferred or list(value)[:8]
        return "; ".join(f"{key.replace('_', ' ')}: {_read_text(value[key])}" for key in keys)
    return "unknown" if value is None else str(value)


def _transfer(db, record_id, body):
    import uuid
    from . import postgres_api as api
    from .modules.inventory import service
    if body.source not in {"godown", "showcase"} or body.destination not in {"godown", "showcase"}:
        raise ValueError("Choose Showcase or Godown.")
    locations = api._locations(db)
    product = api.catalogue_product_detail(body.product_id, db)
    return service.transfer_stock(db, product_id=body.product_id,
        from_location_id=locations[body.source], to_location_id=locations[body.destination],
        quantity=body.quantity, unit=product["base_unit"], owner_approved=True,
        idempotency_key=str(uuid.uuid4()), transactional=False)


def operation_tool_schema():
    schema = OperationBatch.model_json_schema()
    # Supply real service schemas to the model without accepting arbitrary endpoints.
    contracts = {name: model.model_json_schema() for name, (model, _, _) in _contracts().items()}
    return schema, contracts


def _validate_operation(db, operation, *, lock=False):
    from . import postgres_api as api
    model, table, _ = _contracts()[operation.action]
    if set(operation.parameters) - set(model.model_fields):
        raise ValueError(f"Unexpected fields for {operation.action}.")
    body = model.model_validate(operation.parameters)
    if operation.action == "read":
        from .voice_conversation import TOOLS, ToolArguments
        if body.tool not in TOOLS or body.tool == "operation_schema":
            raise ValueError("Choose an authorized business enquiry tool.")
        ToolArguments.model_validate(body.arguments)
    if operation.action in {"inventory_receive", "inventory_transfer"}:
        from .voice_units import same_unit
        product = api.catalogue_product_detail(body.product_id, db)
        if not same_unit(body.unit, product["base_unit"]):
            raise ValueError(f"This product is recorded in {product['base_unit']}. A package conversion must be configured before using {body.unit}.")
    if operation.action == "product_create" and not body.brand:
        raise ValueError("Please provide the product's Brand / Company.")
    reference_tables = {"product_id": "products", "customer_id": "customers", "supplier_id": "suppliers", "category_id": "categories", "parent_id": "categories"}
    references = [operation.parameters, *operation.parameters.get("lines", [])]
    for values in references:
        for field, related_table in reference_tables.items():
            if values.get(field) is not None:
                found = api._one(db, f"SELECT id FROM {related_table} WHERE shop_id=:shop AND id=:id",
                                 shop=api._shop(db), id=UUID(str(values[field])))
                if not found:
                    raise HTTPException(404, f"{field} is not in this shop.")
    before = None
    if table:
        if operation.record_id is None:
            raise ValueError(f"record_id is required for {operation.action}.")
        before = api._one(db, f"SELECT * FROM {table} WHERE shop_id=:shop AND id=:id" + (" FOR UPDATE" if lock else ""),
                          shop=api._shop(db), id=operation.record_id)
        if not before:
            raise HTTPException(404, "Record not found in this shop.")
    if operation.action == "receipt_correct":
        if before['movement_type'] != 'receipt':
            raise ValueError("Select the original physical receipt, not a transfer or correction.")
        batch = api._one(db, "SELECT received_quantity,remaining_quantity,status FROM stock_batches WHERE shop_id=:shop AND id=:id",
                         shop=api._shop(db), id=before['batch_id'])
        if not batch:
            raise ValueError("Receipt batch not found.")
        before = {**before, "current_batch": batch}
    if operation.action.endswith("_update") and not operation.parameters:
        raise ValueError("Specify the fields to change.")
    if operation.action in {"customer_update", "supplier_update"} and "name" not in operation.parameters:
        body = model.model_validate({"name": before["name"], **operation.parameters})
    if operation.action == "purchase_post" and (before.get("payment_terms_snapshot") or "credit").lower() == "cash" and not body.payment_method:
        raise ValueError("Which payment method should be used for this cash purchase?")
    return body, jsonable_encoder(before)


def propose_operations(db, raw, *, commit=True):
    import uuid
    from . import postgres_api as api
    batch = OperationBatch.model_validate(raw)
    if all(operation.action == "read" for operation in batch.operations):
        results = []
        for operation in batch.operations:
            body, _ = _validate_operation(db, operation)
            results.append(_read_text(_read_operation(db, None, body)))
        return {"reply_ta": "", "reply_en": "\n\n".join(results)}
    auth.require_owner_role(db)
    snapshots, summaries, large = [], [], []
    limit = api._one(db, "SELECT confirm_quantity_above FROM shops WHERE id=:shop", shop=api._shop(db))["confirm_quantity_above"]
    for index, operation in enumerate(batch.operations):
        if operation.action == "bill_create" and "idempotency_key" not in operation.parameters:
            operation.parameters["idempotency_key"] = str(uuid.uuid4())
        previous = [i for i in range(index) if operation.record_id is not None and batch.operations[i].record_id == operation.record_id]
        if previous and previous[-1] not in operation.depends_on:
            operation.depends_on.append(previous[-1])
        if any(dependency < 0 or dependency >= index for dependency in operation.depends_on):
            raise ValueError("Dependencies must refer to earlier operation indexes.")
        _, before = _validate_operation(db, operation)
        snapshots.append(before)
        label = (before or {}).get("name") or (before or {}).get("reason") or str(operation.record_id or "new record")
        if (before or {}).get("brand"):
            label = f"{label} ({before['brand']})"
        def readable(value):
            if isinstance(value, list):
                return "; ".join(readable(item) for item in value)
            if isinstance(value, dict):
                return ", ".join(f"{key.replace('_', ' ')}: {readable(item)}" for key, item in value.items() if key not in {"idempotency_key", "owner_approved"})
            return str(value)
        summaries.append(f"{index + 1}. {operation.action.replace('_', ' ')} — {label}. {readable(operation.parameters)}")
        if operation.action == "receipt_correct":
            prior = Decimal(str(before['current_batch']['received_quantity']))
            summaries[-1] += f" Previous total {prior}; intended total {operation.parameters['quantity']}; stock change {Decimal(str(operation.parameters['quantity'])) - prior:+}."
        if operation.action in STOCK_QUANTITY_ACTIONS:
            for values in [operation.parameters, *operation.parameters.get("lines", [])]:
                quantity = values.get("quantity", values.get("qty"))
                if quantity is not None and Decimal(str(quantity)) > limit:
                    large.append(Decimal(str(quantity)))
    payload = {"type": "voice_operations", "actor": str(db.info.get("user_id") or "demo"),
               "language": db.info.get("voice_language", "en"),
               "session_id": db.info.get("_ask_session"),
               "operations": batch.model_dump(mode="json")["operations"], "before": snapshots}
    proposal = api._save_proposal(db, "voice_operations", "voice_operation", uuid.uuid4(), payload)
    if commit:
        db.commit()
    summary = "\n".join(summaries)
    spoken = f"மாற்றங்களைச் சரிபார்த்து உறுதி செய்யுங்கள்:\n{summary}\nஇன்னும் எந்த மாற்றமும் செய்யப்படவில்லை." if payload["language"] == "ta" else f"Indha maattrangalai paarthu confirm pannunga:\n{summary}. Innum edhuvum maathala." if payload["language"] == "tanglish" else ""
    check = replies.large_quantity_check(max(large), limit) if large else {"reply_ta": "", "reply_en": ""}
    return {"reply_ta": check["reply_ta"] + spoken if spoken else "",
            "reply_en": check["reply_en"] + f"Please review and confirm:\n{summary}\nNothing has been executed yet.",
            "confirmation_required": True, "proposal": {"id": proposal["id"], "type": "voice_operations", "name": summary}}


def execute_operations(db, payload):
    from sqlalchemy.orm import Session
    from sqlalchemy.exc import SQLAlchemyError
    from .actions import Conflict, NotFound
    auth.require_owner_role(db)
    if payload["actor"] != str(db.info.get("user_id") or "demo"):
        raise HTTPException(403, "Only the requesting owner can confirm these operations.")
    batch = OperationBatch.model_validate({"operations": payload["operations"]})
    outcomes = []
    for index, operation in enumerate(batch.operations):
        if any(outcomes[d]["status"] != "completed" for d in operation.depends_on):
            outcomes.append({"action": operation.action, "status": "skipped", "reason": "An earlier required operation failed."})
            continue
        try:
            with db.begin_nested():
                body, current = _validate_operation(db, operation, lock=True)
                changed_by_dependency = any(batch.operations[d].record_id == operation.record_id and operation.record_id is not None for d in operation.depends_on)
                if current != payload["before"][index] and not changed_by_dependency:
                    raise HTTPException(409, "Record changed since review; request a fresh proposal.")
                with Session(bind=db.connection(), join_transaction_mode="create_savepoint", expire_on_commit=False) as child:
                    child.info.update(db.info)
                    result = _contracts()[operation.action][2](child, operation.record_id, body)
                    child.commit()
                outcomes.append({"action": operation.action, "status": "completed", "result": jsonable_encoder(result)})
        except (ValueError, HTTPException, Conflict, NotFound) as error:
            outcomes.append({"action": operation.action, "status": "failed", "reason": str(getattr(error, "detail", error))[:300]})
        except SQLAlchemyError:
            outcomes.append({"action": operation.action, "status": "failed", "reason": "The business service could not complete this operation."})
    summary_lines = []
    for i, outcome in enumerate(outcomes):
        line = f"{i + 1}. {outcome['action'].replace('_', ' ')}: {outcome['status']}"
        if "reason" in outcome:
            line += f" — {outcome['reason']}"
        if outcome["action"] == "read" and outcome["status"] == "completed":
            line += "\n" + _read_text(outcome["result"])[:1500]
        summary_lines.append(line)
    summary = "\n".join(summary_lines)
    spoken = summary
    for old, new in ({"completed": "முடிந்தது", "failed": "தோல்வி", "skipped": "தவிர்க்கப்பட்டது"} if payload.get("language") == "ta" else {"completed": "mudinjiduchu", "failed": "seiya mudiyala", "skipped": "seiyala"}).items():
        spoken = spoken.replace(f": {old}", f": {new}")
    return {"ok": all(o["status"] == "completed" for o in outcomes), "reply_ta": spoken if payload.get("language") in {"ta", "tanglish"} else "", "reply_en": summary, "outcomes": outcomes}


class ProductChange(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    record_id: UUID
    name: str | None = Field(default=None, min_length=1, max_length=200)
    current_selling_price: Decimal | None = Field(default=None, ge=0, allow_inf_nan=False)
    reorder_level: Decimal | None = Field(default=None, ge=0, allow_inf_nan=False)
    description: str | None = Field(default=None, max_length=2000)


def propose_product_change(db, raw):
    from . import postgres_api as api
    auth.require_owner_role(db)
    change = ProductChange.model_validate(raw)
    values = change.model_dump(exclude_unset=True, exclude={"record_id"})
    if not values or any(value is None for value in values.values()):
        raise ValueError("Specify a new name, selling price, reorder threshold or description.")
    before = api.catalogue_product_detail(change.record_id, db)
    display_name = f"{before['name']} ({before['brand']})" if before.get("brand") else before["name"]
    before["reorder_level"] = api._reorder_level(db, change.record_id)
    payload = {"type": "voice_product_change", "product_id": str(change.record_id),
               "language": db.info.get("voice_language", "en"),
               "session_id": db.info.get("_ask_session"),
               "actor": str(db.info.get("user_id") or "demo"),
               "changes": jsonable_encoder(values),
               "before": jsonable_encoder({key: before.get(key) for key in values})}
    proposal = api._save_proposal(db, "voice_product_change", "product", change.record_id, payload)
    db.commit()
    summary = "; ".join(f"{key.replace('_', ' ')}: {before.get(key)} → {value}" for key, value in values.items())
    spoken = f"{display_name}: {summary}. மாற்றத்தை உறுதி செய்யவா?" if payload["language"] == "ta" else f"{display_name}: {summary}. Maathattuma?" if payload["language"] == "tanglish" else ""
    return {"reply_ta": spoken, "reply_en": f"Change {display_name}: {summary}? Please confirm.",
            "confirmation_required": True, "proposal": {"id": proposal["id"], "type": "product_change",
                "item_id": change.record_id, "item_label": display_name, "name": summary}}


def execute_product_change(db, payload):
    from . import postgres_api as api
    auth.require_owner_role(db)
    if payload["actor"] != str(db.info.get("user_id") or "demo"):
        raise HTTPException(403, "Only the owner who requested this change can confirm it.")
    product_id = UUID(payload["product_id"])
    current = api._one(db, "SELECT * FROM products WHERE shop_id=:shop AND id=:id FOR UPDATE",
                       shop=api._shop(db), id=product_id)
    if not current:
        raise HTTPException(404, "Product not found.")
    current["reorder_level"] = api._reorder_level(db, product_id)
    actual = jsonable_encoder({key: current.get(key) for key in payload["changes"]})
    if actual != payload["before"]:
        raise HTTPException(409, "Product changed since this proposal. Please request a fresh change.")
    result = api._update_product(product_id, api.ProductPatch(**payload["changes"]), db, commit=False)
    spoken = f"{current['name']} மாற்றப்பட்டது." if payload.get("language") == "ta" else f"{current['name']} maathitten." if payload.get("language") == "tanglish" else ""
    return {"ok": True, "reply_ta": spoken, "reply_en": f"Updated {current['name']}.", "product": result}
