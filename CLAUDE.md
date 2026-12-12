# Munshi: the voice shop assistant for small hardware and spare-parts shops

Munshi turns what a shop owner says at the counter into stock records, bills, supplier orders and
customer callbacks, in Tamil, English or Tanglish, with no typing.

**Core promise:** every "illa" at the counter becomes a sale the shop wins back, and the owner
always knows what to reorder without opening a register.

Repo: https://github.com/Navneshwar/Munshi (public). Live demo: https://munshi-web.onrender.com.
Origin: "India Runs on Voice" hackathon (Scaler x Wispr Flow). Finalist; finale on campus 13 Dec 2026.

## Who it is for

- **Customer:** owner of a 1 to 3 person hardware, plumbing, electrical or truck spare-parts shop
  in Tamil Nadu. 300 to 3,000 items (SKUs). Uses WhatsApp daily and an Android phone. Does not keep
  stock in software today: it is either in a paper register or in their head.
- **Users:** the owner, plus at most one or two counter assistants.
- **The problem:** look-alike items (3/4 vs 1 inch, 8 vs 10 mm) and stock split between the
  showcase and the godown. Shortages are only noticed when a customer asks. Customers turned away
  ("illa") are never written down, so that demand is lost and nobody reorders for it.
- **Why voice:** the owner's hands are busy and a customer is waiting. A single spoken sentence
  is the only form of data entry that will actually happen.

## Business objectives

1. **Prove the value in money.** Every turned-away request carries a rupee value. Show the owner
   each month: "₹X turned away, ₹Y won back by callbacks, Z items reordered in time."
2. **Trustworthy stock.** Stock comes in by voice when goods are received, goes out through sales
   and bills, and moves between showcase and godown, so the numbers match the shelf.
   Without this, nothing else is believed.
3. **Under a minute a day.** Morning briefing, WhatsApp order to each supplier and callback
   list, all from one screen or one spoken question.
4. **Zero-training onboarding.** A new shop is usable within 30 minutes: load the catalogue by
   importing it from a photo of a bill, from a CSV or by voice, never item by item on a keyboard.
5. **Paid product.** Subscription of about ₹299 per shop per month (to be validated), with a free trial.
   The value report (objective 1) justifies the price.

### Success metrics (track from the first pilot shop)
- Sentences understood without a retry: >= 90%.
- Turned-away requests recorded per shop per week (shows the app is used at the counter).
- Share of "arrived" requests that become a call: >= 60%.
- Pilot shops still active after 4 weeks; shops willing to pay after the trial.

## Product status

### Built and working (main branch)
- Voice and typed input on a Talk overlay. Spoken replies in Tanglish, with English shown underneath.
- Turned-away requests (10 s Undo, forget-last), stock moves (read-back + confirm), shortages,
  stock questions, receiving stock, voice sales/bills, adding a new item, customer or supplier by voice.
- Item matching with an "Edhu?" chooser; learning the owner's own word for an item (alias) after a choice.
- Briefing, reorder list per supplier, WhatsApp click-to-chat drafts, callbacks when stock arrives.
- Screens: Home (dashboard), Talk, Billing, Stock, Requests, People, Settings.
  `Business.tsx` (insights from `/api/insights`) exists but is not yet linked in the navigation.
- Optional LLM (Groq / OpenAI / local Ollama) for sentences the rules don't understand.
- Single shop, **no login**, SQLite. Render demo data resets on every restart.

### Finale build (9 to 12 Dec 2026; no code freeze)

Team decision (8 Dec): until the finale, this list comes before the Phase 1 order below.
Source: shop-visit deliverables in `Munshi-review-for-finals/` (4 PDFs, outside the repo).

| Day | Build | Done when |
|---|---|---|
| 9 Dec | `/api/stt` on Groq Whisper large-v3; LLM as the main parser with a strict JSON schema; rule parser as automatic fallback | `sentences.csv` passes through the LLM path; with Groq off, the rules still answer |
| 10 Dec | `items.category` from a fixed category list; LLM suggests a category on add/import; owner confirms; corrections saved | Scored on a test set of real items; low confidence always asks the owner |
| 11 Dec | Embeddings + vector search for item matching; category reports on the Business screen (linked in the nav) | Vector matches go through the "Edhu?" chooser, never auto-picked |
| 12 Dec | Provider-off tests; rehearsal on a phone over mobile data | Demo works online and on the fallback path |

