# Customer requests and callbacks

## 1. Turned-away requests

When the parser identifies a `refused` intent, `actions._save_request()` creates a `CustomerRequest`. If the item matches the catalogue, the request stores the item ID; otherwise it stores the spoken item text. A known customer name is linked when available. Quantity defaults to one when not spoken.

Saving a refused request does not change inventory.

The Talk screen receives `saved_request_id` and offers a 10-second Undo. The backend enforces the Undo window and changes the request status to `undone`.

## 2. Request lifecycle

Current status values:

- `waiting`
- `arrived`
- `called`
- `undone`

When an item's total inventory changes from zero to above zero during stock receipt, all matching `waiting` requests become `arrived` and receive an `arrived_at` timestamp.

The owner can mark a request called. The backend allows this from `waiting` or `arrived` and records `called_at`.

## 3. Callback reminders

`briefing.get_briefing()` includes requests with `arrived` status in its callbacks list and generates a Tanglish/English callback phrase. The Today screen displays those reminders. The Requests screen shows request status and, when a consented customer phone number exists, a call link.

## 4. Forget command

The `forget` intent can undo the latest waiting customer request within the configured forget window. It does not reverse stock movements. The code comment explicitly describes this as a request-only shortcut.

## 5. Value calculation

A request's value is `count × catalogue price` when the item has a known price. When price is missing, `value_inr` is `null` and the UI displays “Value unknown”. This is an indicative value of unmet demand, not a recorded sale.

## 6. Source mapping

- Models: `api/app/models.py`
- Request creation, undo, forget and mark-called: `api/app/actions.py`
- Request views and callbacks: `api/app/briefing.py`
- Reply text: `api/app/replies.py`
- UI: `web/src/screens/Talk.tsx`, `Requests.tsx`, `Today.tsx`, `Stock.tsx`
- API: `api/app/main.py`
- Tests: `api/tests/test_nice_to_have.py`, `api/tests/test_follow_up.py`, `web/src/screens/Requests.test.tsx`
