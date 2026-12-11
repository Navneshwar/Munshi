# Voice implementation checkpoint

Base: `584b39e` (`origin/main`), branch `feature/complete-voice-pipeline`.
This is a partial implementation checkpoint, not a production-readiness claim.

## Implemented in this branch

- `/api/ask` uses the same authenticated `get_db` and active shop as other PostgreSQL routes.
- Ask conversations are persisted in existing conversation tables. Resuming requires both the active shop and the original actor; history is bounded to 12 messages. No schema change.
- Groq requests can select only named read tools. Pydantic rejects unknown arguments and validates IDs, ranges and amounts. Tools receive server-owned shop context; the model cannot supply a shop ID.
- At most four model iterations, eight total tool calls, four calls per iteration. Provider timeout is 12 seconds; PostgreSQL reads have a three-second statement timeout. Tool transactions are read-only and released before further provider requests.
- Financial hypotheticals use Decimal and known on-hand weighted batch cost. Missing prices or incomplete costs produce an unknown profit. They never change prices. This is gross profit before tax and expenses, not a quote or a guarantee.
- Talk has Operations and Ask Munshi modes. Both use the current microphone/STT/TTS controls. Ask preserves its server conversation ID between turns.
- Voice receipt confirmation now posts the purchase AND receives its outstanding delivered quantities through Inventory, in one transaction, with stable receipt keys and callback handling. Ordinary purchase posting still does not receive physical goods.
- Inventory receiving can join an existing caller transaction using a savepoint instead of failing after a preceding read. The caller retains responsibility for committing that outer transaction.

## Coverage matrix

All query tools use actual shop records. Model/provider tests are mocked unless explicitly stated otherwise. Product-information tools include available aliases, brands, price history, purchase costs, batches, expiry, sales, receipts and movements. Financial summaries reuse existing services.

| Module/function | Existing integration | Interaction | Approval/validation | Status |
| --- | --- | --- | --- | --- |
| Catalogue search/details/aliases/brand | `resolve_product`, Product Intelligence | `search_products`, `product_information` | UUID/brand clarification; shop scope | Implemented; PostgreSQL product/isolation tests |
| Product price/cost/history | Product Intelligence | `product_information` | Unknown cost remains unknown | Implemented |
| Hypothetical profit | Product Intelligence cost basis | `profit_estimate` | Decimal; no writes | Unit tested |
| Stock by location/low stock | Existing inventory views | `stock`, `low_stock` | Read-only transaction | Implemented |
| Receive stock | Existing voice receipt proposal, Purchasing, Inventory | Operations | Confirm; idempotency; Godown receipt | Corrected; PostgreSQL tests |
| Move/shortage | Existing voice proposals, Inventory | Operations | Confirm; stock recheck | Existing baseline; integration suite |
| Add product/customer/supplier | Existing voice proposals | Operations | Existing confirmation | Existing baseline |
| Draft sale/confirm/cancel | Existing voice sale and proposal lifecycle | Operations | Existing confirmation; Showcase only | Existing baseline |
| Customer/supplier search/details | Existing contact APIs | Named contact tools | UUID; shop scope | Implemented |
| Customer balance/credit policy | Existing Credit service | `customer_balance`; existing Operations policy intent | Policy mutation uses confirmation | Read tool implemented; baseline policy |
| Supplier payables | Payments service | `supplier_balance` | UUID; shop scope | Implemented |
| Payment recording | Existing payment proposal | Operations | Existing owner confirmation | Existing baseline |
| Sale/purchase history/details | Existing bill APIs | `bills`, `bill_details`, `purchases`, `purchase_details` | 50-record list window; UUID details | Implemented |
| Sales analytics/product performance | Analytics and Product Intelligence | `sales`, `product_information` | Days 1–366; backend calculations | Implemented |
| Customer requests/callback list | Existing request APIs | `requests`; existing demand Operations | Existing demand rules | Query implemented |
| Reminder list | Reminder service | `reminders` | Active records; shop scope | Query implemented |
| Audit search | Audit service | `audit` | 50-record window; shop scope | Query implemented |
| Contact edits/deactivation | Existing UI/API | No mutation tool yet | Owner-approved proposal needed | Pending voice coverage |
| Product edits/price/reorder changes | Existing UI/API | No mutation tool yet | Owner-approved proposal needed | Pending voice coverage |
| Reminder create/edit/complete/cancel | Existing UI/API | No mutation tool yet | Owner-approved proposal needed | Pending voice coverage |
| Request status/undo via conversation | Existing UI/API | Baseline demand undo only | Specific request resolution and approval needed | Incomplete voice coverage |
| Supplier mappings/quotes | Existing UI/API | Product information includes some history | Explicit quote/mapping tools needed | Partial |
| Imports/exports/settings | Existing UI/API | No tool yet | Files need upload/download UI; privileged writes need approval | Pending applicable voice coverage |