- **Slides only, not built:** weekly/monthly customer credit limits (udhaar).
- **Out of scope:** batches/expiry, supplier price tracking, knowledge assistant, targets, peak hours, pgvector.
- Categories are suggestions: the LLM may only pick a category ID from the fixed list, never create one.
- Analytics: SQL computes every number; the LLM only explains it.

### Roadmap to business-ready (in this order; do not skip ahead)

**Phase 1: Pilot-ready (one real shop can use it safely)**
1. Data that is never lost: managed Postgres (or a persistent disk) with automatic daily backups,
   plus a CSV/Excel export.
2. Phone-number OTP login. Every table gets a `shop_id`, and every query is filtered by it.
3. Roles: `owner` (everything) and `staff` (records and bills only; cannot delete, edit prices or
   change settings).
4. Catalogue import: CSV/Excel upload, and voice entry of items one after another.
5. Receiving goods by voice: "Ravi-kitta irundhu 30 box anchor bolt vandhuchu" adds to the godown
   and triggers callbacks.
6. Speech-to-text that works in a noisy shop: a server-side STT service (Whisper or an Indian-language
   provider) as the main path when a key is set, with the browser Web Speech API as fallback.
7. Customer-consent flag on phone numbers; a privacy note that follows the DPDP Act.

**Phase 2: Worth paying for**
8. Monthly value report (objective 1) on the Business screen (link it in the nav), shareable on WhatsApp.
9. WhatsApp Business API (only after Phase 1): morning briefing to the owner, "your item has
   arrived" message to the customer. Keep click-to-chat as the no-key fallback.
10. Bills reduce stock and are kept in a history (already partly built). GST tax invoice as an option.
11. Import a photo of a supplier bill to receive many items at once.
12. Trial, subscription and payment (Razorpay).

**Phase 3: Scale**
13. Works offline and syncs later (keep a local queue on the phone).
14. More languages: Hindi, Kannada, Telugu. Each gets its own normalise + rule tables; the
    pipeline stays the same.
15. More than one shop per owner (branches), and import of sales from Vyapar/Khatabook.
16. Error reporting and uptime monitoring; an admin view of pilot shops.

**Not planned:** demand-forecasting models, HR/payroll, a supplier marketplace, our own payments wallet.

## Rules that never change

1. **Repo stays public. Never commit secrets.** Only `.env.example` with variable names.
2. **`docker compose up --build` from a fresh clone starts the app** and shows the main screen.
   Only **free** providers (free tiers that need a key are fine: Groq, Gemini); never a paid-only one.
   A missing key or a provider error means a clear "key not set" message and the rule-based path,
   never a crash. (Round 2 required running with no keys at all; that was lifted for the finale.)
3. **Voice first.** Every core action can be done by one spoken sentence; typing is the fallback.
4. **Never invent data.** Items, quantities, customers, prices and amounts come only from the
   database or from what the owner said. Unknown price means "unknown", never a guess.
5. **Nothing that changes stock is saved without a read-back and confirm**, except turned-away
   requests (saved instantly, with Undo), which never change stock.
6. **Shop data is isolated** (from Phase 1 onwards): no query, export or log line may mix data from two shops.
7. **Customer phone numbers only with consent.** Never send a customer message the owner did not trigger.

## Git workflow

- `main` must always start with `docker compose up --build`. Never push broken code to `main`.
- Branches: `backend/<task>`, `frontend/<task>`, `docs/<task>`. Small commits, clear messages.
  Open a PR into `main`; checks (pytest, web tests, compose build) must pass before merging.
- Never commit `.env`.

### Commit authorship (strict)
- Every commit is authored only by the team member's own Git account. **No co-authors.**
- Never add `Co-Authored-By:`, `Claude-Session:` or "Generated with Claude Code" lines to commits or PRs.
- `.claude/settings.json` sets `"attribution": {"commit": "", "pr": ""}`.
- `.githooks/commit-msg` strips such lines. Run once after cloning: `git config core.hooksPath .githooks`.
- Before pushing, check `git log -3 --format=full` shows only your name.

## Stack

- **Frontend:** React + Vite + TypeScript + Tailwind, mobile-first PWA, served by nginx.
- **Backend:** Python 3.12 + FastAPI + SQLAlchemy.
- **Database:** SQLite (`/data/munshi.db`) for local and no-key runs. Production moves to Postgres
  via `DATABASE_URL` (Phase 1). Keep the code database-neutral: SQLAlchemy only, no SQLite-only SQL.
- **docker-compose:** `api` (FastAPI, 8000) and `web` (nginx, 8080, proxies `/api`). Optional
  `--profile local-ai` adds Ollama (`qwen2.5:1.5b`); plain `docker compose up` is unchanged.
