# Munshi: voice stock assistant for small hardware shops

Hackathon prototype for "India Runs on Voice" (Scaler x Wispr Flow), Round 2.
Theme: Livelihoods and small business. Deadline: 30 Nov 2026, 11:59 pm IST. Build freeze: 29 Nov, 6 pm.
Repo: https://github.com/Navneshwar/Munshi (must stay public).

## Git workflow

- `main` must always start with `docker compose up --build`. Never push broken code to `main`.
- Work on branches: `backend/<task>` (A), `frontend/<task>` (B), `docs/<task>` (C).
- Small commits with clear messages. Open a pull request into `main`; another teammate checks it starts.
- Never commit `.env`. It is listed in `.gitignore`.

### Commit authorship (strict)

- Every commit is authored only by the team member's own Git account. **No co-authors.**
- Never add `Co-Authored-By:`, `Claude-Session:` or "Generated with Claude Code" lines to
  commit messages or pull request descriptions.
- `.claude/settings.json` in this repo sets `"attribution": {"commit": "", "pr": ""}` to turn
  attribution off.
- `.githooks/commit-msg` removes any such line that slips through. Each person runs once after cloning:
  `git config core.hooksPath .githooks`
- Before pushing, check with `git log -3 --format=full` that only your name appears.

## What Munshi does

A Tamil-speaking owner of a small hardware and truck spare-parts shop speaks one sentence
(Tamil, English or Tanglish) while serving a customer. Munshi records stock moves, shortages,
new items and **requests the shop had to turn away ("illa")**, then gives a morning briefing,
a supplier-wise reorder list sent through WhatsApp, and a reminder to call back customers
when their item arrives.

Core promise: every "illa" at the counter becomes a sale the shop can win back.

## Hard rules from the hackathon (never break these)

1. The GitHub repo is public. Never commit secrets. Only `.env.example` with variable names.
2. `docker compose up` from a fresh clone must start the app and show the main screen
   **with no API keys at all**. Features that need a key show "key not set" instead of crashing.
3. All code is written by the team during the hackathon (well over 300 lines). No starter templates.
4. Voice is the main way to use the app. Typing is a fallback, not the main path.

## Stack (decided, do not change without the team)

- **Frontend:** React + Vite + TypeScript + Tailwind. Mobile-first PWA look. Served by nginx.
- **Backend:** Python 3.12 + FastAPI + SQLAlchemy.
- **Database:** SQLite file in a Docker volume (`/data/munshi.db`). No Supabase, no cloud DB.
- **docker-compose:** two services, `api` (FastAPI on 8000) and `web` (nginx on 8080, proxies `/api` to `api`).
- **Speech-to-text:** default = browser Web Speech API (`ta-IN`, fallback `en-IN`), no key needed.
  Optional = OpenAI Whisper via `/api/stt` when `OPENAI_API_KEY` is set.
- **Understanding:** default = rule-based keyword parser (`api/app/parser_rules.py`), no key needed.
  The rule parser runs first and matches spelling variants by sound ("theernduchu" = "theernthuchu").
  Optional = LLM parser, only for sentences the rules do not understand: Groq (`GROQ_API_KEY`, free tier)
  if set, else OpenAI (`OPENAI_API_KEY`), else a local model when started with
  `docker compose --profile local-ai up` (Ollama, `qwen2.5:1.5b`, no key; plain `docker compose up` is unchanged).
  Both return the same JSON shape. If the LLM call fails, the rule answer stands.
- **Voice replies:** default = browser `speechSynthesis` (Tamil voice if available, else en-IN).
  Optional = Google Cloud TTS when `GOOGLE_TTS_API_KEY` is set.
- **Item matching:** `rapidfuzz` against item names and aliases.
- **Supplier orders:** WhatsApp click-to-chat link (`https://wa.me/<number>?text=<urlencoded>`). No WhatsApp API.

Provider code sits behind small adapter functions so any provider can be swapped.

## Scope

