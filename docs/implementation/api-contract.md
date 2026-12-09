# Munshi backend API contract

All routes are mounted below `/api`. JSON requests and responses use UTF-8. Validation errors use FastAPI's `422` response; missing records use `404`; conflicting state or duplicate unique values use `409`.

For screen-by-screen UI mapping, mutation refresh guidance and proposal rendering requirements, see [frontend-handoff.md](frontend-handoff.md).

## Existing and extended endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Health and optional provider availability. |
| GET | `/briefing` | Existing operational briefing, low stock, waiting requests, callbacks and supplier reorder groups. |
| GET | `/insights?days=7` | Existing request and stock movement insights. Sales are not inferred from requests. |
| POST | `/interpret` | Shared text/Talk interpretation and clarification entry point. |
| POST | `/confirm` | Confirm a pending stock proposal using an idempotency key. |
| POST | `/cancel` | Cancel a pending stock proposal. |
| GET | `/items?q=` | Search products and include showcase, godown, total and reorder information. |
| POST | `/items` | Create a product with optional aliases and initial location quantities. |
| GET | `/items/{item_id}` | Product detail and current inventory. |
| PATCH | `/items/{item_id}` | Update supplied product fields and optionally replace aliases. |
| GET | `/inventory` | Inventory rows; optional `q` filter. |
| GET | `/inventory/attention` | Products needing showcase restock, supplier reorder, or both. |
| GET | `/inventory/movements?item_id=&limit=100` | Recent stock movement history. |
| POST | `/inventory/transfers` | Prepare a transfer between showcase and godown. Confirmation uses an idempotency key. |
| POST | `/receive` | Record a positive stock receipt at showcase or godown. |
| GET | `/requests?status=&q=` | List/search requests; supported statuses are `waiting`, `arrived`, `called`, `undone`. |
| POST | `/requests` | Record a customer request. |
| GET | `/requests/{request_id}` | Request detail and status history. |
| PATCH | `/requests/{request_id}/status` | Apply a supported request status transition. |
| POST | `/requests/{request_id}/undo` | Undo a recent waiting request within the existing time limit. |
| POST | `/requests/{request_id}/called` | Mark a waiting or arrived request called. |
| GET/POST | `/customers` | List/search or create customers. |
| GET/PATCH/DELETE | `/customers/{customer_id}` | Read, update, or delete a customer. Delete preserves requests and bills but unlinks their customer references. |
| GET/POST | `/suppliers` | List/search or create suppliers. |
| GET/PATCH/DELETE | `/suppliers/{supplier_id}` | Read, update, or delete a supplier. Delete preserves products and stock but unlinks their supplier references. |
| GET/PATCH | `/settings` | Read or update shop details, language and units/defaults. |
| GET | `/orders/{supplier_id}/draft` | Prepare a supplier order draft from current reorder calculations. Does not send it. |
| GET | `/bills` | List completed bills, newest first. |
| POST | `/bills` | Save a bill draft with immutable line snapshots and a caller-provided idempotency key. |
| GET | `/bills/{bill_id}` | Read bill header and saved line snapshots. |
| POST | `/bills/{bill_id}/complete` | Confirm bill, atomically deduct showcase stock and record movements. Completion is idempotent. |
| POST | `/sample-data` | Load the fictional sample store only into an empty shop; repeat calls do not duplicate or overwrite data. |
| POST | `/stt` | Optional Whisper transcription; browser speech recognition remains the default. |
| GET/POST | `/catalogue/categories` | List categories or create a category with an optional parent. |
| GET/POST | `/catalogue/products` | Search active products or create a product with structured identity fields and aliases. |
| GET/PATCH | `/catalogue/products/{product_id}` | Read or update product identity; changes to selling price append history. |
| GET | `/catalogue/products/{product_id}/price-history` | Read append-only selling-price history. |
| GET | `/catalogue/products/resolve?q=` | Resolve exact code/name/alias or return ambiguous candidates. |
| POST | `/catalogue/products/{product_id}/price` | Change selling price and append price history. |
| GET/POST | `/purchases` | List purchase bills or create a draft with immutable line snapshots. |
| GET | `/purchases/{bill_id}` | Read a purchase bill and its lines. |
| POST | `/purchases/{bill_id}/post` | Post a draft once, receive quantities into godown, and record stock movements atomically. |
| POST | `/data/imports/{module}/preview?file_name=` | Validate CSV or XLSX for `customers`, `suppliers`, or `products` and persist row diagnostics without business writes. Send file bytes as the request body and set `file_name` to retain its format. Product aliases are pipe-separated in the `aliases` column. |
| POST | `/data/imports/{job_id}/commit` | Atomically commit a valid import preview; retries return the existing committed result. |
| GET | `/data/exports/{module}?format=csv\|xlsx` | Download a CSV or XLSX export for `customers`, `suppliers`, or `products`; defaults to CSV. |
| GET/POST | `/suppliers/{supplier_id}/products` | List or create a supplier-to-product catalogue mapping. |
| GET/POST | `/suppliers/product-mappings/{mapping_id}/quotes` | Read append-only quote history or record a new observed quote. |

