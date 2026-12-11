# Munshi Implementation Handoff

**Snapshot date:** 10 December 2026 · **Working branch:** `thiru/inventory-billing-credit-payments-voice`
**Purpose:** Give the next developer one accurate starting point for continuing Munshi. This report describes the working tree that was tested, not just features implied by filenames or old specifications.

## 1. Read this first

Munshi has a working PostgreSQL runtime and a broad set of API-backed shop workflows. It is not yet a finished, production-ready application. Authentication/RBAC, all-features-by-voice, real-shop acceptance, and the requested UI redesign remain open.

The current design reference supplied with this task is a Figma Make code export in `C:\Users\Admin\AppData\Local\Temp` (`App.tsx`, `Dashboard.tsx`, `Billing.tsx`, `Purchasing.tsx`, `Operations.tsx`, `Records.tsx`, `Intelligence.tsx`, `ui.tsx`, `Icon.tsx`, and related files). It is outside this repository and may not be available to another developer. The export contains its own local `ledger.ts` demo data and operations. Treat its layout, icon, typography, and palette as visual reference only; do not replace Munshi’s live API-backed screens with its local data model.

The supplied reference palette is restrained and light:

| Token | Value | Intended use |
|---|---|---|
| Ink | `#1c2922` | Main text |
| Muted | `#526259` | Secondary text |
| Line | `#e2e8e3` | Borders and dividers |
| Pine | `#21563d` | Brand and selected actions |
| Mint | `#eaf3ec` | Soft selected/hover surfaces |
| Canvas | `#f7f9f7` | Light page background |

The reference structure uses a left navigation rail, a sticky top header with search, full-width desktop content, restrained cards and paginated tables. Preserve Munshi’s workflows and API integration while applying those presentation rules. The current Munshi shell still opens Talk as a right-side overlay; it does not yet implement the requested Talk-left, full-screen split. Do not add browser/mobile or dark-mode switches: those are not part of the current request.

## 2. Authority and repository architecture

When source files disagree, use the current runtime code and `docs/implementation/api-contract.md` for implemented behavior. The PostgreSQL target DDL in `api/migrations/target_schema_v2.sql` is authoritative for the runtime schema. `CLAUDE.md` remains useful for product intent, but some of its older product-status and SQLite statements describe the prototype and are stale relative to the PostgreSQL application.

| Layer | Current implementation |
|---|---|
| Web | React 19, Vite 7, TypeScript 5.9, Tailwind CSS 4; API client in `web/src/api.ts`; screen components in `web/src/screens`; voice capture/output helpers in `web/src/voice`. |
| API | Python 3.12, FastAPI, SQLAlchemy. `api/app/main.py` chooses the PostgreSQL router when the configured SQLAlchemy dialect is PostgreSQL; otherwise it mounts the legacy SQLite routes. |
| PostgreSQL runtime | UUID IDs, `shop_id`-scoped queries, target tables in the DDL, and a configured default shop. Authentication does not yet choose the shop from a signed-in user. |
| SQLite runtime | The earlier integer-ID ORM and route implementation remains for prototype and regression tests. It is not the production Compose schema. Behavior can diverge between the two paths. |
| Migrations | One Alembic chain at `api/migrations/versions`, currently through `0007_inventory_reorder_thresholds`. `0005_target_ddl_schema` replaces the earlier schema and has no automatic downgrade. |
| Local deployment | Compose runs PostgreSQL, API, backup, and Nginx web services. Nginx serves the web app on port 8080 and proxies `/api` to the internal `api:8000`; the API has no host port mapping. `.env` is optional for startup. |

Do not run the destructive baseline migration against valuable data without first verifying the exact target database and its backup. In this audit, clean migrations were tested only on a disposable database; an existing user database’s migration state was not changed or certified.

## 3. Module-by-module status

“Verified” below means covered by the automated checks listed in section 7. It does not mean accepted in a live shop or tested against every external provider/device.

