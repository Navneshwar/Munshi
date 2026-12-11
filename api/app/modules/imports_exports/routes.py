from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ...auth_api import require_owner
from ...db import get_db
from . import service

router = APIRouter(prefix="/data", tags=["CSV import/export"], dependencies=[Depends(require_owner)])


@router.post("/imports/{module}/preview")
async def preview(module: str, request: Request, file_name: str = Query(default="upload.csv", max_length=255),
                  db: Session = Depends(get_db)):
    content = await request.body()
    if not content or len(content) > 10_000_000:
        raise ValueError("CSV must be between 1 byte and 10 MB")
    return service.preview(db, module, file_name, content)


@router.post("/imports/{job_id}/commit")
def commit(job_id: int, db: Session = Depends(get_db)):
    return service.commit_import(db, job_id)


@router.get("/exports/{module}")
def export(module: str, format: str = Query(default="csv", pattern="^(csv|xlsx)$"), db: Session = Depends(get_db)):
    content, filename, media_type = service.export_contacts(db, module, format)
    return Response(content, media_type=media_type,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})
