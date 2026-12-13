# Shop feedback: dashboard, pricing and GST

Dashboard cards for waiting customers, callbacks and low stock open complete lists. Customer details include requested quantities, dates, status, value and a call link when a phone is recorded. Stock details include location quantities, reorder level and supplier. Each list links to its management screen.

Product setup now records a six-digit HSN and optional wholesale price alongside the retail price and default GST. Existing products can be updated through Items → Edit or Catalogue → HSN / GST / wholesale. Catalogue → Details opens product history. Product CSV imports/exports include the new fields.

Sales can select retail or wholesale pricing and override GST per line; zero means no GST on that transaction. Purchases also support different GST rates and a no-GST option. HSN is required for new purchase and sales drafts, including voice drafts. Historical invoices retain their original data; missing HSN values are not invented. Prices, HSN and GST rates are saved on invoice lines independently of later product edits.

When customers owe money, the dashboard shows a collection reminder from the first visit. Settings → Shop profile → Owner WhatsApp enables a prefilled collection reminder to the owner. The owner must press Send in WhatsApp; no paid API or automatic delivery is configured.

## Deployment

Apply migration `0014_hsn_wholesale` before serving the updated API. The existing API Docker startup runs `alembic upgrade head`. The migration adds nullable product HSN/wholesale fields and invoice snapshots; existing products need their HSN filled in before their next purchase or sale.

## Verification

- Frontend suite: 154 passed; production build passed. Billing suite rerun after the wholesale-only product adjustment: 11 passed.
- Parser and voice regressions: 179 passed.
- PostgreSQL billing, finance, analytics, product information and multi-line voice sales: 38 passed, including mixed GST, zero-GST overrides, wholesale pricing, HSN validation, snapshot retention and tenant isolation.
- Isolated PostgreSQL 18 instance only. Test schema loaded without the optional pgvector tables or pgcrypto extension, unavailable on this Windows installation. Migrations from 0005 through 0014 applied successfully. No production database was used.