| Area | Status | Current behavior and remaining work |
|---|---|---|
| Home / dashboard | **Implemented; UI tests pass** | Shows shop briefing, sales summaries, low-stock attention, customer requests/callbacks, recent activity and shortcuts from API data. Rework the desktop layout to the supplied reference; manually verify the complete-height behavior. |
| Talk / voice | **Implemented but incomplete** | Captures audio, transcribes, parses commands and reads replies. Supported commands and gaps are listed in section 5. Not every screen operation has a voice equivalent; live microphone quality and real provider connectivity need manual testing. |
| Catalogue | **Implemented; API/UI coverage exists** | Search/list, create/update products, categories, aliases and selling-price history; archive/status paths are API-backed. Review category and alias management UX. |
| Product information / intelligence | **Implemented; PostgreSQL tests pass** | Reads product metadata, aliases, locations, batches/costs, supplier quotes, purchase and price history, movements, sales/cost metrics and stock investment, including quantity with unknown cost. Lot advice follows the sale allocation policy. It is analytical/read-only; it does not forecast demand. |
| Customers | **Implemented; UI/API coverage exists** | List/search, add/edit/deactivate, contact details and outstanding/credit context. Phone consent collection/enforcement is not implemented. |
| Suppliers | **Implemented; UI/API coverage exists** | List/search, add/edit/deactivate, supplier-product mappings and quote history; mappings and quotes can be managed in the supplier UI. WhatsApp order drafts are reviewed and sent manually. |
| Inventory / stock | **Implemented; PostgreSQL workflow tests pass** | Show balances by Showcase/Godown, receive stock, transfer stock, shortages, movement history, reorder thresholds and attention/replenishment suggestions. Allocation, batch and stock reconciliation logic is present. A real-shop stock-count/reconciliation workflow and physical acceptance remain. |
| Purchasing | **Implemented; PostgreSQL workflow tests pass** | Create a draft, choose cash or credit terms, confirm it, and record physical deliveries separately. Cash posting records and allocates full supplier payment atomically; payment history is visible per bill. Unposted drafts can be cancelled. Posted adjustments/returns remain unsupported. |
| Billing / sales | **Implemented; PostgreSQL workflow tests pass** | Create a draft from priced catalogue items; completion rechecks and deducts Showcase only; cancel a draft. Drafts do not reserve stock. Completed bills start unpaid; payment recording/allocation is separate. GST invoice/receipt generation and richer billing policies remain incomplete. |
| Payments | **Implemented but incomplete** | Record customer receipts or supplier payments with owner approval, allocate them to matching posted bills, and show balances/history. Payment reversal/refund is not exposed as a workflow. |
| Customer credit | **Implemented but incomplete** | Read customer outstanding and set a weekly/monthly credit policy with owner approval. The policy is not enforced as a sales limit, and there is no separate credit ledger; outstanding is computed from posted bills less allocations. |
| Requests / callbacks | **Implemented; UI/API coverage exists** | Record unmet demand, undo recent entries, show lifecycle/history, mark called, and make a waiting request available when stock arrives. Only request creation/forget and some arrival behavior are voice-driven; other lifecycle actions still use the screen. |
| Reminders | **Implemented; PostgreSQL tests pass** | Create, edit, snooze, complete, cancel, filter, and inspect reminder history. Reminders are owner-managed; automatic triggers for low stock, expiry, credit or supplier follow-up are intentionally absent. No voice workflow yet. |
| Business analytics | **Implemented; PostgreSQL tests pass** | Sales analytics from posted bills, daily totals, best sellers, category totals, plus demand/stock insights and a monthly report. Request value is an estimate at current price, not revenue. Recovered sales and timely-reorder impact are unavailable because those relationships are not recorded. |
| Imports / exports | **Implemented but incomplete** | Backend supports preview/validation and commit for product/customer/supplier CSV/XLSX imports and CSV/XLSX exports. Not every application record type can be imported/exported; large real-world files and messy vendor templates need acceptance testing. |
| Audit logs | **Implemented; PostgreSQL tests pass** | Shop-scoped, paginated read-only event search. Coverage is limited to events emitted by implemented workflows. |
| Settings / sample shop | **Implemented but limited** | Health/provider readiness, sample data, and shop-name update. Phone, address, language, units and broader preferences are not persisted by the current target schema/API. |
| Identity, authentication and RBAC | **Partially implemented; opt-in** | Supabase JWT login, shop membership resolution and owner/staff role checks are available with `AUTH_ENABLED=true`. Authentication is off by default for local/demo compatibility; real-shop deployment still needs configuration and acceptance testing. |
| Offline/PWA synchronization | **Not implemented** | No durable offline command queue or later synchronization. |
| Customer messaging | **Partially implemented** | WhatsApp click-to-chat creates an unsent draft for the owner. The app does not send messages automatically and has no WhatsApp Business API integration. |

