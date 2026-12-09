from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ... import actions, matcher
from ...models import Item, ItemAlias, Supplier
from ...normalise import normalize_alias as _normalize_alias
from .models import Category, ProductPriceHistory, utc_now


def normalize_alias(value: str) -> str:
    return _normalize_alias(value)


def _category(db: Session, category_id: int | None) -> Category | None:
    if category_id is None:
        return None
    row = db.get(Category, category_id)
    if row is None or row.status != "active":
        raise actions.NotFound("category not found")
    return row


def _product(db: Session, product_id: int) -> Item:
    row = db.get(Item, product_id)
    if row is None:
        raise actions.NotFound("product not found")
    return row


def product_view(row: Item) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "brand": row.brand,
        "manufacturer_name": row.manufacturer_name,
        "variant": row.variant,
        "product_code": row.product_code,
        "category_id": row.category_id,
        "size_value": row.size_value,
        "size_unit": row.size_unit,
        "size": row.size,
        "base_unit": row.unit,
        "description": row.description,
        "current_selling_price": row.price_inr,
        "reorder_level": row.reorder_level,
        "supplier_id": row.supplier_id,
        "status": row.status,
        "aliases": [
            {"alias": a.alias, "normalized_alias": a.normalized_alias, "language": a.language}
            for a in row.aliases
        ],
    }


def list_categories(db: Session, include_inactive: bool = False) -> list[dict]:
    query = select(Category).order_by(Category.name, Category.id)
    if not include_inactive:
        query = query.where(Category.status == "active")
    return [{"id": c.id, "parent_id": c.parent_id, "name": c.name, "status": c.status}
            for c in db.scalars(query).all()]


def create_category(db: Session, name: str, parent_id: int | None = None) -> dict:
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("category name is required")
    parent = _category(db, parent_id)
    duplicate = db.scalar(select(Category.id).where(
        func.lower(Category.name) == clean_name.casefold(), Category.parent_id == (parent.id if parent else None),
        Category.status == "active",
    ))
    if duplicate:
        raise actions.Conflict("category already exists under this parent")
    row = Category(name=clean_name, parent=parent, status="active")
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise actions.Conflict("category could not be saved") from exc
    return {"id": row.id, "parent_id": row.parent_id, "name": row.name, "status": row.status}


def _aliases(db: Session, product_id: int | None, values: list[dict]) -> list[ItemAlias]:
    out = []
    seen: set[str] = set()
    for value in values:
        alias = value["alias"].strip()
        normalized = normalize_alias(alias)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        out.append(ItemAlias(
            alias=alias,
            normalized_alias=normalized,
            language=value.get("language"),
            source="owner",
        ))
    return out


def _same_product(
    db: Session,
    name: str,
    size: str | None,
    variant: str | None,
    size_value: Decimal | None,
    size_unit: str | None,
    exclude_id: int | None = None,
) -> Item | None:
    query = select(Item).where(
        func.lower(Item.name) == name.casefold(),
        Item.size == size,
        func.lower(Item.variant) == (variant.casefold() if variant else None),
        Item.size_value == size_value,
        func.lower(Item.size_unit) == (size_unit.casefold() if size_unit else None),
    )
    if exclude_id is not None:
        query = query.where(Item.id != exclude_id)
    return db.scalar(query)


def _record_price(db: Session, row: Item, price: Decimal | None, source: str) -> None:
    if price is None or (row.price_inr is not None and Decimal(row.price_inr) == price):
        return
    db.add(ProductPriceHistory(
        product_id=row.id,
        old_price=row.price_inr,
        new_price=price,
        effective_at=utc_now(),
        source=source,
    ))
    row.price_inr = price


def record_price_change(db: Session, row: Item, price: Decimal | None, source: str) -> None:
    """Shared legacy API adapter; callers keep the price write in their transaction."""
    if price is None and row.price_inr is not None:
        raise ValueError("selling price cannot be cleared; unknown prices should remain unset")
    _record_price(db, row, Decimal(price) if price is not None else None, source)


def record_initial_price(db: Session, row: Item, source: str) -> None:
    if row.price_inr is not None:
        db.add(ProductPriceHistory(
            product_id=row.id,
            old_price=None,
            new_price=row.price_inr,
            effective_at=utc_now(),
            source=source,
        ))


def create_product(db: Session, data: dict) -> dict:
    clean_name = data["name"].strip()
    if not clean_name:
        raise ValueError("product name is required")
    size = (data.get("size") or "").strip() or None
    variant = (data.get("variant") or "").strip() or None
    size_value, size_unit = data.get("size_value"), data.get("size_unit")
    if size is None and size_value is not None:
        size = f"{size_value.normalize()} {size_unit}" if size_unit else str(size_value.normalize())
    if _same_product(db, clean_name, size, variant, size_value, size_unit):
        raise actions.Conflict("a product with this name and size already exists")
    code = (data.get("product_code") or "").strip() or None
    if code and db.scalar(select(Item.id).where(func.lower(Item.product_code) == code.casefold())):
        raise actions.Conflict("product code already exists")
    category = _category(db, data.get("category_id"))
    supplier_id = data.get("supplier_id")
    if supplier_id is not None and db.get(Supplier, supplier_id) is None:
        raise actions.NotFound("supplier not found")
    row = Item(
        name=clean_name,
        size=size,
        unit=data.get("base_unit", "pcs").strip() or "pcs",
        brand=data.get("brand"),
        price_inr=data.get("current_selling_price"),
        reorder_level=data.get("reorder_level", 0),
        supplier_id=supplier_id,
        manufacturer_name=data.get("manufacturer_name"),
        variant=variant,
        product_code=code,
        category=category,
        size_value=size_value,
        size_unit=size_unit,
        description=data.get("description"),
        status="active",
        aliases=_aliases(db, None, data.get("aliases", [])),
    )
    db.add(row)
    try:
        db.flush()
        record_initial_price(db, row, "product_create")
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise actions.Conflict("product conflicts with an existing product or code") from exc
    return product_view(row)


