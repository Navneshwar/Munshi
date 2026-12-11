# Product information

The Product information screen is a read-only view of one catalogue product and its related shop records. It loads catalogue metadata and aliases, current balances by active location, batch costs and expiry, supplier quotes, posted purchase history, selling-price history, stock movements, and recent sales.

Stock value includes only recorded batch costs and separately reports quantity with unknown cost.
Showcase guidance uses the same sale allocation policy as billing (`fefo` by default, configurable
with `MUNSHI_STOCK_ALLOCATION_POLICY`) and excludes expired lots.

Sales use posted bills in the selected rolling day window (30 days by default, API accepts 1–365). Revenue is reported from bill lines. Cost and gross profit are reported only for units with recorded batch-cost allocations; units and revenue without a known cost are shown separately. Current stock investment includes active batches with a known cost, while unknown-cost batch quantity is shown separately. Gross profit is not net profit.

The endpoint is `GET /api/products/{product_id}/intelligence?days=30`. It requires the normal shop database context and returns 404 when the product is outside that shop. It reads the existing schema only; no migration is required.
