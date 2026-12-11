from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...auth_api import require_owner
from ...db import get_db
from . import service
from .schemas import QuoteIn, SupplierProductIn

router = APIRouter(prefix="/suppliers", tags=["suppliers"])


@router.get("/{supplier_id}/products")
def supplier_products(supplier_id: int, db: Session = Depends(get_db)):
    return service.list_mappings(db, supplier_id)


@router.post("/{supplier_id}/products", dependencies=[Depends(require_owner)])
def create_supplier_product(supplier_id: int, body: SupplierProductIn, db: Session = Depends(get_db)):
    return service.create_mapping(db, supplier_id, body.model_dump())


@router.get("/product-mappings/{mapping_id}/quotes")
def supplier_quotes(mapping_id: int, db: Session = Depends(get_db)):
    return service.list_quotes(db, mapping_id)


@router.post("/product-mappings/{mapping_id}/quotes", dependencies=[Depends(require_owner)])
def add_supplier_quote(mapping_id: int, body: QuoteIn, db: Session = Depends(get_db)):
    return service.add_quote(db, mapping_id, body.model_dump())