## 4. Important end-to-end workflows

### Stock and purchasing

1. Catalogue product and supplier data are selected from the current shop.
2. A purchase draft stores quantities, costs and totals.
3. Posting the purchase records the receipt in Godown through Inventory, including stock batches, movements and audit events.
4. Manual/voice receipt can make waiting customer requests available for callbacks.
5. A Showcase/Godown transfer is a proposal. Confirmation rechecks current stock and commits both sides and its movement together.
6. A shortage is recorded against Showcase; Godown is not silently consumed.

### Sales and payment

1. A sale draft captures customer (optional), product/quantity lines, and price/name snapshots.
2. Drafting does not reserve stock.
3. Completion locks and rechecks the bill and Showcase balance; it posts the bill, movements and batch allocations atomically. Godown remains unchanged.
4. A completed bill is unpaid. Recording payment and allocating it to bills are distinct, owner-approved operations.
5. Customer/supplier outstanding is calculated from posted bills and allocations; it is not an independent credit ledger.

### Customer requests

1. A “customer asked, item unavailable” command or request form records demand without changing stock.
2. A recent voice request can be undone in the short configured window; “forget” targets a recent waiting request.
3. When stock arrives, matching waiting requests become available/arrived.
4. The owner reviews the callback and uses the request screen/call link to contact the customer. The app does not place calls or send messages itself.

### Import, analytics and reminders

- Imports are previewed and validated before a separate commit. Supported target modules are products, customers and suppliers.
- Sales analytics include posted bills only. Request/demand estimates are labelled separately.
- Reminders prompt a person to act. They do not place orders, adjust stock, change prices or message customers automatically.

## 5. Voice behavior and remaining coverage

### Current voice pipeline

`Talk` captures speech or typed text → optional server STT or browser Web Speech → Tamil/Tanglish normalization and parsing → shop-scoped catalogue/customer/supplier resolution → clarification or proposal → explicit confirmation where a consequential change is involved → existing business service → Tanglish and English reply. The UI can display transcript, edit/retry it, type instead, play/stop speech, choose an ambiguous item, and confirm/change/cancel proposals. A live volume waveform is shown during MediaRecorder capture. `Shift+Space` opens Talk and requests recording.

Configured server STT is preferred when ready; a failure falls back to browser speech on the next microphone attempt. Browser recognition requests `ta-IN` and uses `en-IN` fallback. MediaRecorder upload is available when browser Web Speech is unavailable. Empty/short clips, permission denial, unsupported recognition and transcription errors have a typed-input/error path. LLM parsing is optional and validated; deterministic rules remain the no-provider path. Providers never write business data directly.

### Commands implemented in the PostgreSQL runtime

- Ask stock quantities; record Showcase shortage; propose Showcase/Godown transfer.
- Record stock receipt and purchase receipt, with confirmation and applicable callback behavior.
- Create a simple voice sale/bill proposal (current parser flow centers on one resolved product/quantity).
- Record a turned-away customer request, undo/forget a recent request.
- Resolve ambiguous products by asking the owner; learn a short owner-selected alias when safe.
- Add a product, customer or supplier through a confirmation proposal.
- Ask for a daily briefing/reorder information and prepare a supplier WhatsApp draft.
- Ask customer/supplier outstanding balance.
- Record customer/supplier payment after confirmation.
- Propose and confirm a weekly/monthly customer credit-policy change.

### Voice work still pending

