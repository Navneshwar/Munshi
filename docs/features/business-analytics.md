# Business analytics

The Business screen separates sales analytics from customer demand and follow-up insights.

Sales analytics read posted sales bills and lines. The selected period includes today and the preceding days in the shop's configured timezone. It shows total sales, completed bill count, average bill, daily totals (including zero-sale days), the five best-selling products, and sales grouped by category (including uncategorised products). Draft and cancelled bills are excluded. The route is `GET /api/sales-insights?days=7` and accepts 1–365 days.

Demand insights use customer requests and inventory movements through `GET /api/insights`. They are labelled separately and do not present request value as sales revenue. Customer and supplier contact details remain available in the Business view; contact changes continue to use the People workflows.

The Monthly report uses the shop timezone and calendar month. It displays posted sales, non-cancelled requests, fulfilled follow-ups, stock receipts and recorded voice shortages from `GET /api/monthly-report?year=2026&month=12`. Request value is only an estimate at the current catalogue price; requests do not retain historical prices. Recovered sales and reorders completed in time are explicitly unavailable because the schema does not link requests to sales or record that a reorder prevented a lost sale.
