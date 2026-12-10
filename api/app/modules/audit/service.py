from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from ...actions import Conflict


def search_events(db: Session, *, query: str = "", event_type: str | None = None,
                  limit: int = 50, offset: int = 0) -> dict:
    shop = db.info.get("shop_id")
    if shop is None:
        raise Conflict("shop context is required")
    filters = "shop_id=:shop"
    params = {"shop": shop, "query": f"%{query.strip()}%", "event_type": event_type,
              "limit": limit, "offset": offset}
    if query.strip():
        filters += " AND (event_type ILIKE :query OR entity_type ILIKE :query OR description ILIKE :query)"
    if event_type:
        filters += " AND event_type=:event_type"
    total = db.execute(text(f"SELECT count(*) FROM audit_events WHERE {filters}"), params).scalar_one()
    items = db.execute(text(f"""SELECT id,event_type,entity_type,entity_id,description,before_state,
        after_state,metadata,correlation_id,created_at FROM audit_events WHERE {filters}
        ORDER BY created_at DESC,id DESC LIMIT :limit OFFSET :offset"""), params).mappings().all()
    return {"items": [dict(row) for row in items], "total": total, "limit": limit, "offset": offset}
