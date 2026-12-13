# API reference

All HTTP routes are mounted below `/api` and reached through the web Nginx proxy. The authoritative request/response rules, validation behavior, business invariants and feature limits are in the [PostgreSQL API contract](../implementation/api-contract.md).

## Route groups

| Area | Routes |
| --- | --- |
| Health and shop | `GET /health`, `GET/PATCH /settings` (`shop_name`, `phone`, `address`, `gstin`, `owner_whatsapp`, `default_reorder_level` for items with no level of their own, `confirm_quantity_above` for the large-quantity check in voice read-backs; a blank text field clears it), `POST /sample-data`, `POST /settings/sample-store` |
| Talk | `POST /interpret`, `POST /confirm`, `POST /cancel`, `POST /stt`, `POST /tts` (Sarvam speech, `{text, language, pace?}` -> audio/mpeg, pace 0.5-2.0; 501 without `SARVAM_API_KEY`) |
| Catalogue | `GET /products`, `GET/POST /items`, `GET/PATCH /items/{id}`, `POST /products`, `PATCH /products/{id}`, `/catalogue/categories`, `/catalogue/products`, product resolve and price history routes |
| Customers and suppliers | `GET/POST /customers`, `GET/PATCH/DELETE /customers/{id}` (`phone_consent: true/false` sets or clears `phone_consent_at`), corresponding `/suppliers` routes, supplier product mappings and quote history |
| Requests | `GET/POST /requests`, `GET /requests/{id}`, `PATCH /requests/{id}/status`, `POST /requests/{id}/called`, `POST /requests/{id}/undo` |
| Inventory | `GET /inventory`, `GET /inventory/attention`, `GET /inventory/movements`, `POST /inventory/transfers`, `POST /inventory/receive`, compatibility `POST /receive` |
| Sales | `GET/POST /bills`, `GET /bills/{id}`, `POST /bills/{id}/complete`, `POST /bills/{id}/cancel` |
| Payments and credit | `GET/POST /payments`, `POST /payments/{id}/allocations`, customer/supplier outstanding and bill history routes, `GET /credit/customers/{id}`, `PUT /credit/customers/{id}/policy` |
| Purchasing | `GET/POST /purchases`, `GET /purchases/{id}`, `POST /purchases/{id}/post` |
| Briefing and orders | `GET /briefing`, `GET /insights`, `GET /orders/{supplier_id}/draft` |
| Sales analytics | `GET /sales-insights?days=7` (posted bill totals, daily sales and best-selling products; `days` 1–365) |
| Monthly shop report | `GET /monthly-report?year=2026&month=12` (calendar-month sales, requests, receipts and recorded shortages) |
| Reminders | `GET/POST /reminders`, `PATCH /reminders/{id}`, `POST /reminders/{id}/snooze`, `/complete`, `/cancel`, `GET /reminders/{id}/history` |
| Audit logs | `GET /logs?q=&event_type=&limit=&offset=` |
| Imports and exports | `POST /data/imports/{products\|customers\|suppliers}/preview`, `POST /data/imports/{job_id}/commit`, `GET /data/exports/{module}?format=csv\|xlsx`; `module=all` with `format=xlsx` is the full backup, one sheet per export |

## Runtime and identifier notes

- PostgreSQL is the application runtime. Business record identifiers are UUID strings, not prototype integer IDs.
- The selected shop is configured with `MUNSHI_SHOP_ID` (default UUID `00000000-0000-4000-8000-000000000001`). Authentication/RBAC is not yet enabled.
- The legacy screen adapters (`/items`, `/receive`, legacy body field aliases) preserve familiar response field names while using UUID identifiers.
- The SQLite ORM routes are retained for the existing prototype unit tests; they are not the PostgreSQL contract.
- Error statuses: `422` invalid input, `404` unknown shop-scoped record, `409` state/uniqueness/stock conflict.

For board screen mapping, required refreshes and frontend integration notes, see [frontend handoff](../implementation/frontend-handoff.md).


## Authentication (Supabase Auth, off unless `AUTH_ENABLED=true`)

Every `/api` route except `GET /api/health` (minimal body without a session) and `GET /api/auth/config` needs
`Authorization: Bearer <Supabase access token>`. No token or a bad one returns 401; a signed-in person who is not
in any shop returns 403. Every new person gets their own empty shop and is its owner (`AUTH_OWNER_EMAIL`, when set,
limits who may open a shop); staff are invited by the owner and join that owner's shop. Nobody sees another shop's data.
`POST /api/sample-data` fills only the caller's own empty shop with demo data.

| Route | Who | Purpose |
|---|---|---|
| `GET /api/auth/config` | public | `enabled`, `supabase_url`, `supabase_anon_key` for the web login |
| `GET /api/auth/me` | member | email, role (`owner` or `staff`) |
| `GET /api/team` | owner | members and status |
| `POST /api/team/invite` `{email}` | owner | invite staff; they join at first sign-in with that email |
| `DELETE /api/team/{user_id}` | owner | disable a staff member (the owner cannot be removed) |

Owner only (staff get 403): shop settings, sample data, CSV/XLSX import and export, deleting customers or suppliers,
editing items or products, selling-price changes, credit policy (also by voice confirm), reorder thresholds, team routes.
