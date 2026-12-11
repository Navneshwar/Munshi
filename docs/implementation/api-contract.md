# Munshi PostgreSQL API contract

This contract describes the PostgreSQL runtime selected by `DATABASE_URL` or the `DB_HOST` settings in Docker Compose. All routes are mounted below `/api`. Business IDs are UUIDs; JSON serializes them as strings. Supabase JWT authentication and owner/staff membership checks are opt-in with `AUTH_ENABLED=true`; when disabled, the runtime uses the configured default shop for local/demo compatibility.

## Common behavior

- JSON uses UTF-8. Most writes return the updated record; create routes return `201`.
- Invalid payloads return `422`, missing shop-scoped records return `404`, and duplicate/stale state or insufficient stock returns `409` with a `detail` message.
- Every query is filtered by the configured shop ID. The default is `00000000-0000-4000-8000-000000000001`; override with `MUNSHI_SHOP_ID` after the shop exists.
- With `AUTH_ENABLED=true`, send `Authorization: Bearer <Supabase access token>`. Sensitive payment, purchase-posting, cancellation, receipt, and credit-policy writes require the owner role. The API also requires the explicit `owner_approved` confirmation field/query on those actions.
- Stock changing Talk actions return a proposal and do not mutate inventory until `/confirm`. Structured transfer preview also returns a proposal. Bill drafts do not reserve stock; completion rechecks stock.
- Main records and audit events are committed together for transactional operations. Retryable operations require/reuse their idempotency key.

## Routes

