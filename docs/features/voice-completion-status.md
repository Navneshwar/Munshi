# Voice implementation status — 11 December 2026

Branch: `feature/complete-voice-pipeline`; base `584b39e`. The earlier three commits remain intact. The latest continuation is local and uncommitted. No teammate changes were fetched or integrated.

## Implemented

- Ask uses authenticated shop context, owner-bound persisted conversations and bounded recent history. Operations falls back to Ask for unknown and compound commands.
- Named read tools cover catalogue, stock, prices/costs, batches/expiry, sales, contacts, balances, payments, supplier mappings/quotes, purchases, requests, reminders, imports, settings and audit.
- Groq tool definitions are compact; exact mutation schemas are fetched on demand. Four model iterations, eight tool calls and provider/database timeouts bound execution. No arbitrary SQL or code tool exists.
- Deterministic stock lists work without AI. Decimal calculations provide revenue, gross profit and margin estimates from known costs; incomplete costs remain unknown. Hypotheticals never change prices.
- Thirty-two mutation adapters reuse existing services, with owner approval, shop validation, record snapshots and stale-state rejection. Product read-backs include brand.
- Ordered batches support dependencies and individual completed/failed/skipped outcomes. Each service runs in a savepoint joined to the approval transaction. Failed independent steps do not claim success; dependent steps are skipped. Outer rollback and retry are tested. Replays return saved outcomes.
- Voice sessions and pending proposals are actor-scoped. Voice demand recording and forget actions now require approval rather than writing immediately.
- Ask supports deterministic English/Tamil/Tanglish confirmation and rejection independently of the model. Tamil/Tanglish mutation read-backs and statuses are included.
- Talk retains STT/TTS, text fallback and keyboard controls. The visible page refreshes after confirmation. Lists preserve line breaks; Markdown tables become plain text. English Ask replies no longer select an empty Tamil TTS string.
- All nine existing CSV/Excel export modules use the authenticated download helper after an explicit owner click. Voice can commit an existing validated import job; uploading the file still uses the normal file picker.

## Mutation coverage

The exact schemas and handlers are in `api/app/voice_mutations.py`.

| Area | Supported adapters |
| --- | --- |
| Catalogue | Product create/update, including supported price/reorder fields; category create |
| Customers/suppliers | Create, update, deactivate |
| Inventory | Physical receipt; Showcase/Godown transfer |
| Reminders | Create, edit, snooze, complete, cancel |
| Requests | Create, status update, undo, callback completion |
| Supplier relationships | Product mapping create; quote recording |
| Billing | Draft create, complete, draft cancel |
| Purchasing | Draft create, post; physical receipt is separate |
| Finance | Payment record/allocation; credit policy update |
| Settings/data | Supported shop settings; validated import commit |

Legacy shortage, briefing, balance and supplier-order drafts remain. Voice proposals describing delivered goods post and receive into Godown in the same transaction. Ordinary purchase posting does not report physical receipt.

## Consecutive corrections and exclusions

- “No, make it 15” reads recent authoritative proposal state and treats 15 as the intended total, never an additional receipt. The current business layer has no safe completed-receipt amendment/reversal service. Voice asks for clarification rather than inventing compensation. This remains a teammate integration dependency.
- Posted bill voids/refunds, payment reversals, unsupported purchase cancellations and draft-line edits require corresponding business-service contracts. Voice does not invent them.
- Binary uploads need the ordinary file picker and preview. Account login and team administration retain their secure interfaces.
- Bounded history plus explicit IDs covers the implemented context retrieval. No additional embeddings or vector database was justified; ambiguous older references require clarification.
- Authentication remains configurable. Demo mode with `AUTH_ENABLED` off is unauthenticated and must not be presented as production authorization.

## Current merge integration verification

The `app/workflow-fixes` merge preserves the shared business fixes and adds voice compatibility for explicit bill/receipt/purchase approval, cash purchase payment methods, draft purchase cancellation, capital opening/contribution/withdrawal/expense operations, finance enquiries, purchase payment history, inventory reconciliation, and mixed read/write batches. There are now 36 operation contracts. Read-only batches do not request mutation approval.

