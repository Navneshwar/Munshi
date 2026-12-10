# Catalogue module

The module adds structured product fields, categories, alias normalization and append-only selling-price history while reusing existing `items` rows and integer IDs. Legacy `/api/items` routes remain available for the existing frontend.

## API

- `GET /api/catalogue/categories?include_inactive=false`
- `POST /api/catalogue/categories` with `name` and optional `parent_id`
- `GET /api/catalogue/products?q=&category_id=&status=active`
- `POST /api/catalogue/products`
- `GET /api/catalogue/products/{id}`
- `PATCH /api/catalogue/products/{id}`
- `GET /api/catalogue/products/resolve?q=`
- `POST /api/catalogue/products/{id}/price` with `{ "price": 120.00 }`
- `GET /api/catalogue/products/{id}/price-history`

Product writes validate duplicate identity, product-code uniqueness, category references and normalized aliases. A match or candidate list does not authorize stock or billing changes. Price history and the current price are written in the same transaction. Unknown prices remain null; changing a known price to null is rejected.

## Schema and compatibility

`categories` and `product_price_history` are module-owned tables. New identity fields are added to the existing `items` table to avoid a parallel product catalogue and preserve existing IDs. `price_inr` is migrated to `NUMERIC(14,2)` while legacy response keys remain unchanged. Product codes are unique when supplied. Normalized aliases may be shared by legacy product variants; the resolver returns an ambiguity for the user to clarify instead of rejecting those records. Legacy aliases are normalized during the explicit data transfer.

Authentication, RBAC and tenant scoping are deferred. This stage remains single-shop and must not be exposed as a multi-tenant service.
