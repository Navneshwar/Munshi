# Daily briefing and WhatsApp orders

## 1. Daily briefing

`GET /api/briefing` calls `briefing.get_briefing()`.

The briefing includes:

- Items at or below reorder level.
- Waiting turned-away requests.
- Known catalogue value of those requests.
- Count of requests whose item price is unknown.
- Requests whose item has arrived and are ready for callback.
- Supplier-grouped reorder lines.
- Tanglish and English summary text.

## 2. Reorder calculation

For each item:

- `total = showcase + godown`
- Item is considered low stock when `total <= reorder_level`.
- Suggested order quantity is `max(0, 2 * reorder_level - total)`.
- Items without a supplier are not included in supplier order groups.

## 3. WhatsApp draft

The frontend asks for a draft with `GET /api/orders/{supplier_id}/draft`. The backend builds a plain-text order and a `https://wa.me/` click-to-chat URL containing URL-encoded text.

The browser opens WhatsApp with the draft. The owner reviews and sends it. The application does not use the WhatsApp Business API and does not send messages automatically.

## 4. Business insights

`GET /api/insights` returns a seven-day summary by default:

- Turned-away request count and known value.
- Called-back request count and known value.
- Most-asked items.
- Distinct items with shortage movements.
- Number of stock-receipt movements.

The UI explicitly states that these values are counted from requests and stock records and that Munshi does not record sales or bills.

## 5. Source mapping

- Calculations and order draft: `api/app/briefing.py`
- Reply text: `api/app/replies.py`
- Routes: `api/app/main.py`
- UI: `web/src/screens/Today.tsx`, `web/src/screens/Business.tsx`
- Client methods: `web/src/api.ts`