- Reminder creation/edit/snooze/complete/cancel and reminder-history queries.
- Product Intelligence, sales analytics and audit-log questions/operations.
- Request lifecycle operations such as selecting/marking a callback called by voice.
- Purchase, sale and payment allocation workflows beyond the current simple voice proposal shapes.
- Voice edits/deactivation/deletion for catalogue/people, imports/exports, and settings.
- Reliable multi-turn slot filling for all missing fields and explicit spoken corrections for every pending proposal.
- Test-set evaluation on real hardware-shop Tamil/Tanglish speech in noisy environments; fluent-speaker review of Tanglish replies.
- Manual device testing of mic permissions, browser fallback, mobile capture and actual configured STT/LLM/TTS services.

The voice module is therefore useful for core counter tasks, but it is **not yet equivalent to every screen or every API operation**. Do not describe the entire application as fully voice-operable until the above gaps are closed and tested.

### Provider facts

- `GROQ_API_KEY` can enable server STT and optional parsing; `VOICE_STT_PROVIDER` selects Groq, ElevenLabs, Sarvam or OpenAI STT. Sarvam should remain a demo/final-testing choice per team direction.
- Optional parsing currently tries Groq, Gemini, OpenAI, then a ready local Ollama model; parser/provider tests use mocks. The deterministic parser works without API keys.
- Browser `speechSynthesis` provides spoken replies. Google TTS readiness is reported but a Google TTS response path is not used by the current Talk screen.
- Krisp key alone does not activate Krisp audio processing. Browser echo cancellation/noise suppression/gain control are requested for MediaRecorder.
- No real API-key values are documented here. External provider connectivity was not tested in this audit.

## 6. Runtime entry points and ownership

| Concern | Main entry points |
|---|---|
| API selection and deployment routes | `api/app/main.py`, `api/app/db.py`, `docker-compose.yml`, `api/Dockerfile` |
| PostgreSQL compatibility routes/Talk | `api/app/postgres_api.py` |
| Target schema and migrations | `api/migrations/target_schema_v2.sql`, `api/migrations/versions/0001`–`0007` |
| Inventory | `api/app/modules/inventory/{routes,service,allocation}.py` |
| Billing | `api/app/modules/billing/{routes,service}.py` |
| Purchasing | `api/app/modules/purchasing/{routes,service,schemas,models}.py` |
| Payments / customer credit | `api/app/modules/payments/{routes,service}.py`, `api/app/modules/credit/{routes,service}.py` |
| Catalogue / supplier products | `api/app/modules/catalogue/`, `api/app/modules/suppliers/` |
| Product information, analytics, reminders, logs | `api/app/modules/product_intelligence/`, `analytics/`, `reminders/`, `audit/` |
| Imports/exports | `api/app/modules/imports_exports/` |
| Legacy prototype behavior | `api/app/models.py`, `actions.py`, `briefing.py`, `management.py`, SQLite route section in `main.py` |
| Frontend shell/navigation | `web/src/App.tsx`, `web/src/style.css` |
| Frontend screens | `web/src/screens/` (notably `Dashboard`, `Talk`, `Billing`, `Stock`, `Requests`, `People`, `Business`, `Transactions`, `Modules`, `Settings`) |
| API contracts/client types | `web/src/api.ts`, `docs/implementation/api-contract.md` |
| Voice capture and speech | `web/src/voice/stt.ts`, `web/src/voice/level.ts`, `web/src/voice/tts.ts`, `api/app/parser_rules.py`, `parser_llm.py`, `normalise.py` |

For exact request/response shapes and confirmation rules, read `docs/implementation/api-contract.md` before changing frontend integration. Update that contract and related feature docs when endpoints or behavior change.

## 7. Verification performed for this snapshot