def update_product(db: Session, product_id: int, changes: dict) -> dict:
    row = _product(db, product_id)
    changes = dict(changes)
    if "name" in changes:
        changes["name"] = changes["name"].strip()
        if not changes["name"]:
            raise ValueError("product name cannot be empty")
    if "size" in changes:
        changes["size"] = (changes["size"] or "").strip() or None
    if _same_product(
        db,
        changes.get("name", row.name),
        changes.get("size", row.size),
        changes.get("variant", row.variant),
        changes.get("size_value", row.size_value),
        changes.get("size_unit", row.size_unit),
        row.id,
    ):
        raise actions.Conflict("a product with this name and size already exists")
    if "category_id" in changes:
        row.category = _category(db, changes.pop("category_id"))
    if "supplier_id" in changes:
        supplier_id = changes["supplier_id"]
        if supplier_id is not None and db.get(Supplier, supplier_id) is None:
            raise actions.NotFound("supplier not found")
    if "product_code" in changes:
        code = (changes["product_code"] or "").strip() or None
        if code and db.scalar(select(Item.id).where(
            func.lower(Item.product_code) == code.casefold(), Item.id != product_id
        )):
            raise actions.Conflict("product code already exists")
        changes["product_code"] = code
    if "aliases" in changes:
        row.aliases = _aliases(db, product_id, changes.pop("aliases") or [])
    if "current_selling_price" in changes:
        price = changes.pop("current_selling_price")
        record_price_change(db, row, price, "catalogue_update")
    for key, value in changes.items():
        setattr(row, {"base_unit": "unit"}.get(key, key), value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise actions.Conflict("product could not be saved") from exc
    return product_view(row)


def change_selling_price(db: Session, product_id: int, price: Decimal, source: str = "owner") -> dict:
    row = _product(db, product_id)
    _record_price(db, row, price, source)
    db.commit()
    return product_view(row)


def get_product(db: Session, product_id: int) -> dict:
    row = _product(db, product_id)
    history = db.scalars(select(ProductPriceHistory).where(
        ProductPriceHistory.product_id == product_id
    ).order_by(ProductPriceHistory.effective_at.desc(), ProductPriceHistory.id.desc())).all()
    return {**product_view(row), "price_history": [
        {"old_price": entry.old_price, "new_price": entry.new_price,
         "effective_at": entry.effective_at.isoformat(), "source": entry.source}
        for entry in history
    ]}


def get_price_history(db: Session, product_id: int) -> list[dict]:
    _product(db, product_id)
    return get_product(db, product_id)["price_history"]


def resolve_product(db: Session, query: str) -> dict:
    normalized = normalize_alias(query)
    alias_matches = db.scalars(select(ItemAlias).where(ItemAlias.normalized_alias == normalized)).all()
    alias_products = {alias.item_id: db.get(Item, alias.item_id) for alias in alias_matches}
    alias_products = {key: value for key, value in alias_products.items()
                      if value is not None and value.status == "active"}
    if len(alias_products) == 1:
        return {"status": "matched", "product": product_view(next(iter(alias_products.values()))), "candidates": []}
    if len(alias_products) > 1:
        return {"status": "ambiguous", "product": None,
                "candidates": [product_view(p) for p in alias_products.values()]}
    code_match = db.scalar(select(Item).where(func.lower(Item.product_code) == query.strip().casefold()))
    if code_match is not None and code_match.status == "active":
        return {"status": "matched", "product": product_view(code_match), "candidates": []}
    status, item, candidates = matcher.match(db, query)
    if status == "auto" and item is not None and item.status == "active":
        return {"status": "matched", "product": product_view(item), "candidates": []}
    return {"status": "ambiguous" if status == "choose" else "not_found",
            "product": None, "candidates": [product_view(x) for x in candidates if x.status == "active"]}


def search_products(db: Session, query: str = "", category_id: int | None = None, status: str = "active") -> list[dict]:
    statement = select(Item).order_by(Item.name, Item.id)
    if status != "all":
        statement = statement.where(Item.status == status)
    if category_id is not None:
        statement = statement.where(Item.category_id == category_id)
    rows = db.scalars(statement).all()
    needle = query.strip().casefold()
    if needle:
        rows = [r for r in rows if needle in r.name.casefold()
                or needle in (r.product_code or "").casefold()
                or needle in (r.brand or "").casefold()
                or needle in (r.variant or "").casefold()
                or any(needle in a.alias.casefold() for a in r.aliases)]
    return [product_view(row) for row in rows]


def set_product_status(db: Session, product_id: int, status: str) -> dict:
    if status not in {"active", "inactive", "archived"}:
        raise ValueError("status must be active, inactive, or archived")
    row = _product(db, product_id)
    row.status = status
    db.commit()
    return product_view(row)
