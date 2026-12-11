# Business reversals: current delivery

Implemented locally on `feature/complete-voice-pipeline`; no commit or push.

- Receipt correction adjusts the intended total, balances, batch quantities and linked purchase receipt counts atomically. Original receipt movements remain; compensating movements reference the original receipt. Original location is preserved. Sold quantities cannot be removed; transferred/adjusted lots are rejected. Quantity zero reverses an untouched receipt. Approval, tenant checks, reason and idempotency are required.
- Unpaid credit-bill void restores the original allocation lots, records compensating movements, retains bill/line/allocation evidence and marks the bill reversed. Paid/cash/allocated bills are rejected; no refund is fabricated.
- Full unallocated-payment reversal preserves the original payment, records an audit event and marks it reversed. Allocated and partial reversals are rejected. Finance already excludes reversed payments.
- Voice adapters expose all three restricted operations. Receipt review includes intended total and delta and snapshots current batch state. Ambiguous follow-ups request receipt selection; they never create another full receipt.
- Stock has a receipt-correction form with explicit approval. Billing has an unpaid-credit-bill void action in bill details. Payment reversal currently has API/voice access, but no dedicated screen action.

## Verification

- Focused PostgreSQL workflow tests: **10 passed**.
- Backend unit suite: **517 passed**.
- Full PostgreSQL suite on a new isolated database: **87 passed**.
- Frontend suite: **114 passed**. Production build passed; bundle-size warning remains.
- Python compilation and whitespace checks passed.
- Initial regression runs exposed invalid supplier-payment fixture columns, missing request transaction boundaries in purchase retry tests, and outdated frontend labels/mocks. Fixtures were corrected and the above suites rerun. Running SQLite and PostgreSQL tests in the same process also caused SQLite setup errors; they were rerun separately.
- Reusing a populated PostgreSQL test database caused 18 auth-fixture setup errors because that fixture deletes users still referenced by earlier test approvals. Final PostgreSQL verification used a new disposable database, with no application data reset.
- Fresh migrations initially failed because 0005 loads current target DDL containing capital_entries and 0012 created it again. 0012 now recognizes an existing compatible table, verifies required columns and ensures its indexes. Both upgrade from 0011 and a clean installation through head passed on disposable databases. No new tables, columns or migration head were introduced; the development database was not changed.

## Remaining implementation

Paid bill refunds, partial/allocated customer or supplier payment reversals, and corrections across transferred-lot lineage remain incomplete. They need an immutable reversal ledger and reconciliation of allocations, cash flows, period reporting and settlement history. Limited, necessary schema work is authorized by the owner, but has **not** been implemented in this delivery. Do not describe these workflows as finished.

Live LLM interpretation of the new adapters, real microphone acceptance, concurrency stress, dedicated payment reversal UI, purchase-linked correction coverage and full refund workflows still need verification/implementation. The running Docker app has not been rebuilt with these local changes.

Manual checks using disposable shop records: receive 10, correct to 15, confirm stock increases by 5; retry same key and verify no duplicate. Reduce the receipt or enter zero; inspect compensation history. Sell 2 from 10 and reject correction below 2. Void an unpaid credit bill and check the original Showcase lots and customer balance. Reverse an unallocated payment and check its retained history. Confirm paid/allocated cases fail clearly without changes. Verify ambiguous voice corrections request the original receipt.