| Check | Result |
|---|---|
| Frontend tests: `cd web; npm test -- --reporter=dot` | **83 passed**, 15 test files. |
| Frontend production build: `cd web; npm run build` | **Passed** (`tsc -b` and Vite production bundle). |
| SQLite-backed API tests: Docker API image, `pytest /tests -q` | **276 passed**, 1 Starlette/httpx deprecation warning. Tests use the temporary SQLite fixture; this is not PostgreSQL runtime coverage. |
| PostgreSQL integration tests: all `api/tests_postgres` | **26 passed**, 1 Starlette/httpx deprecation warning. Run after applying Alembic through `0007` to a newly created, memory-only PostgreSQL test database; that container was removed after the run. |
| Migration clean-install path | **Passed** on the same disposable PostgreSQL database through `alembic upgrade head`. |
| `git diff --check` | **Passed** (Git emitted line-ending conversion notices for some files). |
| Live microphone / real STT, LLM or TTS provider | **Not tested** in this audit. |
| Full Compose startup and visual/manual browser acceptance | **Not rerun** as part of this report. Use the steps below after UI work. |

The local Python environment did not have `pytest`; backend tests were run inside the Docker API image. No project PostgreSQL database or persistent Docker volume was used for the PostgreSQL integration suite.

## 8. Known product and engineering gaps

1. **Authentication and authorization:** Supabase authentication and role checks are opt-in; configure and verify them before exposing the service. When disabled, the configured shop ID is not a user identity or permission check.
2. **Phone consent/privacy:** no end-to-end consent collection/enforcement; do not assume a stored phone number grants permission to message.
3. **Credit enforcement:** customer policies can be recorded/read, but bill completion does not enforce a period credit limit. No credit ledger exists.
4. **Voice coverage:** many screen/API actions listed above still have no voice workflow.
5. **Production data upgrade:** clean-install migrations pass; compatibility of `0005` with valuable legacy data requires a verified backup and deliberate migration rehearsal.
6. **SQLite/PostgreSQL split:** prototype tests can pass while PostgreSQL-specific runtime behavior differs; test PostgreSQL changes against `tests_postgres`.
7. **Manual acceptance:** no noisy-shop speech accuracy result, real mobile-browser capture pass, live provider health test, full Compose smoke test, or pilot stock reconciliation is claimed here.
8. **UI:** the current shell is not yet the requested design. The Talk-left full-screen split, restrained reference palette, consistent professional type/icons, and screen-by-screen tables/pagination still need implementation and visual review.
9. **Operational scope:** no offline sync, automatic reminder generation, WhatsApp Business API send, payment reversal, GST invoice workflow, purchase returns/adjustments, or real multi-shop identity resolution.

## 9. Safe continuation checklist

1. Read `CLAUDE.md`, `docs/implementation/frontend-handoff.md`, `docs/implementation/api-contract.md`, and the feature document for the screen being changed.
2. Keep the PostgreSQL schema and shared migration chain authoritative. Avoid schema changes unless necessary and coordinated with the schema owner.
3. Keep the Figma Make export as a presentation reference. Do not copy `ledger.ts` demo operations or hardcoded sample business records into runtime screens.
4. For the UI task, first restructure the shell so Talk is a left pane and the selected API-backed screen occupies the remaining right pane at desktop size; preserve the narrow/mobile navigation behavior and all existing destinations.
5. Apply the light tokens in section 1, professional typography, consistent icon sizing, compact whitespace, full-width desktop tables and real pagination. Keep semantic focus/keyboard behavior and existing loading/empty/error states.
6. Run `cd web && npm test && npm run build`; run the full SQLite test suite and PostgreSQL integration suite in isolated databases for behavior changes. Do not use the project database for fixtures that leave test rows behind.
7. Run `docker compose up --build` only after checking the intended local database and current migrations. Never use `docker compose down -v` for ordinary shutdown.
8. Manually test at `http://localhost:8080`: navigate every screen, open Talk from a non-default screen, verify the complete screen remains visible beside Talk, type and speak supported commands, confirm/cancel proposals, exercise errors, and check narrow viewport layout.
9. Never expose `.env` values. Keep `imps.txt` and any unrelated user files out of commits unless their owner explicitly requests them.

## 10. Source-of-truth maintenance

Update this report when a workflow is actually implemented or a test result changes. For each new capability, record the UI entry point, API/service path, confirmation/approval behavior, data refresh behavior, test coverage, and any limitation. Mark a feature “complete and verified” only after its end-to-end path is exercised against the PostgreSQL runtime and relevant UI tests pass; reserve live-shop/device claims for manual acceptance evidence.