`POST /ask` accepts `{text, session_id?}` for business conversation and owner-approved operation proposals.
It returns the usual reply fields plus `session_id` and successful tool `sources`.
The session is scoped to the authenticated actor and active shop; unknown or
other-owner sessions return 404. Groq/provider failure returns a truthful
`unavailable` reply; deterministic Operations remain available. Read tools cannot mutate records.
Mutation tools return a read-back and a proposal (`product_change` or `voice_operations`),
not an executed change. Confirm/cancel using the existing `/confirm` and `/cancel`
endpoints, or an explicit English/Tamil/Tanglish decision in the same Ask conversation.
Batches contain up to ten operations and return individual completed/failed/skipped outcomes;
retries return saved outcomes. Dependent steps are skipped if a prerequisite failed.
Voice-recorded demand and forget requests now also require owner confirmation.
See `docs/features/voice-completion-status.md` for coverage and remaining work.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Database health and configured shop ID. |
| POST | `/interpret` | Shared text/voice conversation entry point; returns reply, clarification, candidates or confirmation proposal. |
| POST | `/confirm` | Confirm a pending proposal with `{proposal_id, idempotency_key}`. |
| POST | `/cancel` | Cancel a pending proposal with `{proposal_id}`. |
| GET | `/products?q=` | Active product catalogue records. |
| GET/POST | `/items` | Legacy screen adapter for product list/create; uses UUID IDs and returns legacy field names. |
| GET/PATCH | `/items/{item_id}` | Read/update product through the screen adapter. |
| POST | `/products` | Create a structured catalogue product. |
| PATCH | `/products/{product_id}` | Update product fields and optional aliases. |
| GET/POST | `/catalogue/categories` | List/create categories. |
| GET/POST | `/catalogue/products` | Search/create catalogue products. |
| GET/PATCH | `/catalogue/products/{product_id}` | Read/update catalogue product. |
| GET | `/catalogue/products/resolve?q=` | Exact/alias product resolution. |
| GET | `/catalogue/products/{product_id}/price-history` | Append-only selling price history. |
| POST | `/catalogue/products/{product_id}/price` | Change price and append price history. |
| GET/POST | `/suppliers/{supplier_id}/products` | List/create supplier-product mappings. |
| GET/POST | `/suppliers/product-mappings/{mapping_id}/quotes` | List/add supplier quote history. |
| GET/POST | `/customers` | Search/list or create customers. |
| GET/PATCH/DELETE | `/customers/{contact_id}` | Read/update/deactivate customer. |
| GET/POST | `/suppliers` | Search/list or create suppliers. |
| GET/PATCH/DELETE | `/suppliers/{contact_id}` | Read/update/deactivate supplier. |
| GET/POST | `/requests` | Search/filter or record customer demand. |
| GET | `/requests/{request_id}` | Request details and available history fields. |
| PATCH | `/requests/{request_id}/status` | Change request status. Compatibility values `called` and `arrived` map to DDL values. |
| POST | `/requests/{request_id}/called` | Mark a request fulfilled/called. |
| POST | `/requests/{request_id}/undo` | Cancel/undo a recent request where eligible. |
| GET | `/inventory` | Product balances for Showcase and Godown; optional `q`. |
| GET | `/inventory/attention` | Showcase restock and supplier replenishment needs. |
| GET | `/inventory/movements?product_id=&limit=` | Stock movement history. |
| POST | `/inventory/transfers` | Prepare a transfer proposal; does not change stock. |
| POST | `/inventory/receive` | Receive quantity into a named location and report newly available requests. |
| POST | `/receive` | Legacy receive adapter accepting `item_id`, `qty`, and `location`. |
| GET/POST | `/bills` | List or create a sale bill draft with frozen line snapshots. |
| GET | `/bills/{bill_id}` | Bill header and saved line snapshots. |
| POST | `/bills/{bill_id}/complete` | Confirm a bill; atomically deducts Showcase only and writes movement/audit records. |
| POST | `/bills/{bill_id}/cancel` | Cancel an unposted draft without changing stock. |
| GET/POST | `/purchases` | List/create supplier purchase bill drafts. |
| GET | `/purchases/{bill_id}` | Purchase bill and lines. |
| POST | `/purchases/{bill_id}/post` | Confirm a purchase order; cash terms settle the supplier bill atomically, while physical receipts remain separate. |
| POST | `/purchases/{bill_id}/cancel` | Cancel an unposted draft only; posted bills remain immutable. |
| GET/POST | `/payments` | List or record an owner-approved customer receipt or supplier payment. Writes require an `Idempotency-Key` header. |
| POST | `/payments/{payment_id}/allocations` | Allocate an owner-approved payment to posted bills for the same counterparty. Writes require an `Idempotency-Key` header. |
| GET | `/payments/customers/{customer_id}/outstanding` | Return posted sales bills, paid totals and outstanding balance. |
| GET | `/payments/suppliers/{supplier_id}/outstanding` | Return posted purchase bills, paid totals and outstanding payable. |
| GET | `/payments/bills/{bill_id}` | Read customer payment allocations for a posted sales bill. |
| GET | `/payments/purchase-bills/{bill_id}` | Read supplier payment allocations for a purchase bill. |
| GET | `/credit/customers/{customer_id}` | Read the active policy and customer outstanding balance. |
| PUT | `/credit/customers/{customer_id}/policy` | Change a customer credit policy after owner approval; requires an `Idempotency-Key` header. |
| GET/PATCH | `/settings` | Read/update the shop name. Other profile preferences are not persisted by the current schema. |
| POST | `/sample-data` or `/settings/sample-store` | Load fictional demo records only into an empty shop; repeated loads report existing state. |
| GET | `/briefing` | Sales summary, recent bills/activity, inventory attention, requests and reorder groups. |
| GET | `/insights?days=7` | Request, callback, shortage and receipt summary for a period. |
| GET/POST | `/reminders` | List reminders by status or create a dated owner follow-up. |
| PATCH | `/reminders/{reminder_id}` | Edit an active reminder's reason or due date. |
| POST | `/reminders/{reminder_id}/snooze` | Snooze an active reminder until a specified time. |
| POST | `/reminders/{reminder_id}/complete` | Complete an active reminder. |
| POST | `/reminders/{reminder_id}/cancel` | Cancel an active reminder. |
| GET | `/reminders/{reminder_id}/history` | Read the reminder's lifecycle history. |
| GET | `/logs?q=&event_type=&limit=&offset=` | Search the current shop's append-only business audit history. |
| GET | `/orders/{supplier_id}/draft` | Prepare an unsent supplier WhatsApp order draft. |
| POST | `/data/imports/{module}/preview?file_name=` | Preview CSV/XLSX for `products`, `customers` or `suppliers`; stores a validated import job. |
| POST | `/data/imports/{job_id}/commit` | Commit a ready import job transactionally. |
| GET | `/data/exports/{module}?format=csv\|xlsx` | Export shop-scoped products, customers or suppliers. |
| POST | `/stt` | Optional speech-to-text provider route registered by the application. |

### Core payloads

Product creation (`POST /products` or `/catalogue/products`) accepts `name`, `base_unit`, and optional `brand`, `manufacturer_name`, `variant`, `product_code`, `category_id`, `size_value`, `size_unit`, `reorder_level`, `description`, `current_selling_price`, `tax_rate` (percentage from 0 to 100; nullable when unknown), and `aliases`. `reorder_level` is stored in the Inventory-owned threshold table. Prices and quantities are decimal values. IDs in all requests are UUID strings.

Customer/supplier creation accepts `name` plus optional `phone`, `email`, `address`, `notes`; suppliers also accept `contact_person`, `payment_terms`, `credit_period_days`, and `credit_limit`.

Request creation accepts `requested_product_text`, optional `customer_id`, `resolved_product_id`, `quantity`, `unit` and `notes`. Legacy aliases `item_text`, `item_id`, and `count` are accepted by the screen adapter.

