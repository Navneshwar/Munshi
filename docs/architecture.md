# Munshi system architecture

## 1. Purpose and scope

This document describes the implementation represented by the current repository. It distinguishes current behaviour from staged modules and future integrations.

Munshi is a mobile-first React web application backed by a FastAPI service and PostgreSQL database. Its main interaction is a voice/text conversation that translates shop-floor language into a bounded set of inventory and customer-request operations.

## 2. Runtime topology

The default Docker Compose deployment contains two services:

| Service | Build / image | Responsibility | Network |
|---|---|---|---|
| `db` | `postgres:18.7` | Persistent PostgreSQL database | Internal Compose network |
| `web` | `web/Dockerfile` (Vite build, then Nginx) | Serves the React application on host port 8080 and proxies `/api/` to the API service | Host `8080:80`; internal API proxy |
| `api` | `api/Dockerfile` (Python 3.12 slim) | Alembic migrations, FastAPI routes, parsing, business rules and persistence | Internal port 8000; not published to host |

The API connects to the PostgreSQL `db` service. The web service depends on the API service. Nginx forwards `/api/` requests to `http://api:8000/api/`. The prior SQLite volume is retained read-only for explicit data transfer.

The optional `local-ai` Compose profile adds `ollama` and `ollama-pull` services and a separate `ollama-models` volume. The default `docker compose up` does not start or download Ollama.

## 3. Component responsibilities

### Frontend (`web/src`)

- `App.tsx`: top-level tab navigation and Settings view switching.
- `screens/Talk.tsx`: voice/text interaction, transcript, replies, candidate choice, proposal confirmation/cancellation and request Undo.
- `screens/Dashboard.tsx`: briefing, low stock, turned-away requests, callbacks and WhatsApp draft review.
- `screens/Requests.tsx`: request list, status and callback/Undo actions.
- `screens/Stock.tsx`: stock search and manual stock receipt.
- `screens/Settings.tsx`: service/key status, voice capability status and sample-shop loading.
- `screens/Business.tsx`: sales/request insights and customer/supplier directory.
- `api.ts`: typed HTTP client for `/api` endpoints.
- `voice/stt.ts`: browser Web Speech API wrapper.
- `voice/tts.ts`: browser Speech Synthesis wrapper.

### Backend (`api/app`)

- `main.py`: FastAPI application, request schemas, HTTP routes and error handlers.
- `actions.py`: interpretation orchestration and validated voice/write-side business operations.
- `management.py`: validated catalogue, inventory, contact, request, settings and billing operations.
- `normalise.py`: Tamil-script replacement/transliteration, number/fraction, size and location normalization, sound skeleton.
- `parser_rules.py`: default keyword/sound-based intent and entity parser.
- `matcher.py`: RapidFuzz catalogue matching and candidate selection.
- `parser_llm.py`: optional Groq/OpenAI/Ollama adapter and shortlist item picker.
- `briefing.py`: stock balances, request views, reorder suggestions, callbacks, supplier drafts and insights.
- `replies.py`: Tanglish spoken response and English display templates.
- `models.py`: legacy operational SQLAlchemy models, retained for compatibility.
- `modules/catalogue/`: catalogue service, routes, schemas, categories and price history.
- `migrations/`: Alembic PostgreSQL schema history.
- `db.py`: engine, session factory, base class and UTC-naive timestamp helper.
- `sample_data.py`: idempotent fictional demo-shop loader.

## 4. End-to-end application lifecycle

1. Docker Compose starts the API and web containers.
2. The API waits for PostgreSQL health and runs `alembic upgrade head` before starting FastAPI.
3. Nginx serves the built React application at `http://localhost:8080`.
4. The user loads sample data through Settings. `POST /api/sample-data` calls `sample_data.load()`. It only inserts the fictional dataset if no shop data exists; the all-or-nothing load includes suppliers, customers, catalogue items, aliases, inventory and requests, and returns actual counts.
5. The owner speaks through the browser recognition interface or types a sentence.
6. The frontend calls `POST /api/interpret`.
7. The backend selects the best browser transcript alternative, parses it, matches any item against the shop catalogue and returns a reply, candidate list or pending proposal.
8. For stock movement, the frontend displays a confirmation card. Only after confirmation does it call `POST /api/confirm`.
9. The backend rechecks stock and commits the inventory changes, movement record, proposal status and idempotency record together.
10. The frontend displays Tanglish and English replies and uses browser speech synthesis when enabled.

Billing uses `POST /api/bills` to save immutable line snapshots, then requires an explicit `POST /api/bills/{id}/complete` operation. The completion transaction checks showcase stock, deducts only showcase quantities, records sale movements and marks the bill completed. Dashboard sales totals are derived from completed bills.