### Build (5 core flows + safety)
1. **Refused request:** "Murugan truck air filter kettaaru, illa." Saved instantly, 10-second Undo.
2. **Stock move:** "Godown-la irundhu anju box anchor bolt showcase-ku eduthutu vaa." Read back, save only after confirm.
3. **Shortage / stock question:** "Mukkal inch CPVC elbow theernduchu." / "Anchor bolt evlo irukku?"
4. **Briefing + order:** "Innaikku enna order pannanum?" then "Ravi-ku anuppu." opens WhatsApp.
5. **Callback:** when a requested item's stock rises above zero, the request becomes "arrived" and the app prompts a call.
6. Safety on every flow: read-back, "Edhu?" chooser, "Sariya kekkala" retry, quantity check.

### Nice to have (only if core is done by 28 Nov night)
- Add new item by voice ("Pudhu item add pannu, one-inch GI clamp").
- "Idha maranthudu" (forget last record).
- Alias learning after an "Edhu?" choice.

### Do NOT build (mention as "next" in the deck)
Login/auth, multi-shop, offline sync, audit dashboards, demand forecasting models, billing/GST, HR.

## Screens (bottom tab bar, text >= 18px, touch targets >= 48px, high contrast)

1. **Talk (default):** transcript at top; reply (Tanglish line + English line); confirmation card
   (Confirm / Change / Cancel); candidate chooser for "Edhu?"; a large 96px hold-to-talk button at
   bottom centre that pulses while recording; "Type instead" link opens a text box.
2. **Today:** date, items below reorder level, turned-away requests with rupee value, callbacks,
   reorder cards per supplier with "Send on WhatsApp".
3. **Requests:** cards with customer, item, size, count, rupee value, date, status chip
   (waiting / arrived / called), Undo (within 10 s) and Call / Mark called.
4. **Stock:** searchable rows with item, size, showcase, godown, total, reorder level, supplier;
   rows below reorder level marked red.

Every screen has loading, empty and error states. Settings (gear icon) has "Load sample shop"
and shows which keys are set.

## Data model (SQLite via SQLAlchemy)

- `items`: id, name, size, unit, brand, price_inr (nullable), reorder_level, supplier_id
- `item_aliases`: id, item_id, alias (lowercase)
- `inventory`: item_id, location (`showcase` | `godown`), qty (integer, >= 0)
- `stock_movements`: id, item_id, from_location, to_location, qty, reason (`move`|`shortage`|`receive`|`adjust`), created_at
- `suppliers`: id, name, whatsapp (E.164 digits)
- `customers`: id, name, phone (nullable, only with consent)
- `customer_requests`: id, item_id (nullable), item_text, customer_id (nullable), count, status (`waiting`|`arrived`|`called`|`undone`), created_at, arrived_at, called_at
- `proposals`: id, action JSON, status (`awaiting_confirmation`|`committed`|`cancelled`), created_at, expires_at
- `operations`: idempotency_key (unique), proposal_id, result JSON

Quantities are integers in the prototype (boxes, pieces, cans). Prices in INR, nullable.

## Business rules

- Total stock = showcase + godown.
- A move subtracts from source and adds to destination in **one transaction**. Reject if source has too little.
- Stock never goes negative.
- Shortage sets showcase to 0, leaves godown unchanged, records a movement, and reports godown qty.
- Refused requests never change stock.
- Request value = count x price. If price is unknown, value is "unknown", never guessed.
- Reorder when total <= reorder_level. Suggested qty = max(0, 2 x reorder_level - total). Group by supplier.
- When an item's total stock goes from 0 to above 0, every `waiting` request for that item becomes `arrived`.
- Confirm uses an idempotency key: the same key twice returns the first result and changes nothing.
- Recheck stock at confirm time, not only at proposal time.

## Voice pipeline

```
speech (browser or Whisper) -> transcript
  -> normalise (Tamil numbers, fractions, locations)
  -> parse (rule parser, or LLM if key set) -> intent JSON
  -> match item (rapidfuzz on names + aliases)
  -> clarify ("Edhu?") or build proposal with read-back
  -> confirm ("sari" / button) -> transaction -> reply text -> speak it
```

### Intent JSON (both parsers return exactly this)

