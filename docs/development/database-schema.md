# Database schema

The SQLAlchemy models are defined in `api/app/models.py` and the module model packages. PostgreSQL is the default runtime database. Alembic owns schema upgrades; application startup does not use `create_all` to modify a deployed schema.

## Tables

| Table | Purpose | Important fields |
|---|---|---|
| `suppliers` | Supplier directory | `id`, `name`, `whatsapp` |
| `items` | Shop catalogue | `id`, `name`, `size`, `unit`, `brand`, `price_inr`, `reorder_level`, `supplier_id` |
| `categories` | Parent/child product categories | `id`, `parent_id`, `name`, `status` |
| `item_aliases` | Alternate shop vocabulary | `id`, `item_id`, `alias`, normalized form, language and source |
| `product_price_history` | Append-only selling-price changes | `product_id`, old/new price, effective timestamp, source |
| `inventory` | Quantity by item and location | Composite key `item_id`, `location`; `qty` |
| `stock_movements` | Movement/shortage/receipt history | `item_id`, `from_location`, `to_location`, `qty`, `reason`, `created_at` |
| `customers` | Customer directory | `id`, `name`, optional `phone` |
| `customer_requests` | Turned-away demand and callback lifecycle | `item_id`, `item_text`, `customer_id`, `count`, `status`, timestamps |
| `proposals` | Pending stock-operation proposals | `action` JSON, `status`, `created_at`, `expires_at` |
| `operations` | Idempotent operation result | `idempotency_key`, `proposal_id`, `result` JSON |
| `bills` | Draft/completed bill header | Optional customer, unique idempotency key, status, total and timestamps |
| `bill_lines` | Immutable bill line snapshot | Product reference plus saved name, size, unit, quantity, unit price and amount |
| `customer_request_history` | Request status transitions | Request FK, previous/new status and timestamp |
| `shop_settings` | Single-shop settings | Shop name, phone, address, language and units JSON |

## Relationships and constraints

- `items.supplier_id` references `suppliers.id`.
- `item_aliases.item_id` references `items.id`; aliases are deleted with their item.
- `inventory.item_id` references `items.id`.
- `stock_movements.item_id` references `items.id`.
- `customer_requests.item_id` and `customer_id` are nullable foreign keys.
- `proposals` are referenced by `operations`.
- Inventory uses a check constraint `qty >= 0`.
- `operations.idempotency_key` is the primary key.
- Bill creation keys are unique. Bill line snapshots preserve historical labels and prices.
- Product codes are unique when present; product status is constrained to active, inactive or archived.
- Catalogue additions retain the existing `items` table and integer product IDs for compatibility. Legacy routes and identifiers remain usable.

## Important business semantics

- Location values are `showcase` and `godown`.
- Total stock is derived; it is not stored as a separate inventory column.
- Request statuses are `waiting`, `arrived`, `called`, `undone`.
- Proposal statuses include `awaiting_confirmation`, `committed`, `cancelled`.
- Movement reasons used in code include `move`, `shortage`, `receive`, `adjust`, and `sale`.
- Prices are nullable. A missing price must remain unknown.
- Bills require known prices and sufficient showcase stock at completion; completed bill deductions and stock movement rows are written in the same database transaction.
- Existing operational timestamps remain naive UTC for compatibility with the legacy application. New catalogue history timestamps use timezone-aware UTC.

## Upgrade compatibility

## Migration history

`api/migrations/versions/0001_legacy_schema.py` establishes the current schema on PostgreSQL with existing integer IDs. `0002_catalogue_fields.py` adds catalogue fields and history. Existing SQLite data is transferred with `python -m app.migrate_legacy_sqlite <sqlite-file>` after `alembic upgrade head`; the source file is read-only and the target must be empty.

The current stage remains single-shop and does not add authentication or RBAC. Tenant ownership and authorization are deferred as requested and must be designed before multi-shop deployment.

## Persistence configuration

- Local code default: `postgresql+psycopg://munshi:munshi-dev-only@localhost:5432/munshi`.
- Docker Compose: PostgreSQL service `db`, persistent volume `munshi-postgres`.
- Legacy SQLite data stays in the `munshi-data` volume until separately retired.