- **Hosting:** Render (`render.yaml`). Any production database must be outside the container.
- **Speech-to-text:** `/api/stt` on Groq Whisper large-v3 (`GROQ_API_KEY`, free tier) as the main path;
  browser Web Speech API (`ta-IN`, fallback `en-IN`) when no key is set or Groq fails.
- **Understanding:** the LLM parser is the main path: Groq (`GROQ_API_KEY`), else Gemini
  (`GEMINI_API_KEY`), else local Ollama. The rule parser (`parser_rules.py`) is the fallback when no
  key is set, the provider fails or a free-tier rate limit is hit. Both parsers return the same JSON.
  The LLM may only pick items and categories from the shop's own data. Routing (12 Dec 2026): the counter parser uses a
  small model (`GROQ_PARSER_MODEL`, default `openai/gpt-oss-20b`); Ask Munshi uses `GROQ_MODEL` (large). Speech-to-text gets
  the shop's top 40 product names plus customers and suppliers as a hint (Sarvam `keyterms`, Whisper `prompt`).
- **Ask anything (decision 13 Dec 2026, owner):** Ask Munshi may write ONE read-only SELECT (`query_shop`,
  `api/app/ask_sql.py`). Guards: SELECT/WITH only, READ ONLY transaction, 3 s timeout, 200 rows; every allowed
  table is replaced by a this-shop-only CTE; other tables, `public.`, `pg_*` and system functions are refused.
  The rows are shown in Talk as a table (and a bar chart for name + number); the LLM only explains them.
  Tested in `api/tests_postgres/test_ask_sql.py`. Long recordings go in 25 s pieces (up to ~100 s); several
  sales in one sentence become one bill with one read-back.
- **Embeddings / vector search:** Gemini embeddings (`GEMINI_API_KEY`, free tier), stored in SQLite and
  compared in memory (300 to 3,000 items fit). No pgvector. No key means rapidfuzz only.
- **No paid-only providers** (OpenAI support may stay in code but is not used in the finale).
- **Voice replies:** Sarvam text-to-speech (`/api/tts`, `bulbul:v3`, `SARVAM_TTS_MODEL` / `SARVAM_TTS_SPEAKER` optional) when `SARVAM_API_KEY` is set (team decision 12 Dec 2026, finale); else browser `speechSynthesis` (Tamil voice if available, else en-IN). Ask Munshi adds a Tamil-script spoken line.
- **Matching:** `rapidfuzz` on item names and aliases.
- **Supplier/customer messages:** WhatsApp click-to-chat (`https://wa.me/<number>?text=...`) now;
  WhatsApp Business API in Phase 2, optional and behind a key.

Each provider sits behind a small adapter function so it can be swapped. Adding a new cloud
service, auth provider or paid dependency is a team decision: write it down in this file first.

## Data model (`api/app/models.py`)

Current tables: `items`, `item_aliases`, `inventory` (item_id, location `showcase|godown`, qty >= 0),
`stock_movements` (reason `move|shortage|receive|adjust|sale`), `suppliers`, `customers`,
`customer_requests` (status `waiting|arrived|called|undone`), `customer_request_history`,
`proposals`, `operations` (idempotency), `bills`, `bill_lines`, `shop_settings`.

Finale adds: `items.category` (ID from a fixed list, nullable) with its source, confidence and owner
correction, and a table of item embeddings.

Phase 1 adds: `shops`, `users` (phone, role, shop_id), a `shop_id` on every business table, and
`customers.consent_at`. Write schema changes as migrations (Alembic) once a real shop's data exists;
never drop or rewrite a pilot shop's data to make a change easier.

Quantities are integers (boxes, pieces, cans). Prices are whole rupees, nullable.

## Business rules (live in `actions.py`, `briefing.py`, `management.py`, never in routes or React)

- Total stock = showcase + godown. Stock never goes negative.
- A move subtracts from the source and adds to the destination in **one transaction**. Reject it if the source has too little.
- Shortage sets showcase to 0, leaves the godown unchanged, records a movement and reports the godown qty.
- Turned-away requests never change stock. Request value = count x price; unknown price means "unknown".
- Reorder when total <= reorder_level. Suggested qty = max(0, 2 x reorder_level - total). Grouped by supplier.
- When an item's total stock goes from 0 to above 0, every `waiting` request for it becomes `arrived`.
- Confirm uses an idempotency key: the same key twice returns the first result and changes nothing.
- Recheck stock at confirm time, not only at proposal time.
- Completing a bill reduces stock in one transaction and is idempotent like confirm.

