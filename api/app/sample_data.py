"""Sample hardware + truck-parts shop. All names and numbers are fictional."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import now
from .normalise import normalize_alias
from .modules.catalogue.service import record_initial_price
from .models import (Customer, CustomerRequest, CustomerRequestHistory, Inventory, Item, ItemAlias,
                     ShopSettings, Supplier)

SUPPLIERS = {"Ravi": "919000000001", "Selvam": "919000000002", "Kumar": "919000000003"}

CUSTOMERS = [("Murugan", "919800000001"), ("Senthil", "919800000002"), ("Karthik", "919800000003"),
             ("Pandi", "919800000004"), ("Arul", "919800000005")]

# name, size, unit, price_inr, reorder_level, supplier, showcase, godown, aliases
ITEMS = [
    ("CPVC elbow", "1/2 inch", "pcs", 12, 20, "Ravi", 15, 40, ["half inch elbow", "arai inch elbow", "ara inch elbow"]),
    ("CPVC elbow", "3/4 inch", "pcs", 18, 20, "Ravi", 4, 10, ["kuzhai elbow", "mukkal elbow", "mukka inch elbow"]),
    ("CPVC elbow", "1 inch", "pcs", 25, 15, "Ravi", 10, 30, ["one inch elbow", "oru inch elbow"]),
    ("CPVC tee", "1/2 inch", "pcs", 15, 20, "Ravi", 12, 30, ["arai tee", "half inch tee", "ara inch tee"]),
    ("CPVC tee", "3/4 inch", "pcs", 22, 20, "Ravi", 6, 20, ["mukkal tee", "mukka inch tee"]),
    ("CPVC tee", "1 inch", "pcs", 30, 15, "Ravi", 5, 5, ["one inch tee", "oru inch tee"]),
    ("CPVC pipe", "3/4 inch", "length", 160, 10, "Ravi", 8, 25, ["mukkal pipe", "pipe", "pipeuh", "mukka inch pipe"]),
    ("Solvent cement", None, "can", 95, 5, "Ravi", 3, 2, ["cement can", "pasai", "cement uh"]),
    ("Ball valve", "1/2 inch", "pcs", 140, 10, "Ravi", 6, 12, ["valve", "tap valve", "Ball valveuh"]),
    ("Teflon tape", None, "pcs", 10, 30, "Ravi", 20, 50, ["tape", "thread tape", "teflon tape"]),
    ("Anchor bolt", "8 mm", "box", 180, 5, "Selvam", 3, 10, ["anchor 8mm", "8mm anchor", "chinna anchor", "chinna anchor bolt", "anchor bolt 8mm", "boltuh ettu mm"]),
    ("Anchor bolt", "10 mm", "box", 220, 5, "Selvam", 4, 20, ["anchor 10mm", "anchor bolt 10mm", "anchor bolt pattu mm", "10mm anchor bolt", "10mm boltuh"]),
    ("Anchor bolt", "12 mm", "box", 260, 5, "Selvam", 2, 2, ["anchor 12mm", "anchor bolt 12mm", "anchor both pannendu mm", "12mm bolt", "periya anchor"]),
    ("Wood screw", "1 inch", "box", 90, 5, "Selvam", 6, 15, ["marai", "chinna screw", "oru inch screw", "1 inch screw"]),
    ("Wood screw", "2 inch", "box", 120, 5, "Selvam", 3, 8, ["periya screw", "rendu inch screw", "2 inch screw"]),
    ("Self-drilling screw", "1 inch", "box", 150, 5, "Selvam", 2, 3, ["drilling screw", "sheet screw"]),
    ("GI clamp", "1/2 inch", "pcs", 8, 30, "Selvam", 25, 60, ["half inch clamp", "arai inch clamp", "ara inch GI clamp"]),
    ("GI clamp", "3/4 inch", "pcs", 10, 30, "Selvam", 20, 50, ["mukkal clamp", "mukka inch clamp", "mukka inch GI clamp"]),
    ("GI clamp", "1 inch", "pcs", 12, 25, "Selvam", 0, 0, ["one inch clamp", "oru inch clamp", "oru inch GI clamp"]),
    ("Hacksaw blade", None, "pcs", None, 20, "Selvam", 15, 30, ["blade", "blade uh", "hacksaw blade"]),
    ("Truck air filter", None, "pcs", 850, 4, "Kumar", 0, 0, ["air filter", "lorry air filter", "truck uh air filter", "truck air filter"]),
    ("Truck oil filter", None, "pcs", 450, 6, "Kumar", 3, 8, ["oil filter", "lorry oil filter", "truck uh oil filter", "truck oil filter"]),
    ("Truck diesel filter", None, "pcs", 520, 6, "Kumar", 2, 4, ["diesel filter", "fuel filter", "lorry diesel filter", "truck uh diesel filter", "truck diesel filter"]),
    ("Engine oil", "5 L", "can", 1650, 4, "Kumar", 2, 6, ["periya oil", "oil can", "anchi litre oil can", "anchi litre oil", "5 litres oil can", "5 litre engine oil", "five litre engine oil"]),
    ("Engine oil", "1 L", "can", 380, 10, "Kumar", 8, 20, ["chinna oil", "oil dabba", "oru litre oil dabba", "oru litre oil", "1 litre oil dabba", "1 litre engine oil", "one litre engine oil"]),
    ("Fan belt A38", None, "pcs", 320, 5, "Kumar", 4, 6, ["fan belt", "fan belt A38", "belt A38"]),
    ("Fan belt A42", None, "pcs", 360, 5, "Kumar", 1, 2, ["fan belt", "fan belt A42", "belt A42"]),
    ("Brake shoe", None, "set", None, 4, "Kumar", 2, 4, ["brake", "shoe", "brake shoe"]),
    ("Grease", "1 kg", "can", 280, 5, "Kumar", 3, 6, ["grease dabba", "grease uh"]),
    ("Clutch plate", None, "pcs", 2400, 2, "Kumar", 1, 1, ["clutch", "clutch plate uh", "plate uh"]),
    # A fuller shelf: mostly healthy stock, a few that need bringing from the godown.
    ("Wall plug", "6 mm", "box", 60, 4, "Selvam", 6, 14, ["rawl plug 6", "wall plug 6", "rawl plug 6 mm", "wall plug 6 mm", "chinna plug", "6mm plug"]),
    ("Wall plug", "8 mm", "box", 75, 4, "Selvam", 2, 12, ["rawl plug 8", "wall plug 8", "rawl plug 8 mm", "wall plug 8 mm", "periya plug", "8mm plug"]),
    ("Door hinge", "3 inch", "pair", 70, 6, "Selvam", 10, 24, ["chinna hinge", "door hinge moonu inch", "moonu inch door hinge"]),
    ("Door hinge", "4 inch", "pair", 95, 6, "Selvam", 8, 18, ["periya hinge", "door hinge naalu inch", "naalu inch door hinge"]),
    ("Door latch", None, "pcs", 120, 4, "Selvam", 5, 10, ["latch", "thaazhpaal", "door latch", "taapaal"]),
    ("Padlock", "50 mm", "pcs", 240, 4, "Selvam", 1, 9, ["poottu", "lock"]),
    ("Wire nail", "2 inch", "kg", 110, 5, "Selvam", 8, 20, ["chinna aani", "kutty aani", "rendu inch aani", "aani rendu inch", "2 inch aani"]),
    ("Wire nail", "3 inch", "kg", 115, 5, "Selvam", 7, 15, ["periya aani", "moonu inch aani", "aani moonu inch", "3 inch aani"]),
    ("Spanner set", None, "set", 450, 2, "Selvam", 3, 4, ["spanner", "spanner set"]),
    ("Cotton gloves", None, "pair", 35, 10, "Selvam", 14, 40, ["gloves", "kai urai"]),
    ("Paint brush", "2 inch", "pcs", 55, 8, "Selvam", 10, 25, ["brush", "paint brush"]),
    ("Sandpaper", None, "sheet", 12, 20, "Selvam", 30, 80, ["emery paper", "sand paper"]),
    ("Modular switch", "6 A", "pcs", 45, 15, "Selvam", 20, 60, ["switch", "modular switch"]),
    ("LED bulb", "9 W", "pcs", 99, 12, "Selvam", 15, 36, ["bulb", "led", "LED bulb"]),
    ("Copper wire", "1.5 sq mm", "coil", 1350, 3, "Selvam", 4, 5, ["wire", "current wire", "copper wire"]),
    ("Plumbing putty", None, "tin", 150, 4, "Ravi", 5, 8, ["putty", "seal putty"]),
    ("Bib cock", "1/2 inch", "pcs", 180, 5, "Ravi", 3, 10, ["bibcock", "tap"]),
    ("Shower head", None, "pcs", 320, 3, "Ravi", 4, 6, ["shower"]),
    ("Water tank connector", "1 inch", "pcs", 65, 6, "Ravi", 8, 16, ["tank connector", "coupling"]),
    ("Wiper rubber", "20 inch", "pcs", 180, 6, "Kumar", 8, 12, ["wiper", "wiper rubber"]),
    ("Head lamp", "H4", "pcs", 260, 4, "Kumar", 2, 8, ["head light", "headlamp"]),
    ("Air horn", "12 V", "pcs", 650, 2, "Kumar", 3, 3, ["horn"]),
    ("Coolant", "1 L", "can", 240, 6, "Kumar", 8, 14, ["radiator water"]),
    ("Radiator hose", None, "pcs", 420, 3, "Kumar", 4, 4, ["hose"]),
    ("Wheel nut", None, "pcs", 45, 20, "Kumar", 30, 60, ["chakra nut", "nut"]),
    ("Mud flap", None, "pair", 380, 2, "Kumar", 3, 4, ["mud guard", "mud flap"]),
    ("Tail lamp", None, "pcs", 290, 3, "Kumar", 4, 5, ["back light"]),
]


def load(db: Session, include_requests: bool = True) -> dict:
    """Load demo records only into a database with no shop data; never merge into a real shop."""
    # Only catalogue/contacts count as a real shop; requests or proposals from talking first must not block the demo.
    existing_shop = any(db.scalar(select(model).limit(1)) is not None for model in (Supplier, Customer, Item))
    if existing_shop:
        return {"status": "already_loaded", "loaded": False, "counts": _counts(db)}
    try:
        return _load_empty(db, include_requests)
    except Exception:
        db.rollback()
        return {"status": "failed", "loaded": False, "detail": "Sample Store could not be loaded.",
                "counts": _counts(db)}


def _load_empty(db: Session, include_requests: bool) -> dict:
    suppliers = {name: Supplier(name=name, whatsapp=num) for name, num in SUPPLIERS.items()}
    db.add_all(suppliers.values())
    if db.get(ShopSettings, 1) is None:  # keep settings the owner already saved
        db.add(ShopSettings(id=1, shop_name="Munshi Auto Spares", phone="+91 98765 43210",
                            address="Coimbatore, Tamil Nadu", language="Tamil",
                            units={"quantity": "pcs", "currency": "INR"}))
    db.add_all(Customer(name=n, phone=p) for n, p in CUSTOMERS)
    db.flush()
    customers = {c.name: c for c in db.scalars(select(Customer)).all()}
    items_by_label: dict[str, Item] = {}
    for name, size, unit, price, reorder, sup, showcase, godown, aliases in ITEMS:
        item = Item(name=name, size=size, unit=unit, price_inr=price, reorder_level=reorder,
                    supplier=suppliers[sup], aliases=[
                        ItemAlias(alias=a, normalized_alias=normalize_alias(a), source="sample")
                        for a in aliases
                    ])
        db.add(item)
        db.flush()
        record_initial_price(db, item, "sample_store")
        items_by_label[item.label] = item
        db.add_all([Inventory(item_id=item.id, location="showcase", qty=showcase),
                    Inventory(item_id=item.id, location="godown", qty=godown)])
    # A spread of waiting, arrived and called requests makes the request and callback views useful on first load.
    samples = [
        ("Murugan", "Fan belt A42", 1, "waiting"),
        ("Senthil", "Truck air filter", 1, "arrived"),
        ("Arul", "CPVC elbow 3/4 inch", 2, "called"),
        ("Karthik", "GI clamp 1 inch", 1, "waiting"),
    ]
    requests = []
    for customer_name, label, qty, status in (samples if include_requests else []):
        product = items_by_label[label]
        request = CustomerRequest(customer_id=customers[customer_name].id, item_id=product.id,
                                  item_text=product.label, count=qty, status=status,
                                  arrived_at=now() if status in ("arrived", "called") else None,
                                  called_at=now() if status == "called" else None)
        db.add(request)
        requests.append((request, status))
    db.flush()
    for request, status in requests:
        db.add(CustomerRequestHistory(request_id=request.id, from_status=None, to_status="waiting"))
        if status != "waiting":
            db.add(CustomerRequestHistory(request_id=request.id, from_status="waiting", to_status="arrived"))
        if status == "called":
            db.add(CustomerRequestHistory(request_id=request.id, from_status="arrived", to_status="called"))
    db.commit()
    return {"status": "loaded", "loaded": True, "counts": _counts(db)}


def _counts(db: Session) -> dict:
    return {
        "items": db.scalar(select(func.count()).select_from(Item)) or 0,
        "aliases": db.scalar(select(func.count()).select_from(ItemAlias)) or 0,
        "customers": db.scalar(select(func.count()).select_from(Customer)) or 0,
        "suppliers": db.scalar(select(func.count()).select_from(Supplier)) or 0,
        "requests": db.scalar(select(func.count()).select_from(CustomerRequest)) or 0,
    }
