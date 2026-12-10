import csv
import io
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...actions import NotFound
from ...models import Customer, Item, ItemAlias, ProductPriceHistory, Supplier
from ..catalogue.service import normalize_alias
from .models import ExportJob, ImportJob, ImportRow

CONTRACT = "munshi-people-v1"
FIELDS = {"customers": ("name", "phone"), "suppliers": ("name", "whatsapp")}
MODELS = {"customers": Customer, "suppliers": Supplier}
PRODUCT_FIELDS = ("name", "size", "base_unit", "brand", "product_code", "category_id", "size_value",
                  "size_unit", "description", "current_selling_price", "reorder_level", "supplier_id", "aliases")


def preview(db: Session, module: str, file_name: str, content: bytes) -> dict:
    if module not in (*FIELDS, "products"):
        raise ValueError("imports currently support customers, suppliers and products")
    try:
        if file_name.lower().endswith((".xlsx", ".xlsm")):
            from openpyxl import load_workbook

            workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            sheet = workbook.active
            values = sheet.iter_rows(values_only=True)
            headers = [str(v).strip() if v is not None else "" for v in next(values, ())]
            parsed = [dict(zip(headers, ("" if v is None else str(v) for v in row))) for row in values]
            workbook.close()
        else:
            text = content.decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(text))
            headers = reader.fieldnames or []
            parsed = list(reader)
        fields = PRODUCT_FIELDS if module == "products" else FIELDS[module]
        required = {"name", "base_unit"} if module == "products" else {"name"}
        missing = required - set(headers)
        if missing:
            raise ValueError(f"missing CSV columns: {', '.join(sorted(missing))}")
    except UnicodeDecodeError as exc:
        raise ValueError("file must be UTF-8 encoded") from exc
    if len(parsed) > 5000:
        raise ValueError("CSV import is limited to 5000 rows")
    model = MODELS.get(module)
    seen: set[str] = set()
    rows = []
    for number, raw in enumerate(parsed, 2):
        data = {field: (raw.get(field) or "").strip() or None for field in fields}
        errors = []
        name = data["name"]
        if not name:
            errors.append("name is required")
        else:
            key = name.casefold()
            if module == "products":
                size = data.get("size")
                if key in seen or db.scalar(select(Item.id).where(func.lower(Item.name) == key, Item.size == size)):
                    errors.append("product name and size already exist")
                if data.get("product_code") and db.scalar(select(Item.id).where(
                        func.lower(Item.product_code) == data["product_code"].casefold())):
                    errors.append("product code already exists")
                for field in ("category_id", "supplier_id"):
                    if data.get(field):
                        try:
                            int(data[field])
                        except ValueError:
                            errors.append(f"{field} must be an integer")
                try:
                    if data.get("current_selling_price"):
                        Decimal(data["current_selling_price"])
                    if data.get("reorder_level") and int(data["reorder_level"]) < 0:
                        errors.append("reorder_level cannot be negative")
                except (InvalidOperation, ValueError):
                    errors.append("price and reorder level must be numeric")
            elif key in seen or db.scalar(select(model.id).where(func.lower(model.name) == key)):
                errors.append("name already exists")
            seen.add(key)
        rows.append(ImportRow(row_number=number, raw_data=raw, normalized_data=data,
                              validation_status="invalid" if errors else "valid",
                              errors={"messages": errors} if errors else None))
    file_format = "xlsx" if file_name.lower().endswith((".xlsx", ".xlsm")) else "csv"
    job = ImportJob(module=module, file_name=file_name[:255], format=file_format, contract_version=CONTRACT,
                    status="ready" if rows and all(row.validation_status == "valid" for row in rows) else "invalid",
                    row_counts={"total": len(rows), "valid": sum(r.validation_status == "valid" for r in rows),
                                "invalid": sum(r.validation_status == "invalid" for r in rows)})
    db.add(job)
    db.flush()
    for row in rows:
        row.import_job_id = job.id
        db.add(row)
    db.commit()
    return {"id": job.id, "module": job.module, "contract_version": job.contract_version, "status": job.status,
            "counts": job.row_counts,
            "rows": [{"row_number": r.row_number, "data": r.normalized_data, "status": r.validation_status,
                      "errors": r.errors} for r in rows]}