## Voice pipeline

```
speech (browser or STT service) -> transcript (+ Chrome's alternative guesses)
  -> normalise (Tamil numbers, fractions, locations, Tamil script)
  -> parse (rule parser; LLM only if rules say unknown) -> intent JSON
  -> match item (rapidfuzz on names + aliases)
  -> clarify ("Edhu?") or build proposal with read-back
  -> confirm ("sari" / button) -> transaction -> reply text -> speak it
```

Intent JSON is the same for both parsers. Missing fields are `null`; the parser never invents values.
The list of intents and trigger words lives in `api/app/parser_rules.py` (the source of truth;
do not copy it here). Every new sentence pattern gets a row in `api/tests/sentences.csv` or `variants.csv`.

- Numbers: onnu 1 ... pathu 10, aimbadhu 50. Fractions: kaal 1/4, arai 1/2, mukkal 3/4.
- Locations: godown / godown-la / store-la -> godown; showcase / showcase-ku / munnadi -> showcase.
- Matching: auto-pick only if the best score >= 85 **and** >= 10 above the second; else show the top 3 and
  ask "Edhu?". Below 60: "Catalogue-la illa. Pudhu item-a add pannalaama?"
- Never silently change a size (3/4 inch is never swapped for 1 inch).

## Replies and safety

All reply strings live in `api/app/replies.py`, each with a Tanglish line (spoken) and an English line (shown).
Tamil lines must be checked by a fluent speaker before any release.

- Recording under 1 second, empty transcript or under 2 words: "Sariya kekkala, innoru thadava sollunga."
  Save nothing. After 2 failures in a row, open typed input automatically.
- Never ask the owner to switch language.
- Quantity > 50, or more than the source stock: ask "Anju-va, aimbadhu-va?" before proposing.
- "thappu, moonu box" while a proposal is pending: change only that field and read back again.
- Any provider error (STT, LLM, TTS, WhatsApp): fall back to the free path and keep working.

## API

All routes are under `/api`, defined in `api/app/main.py` and documented in
`docs/development/api-reference.md`. Keep that file in sync with every route change.
From Phase 1, every route except `/health` and login requires a session and works only on that shop's data.

## Screens

Bottom tab bar: Home, Talk (overlay, opened from anywhere), Billing, Stock, Requests, People,
Settings. Text >= 18px, touch targets >= 48px, high contrast, works one-handed on a 6-inch Android phone.
Every screen has loading, empty and error states. Hold-to-talk button: 96px, pulses while recording.

## Folder structure

```
api/app/   main.py (routes only), models.py, db.py, normalise.py, parser_rules.py, parser_llm.py,
           matcher.py, actions.py, briefing.py, management.py, replies.py, sample_data.py
api/tests/ pytest; sentences.csv + variants.csv are the parser regression set
web/src/   App.tsx, api.ts, screens/*.tsx (+ .test.tsx), voice/stt.ts, voice/tts.ts
docs/      architecture, feature docs, API reference, schema, setup, testing
```

## How to work in this repo (instructions for Claude Code)

- Work in small steps. After each step: `pytest` in `api/`, `npm test` in `web/`,
  `docker compose up --build` with no `.env`, then commit.
- Business rules go in the backend service modules, never in routes or React components.
- Every new reply string goes in `replies.py` with both Tanglish and English.
- Never write real keys anywhere; read them from environment variables only.
- Follow the roadmap order. Do not start a Phase 2 item while a Phase 1 item is open, unless the team says so.
  Until 13 Dec 2026 the "Finale build" list comes first.
- Anything touching login, shop isolation, money or customer data needs a test that proves the rule.
- Prefer simple, readable code over clever code: the team must be able to explain every line.

## Definition of business-ready (Phase 1 exit)

- [ ] A pilot shop's data survives restarts and deploys, with a daily backup it can restore.
- [ ] Owner logs in by OTP; a second shop cannot see the first shop's data (tested).
- [ ] Staff role cannot delete records, change prices or change settings (tested).
- [ ] The catalogue can be loaded from CSV in under 30 minutes.
- [ ] Receiving, moving, selling and shortage keep stock equal to the shelf for a week in a real shop.
- [ ] >= 90% of the pilot shop's real sentences are understood without a retry.
- [ ] Fresh clone + `docker compose up --build` still works with no keys.
- [ ] No secrets in the repo history.
