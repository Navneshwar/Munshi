# Munshi frontend handoff

This is the integration guide for building the UI against the backend on final/backend. The complete route inventory and business rules are in [api-contract.md](api-contract.md); this document maps those APIs to the desktop/mobile board and calls out frontend-specific integration work.

## Integration basics

- All endpoints are under /api. The existing web client sends JSON through its request<T>() helper and the dev/prod proxy.
- There is no authentication flow in this prototype.
- Keep API calls and shared response types in web/src/api.ts; the current types describe the older screens and need extending for the new endpoints and fields.
- The backend stores UTC timestamps as naive ISO strings. Use the existing parseApiDate() helper, which treats strings without a timezone suffix as UTC.
- Render null prices and request values as “unknown”; do not display them as zero.
- For a 409, display the response detail when present. An insufficient-showcase-stock error tells the owner to move stock from godown. The current shared request helper replaces most 409 details with a generic message.
- After a successful write, refresh the affected view from the backend. Do not calculate and persist stock totals or bill totals in the browser.

## Screens and backend calls

| Board screen | Load data | User operations |
| --- | --- | --- |
| Home | GET /briefing | Review sales, stock attention, requests, callbacks, activity and supplier order drafts. |
| Talk | POST /interpret | Send typed text or recognized transcript; confirm or cancel proposals; select an item candidate by resubmitting with item_id. |
| Stock | GET /inventory?q=..., GET /inventory/attention, GET /inventory/movements | Create/update product, receive stock, or prepare and confirm a showcase/godown transfer. |
| Billing | GET /items?q=..., GET /customers?q=..., GET /bills | Save draft, inspect it, complete it, and reload bill history/inventory. |
| Requests | GET /requests?status=... | Create request, change supported status, mark called, undo a recent request, inspect history. |
| People | GET /customers?q=..., GET /suppliers?q=... | Create, update or delete a customer/supplier; open contact details and request/product history. |
| Settings | GET /settings | PATCH /settings; load the sample store and display returned status and counts. |

The current frontend source has Today, Talk, Stock, Requests, Business and Settings screens. The provided layout board has a dedicated Billing screen and separate People views; these are frontend additions. Existing Today/Business screens can reuse the corresponding briefing and people endpoints.

## Home / Today

Call GET /briefing. Existing fields remain available: reply_ta, reply_en, low_stock, turned_away, turned_away_value_inr, turned_away_unknown_count, callbacks, and reorder.

New dashboard fields:

    {
      "sales_today_inr": 8450,
      "sales_yesterday_inr": 7545,
      "sales_change_percent": 12,
      "sales_last_7_days": [{"date":"2026-11-30","sales_inr":8450}],
      "recent_bills": [{"id":41,"total_inr":680,"customer":"Murugan","completed_at":"2026-11-30T10:00:00"}],
      "recent_activity": [{
        "type":"bill", "bill_id":41, "description":"Billed 2 × PVC Pipe",
        "total_inr":680, "created_at":"2026-11-30T10:00:00"
      }]
    }

sales_change_percent is null when yesterday had no completed sales. The chart series uses India local calendar dates. recent_activity may contain bill and stock-movement entries, with type values such as bill, receive, move, shortage, or sale.

Use the existing GET /orders/{supplier_id}/draft to prepare the WhatsApp draft. Opening the returned wa_link is the only send step; the backend does not send messages.

## Talk / confirmation flow

Both the persistent Talk control and dedicated Talk page must call the same POST /interpret endpoint:

    {"text":"Sold 2 CPVC pipe 3/4 inch","item_id":null,"alternatives":[]}

The response uses structured fields such as intent, reply_ta, and reply_en; it can also contain candidates, an item, balances, a saved request ID, a bill preview, or a proposal. Keep the existing typed-input fallback when browser speech recognition is unavailable.

Proposal response shapes are discriminated by proposal.type:

| Type | Important fields | Confirmation effect |
| --- | --- | --- |
| move | id, item_id, item_label, qty, unit, from, to | Moves stock between locations and records a movement. |
| bill | id, bill_id, item_id, item_label, qty, unit, amount_inr | Completes the bill and deducts showcase stock only. |
| add_item | id, item_label | Adds the product with unknown price and zero stock. |
| add_contact | id, kind, name | Creates a customer or supplier. |

Only show Confirm when the response includes a proposal. Call:

    POST /api/confirm
    {"proposal_id":123,"idempotency_key":"stable-key-for-this-confirm-attempt"}

Generate one key per proposal confirmation and reuse that same key if retrying the request. A successful confirmation response contains ok: true and the operation result. To cancel, call POST /api/cancel with {"proposal_id":123}. A cancelled/expired proposal returns 409.

Do not assume every proposal is a move or render from → to for all action types. The current Talk component’s proposal type/card is move-only and needs a type-aware rendering branch.

For ambiguous product matching, render each candidates[] choice and call /interpret with the original text and selected item_id. Pass speech alternatives when available. The deterministic path works without an LLM key.