## Remaining work

Team boundary update: continue voice-only work on the current branch. Preserve
existing receiving changes; further non-voice business defects belong to the
teammate. No teammate fetch/integration is authorized yet.

Latest voice batch adds payments, balances summary, bill payment allocations,
supplier-product mappings, supplier quote history, request history and reminder
history as named read tools through existing services. Record-specific queries
require a UUID. Focused conversation suite: **15 passed** in Docker. Stock-list
requests have a deterministic English/Tamil-mixed fallback; model answers are
instructed to avoid raw Markdown tables. Live provider formatting remains
unverified. Next unfinished task: owner/session-bound mutation proposal adapters
and their transaction/approval tests, followed by multi-operation execution.

1. Complete the missing mutation coverage above using owner-bound approval proposals and existing service contracts. Ask is intentionally read-only and currently directs mutation requests to Operations.
2. Multi-operation utterances are still staged by the baseline executor. Ordered execution, dependency handling and individual approvals/outcomes are not implemented by this change.
3. Authoritative corrections to completed operations remain incomplete. Never turn “make it 15” after a committed receipt of 10 into an additional receipt of 15.
4. Operations still need review of owner/session binding and provider requests inside long database transactions. Ask has separate owner-bound history and releases read transactions before provider calls.
5. English/Tamil/Tanglish share one model/tool path, but full language coverage and a fluent-speaker review have not been verified. Microphone, noisy-shop STT, live Sarvam and live Groq are unverified.
6. No new semantic database is needed for the current bounded recent-history lookup. Older semantic conversation retrieval has not been implemented.
7. Existing authentication remains configurable (`AUTH_ENABLED`). Demo mode is not authenticated. Do not call it production authorization when disabled.

## Verification evidence

- Docker backend unit suite: 499 passed before the final defensive/tool-search refinements.
- Dedicated PostgreSQL conversation tests: 3 passed on a disposable, memory-backed PostgreSQL instance.
- First full PostgreSQL run: 60 passed, 2 failed. Both failures were receiving defects corrected here. Focused receiving/conversation rerun: 21 passed.
- Frontend build passed after restoring existing dependencies with `npm ci`; Vite reports a bundle-size warning.
- Frontend suite: 111 passed before adding the Ask routing test; focused Talk suite after that test: 18 passed.
- Provider verification is mocked, not a live credentials or microphone acceptance test.

Final verification after fixes: API image rebuilt successfully; full PostgreSQL
suite **62 passed** (including the strengthened duplicate receipt confirmation
assertions); final conversational unit tests **6 passed**; frontend suite
**112 passed**, production build passed. The full backend unit suite's earlier
**499 passed** result is unchanged by the subsequent receiving fixes; those fixes
were exercised against PostgreSQL. Vite's bundle-size and Starlette's deprecation
warnings remain non-failing warnings.

No commits, merges or pushes were made. `repomix-output.xml` and `test_audio.wav` are unrelated untracked inputs and are preserved.
