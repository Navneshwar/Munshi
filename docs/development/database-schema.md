# Database schema

The SQLAlchemy models are defined in `api/app/models.py`. The database is SQLite in the default deployment.

## Tables

| Table | Purpose | Important fields |
|---|---|---|
| `suppliers` | Supplier directory | `id`, `name`, `whatsapp` |
| `items` | Shop catalogue | `id`, `name`, `size`, `unit`, `brand`, `price_inr`, `reorder_level`, `supplier_id` |
| `item_aliases` | Alternate shop vocabulary | `id`, `item_id`, `alias` |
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
- New tables are additive. Startup `create_all` creates missing tables and does not alter or drop existing tables.

## Important business semantics

- Location values are `showcase` and `godown`.
- Total stock is derived; it is not stored as a separate inventory column.
- Request statuses are `waiting`, `arrived`, `called`, `undone`.
- Proposal statuses include `awaiting_confirmation`, `committed`, `cancelled`.
- Movement reasons used in code include `move`, `shortage`, `receive`, `adjust`, and `sale`.
- Prices are nullable. A missing price must remain unknown.
- Bills require known prices and sufficient showcase stock at completion; completed bill deductions and stock movement rows are written in the same database transaction.
- Timestamps are generated as UTC and stored as naive datetimes for SQLite compatibility.

## Upgrade compatibility

The current schema change adds only four tables and does not rename or alter existing columns. SQLAlchemy `create_all` is sufficient for this additive change because it creates missing tables; it is not used as a column migration mechanism. The backend test suite creates the existing table set first, inserts a customer record, applies `create_all`, and checks that the record remains and the new tables exist.

## Persistence configuration

- Code default: `sqlite:///./munshi.db`.
- Docker Compose: `sqlite:////data/munshi.db`.
- Named Docker volume: `munshi-data`.
- `docker compose down -v` removes the named volume.
