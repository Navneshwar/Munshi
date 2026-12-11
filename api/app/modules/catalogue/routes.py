from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...auth_api import require_owner
from ...db import get_db
from . import service
from .schemas import CategoryCreateIn, PriceChangeIn, ProductCreateIn, ProductUpdateIn

router = APIRouter(prefix="/catalogue", tags=["catalogue"])


@router.get("/categories")
def categories(include_inactive: bool = False, db: Session = Depends(get_db)):
    return service.list_categories(db, include_inactive)


@router.post("/categories")
def create_category(body: CategoryCreateIn, db: Session = Depends(get_db)):
    return service.create_category(db, body.name, body.parent_id)


@router.get("/products")
def products(
    q: str = Query(default="", max_length=200),
    category_id: int | None = None,
    status: Literal["active", "inactive", "archived", "all"] = "active",
    db: Session = Depends(get_db),
):
    return service.search_products(db, q, category_id, status)


@router.post("/products")
def create_product(body: ProductCreateIn, db: Session = Depends(get_db)):
    return service.create_product(db, body.model_dump())


@router.get("/products/resolve")
def resolve_product(q: Annotated[str, Query(min_length=1, max_length=300)], db: Session = Depends(get_db)):
    return service.resolve_product(db, q)


@router.get("/products/{product_id}")
def product_detail(product_id: int, db: Session = Depends(get_db)):
    return service.get_product(db, product_id)


@router.get("/products/{product_id}/price-history")
def product_price_history(product_id: int, db: Session = Depends(get_db)):
    return service.get_price_history(db, product_id)


@router.patch("/products/{product_id}", dependencies=[Depends(require_owner)])
def update_product(product_id: int, body: ProductUpdateIn, db: Session = Depends(get_db)):
    changes = body.model_dump(exclude_unset=True)
    if "current_selling_price" in changes and changes["current_selling_price"] is None:
        raise ValueError("selling price cannot be cleared; unknown prices should remain unset")
    if "status" in changes and changes["status"] is None:
        raise ValueError("status cannot be null")
    return service.update_product(product_id=product_id, db=db, changes=changes)


@router.post("/products/{product_id}/price", dependencies=[Depends(require_owner)])
def change_price(product_id: int, body: PriceChangeIn, db: Session = Depends(get_db)):
    return service.change_selling_price(db, product_id, body.price)
