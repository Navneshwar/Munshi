import csv
import io

import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import select

from app.models import Customer
from app.modules.imports_exports import service
from app.modules.imports_exports.models import ExportJob


def test_customer_csv_preview_and_commit_are_two_step_and_idempotent(db):
    preview = service.preview(db, "customers", "people.csv", b"name,phone\nAsha,9000000001\nBala,\n")
    assert preview["status"] == "ready"
    assert preview["counts"] == {"total": 2, "valid": 2, "invalid": 0}
    assert db.scalar(select(Customer).where(Customer.name == "Asha")) is None

    result = service.commit_import(db, preview["id"])
    assert result["status"] == "committed"
    assert result["counts"]["committed"] == 2
    assert db.scalar(select(Customer).where(Customer.name == "Asha")).phone == "9000000001"
    assert service.commit_import(db, preview["id"])["status"] == "committed"


def test_csv_preview_marks_duplicates_and_blocks_commit(db):
    preview = service.preview(db, "customers", "duplicate.csv", b"name,phone\nKavi,\nKAVI,\n")
    assert preview["status"] == "invalid"
    assert preview["counts"]["invalid"] == 1
    with pytest.raises(ValueError, match="pass preview validation"):
        service.commit_import(db, preview["id"])


def test_csv_export_uses_contract_columns_and_creates_job(db):
    service.preview(db, "customers", "export-seed.csv", b"name,phone\nMaya,\n")
    content, filename, _ = service.export_contacts(db, "customers")
    rows = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
    assert filename == "customers.csv"
    assert {"name", "phone"} <= set(rows[0])
    assert any(row["name"] == "Murugan" for row in rows)
    assert db.scalar(select(ExportJob).where(ExportJob.module == "customers"))


def test_xlsx_preview_and_export_round_trip_contacts(db):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["name", "phone"])
    sheet.append(["XLSX Contact", "9000000002"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    preview = service.preview(db, "customers", "contacts.xlsx", buffer.getvalue())
    assert preview["status"] == "ready"
    service.commit_import(db, preview["id"])

    content, filename, media_type = service.export_contacts(db, "customers", "xlsx")
    exported = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    rows = list(exported.active.iter_rows(values_only=True))
    assert filename == "customers.xlsx"
    assert "spreadsheetml" in media_type
    assert rows[0] == ("name", "phone")
    assert ("XLSX Contact", "9000000002") in rows
    exported.close()


def test_product_csv_import_creates_price_snapshot_aliases_and_export(db):
    preview = service.preview(db, "products", "products.csv",
        b"name,base_unit,product_code,current_selling_price,reorder_level,aliases\n"
        b"Seal Washer,pcs,SW-01,2.50,4,seal|washer\n")
    assert preview["status"] == "ready"
    result = service.commit_import(db, preview["id"])
    assert result["status"] == "committed"
    from app.models import Item
    from app.modules.catalogue.models import ProductPriceHistory
    item = db.scalar(select(Item).where(Item.product_code == "SW-01"))
    assert item.price_inr == 2.5
    assert db.scalar(select(ProductPriceHistory).where(ProductPriceHistory.product_id == item.id))
    assert "seal|washer" in service.export_contacts(db, "products")[0].decode("utf-8-sig")