Supplier product mappings capture the supplier’s product name/code, MOQ, lead time and availability. Quote submissions append a history row and update the mapping’s latest quoted price; they do not change the product selling price.

## Product and inventory payloads

The new catalogue endpoints use the existing integer product IDs and `items` records. Product creation accepts `name`, `brand`, `manufacturer_name`, `variant`, optional `product_code`, `category_id`, `size_value`, `size_unit`, `base_unit`, `description`, `current_selling_price`, and language-tagged aliases. The old `/items` payload and response remain available for the existing frontend.

Product create example:

```json
{
  "name": "PVC Pipe", "size": "3/4 inch", "unit": "length",
  "brand": null, "price_inr": 160, "reorder_level": 10,
  "supplier_id": 1, "aliases": ["mukkal pipe"],
  "showcase": 8, "godown": 25
}
```

Products return `id`, `name`, `size`, `label`, `unit`, `brand`, `price_inr`, `reorder_level`, `supplier_id`, `supplier`, `aliases`, `showcase`, `godown`, `total`, and `low`. `total` is always `showcase + godown`; `low` means total is at or below `reorder_level`.

The briefing response also includes `sales_today_inr`, `sales_yesterday_inr`, `sales_change_percent` (null when yesterday had no sales), a dated `sales_last_7_days` series, `recent_bills`, and a combined `recent_activity` list built from completed bills and recorded stock movements.

Attention rows add `showcase_restock` and `supplier_reorder` booleans, `showcase_restock_qty`, `supplier_reorder_qty`, and `recommended_action` (`bring_from_godown`, `reorder_from_supplier`, `both`, or `none`). Supplier reorder uses total stock and the existing reorder level. Showcase restock is a separate recommendation when showcase is below the reorder level (or empty) and godown has available stock.

Transfer example:

```json
{"item_id": 12, "qty": 2, "from": "godown", "to": "showcase"}
```

Transfer creates a confirmation proposal. The response includes `proposal`; clients call `/confirm` with its `id` and a unique `idempotency_key` after owner confirmation, or `/cancel` to cancel. The source balance is rechecked at confirmation.

## Billing payloads and behavior

Create bill draft:

```json
{
  "idempotency_key": "draft-uuid", "customer_id": 3,
  "lines": [{"item_id": 12, "qty": 2}]
}
```

The response includes bill `id`, `status: "draft"`, customer, line snapshots (`item_name`, `item_size`, `unit`, `qty`, `unit_price_inr`, `amount_inr`) and `total_inr`. Each product must exist, quantity must be positive, and the product must have a known nonnegative price. Creating a draft does not change stock.

`POST /bills/{bill_id}/complete` requires explicit confirmation by the caller. It revalidates showcase quantities, deducts showcase only, leaves godown unchanged, writes stock movements, marks the bill completed and commits all changes atomically. Insufficient showcase stock returns `409` with an actionable message; no godown fallback is performed. Repeating completion returns the completed bill without another deduction. Historical line snapshots never change when the catalogue changes.