Current lightweight checks: five focused voice mutation tests passed in Docker; Python compilation, runtime imports/contract construction, TypeScript compilation and whitespace/conflict checks passed. Full PostgreSQL regression, live providers and real-device acceptance were not rerun after this merge. Incoming migration `0012` is retained but has not been applied. Receipt amendment/reversal and posted-document/payment reversals still require supported business-service contracts. Draft purchase cancellation is now supported.

## Earlier verification (before the current merge)

- Docker backend unit suite: **515 passed**.
- Disposable PostgreSQL suite: **71 passed**.
- Frontend suite: **114 passed**; production build passed.
- Targeted conversation/mutation refinements: **22 passed**.
- Real database tests cover contact/reminder/request lifecycles, supplier mappings/quotes, product/category/settings updates, receipts/transfers, bills, payments/credit, imports, rollback, failure/dependencies, stale proposals and replay.
- English/Tamil/Tanglish proposal and confirmation flows passed against PostgreSQL with mocked interpretation. This is not a claim of live language accuracy for every adapter.
- One live Groq product-price enquiry succeeded with fictional isolated records. The earlier HTTP 413 was traced to oversized tool schemas and corrected. Later live mutation checks hit HTTP 429 token rate limits; prices remained unchanged before approval. Live mutation interpretation remains unverified.
- API/web rebuilt; localhost frontend and proxied health returned **200**; `/api/ask` is in OpenAPI. Later API refinements require the final rebuild recorded in the chat.
- Final rebuild and regression completed after all refinements: **515 backend**, **71 PostgreSQL**, **114 frontend** tests passed; frontend and proxied health again returned **200**.
- Real microphone/noisy-shop capture, live Sarvam and audible TTS need manual acceptance. Provider/STT/TTS failure paths have mocked coverage. Vite bundle-size and Starlette deprecation warnings remain.

## Manual acceptance

Use disposable records. Request a price change, inspect brand and read-back, cancel, then repeat and confirm. Check saved price/history. Try receive-then-transfer in one batch, confirm once and retry; verify receipt quantity was added once. Try an insufficient transfer with a dependent step and inspect failed/skipped outcomes. Say “No, make it 15” after a completed receipt and verify no extra stock is added. Repeat in Tamil/Tanglish after provider limits clear. Test Shift+Space start/stop, Ctrl+Space cancel, microphone permissions, Sarvam/browser fallback and audible replies on a real device.

No schema or migration changes were made. Application data and volumes were retained. `repomix-output.xml`, `test_audio.wav` and `qa/` were left untouched. No commits, merges or pushes were made during this continuation.

## Changed files and commands

New: `api/app/voice_mutations.py`, `api/tests/test_voice_mutations.py`, `web/src/voice/tts.test.ts`.
Modified: `api/app/postgres_api.py`, `api/app/voice_conversation.py`, `api/tests/test_voice_conversation.py`, `api/tests_postgres/test_voice_conversation.py`, `api/tests_postgres/test_inventory_billing_payments.py`, `web/src/App.tsx`, `web/src/api.ts`, `web/src/screens/Talk.tsx`, `web/src/screens/Talk.test.tsx`, `web/src/voice/tts.ts`, and voice/API documentation.

Unit checks: `docker compose run --rm --no-deps -v "${PWD}/api/app:/app/app:ro" -v "${PWD}/api/tests:/app/tests:ro" --entrypoint python api -m pytest tests -q -p no:cacheprovider`.
PostgreSQL checks: a memory-backed `munshi-voice-adapter-tests` container; existing migrations were applied only to its disposable `voice_test` database, then `python -m pytest tests_postgres -q -p no:cacheprovider` ran with app/tests mounted read-only.
Frontend: `npm run build` and `npm test -- --reporter=dot` in `web`.
Runtime: `docker compose up --build -d --no-deps api web`; existing application migration head was verified first as unchanged `0011_product_brand_identity`.

Status: **IMPLEMENTED WITH EXTERNAL VERIFICATION PENDING** for the supported service contracts and explicit exclusions above. This does not claim exhaustive live-language accuracy, real-device acceptance, or availability of unsupported business correction services.