def commit_import(db: Session, job_id: int) -> dict:
    job = db.scalar(select(ImportJob).where(ImportJob.id == job_id).with_for_update())
    if job is None:
        raise NotFound("import job not found")
    if job.status == "committed":
        return {"id": job.id, "status": job.status, "counts": job.row_counts}
    if job.status != "ready":
        raise ValueError("import must pass preview validation before commit")
    rows = db.scalars(select(ImportRow).where(ImportRow.import_job_id == job.id).order_by(ImportRow.row_number)
                      .with_for_update()).all()
    model = MODELS.get(job.module)
    for row in rows:
        values = row.normalized_data
        if job.module == "products":
            if db.scalar(select(Item.id).where(func.lower(Item.name) == values["name"].casefold(),
                                                Item.size == values.get("size"))):
                db.rollback()
                raise ValueError(f"row {row.row_number}: product now exists; create a new preview")
            price = Decimal(values["current_selling_price"]) if values.get("current_selling_price") else None
            item = Item(name=values["name"], size=values.get("size"), unit=values.get("base_unit") or "pcs",
                        brand=values.get("brand"), product_code=values.get("product_code"),
                        category_id=int(values["category_id"]) if values.get("category_id") else None,
                        size_value=Decimal(values["size_value"]) if values.get("size_value") else None,
                        size_unit=values.get("size_unit"), description=values.get("description"),
                        price_inr=price, reorder_level=int(values.get("reorder_level") or 0),
                        supplier_id=int(values["supplier_id"]) if values.get("supplier_id") else None,
                        status="active")
            db.add(item)
            db.flush()
            alias_list = [value.strip() for value in (values.get("aliases") or "").split("|") if value.strip()]
            for alias in alias_list:
                db.add(ItemAlias(item_id=item.id, alias=alias, normalized_alias=normalize_alias(alias), source="import"))
            if price is not None:
                db.add(ProductPriceHistory(product_id=item.id, old_price=None, new_price=price,
                                           effective_at=datetime.now(timezone.utc), source="import"))
            entity = item
        else:
            if db.scalar(select(model.id).where(func.lower(model.name) == values["name"].casefold())):
                db.rollback()
                raise ValueError(f"row {row.row_number}: name now exists; create a new preview")
            contact = model(**values)
            db.add(contact)
            db.flush()
            entity = contact
        row.committed_entity_type = "product" if job.module == "products" else job.module[:-1]
        row.committed_entity_id = entity.id
        row.validation_status = "committed"
    job.status = "committed"
    job.committed_at = datetime.now(timezone.utc)
    job.row_counts = {**(job.row_counts or {}), "committed": len(rows)}
    db.commit()
    return {"id": job.id, "status": job.status, "counts": job.row_counts}


def export_contacts(db: Session, module: str, file_format: str = "csv") -> tuple[bytes, str, str]:
    if module not in (*FIELDS, "products"):
        raise ValueError("exports currently support customers, suppliers and products")
    model = Item if module == "products" else MODELS[module]
    fields = PRODUCT_FIELDS if module == "products" else FIELDS[module]
    records = []
    for row in db.scalars(select(model).order_by(model.id)):
        if module == "products":
            aliases = db.scalars(select(ItemAlias.alias).where(ItemAlias.item_id == row.id).order_by(ItemAlias.id)).all()
            records.append({"name": row.name, "size": row.size or "", "base_unit": row.unit,
                "brand": row.brand or "", "product_code": row.product_code or "", "category_id": row.category_id or "",
                "size_value": row.size_value or "", "size_unit": row.size_unit or "", "description": row.description or "",
                "current_selling_price": row.price_inr if row.price_inr is not None else "",
                "reorder_level": row.reorder_level, "supplier_id": row.supplier_id or "", "aliases": "|".join(aliases)})
        else:
            records.append({field: getattr(row, field) or "" for field in fields})
    if file_format == "xlsx":
        from openpyxl import Workbook

        workbook = Workbook(write_only=True)
        sheet = workbook.create_sheet(module)
        sheet.append(list(fields))
        for record in records:
            sheet.append([record[field] for field in fields])
        out = io.BytesIO()
        workbook.save(out)
        payload, media_type, extension = out.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"
    elif file_format == "csv":
        out = io.StringIO(newline="")
        writer = csv.DictWriter(out, fieldnames=fields, lineterminator="\r\n")
        writer.writeheader()
        writer.writerows(records)
        payload, media_type, extension = out.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8", "csv"
    else:
        raise ValueError("export format must be csv or xlsx")
    job = ExportJob(module=module, format=file_format, status="completed", visible_columns=list(fields),
                    completed_at=datetime.now(timezone.utc))
    db.add(job)
    db.commit()
    return payload, f"{module}.{extension}", media_type
