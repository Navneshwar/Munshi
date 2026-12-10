# Munshi frontend handoff

The React app already contains the mobile-first Munshi screens and styling. Integrate those screens with the PostgreSQL API while preserving the existing look, voice-first flow and responsive navigation. The API now uses UUID business IDs, so replace numeric ID assumptions throughout the TypeScript types and form state. The canonical route and transaction contract is [api-contract.md](api-contract.md).

## Shared client rules

- Use the `/api` proxy and keep fetch calls/types in `web/src/api.ts`.
- Treat product, customer, supplier, request, bill, movement and proposal IDs as opaque strings. Never call `Number()` on a record ID.
- Render absent prices or quantities as unknown/blank; do not show them as zero. Monetary and stock values are computed by the backend.
- Prefer API error `detail` (especially `409` stock conflicts). After successful writes, refresh affected views from the server.
- PostgreSQL timestamps include timezone information; the existing `parseApiDate()` helper accepts both timestamp forms.
- API authentication is not enabled yet; the backend uses the configured single shop. Do not imply a logged-in user or shop switcher.

## Board screens and integration

| Screen | Initial data | Actions and refreshes |
| --- | --- | --- |
| Home | `GET /briefing` | Display today's/yesterday's sales, 7-day series, low stock, reorder groups, requests, callbacks and recent activity. Refresh after billing, receipt, transfer or request changes. |
| Talk overlay and dedicated Talk | `POST /interpret` | Send typed or recognized text and alternatives. Show candidates for disambiguation; submit the original text with selected `item_id`. Render proposal types and require explicit confirm/cancel. Both surfaces use this same endpoint. |
| Stock | `GET /inventory`, `/inventory/attention`, `/inventory/movements`, `/suppliers` | Create/edit product, receive stock, prepare transfer proposal and confirm/cancel. Refresh balances, attention, movements and callback/request views after confirmation/receipt. |
| Billing | `GET /items`, `/customers`, `/bills` | Save draft, review snapshots, complete explicitly, then refresh history, product balances and briefing. Drafts do not reserve stock. |
| Requests | `GET /requests?status=&q=` | Create request, mark arrived/called, undo a newly saved request, read status history. Refresh requests and briefing after each write. |
| People | `GET /customers`, `/suppliers` | Create/edit profiles and inspect request/product summaries. Delete endpoints soft-disable a contact; remove it from the active UI list and explain that historical records remain. |
| Settings | `GET/PATCH /settings` | Save the shop name. The current schema does not persist phone/address/language/unit defaults. `POST /settings/sample-store` loads fictional data only in an empty shop; display actual status/counts. |

## UUID payloads and response adapters

The screen adapters keep familiar fields while their IDs are UUID strings:

- Product rows use `id`, `name`, `size`, `label`, `unit`, `price_inr`, `reorder_level`, `supplier_id`, `supplier`, `aliases`, `showcase`, `godown`, `total`, and `low`. `reorder_level` is an API adapter value backed by Inventory's `inventory_reorder_thresholds` table, not a Catalogue product column.
- Request statuses are presented as `waiting`, `arrived`, `called`, or `undone`. The DDL uses `open`, `available`, `fulfilled`, and `cancelled`; the API maps between them.
- Bill status is `draft` or `completed`. Each line contains a frozen `label`, `qty`, `unit_price_inr`, and `amount_inr`; the backend keeps its bill/product snapshots.
- Settings return `shop_name`, nullable `phone`/`address`, `language`, and `units`.
- Soft disable returns `{disabled:true, kind, id}`.

The `GET /inventory` response includes current selling price and linked active supplier data. The legacy item create/update routes accept screen fields (`size`, `unit`, `price_inr`, `supplier_id`, aliases). `size` such as `3/4 inch` is parsed into the existing numeric size/unit columns; do not convert a UUID to a number to display a short ID.

## Confirmation flow

Proposal IDs are UUID strings. Show Confirm only when `confirmation_required` or `proposal` is present. Proposal types currently include stock `move`, `shortage`, confirmed `bill`, `add_item` and `add_contact`.

```json
POST /api/confirm
{"proposal_id":"<uuid>","idempotency_key":"<stable-uuid-for-this-attempt>"}
```

Create one idempotency key for each user confirmation and reuse it unchanged on request retry. Use `POST /api/cancel` with the proposal ID to reject it. Transfer proposals recheck source stock on confirmation. Bill confirmation consumes Showcase only and can return `409` if Showcase stock changed. Do not render every proposal as a transfer; use a type-aware preview.

## Billing payload example

```json
POST /api/bills
{
  "idempotency_key":"<unique-key>",
  "customer_id":"<customer-uuid-or-null>",
  "lines":[{"item_id":"<product-uuid>","qty":2}]
}
```

Use the price returned from the backend; unknown price blocks billing. Completing a draft is a separate explicit action: `POST /api/bills/{bill_id}/complete`. On an insufficient-stock conflict, preserve the draft and refresh stock. Repeated completion does not deduct twice.

## Requests, contacts and sample store

For a request linked to an existing product, send `customer_id`, `item_id`, and `count`; the backend derives the display text from that product. For an unresolved request, send `item_text` instead. When stock moves from total zero to positive, waiting requests for that product become `arrived` and the receipt response includes callback records.

Customer/supplier deletes are soft disables to preserve history. The app should explain the contact is inactive, not claim that associated records were deleted. Sample Store loading returns `status` (`loaded` or `already_loaded`) and actual counts. A populated shop receives `409`; show that result and keep its data unchanged.

## Import/export

The backend also supports raw CSV/XLSX preview and commit for products, customers and suppliers, and CSV/XLSX export. Import preview accepts file bytes at `/api/data/imports/{module}/preview?file_name=...`; commit only after a ready/valid preview. These endpoints can be surfaced from Settings when the data-management UI is ready.
