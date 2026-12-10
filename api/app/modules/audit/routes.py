from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...db import get_db
from . import service

router = APIRouter(prefix="/logs", tags=["audit logs"])


@router.get("")
def search_logs(q: str = Query(default="", max_length=200), event_type: str | None = Query(default=None, max_length=120),
               limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0),
               db: Session = Depends(get_db)):
    return service.search_events(db, query=q, event_type=event_type, limit=limit, offset=offset)
