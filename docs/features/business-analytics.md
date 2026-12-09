# Business analytics

The Business screen separates sales analytics from customer demand and follow-up insights.

Sales analytics read posted sales bills and lines. The selected period includes today and the preceding days in the shop's configured timezone. It shows total sales, completed bill count, average bill, daily totals (including zero-sale days), the five best-selling products, and sales grouped by category (including uncategorised products). Draft and cancelled bills are excluded. The route is `GET /api/sales-insights?days=7` and accepts 1–365 days.

Demand insights use customer requests and inventory movements through `GET /api/insights`. They are labelled separately and do not present request value as sales revenue. Customer and supplier contact details remain available in the Business view; contact changes continue to use the People workflows.