Inventory transfer accepts `{product_id, quantity, source, destination}` where source/destination are `showcase` or `godown`; legacy aliases `item_id`, `qty`, `from`, and `to` are accepted. The response contains `confirmation_required` and a proposal ID. Confirm through `/confirm` with a newly generated key, reused unchanged on retry.

Sale draft accepts `{idempotency_key, customer_id?, lines:[{product_id, quantity}]}`; legacy aliases `item_id` and `qty` are accepted for lines. Current prices, product/customer names, GST percentage (`tax_rate_snapshot`) and calculated line tax amount are snapshotted at draft time. The percentage is retained even if the catalogue rate changes later. `POST /bills/{id}/complete` rechecks active product and Showcase balance. It never consumes Godown stock. Cancel an abandoned draft with `POST /bills/{id}/cancel`; drafts are not included in completed bill history.

Purchase draft accepts `{supplier_id, bill_number?, bill_date, due_date?, payment_terms_snapshot?, lines:[{product_id, quantity, unit, unit_cost, description?, discount?, tax?, tax_percent?}]}`. `payment_terms_snapshot` is `cash` or `credit`. Posting confirms the supplier order; it does not count physical stock as received. Physical receipt is recorded separately through `/inventory/receive`, which writes Godown balances, batches and movements. Cash posting requires `payment_method` in the query and atomically records and allocates full payment to the purchase bill. Credit posting creates no payment. Drafts can be cancelled; posted purchase cancellation/adjustments are not supported because receipts and payment allocations may already exist.

`GET /inventory` rows include `id`, `name`, `size`, `label`, `unit`, `price_inr`, `reorder_level`, `showcase`, `godown`, `total`, and product/supplier metadata. `GET /inventory/attention` distinguishes moving stock from Godown to Showcase from supplier reorder; either or both may apply.

## Confirmation, transaction and retry rules

- LLM/rule parsing only proposes intent. Backend validation and confirmation own every write.
- `/confirm` locks the pending proposal, rechecks relevant stock, records its decision and idempotency result, and commits the operation in one DB transaction.
- Sales deduct from the Showcase location only. Insufficient Showcase quantity returns `409`; no partial deduction is committed.
- Structured purchase posting confirms the order but does not receive physical stock. A voice receive-stock confirmation combines posting with one linked Godown receipt in the same transaction. Repeating either successful operation does not duplicate its payment or receipt.
- Sample Store returns actual status/counts and refuses to seed a shop with business data; it does not overwrite real shop records.
- Import preview does not create business entities. Only a valid preview can be committed; duplicate conflicts abort the commit transaction.

## Stock allocation

Completed sales use `MUNSHI_STOCK_ALLOCATION_POLICY`, which accepts `fefo`, `fifo`, or `lifo` and
defaults to `fefo`. Product Information uses the same setting when recommending a Showcase lot.
Expired lots are excluded from both sale allocation and the recommendation.

## Deliberate scope limits

### Receipt correction and conservative reversals

- `POST /inventory/receipts/{receipt_id}/correct`: `{quantity, reason, owner_approved}` plus `Idempotency-Key`. Quantity is the intended total, not an increment; zero fully reverses an untouched receipt. Existing sales remain allocated; a correction cannot remove consumed stock. Transferred/otherwise adjusted batches are rejected. Linked purchase received quantities are reconciled, while supplier invoices and payments remain unchanged. Original receipt evidence is retained alongside compensating movements.
- `POST /bills/{bill_id}/void`: `{reason, owner_approved}` plus `Idempotency-Key`. Currently restricted to unpaid posted credit bills without payment allocations. Restores exact original lots and excludes the reversed bill from outstanding balances and completed sales. Paid/cash bills require a refund workflow and are rejected without changes.
- `POST /payments/{payment_id}/reverse`: `{reason, owner_approved}` plus `Idempotency-Key`. Currently reverses an entire posted, unallocated payment. Original amount and audit history remain; reversed payments cannot be allocated. Allocated payments and partial reversals remain unsupported.
- Voice adapters: `receipt_correct`, `bill_void`, `payment_reverse`, with existing proposal/owner approval and retry safeguards. Receipt proposals snapshot current batch quantities for stale-change detection; ambiguous corrections still ask for an exact receipt. `receipts` is a read-only discovery tool.

These are conservative operations, not a complete refunds implementation. Partial/allocated payment reversal, paid refunds and transferred-lot correction still require implementation and end-to-end acceptance.

Authentication and role enforcement are opt-in through `AUTH_ENABLED`; the unauthenticated default-shop mode is for local/demo use. Automatic credit-ledger posting, purchase returns/adjustments and multi-shop identity resolution are not implemented. Payment and credit changes use explicit approval and do not occur automatically when a sale is completed.
