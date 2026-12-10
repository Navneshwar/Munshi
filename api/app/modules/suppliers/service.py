from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...actions import Conflict, NotFound
from ...models import Item, Supplier
from .models import SupplierProduct, SupplierProductPriceHistory


def _mapping_view(row: SupplierProduct) -> dict:
    return {"id": row.id, "supplier_id": row.supplier_id, "product_id": row.product_id,
            "supplier_product_name": row.supplier_product_name, "supplier_product_code": row.supplier_product_code,
            "quoted_price": row.quoted_price, "currency_code": row.currency_code, "moq": row.moq,
            "lead_time_days": row.lead_time_days, "availability_status": row.availability_status,
            "last_verified_at": row.last_verified_at}


def list_mappings(db: Session, supplier_id: int) -> list[dict]:
    if db.get(Supplier, supplier_id) is None:
        raise NotFound("supplier not found")
    rows = db.scalars(select(SupplierProduct).where(SupplierProduct.supplier_id == supplier_id)
                      .order_by(SupplierProduct.id)).all()
    return [_mapping_view(row) for row in rows]


def create_mapping(db: Session, supplier_id: int, values: dict) -> dict:
    if db.get(Supplier, supplier_id) is None:
        raise NotFound("supplier not found")
    if db.get(Item, values["product_id"]) is None:
        raise NotFound("product not found")
    row = SupplierProduct(supplier_id=supplier_id, **values)
    db.add(row)
    try:
        db.flush()
        if row.quoted_price is not None:
            db.add(SupplierProductPriceHistory(supplier_product_id=row.id, price=row.quoted_price,
                unit=db.get(Item, row.product_id).unit, observed_at=datetime.now(timezone.utc),
                source_type="mapping_create", verification_status="unverified"))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("supplier product mapping already exists") from exc
    return _mapping_view(row)


def list_quotes(db: Session, mapping_id: int) -> list[dict]:
    if db.get(SupplierProduct, mapping_id) is None:
        raise NotFound("supplier product mapping not found")
    rows = db.scalars(select(SupplierProductPriceHistory).where(
        SupplierProductPriceHistory.supplier_product_id == mapping_id).order_by(
            SupplierProductPriceHistory.observed_at.desc(), SupplierProductPriceHistory.id.desc())).all()
    return [{"id": row.id, "price": row.price, "unit": row.unit, "observed_at": row.observed_at,
             "effective_at": row.effective_at, "source_type": row.source_type,
             "source_ref": row.source_ref, "verification_status": row.verification_status} for row in rows]


def add_quote(db: Session, mapping_id: int, values: dict) -> dict:
    mapping = db.get(SupplierProduct, mapping_id)
    if mapping is None:
        raise NotFound("supplier product mapping not found")
    observed = datetime.now(timezone.utc)
    quote = SupplierProductPriceHistory(supplier_product_id=mapping_id, price=values["price"],
        unit=values["unit"], observed_at=observed, source_type=values["source_type"],
        source_ref=values.get("source_ref"), verification_status="unverified")
    mapping.quoted_price = values["price"]
    mapping.last_verified_at = observed
    db.add(quote)
    db.commit()
    return {"id": quote.id, "supplier_product_id": mapping_id, "price": quote.price,
            "unit": quote.unit, "observed_at": quote.observed_at,
            "verification_status": quote.verification_status}