```json
{
  "intent": "refused | move | shortage | ask_stock | briefing | send_order | add_item | yes | no | forget | unknown",
  "item": "anchor bolt", "size": "10 mm", "qty": 5,
  "from": "godown", "to": "showcase",
  "customer": "Murugan", "supplier": "Ravi"
}
```
Missing fields are `null`. The parser never invents values.

### Normalisation tables

- Numbers: onnu 1, rendu 2, moonu 3, naalu 4, anju 5, aaru 6, ezhu 7, ettu 8, ombodhu 9, pathu 10, aimbadhu 50.
- Fractions: kaal 1/4, arai 1/2, mukkal 3/4 (so "mukkal inch" = "3/4 inch").
- Locations: godown / godown-la / store-la -> godown; showcase / showcase-ku / munnadi -> showcase.

### Rule parser keywords (first match wins, case-insensitive)

| Intent | Trigger words |
|---|---|
| refused | `illa` together with `kettaar`, `kettaanga`, `kekkuraanga`, `asked` |
| move | `eduthutu vaa`, `kondu vaa`, `move`, or both a from-location and a to-location |
| shortage | `theernduchu`, `theerndhu pochu`, `khatam`, `finished`, `out of stock` |
| ask_stock | `evlo irukku`, `irukka`, `how many`, `stock enna` |
| briefing | `enna order`, `order pannanum`, `briefing`, `innaikku enna` |
| send_order | `anuppu`, `send` with a supplier name |
| add_item | `pudhu item`, `new item`, `add pannu` |
| yes | `sari`, `aama`, `ok`, `seri`, `confirm` |
| no | `illa`, `venaam`, `venam`, `thappu`, `cancel` (only while a proposal is pending) |
| forget | `maranthudu`, `forget` |

Customer name = a capitalised word before the item that matches a known customer, else `null`.

### Matching thresholds

- Auto-pick only if the best score >= 85 **and** at least 10 points above the second.
- Otherwise show the top 3 as buttons and ask "Edhu?".
- If no item scores >= 60: "Catalogue-la illa. Pudhu item-a add pannalaama?"
- Never silently change a size (3/4 inch is never swapped for 1 inch).

## Replies (Tanglish spoken + English shown underneath)

| Situation | Tanglish | English |
|---|---|---|
| Refused saved | Murugan-ku truck air filter illa-nu note pannitten. | Noted: Murugan asked for a truck air filter we don't have. |
| Move read-back | Anju box anchor bolt 10 mm showcase-ku. Sari-ya? | Move 5 boxes of anchor bolt 10 mm to showcase. OK? |
| Move done | Seri, maathitten. Showcase-la 9, godown-la 15. | Done. Showcase 9, godown 15. |
| Shortage | Seri. Godown-la 12 irukku. | Noted. 12 left in the godown. |
| Stock answer | Showcase-la 4, godown-la 20, mottham 24. | Showcase 4, godown 20, total 24. |
| Which one | Edhu? | Which one? |
| Not in catalogue | Catalogue-la illa. Pudhu item-a add pannalaama? | Not in the catalogue. Add it as a new item? |
| Big number | Anju-va, aimbadhu-va? | Did you say 5 or 50? |
| Did not hear | Sariya kekkala, innoru thadava sollunga. | I didn't hear clearly, please say it again. |
| Callback | Murugan kettha air filter vandhuduchu. Call pannunga. | The air filter Murugan asked for has arrived. Please call him. |
| Cancelled | Seri, vittudren. | OK, cancelled. |
| Key missing | Indha feature-ku key set pannala. | Key not set for this feature. |

Team: the Tamil lines must be checked by a fluent speaker before the demo.

## Error handling

- Recording under 1 second, empty transcript, or under 2 words: reply "Sariya kekkala…", save nothing.
  After 2 failures in a row, open the typed input automatically.
- Never ask the owner to switch language.
- Quantity > 50 or more than the source stock: ask "Anju-va, aimbadhu-va?" before proposing.
- "thappu, moonu box" while a proposal is pending: change only that field and read back again.
- Any provider error (STT, LLM, TTS): fall back to the no-key path and keep working.
- Never invent items, quantities, customers or amounts. Every answer comes from the database.