## Customer, supplier and request payloads

Customer example: `{"name":"Murugan","phone":"919800000001"}`. Supplier example: `{"name":"Ravi","whatsapp":"919000000001"}`. Names are required; phone and WhatsApp values may be omitted. Duplicate names return `409`. Delete returns `{"deleted":true,"kind":"customer|supplier","id":1,"detached":{"requests":2,"bills":1}}` for customers or `{"detached":{"items":2}}` for suppliers. Deleting an unknown contact returns `404`.

Settings use `{"shop_name":"Munshi Auto Spares","phone":"+91 98765 43210","address":"Coimbatore, Tamil Nadu","language":"Tamil","units":{"quantity":"pcs"}}`. PATCH only changes supplied fields.

Request example: `{"customer_id":1,"item_id":12,"item_text":"PVC Pipe 3/4 inch","count":2}`. At least an `item_id` or nonempty `item_text` is required. The status endpoint allows waiting → arrived/called and arrived → called; undone remains available only through the existing short-window undo operation. Request detail includes status history.

## Sample Store response

The endpoint returns `{"status":"loaded"|"already_loaded"|"failed","loaded":true|false,"counts":{"items":30,"aliases":45,"customers":5,"suppliers":3,"requests":4}}` for the current fictional dataset. Counts always reflect the database's actual contents. A populated shop is left unchanged and returns `already_loaded`. Loading is all-or-nothing; a failed load rolls back and returns the actual post-rollback counts.

## Validation and error behavior

| Area | Validation and responses |
| --- | --- |
| Product create/update | Required name and unit; quantities, price and reorder level cannot be negative. Missing item/supplier is 404; duplicate name+size is 409; invalid fields are 422. |
| Receive/transfer | Quantity must be positive and location must be showcase or godown. Unknown item is 404. A transfer from an insufficient source returns a normal interpretation response without a proposal; otherwise it returns a proposal for confirmation. |
| Requests | Count must be positive and a valid customer/product reference must exist. Unknown request is 404; unsupported status transition is 409; the existing undo endpoint enforces its short undo window. |
| Customers/suppliers | Name is required. Unknown record is 404; duplicate name is 409; invalid fields are 422. Delete unlinks dependent records but preserves requests, bills, products and stock. |
| Bills | Lines are required, quantities must be positive, customer/product references must exist, and each product must have a known nonnegative price. Reusing a draft key with different contents is 409. Insufficient showcase stock during completion is 409 and leaves the draft, stock, and movement history unchanged. |
| Talk/confirmation | Invalid proposal IDs are 404; expired or cancelled proposals are 409; validation conflicts never write stock. Confirmation is idempotent by key and proposal. |

## Talk coverage and confirmation

`POST /interpret` remains the shared conversation endpoint for the persistent Talk overlay and dedicated Talk page. It accepts `{"text":"...","item_id":null,"alternatives":[]}` and returns structured reply fields, candidates, balances, saved request ID, or a proposal. Existing stock transfers, single-item sale commands, add-product commands, and customer/supplier creation return previews and require /confirm; sale confirmation uses the same bill snapshot/stock transaction as the structured API. Product creation by Talk starts with unknown price and zero stock, which the owner can then fill through the product API. The deterministic parser remains available without an external model key. Customer/supplier reads and updates remain structured API operations.

Current deterministic command examples include “godown-la irundhu anju box anchor bolt 10 mm showcase-ku eduthutu vaa” (transfer proposal), “Murugan truck air filter kettaaru, illa” (record refused demand), “Truck air filter evlo irukku” (stock answer), “Ravi-ku order anuppu” (supplier order draft), “Sold 2 CPVC pipe 3/4 inch” (bill preview), “Add new item workshop filter” (product preview), and “Add customer Vasan phone 9876543210” (contact preview). The same endpoint accepts English, Tanglish and supported Tamil-script terms; ambiguous product names return candidate choices instead of guessing.