## 5. Voice request sequence

```mermaid
sequenceDiagram
    actor Owner
    participant UI as React Talk screen
    participant STT as Browser Web Speech API
    participant API as FastAPI /interpret
    participant N as normalise.py
    participant R as parser_rules.py
    participant L as optional parser_llm.py
    participant M as matcher.py
    participant DB as SQLite
    Owner->>UI: Hold microphone / speak
    UI->>STT: Start ta-IN recognition
    STT-->>UI: Transcript + alternatives
    UI->>API: POST /api/interpret
    API->>DB: Load known customer/supplier names and pending state
    API->>N: Normalize sentence
    API->>R: Parse intent and entities
    alt Rule parser returns unknown and optional provider is ready
        R-->>API: unknown intent
        API->>L: Optional structured parse
        L-->>API: Validated JSON or failure
    else Rule parser understands sentence
        R-->>API: Parsed intent JSON
    end
    API->>M: Match extracted item and exact size
    M->>DB: Read catalogue names and aliases
    M-->>API: Auto match / candidates / no match
    API-->>UI: Reply, candidates or proposal
    UI-->>Owner: Display reply and request confirmation if needed
```

## 6. Language understanding path

The default path is:

`browser transcript → normalise → rule parser → catalogue matcher → action handler`

The optional model is not the primary parser. `actions.parse()` invokes `parser_rules.parse()` first. Only when the returned intent is `unknown` and `parser_llm.provider()` returns a configured provider does it call the optional LLM parser. If that call fails or returns invalid output, the rule result remains.

For item ambiguity, the matcher may return candidates. If an optional model is available, `parser_llm.pick_item()` may choose only from a bounded shortlist. `actions._told_apart()` then checks that the utterance contains distinguishing evidence before accepting that choice. Otherwise the UI receives the normal “Edhu?” candidate list.

## 7. Business-operation boundaries

- A refused request is recorded as a `CustomerRequest`; it does not change stock.
- A stock move first creates a `Proposal` and read-back. It is not applied until confirmation.
- Confirmation checks proposal state/expiry, checks source stock again, and writes both balances, `StockMovement`, proposal state and `Operation` in one transaction.
- Shortage sets showcase stock to zero, leaves godown stock unchanged and records a movement.
- Receiving stock records a movement. If total stock was zero before receipt, waiting requests for that item become `arrived`.
- Reorder suggestions are derived from `total <= reorder_level`; suggested quantity is `max(0, 2 * reorder_level - total)`.
- WhatsApp order generation creates a click-to-chat URL with encoded draft text. It does not call a WhatsApp API or send a message.

## 8. Persistence

SQLite is configured by `DATABASE_URL`, defaulting in code to `sqlite:///./munshi.db`; Compose overrides it with `sqlite:////data/munshi.db`. The named volume persists the database across container recreation. `docker compose down -v` removes the named volume and therefore deletes local shop data.

See [database-schema.md](development/database-schema.md) for tables and relationships.

## 9. API boundary

All application routes are under `/api`. Nginx proxies browser requests to the API container. See [api-reference.md](development/api-reference.md).

## 10. Optional services and current status

| Capability | Current implementation | Key / activation |
|---|---|---|
| Browser speech input | Active in Talk screen | Browser support and microphone permission; no API key |
| Whisper STT endpoint | Backend route exists, but current Talk screen does not call it | `OPENAI_API_KEY` |
| Rule parser | Active default | No key |
| Groq / OpenAI parser | Optional fallback for unknown sentences | `GROQ_API_KEY` or `OPENAI_API_KEY` |
| Local Ollama parser | Optional fallback for unknown sentences | `docker compose --profile local-ai up --build` |
| Browser speech output | Active in Talk screen | Browser Speech Synthesis support |
| Google Cloud TTS | Not wired into current frontend voice path | `GOOGLE_TTS_API_KEY` is present in configuration/status only |

## 11. Current limitations to preserve in documentation

- Supabase authentication and owner/staff role checks are available when `AUTH_ENABLED=true`. With authentication disabled, the configured default shop remains available for local/demo compatibility; do not expose that mode as a public multi-tenant service.
- `add_item` uses the shared proposal/confirmation path and creates the catalogue record only after confirmation.
- The optional local-model setup is performed through Docker Compose; there is no in-app download popup/progress flow.
- Turned-away request value is a separate estimate based on current catalogue prices; it is not sales revenue.
- Talk supports confirmed single-item sale commands, product creation and customer/supplier creation. Multi-line bills and customer/supplier reads or updates still use the structured APIs.
- The backend has a Whisper endpoint, but the current frontend uses browser recognition.
