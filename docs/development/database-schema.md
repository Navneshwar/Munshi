# PostgreSQL database schema

The PostgreSQL production/demo runtime uses the UUID, shop-scoped schema defined in [`api/migrations/target_schema_v2.sql`](../../api/migrations/target_schema_v2.sql). SQLAlchemy Core queries in `api/app/postgres_api.py` target that schema. The older ORM in `api/app/models.py` remains for the isolated SQLite prototype and its regression tests; it does not describe the PostgreSQL production schema.

## Initialization and shop scope

The API uses `DATABASE_URL`, or the `DB_HOST`/`POSTGRES_*` variables from Docker Compose. On each PostgreSQL request, `get_db()` ensures the configured shop exists and initializes its `Showcase` and `Godown` locations. The default shop UUID is `00000000-0000-4000-8000-000000000001`; configure an existing shop with `MUNSHI_SHOP_ID` and optionally set `MUNSHI_SHOP_NAME`. All PostgreSQL business queries include the selected shop ID. Authentication and membership-based active-shop resolution are deferred.

## Main relationships

- `shops` is the tenant root. `users` and `shop_memberships` establish the future identity layer.
- `categories` and `products` are shop scoped. `product_aliases`, `product_price_history`, and `product_embeddings` attach catalogue metadata to products.
- `customers`, `customer_requests`, and `customer_credit_policies` hold customer records, requests, and credit terms. Customer outstanding is calculated from posted sales bills and payment allocations; the target DDL has no credit-ledger table.
- `suppliers`, `supplier_products`, and `supplier_product_price_history` hold suppliers, product mappings, and quoted prices.
- `stock_locations` define Showcase/Godown. `inventory_balances` is the current quantity by product/location. `stock_batches` retains receipt/cost provenance. `stock_movements` is the operational ledger for receipts, transfers, sales and adjustments.
- `sales_bills`/`sales_bill_lines` preserve sales snapshots. `purchase_bills`/`purchase_bill_lines` preserve supplier purchase snapshots. Confirm/post operations write associated stock records transactionally.
- `approval_proposals`, `approval_decisions`, `conversation_sessions`, `conversation_turns`, and `idempotency_records` support backend-controlled Talk workflows and retries.
- `audit_events` records relevant changes. `import_jobs`, `import_rows`, and `export_jobs` track import/export work.

## Stock and billing invariants

- Total inventory is the sum of `inventory_balances.quantity` across active shop locations. Showcase and Godown are separate `stock_locations`.
- Quantities cannot be negative. Receiving and transfer operations append movements and update balances within a transaction.
- Inventory reorder thresholds are stored in the Inventory-owned `inventory_reorder_thresholds` table; the Catalogue `products` table remains unchanged. Showcase replenishment is a separate recommendation based on Showcase quantity and available Godown stock.
- A sale confirmation validates current product and Showcase quantity, saves immutable line snapshots, deducts only Showcase, writes movements/audit records, and commits atomically. Drafts do not reserve stock.
- Posting a purchase confirms the supplier order but does not itself receive physical stock. Physical receipt writes Godown balances, batches, and movements separately. Cash purchase posting records and allocates supplier payment in the same transaction; credit purchases remain payable. Only unposted drafts can be cancelled; posted bill adjustments/returns are not implemented.
- Sales allocation and Product Information lot guidance share `MUNSHI_STOCK_ALLOCATION_POLICY` (`fefo` by default; `fifo` and `lifo` are supported). Expired lots are excluded from sale allocation and the recommended Showcase lot.
- Business tables carry `shop_id`; constraints and application queries keep records scoped to a shop.

## Migration history and compatibility

Alembic is the single migration history under `api/migrations/versions`:

| Revision | Purpose |
| --- | --- |
| `0001`–`0004` | Prototype PostgreSQL schema changes. |
| `0005_target_ddl_schema` | Replaces prior public business tables with the approved UUID/shop-scoped target schema. This migration is intentionally destructive, as explicitly authorized for this fresh foundation; it has no automatic downgrade. |
| `0006_developer_b_query_indexes` | Adds indexes for stock allocation and common billing, payment, and credit lookups. |
| `0007_inventory_thresholds` | Adds shop-scoped Inventory reorder thresholds without changing Catalogue-owned products. |

`0005` reads the SQL from `target_schema_v2.sql`; keep the baseline and migration DDL aligned. The current schema stores only the shop name in `shops`; the API returns defaults for phone, address, language and units, but does not persist them.

Apply with `alembic upgrade head` from `api/`. Do not use `create_all()` as a PostgreSQL migration mechanism. The SQLite test fixture creates only the prototype ORM schema in a temporary database and does not exercise PostgreSQL DDL compatibility.

## Runtime selection

- Docker Compose uses PostgreSQL with the pgvector-enabled image required by the schema extension.
- Set `DATABASE_URL` for non-Compose PostgreSQL deployments, or provide `DB_HOST`, `DB_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD`.
- SQLite models/routes are retained only for the existing prototype tests; PostgreSQL selects the shop-scoped UUID API router.
- Never store credentials in tracked files. `.env` is local configuration; `.env.example` documents names only.
