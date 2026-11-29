# API reference

All routes are mounted under `/api`. The frontend reaches them through the Nginx proxy.

## Health and setup

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | API health and optional provider-key/model status |
| POST | `/api/sample-data` | Load fictional sample shop if the database is empty |

## Conversation and operations

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/interpret` | Interpret text, optional selected item ID and transcript alternatives |
| POST | `/api/confirm` | Confirm a proposal with an idempotency key |
| POST | `/api/cancel` | Cancel a pending proposal |
| POST | `/api/stt` | Optional Whisper transcription endpoint; requires `OPENAI_API_KEY` |

`/api/interpret` request fields:

```json
{
  "text": "Godown-la irundhu anju box anchor bolt 10 mm showcase-ku eduthutu vaa",
  "item_id": null,
  "alternatives": []
}
```

`text` is limited to 500 characters. Each alternative is limited to 500 characters and the list is limited to five.

`/api/confirm` request:

```json
{
  "proposal_id": 123,
  "idempotency_key": "unique-client-generated-key"
}
```

## Requests

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/requests` | List requests; optional `status` query parameter |
| POST | `/api/requests/{request_id}/undo` | Undo a recent waiting request within the permitted window |
| POST | `/api/requests/{request_id}/called` | Mark a waiting/arrived request called |

## Catalogue and stock

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/items?q=...` | Search catalogue and return stock balances |
| POST | `/api/receive` | Receive positive quantity for an item at `showcase` or `godown` |

`/api/receive` request:

```json
{
  "item_id": 12,
  "qty": 4,
  "location": "godown"
}
```

## Briefing, orders and business directory

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/briefing` | Low stock, waiting requests, callbacks and supplier reorder groups |
| GET | `/api/orders/{supplier_id}/draft` | Prepare supplier-specific WhatsApp draft |
| GET | `/api/customers` | Customer directory and request history |
| GET | `/api/suppliers` | Supplier directory and linked catalogue items |
| GET | `/api/insights` | Seven-day operational/request insights |

## Error handling

- `404`: record or supplier not found.
- `409`: operation conflict, expired/cancelled proposal or invalid status transition.
- `422`: request validation or invalid business input.
- `/api/stt` returns `501` with a key-not-set reply when `OPENAI_API_KEY` is absent and `502` when the upstream speech provider fails.

For exact response fields, inspect the route and the functions it calls in `api/app/main.py`, `api/app/actions.py` and `api/app/briefing.py`.
