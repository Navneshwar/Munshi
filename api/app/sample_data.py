"""Sample hardware + truck-parts shop. All names and numbers are fictional."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Customer, Inventory, Item, ItemAlias, Supplier

SUPPLIERS = {"Ravi": "919000000001", "Selvam": "919000000002", "Kumar": "919000000003"}

CUSTOMERS = [("Murugan", "919800000001"), ("Senthil", "919800000002"), ("Karthik", "919800000003"),
             ("Pandi", "919800000004"), ("Arul", "919800000005")]

# name, size, unit, price_inr, reorder_level, supplier, showcase, godown, aliases
ITEMS = [
    ("CPVC elbow", "1/2 inch", "pcs", 12, 20, "Ravi", 15, 40, ["half inch elbow", "arai inch elbow"]),
    ("CPVC elbow", "3/4 inch", "pcs", 18, 20, "Ravi", 4, 10, ["kuzhai elbow", "mukkal elbow"]),
    ("CPVC elbow", "1 inch", "pcs", 25, 15, "Ravi", 10, 30, ["one inch elbow"]),
    ("CPVC tee", "1/2 inch", "pcs", 15, 20, "Ravi", 12, 30, ["arai tee", "half inch tee"]),
    ("CPVC tee", "3/4 inch", "pcs", 22, 20, "Ravi", 6, 20, ["mukkal tee"]),
    ("CPVC tee", "1 inch", "pcs", 30, 15, "Ravi", 5, 5, ["one inch tee"]),
    ("CPVC pipe", "3/4 inch", "length", 160, 10, "Ravi", 8, 25, ["mukkal pipe", "pipe"]),
    ("Solvent cement", None, "can", 95, 5, "Ravi", 3, 2, ["cement can", "pasai"]),
    ("Ball valve", "1/2 inch", "pcs", 140, 10, "Ravi", 6, 12, ["valve", "tap valve"]),
    ("Teflon tape", None, "pcs", 10, 30, "Ravi", 20, 50, ["tape", "thread tape"]),
    ("Anchor bolt", "8 mm", "box", 180, 5, "Selvam", 3, 10, ["anchor 8", "chinna anchor"]),
    ("Anchor bolt", "10 mm", "box", 220, 5, "Selvam", 4, 20, ["anchor 10"]),
    ("Anchor bolt", "12 mm", "box", 260, 5, "Selvam", 2, 2, ["anchor 12", "periya anchor"]),
    ("Wood screw", "1 inch", "box", 90, 5, "Selvam", 6, 15, ["screw", "marai"]),
    ("Wood screw", "2 inch", "box", 120, 5, "Selvam", 3, 8, ["periya screw"]),
    ("Self-drilling screw", "1 inch", "box", 150, 5, "Selvam", 2, 3, ["drilling screw", "sheet screw"]),
    ("GI clamp", "1/2 inch", "pcs", 8, 30, "Selvam", 25, 60, ["half inch clamp"]),
    ("GI clamp", "3/4 inch", "pcs", 10, 30, "Selvam", 20, 50, ["mukkal clamp"]),
    ("GI clamp", "1 inch", "pcs", 12, 25, "Selvam", 0, 0, ["one inch clamp"]),
    ("Hacksaw blade", None, "pcs", None, 20, "Selvam", 15, 30, ["blade"]),
    ("Truck air filter", None, "pcs", 850, 4, "Kumar", 0, 0, ["air filter", "lorry air filter"]),
    ("Truck oil filter", None, "pcs", 450, 6, "Kumar", 3, 8, ["oil filter", "lorry oil filter"]),
    ("Truck diesel filter", None, "pcs", 520, 6, "Kumar", 2, 4, ["diesel filter", "fuel filter"]),
    ("Engine oil", "5 L", "can", 1650, 4, "Kumar", 2, 6, ["periya oil", "oil can"]),
    ("Engine oil", "1 L", "can", 380, 10, "Kumar", 8, 20, ["chinna oil"]),
    ("Fan belt A38", None, "pcs", 320, 5, "Kumar", 4, 6, ["fan belt"]),
    ("Fan belt A42", None, "pcs", 360, 5, "Kumar", 1, 2, ["fan belt"]),
    ("Brake shoe", None, "set", None, 4, "Kumar", 2, 4, ["brake"]),
    ("Grease", "1 kg", "can", 280, 5, "Kumar", 3, 6, ["grease dabba"]),
    ("Clutch plate", None, "pcs", 2400, 2, "Kumar", 1, 1, ["clutch"]),
]


def load(db: Session) -> dict:
    """Idempotent: does nothing if a shop is already loaded."""
    if db.scalar(select(Supplier.id).limit(1)) is not None:
        return {"loaded": False}
    suppliers = {name: Supplier(name=name, whatsapp=num) for name, num in SUPPLIERS.items()}
    db.add_all(suppliers.values())
    db.add_all(Customer(name=n, phone=p) for n, p in CUSTOMERS)
    for name, size, unit, price, reorder, sup, showcase, godown, aliases in ITEMS:
        item = Item(name=name, size=size, unit=unit, price_inr=price, reorder_level=reorder,
                    supplier=suppliers[sup], aliases=[ItemAlias(alias=a) for a in aliases])
        db.add(item)
        db.flush()
        db.add_all([Inventory(item_id=item.id, location="showcase", qty=showcase),
                    Inventory(item_id=item.id, location="godown", qty=godown)])
    db.commit()
    return {"loaded": True, "items": len(ITEMS)}
