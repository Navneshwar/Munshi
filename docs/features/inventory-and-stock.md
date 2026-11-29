# Inventory and stock operations

## 1. Inventory representation

Each item has two inventory rows keyed by `(item_id, location)`:

- `showcase`
- `godown`

Total quantity is calculated as showcase plus godown. The database model has a check constraint preventing negative quantities.

## 2. Stock movement flow

1. Owner speaks a movement request.
2. Parser extracts item, size, quantity, source and destination.
3. Catalogue matcher resolves the item.
4. `actions._propose_move()` checks current source quantity.
5. Backend creates a `Proposal` with an expiry and returns read-back text.
6. Frontend displays Confirm / Change / Cancel.
7. Confirm sends proposal ID and a new idempotency key.
8. Backend rechecks proposal state, expiry and source stock.
9. Source decrement, destination increment, movement row, proposal status and operation result are committed together.

A repeated request using the same idempotency key returns the stored result rather than applying the movement again. A proposal already committed also returns its first result.

## 3. Shortage flow

A shortage means the showcase is empty for the identified item:

- If showcase quantity is non-zero, a `StockMovement` with reason `shortage` is recorded.
- Showcase quantity is set to zero.
- Godown quantity is unchanged.
- Munshi reports the remaining godown quantity.

## 4. Receive-stock flow

The Stock screen lets the owner select an item, positive integer quantity and destination location. The backend:

- validates the item, quantity and location;
- records a `receive` movement;
- increments the selected inventory location;
- if total stock was zero before receipt, changes all waiting requests for that item to `arrived`;
- returns updated balances and callback details.

## 5. Reorder calculation

`briefing.reorder_by_supplier()` includes items where total stock is less than or equal to reorder level and a supplier exists.

Suggested quantity:

```text
max(0, 2 × reorder_level − current_total)
```

Items are grouped by supplier.

## 6. Source mapping

- Models: `api/app/models.py`
- Stock/action rules: `api/app/actions.py`
- Balance and reorder calculations: `api/app/briefing.py`
- API endpoints: `api/app/main.py`
- Frontend screen: `web/src/screens/Stock.tsx`
- Tests: `api/tests/test_follow_up.py`, `api/tests/test_rules.py`, `web/src/screens/Stock.test.tsx`