## API (FastAPI, all under `/api`)

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | `{ok, keys: {openai: bool, groq: bool, local_ai: bool, google_tts: bool}}` |
| POST | `/interpret` | `{text, item_id?, alternatives?}` -> `{reply_ta, reply_en, heard, proposal?, candidates?, saved_request_id?}` (alternatives = Chrome's other guesses; heard = the one used) |
| POST | `/confirm` | `{proposal_id, idempotency_key}` -> result + new balances |
| POST | `/cancel` | `{proposal_id}` |
| POST | `/requests/{id}/undo` | Undo within 10 s |
| POST | `/requests/{id}/called` | Mark called |
| GET | `/requests` | List, filter by status |
| GET | `/items?q=` | Search items with stock |
| GET | `/briefing` | Low stock, turned-away value, callbacks, reorder by supplier |
| GET | `/orders/{supplier_id}/draft` | `{text, wa_link}` |
| POST | `/receive` | `{item_id, qty, location}` (for demo: stock arriving, triggers callbacks) |
| POST | `/sample-data` | Load the sample shop (idempotent) |
| POST | `/stt` | Audio -> text via Whisper; 501 "key not set" without a key |

WhatsApp draft format:
```
Vanakkam Ravi, order:
1. Anchor bolt 10 mm - 30 box
2. CPVC elbow 3/4 inch - 50 pcs
- Munshi
```

## Sample shop (`api/app/sample_data.py`, loaded only by the Settings button)

About 30 items with deliberate look-alikes: CPVC elbows and tees in 1/2, 3/4 and 1 inch;
anchor bolts 8, 10, 12 mm; screws; GI clamps; truck air filters, oil filters, engine oil 5 L, fan belts.
2 to 3 aliases each (e.g. "kuzhai elbow" -> CPVC elbow 3/4 inch). Suppliers Ravi, Selvam, Kumar
(fake numbers like 919000000001). Customers: Murugan and four other plumbers/mechanics.
All names and numbers are fictional.

## Folder structure

```
/
  CLAUDE.md
  README.md
  docker-compose.yml
  .env.example
  api/
    Dockerfile
    requirements.txt
    app/
      main.py           # FastAPI app and routes
      db.py, models.py  # SQLAlchemy
      normalise.py      # Tamil numbers, fractions, locations
      parser_rules.py   # no-key parser
      parser_llm.py     # optional LLM parser
      matcher.py        # rapidfuzz matching
      actions.py        # business rules and transactions
      briefing.py       # briefing and reorder
      replies.py        # reply strings
      sample_data.py
    tests/
      test_rules.py
      test_parser.py    # runs tests/sentences.csv
      sentences.csv     # the team's 20 real test sentences + expected intent
  web/
    Dockerfile, default.conf.template   # nginx; API_URL filled in at start
    src/
      screens/ Talk.tsx Today.tsx Requests.tsx Stock.tsx
      voice/ stt.ts tts.ts
      api.ts
```

## How to work in this repo (instructions for Claude Code)

- Work in small steps. After each step: run `pytest` in `api/`, run `docker compose up --build`,
  check the main screen loads with no `.env`, then commit.
- Keep the stack above. Do not add Supabase, auth, or new cloud services.
- Never write real keys anywhere. Read them from environment variables only.
- Keep business rules in `actions.py` and `briefing.py`, not in routes or React components.
- Every new reply string goes in `replies.py` with both Tanglish and English.
- Prefer simple, readable code over clever code: the team must explain it to judges.

## Definition of done (check on 30 Nov)

- [ ] Fresh clone + `docker compose up --build` opens the Talk screen with no keys.
- [ ] "Load sample shop" works.
- [ ] The 5 core flows work by voice in Chrome and by typing.
- [ ] All 20 sentences in `sentences.csv` give the expected intent with the rule parser.
- [ ] `pytest` passes: moves are atomic, stock never negative, idempotent confirm, callbacks trigger.
- [ ] No secrets in the repo history.
- [ ] README explains setup in under 10 lines.