Talk currently supports stock checks, shortage/refused-demand recording, stock-move proposals, briefing/order drafts, product creation, contact creation, and confirmed single-item bills. Contact reads/updates and multi-line bills use the structured APIs.

## Stock and products

GET /inventory returns products with id, name, size, label, unit, brand, price_inr, reorder_level, supplier_id, supplier, aliases, showcase, godown, total, and low. Search uses ?q=.

GET /inventory/attention returns only rows that need action, with:

- showcase_restock, showcase_restock_qty: move available quantity from godown to showcase.
- supplier_reorder, supplier_reorder_qty: supplier order based on total stock and the existing reorder_level.
- recommended_action: bring_from_godown, reorder_from_supplier, both, or none.

Never derive total stock from showcase alone: total = showcase + godown. A low showcase recommendation and supplier reorder are distinct and may both apply.

Product forms:

- POST /items: name required; optionally send size, unit, brand, price_inr, reorder_level, supplier_id, aliases, showcase, and godown.
- GET /items/{item_id}: product detail.
- PATCH /items/{item_id}: send only changed fields. Send aliases: [] to clear aliases.
- GET /inventory/movements?item_id=12&limit=100: newest movements first.

Receive stock with POST /receive:

    {"item_id":12,"qty":4,"location":"godown"}

The response includes current balances and any callbacks activated when a previously empty product receives stock.

Prepare a transfer with POST /inventory/transfers:

    {"item_id":12,"qty":2,"from":"godown","to":"showcase"}

This only returns a proposal. Require owner confirmation and then call /confirm; the backend rechecks available source stock at that point.

## Billing

Use the item endpoint for product selection and customer list for the optional customer. Save a bill draft:

    POST /api/bills
    {
      "idempotency_key":"draft-uuid",
      "customer_id":3,
      "lines":[{"item_id":12,"qty":2},{"item_id":18,"qty":1}]
    }

The response includes id, status: draft, total_inr, customer fields, and line snapshots with item_name, item_size, unit, qty, unit_price_inr, and amount_inr. Prices and labels are frozen when the draft is created.

Use GET /bills/{bill_id} to reload a draft or GET /bills for completed history. Complete only on the owner’s explicit Complete Bill action:

    POST /api/bills/41/complete

Completion returns the completed bill. On 409, preserve the draft, show the actionable backend message, and refresh inventory; the server has not deducted stock. Successful completion deducts showcase only, records a sale movement, and is safe to retry.

## Requests

List all active requests with GET /requests; filter by status (waiting, arrived, called, undone) or search with q. Without a status filter, undone requests are omitted.

Create:

    POST /api/requests
    {"customer_id":1,"item_id":12,"item_text":"PVC Pipe 3/4 inch","count":2}

Use PATCH /requests/{id}/status for supported transitions waiting → arrived/called and arrived → called. Use POST /requests/{id}/called as the existing shortcut. Undo is only available through POST /requests/{id}/undo and retains the short undo window. GET /requests/{id} includes history[] with from_status, to_status, and created_at.

After receive, status, call or undo actions, refresh the list and relevant briefing/people view.

## People

- GET /customers?q=... returns matching customer profiles. Profiles include id, name, phone, and requests[].
- POST /customers: {"name":"Murugan","phone":"919800000001"}.
- GET/PATCH/DELETE /customers/{id}: detail/update/delete; PATCH includes only changed fields. Delete unlinks the customer from requests and bills while retaining those records.
- GET /suppliers?q=... returns supplier profiles with linked items[].
- POST /suppliers: {"name":"Ravi","whatsapp":"919000000001"}.
- GET/PATCH/DELETE /suppliers/{id}: detail/update/delete. Delete unlinks products from the supplier while retaining products and stock.

Delete returns `deleted`, the contact kind and id, and the counts of detached records. Deleting an unknown contact returns 404. Duplicate names return 409.

## Settings and sample data

GET /settings returns shop_name, phone, address, language, and units. Update only edited fields with PATCH /settings.

Call POST /sample-data from the Load Sample Store action. The result has status (loaded, already_loaded, or failed), loaded, and actual counts for items, aliases, customers, suppliers and requests. Display the returned result; do not assume that every click loads records. Any existing shop data is protected.

## Error handling and integration checks

- 422: invalid fields/quantities/locations; show validation feedback.
- 404: referenced item, request, contact, bill or proposal does not exist.
- 409: duplicate name/key, unsupported transition, stale proposal, or insufficient showcase stock. Prefer the backend detail message and refresh affected state.
- After bill completion refresh /bills, /inventory or /items, and /briefing.
- After receiving or transferring stock refresh inventory, attention, movements, requests/callbacks, and briefing as needed.
- Load sample data only through the Settings action; repeated calls return already_loaded and current counts.

The backend regression suite passed with 239 tests when this handoff was prepared. The frontend owner should add UI tests for proposal types, billing draft/completion, validation conflicts, sample-load states and refresh behavior while integrating.
