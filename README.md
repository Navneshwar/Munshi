# Munshi

Munshi is a voice-first stock and customer-request assistant for small hardware and truck spare-parts shops. A shop owner can speak in Tamil, English or Tanglish to record stock movements, shortages and customer requests the shop could not fulfil. Munshi also provides a daily stock briefing, supplier-wise WhatsApp order drafts and customer callback reminders.

The default application is designed to run without API keys.

**Live demo:** https://munshi-web.onrender.com. Use Chrome. The first visit can take up to a minute while the free server wakes up. The demo has no login, so use it with the fictional sample shop only (see [limitations](#scope-and-current-limitations)).
If the shop is empty, open **Settings → Load sample shop**. The microphone works there because the site uses HTTPS.

## Core capabilities

- Record turned-away customer requests, with a short Undo window.
- Propose stock movements between the showcase and godown; read back and confirm before writing.
- Record shortages and answer stock-balance questions.
- Match spoken item names and aliases against the shop catalogue.
- Ask the owner to choose when the item or model is ambiguous.
- Show low-stock items, waiting requests and callback reminders.
- Prepare supplier-specific WhatsApp click-to-chat drafts.
- Receive stock and move waiting requests to `arrived` when the item becomes available.
- Create simple bills by voice (`Rendu teflon tape bill pannu`) or on the **Billing** screen; completing a bill updates stock.
- Add a new catalogue item, customer or supplier by voice, always with a confirmation first.
- Forget the last turned-away request with `Idha maranthudu`, and learn the owner's own word for an item after an "Edhu?" choice.
- Manage customers and suppliers (**People**) and see request and sales insights (**Business**).

## Technology

| Layer | Implementation |
|---|---|
| Frontend | React, TypeScript, Vite, Tailwind CSS |
| Web server | Nginx |
| Backend | Python 3.12, FastAPI |
| ORM / persistence | SQLAlchemy, PostgreSQL and Alembic |
| Default speech input | Browser Web Speech API (`ta-IN`; `en-IN` fallback when Tamil is unsupported) |
| Language processing | Tamil/Tanglish normalization and rule-based parser |
| Catalogue matching | RapidFuzz |
| Optional language model | Groq, OpenAI or local Ollama |
| Spoken replies | Browser Speech Synthesis |
| Supplier order handoff | WhatsApp click-to-chat URL |

## Architecture and developer documentation

- [System architecture and end-to-end flow](docs/architecture.md)
- [Voice pipeline](docs/features/voice-pipeline.md)
- [Parser and normalization](docs/features/parser-and-normalization.md)
- [Catalogue matching](docs/features/catalogue-matching.md)
- [Inventory and stock operations](docs/features/inventory-and-stock.md)
- [Customer requests and callbacks](docs/features/customer-requests-and-callbacks.md)
- [Briefing and WhatsApp orders](docs/features/briefing-and-whatsapp-orders.md)
- [Optional AI providers and local model](docs/features/optional-ai.md)
- [Screen and frontend flow](docs/features/frontend-screens.md)
- [Database schema](docs/development/database-schema.md)
- [PostgreSQL migrations and legacy data transfer](docs/development/docker-and-setup.md#database-and-data-volumes)
- [API reference](docs/development/api-reference.md)
- [Docker and local setup](docs/development/docker-and-setup.md)
- [Testing](docs/development/testing.md)
- [Coding conventions and safe changes](docs/development/coding-conventions.md)
- [Architecture diagrams](docs/diagrams/README.md)

## Prerequisites

- Docker Desktop (Windows/macOS) or Docker Engine with the Docker Compose plugin (Linux).
- Docker engine must be running before executing Compose commands.
- Chrome is recommended for the browser speech-recognition experience.
- Microphone access for voice input. Typed input remains available.

## Run with Docker Compose

From a terminal:

```bash
git clone https://github.com/Navneshwar/Munshi.git
cd Munshi
docker compose up --build
```

Wait for both services to start, then open:

```text
http://localhost:8080
```

No `.env` file or API keys are required for the default application.

### First-time sample-shop setup

1. Open **Settings** in the application.
2. Select **Load sample shop**.
3. Return to **Talk**.
4. Allow microphone access in Chrome.
5. Hold the microphone button to speak, or select **Type instead**.

The sample loader is idempotent. If any items, customers or suppliers already exist, it reports that the sample shop is already loaded rather than inserting it again. The sample names, phone numbers and catalogue values are fictional.

### Try the core flow

| Say / do | Expected result |
|---|---|
| `Murugan truck air filter kettaaru, illa` | Records a turned-away request; offers Undo for 10 seconds |
| `Godown-la irundhu anju box anchor bolt 10 mm showcase-ku eduthutu vaa` | Reads back a proposed movement; confirm with `Sari` |
| `Mukkal inch CPVC elbow theernduchu` | Sets showcase stock to zero and reports godown stock |
| `Anchor bolt 10 mm evlo irukku` | Reports showcase, godown and total |
| `Innaikku enna order pannanum` | Shows low-stock items, waiting requests and callback information |
| `Ravi-ku anuppu` | Prepares a WhatsApp order draft for Ravi; the owner sends it |
| **Stock → Receive stock** | Receiving an item that had zero total stock can trigger waiting customer requests to become arrived |

Run these in the order shown: the last step calls back the customer from the first one.

## Optional language-model enhancement

The rule-based parser is the default and runs without a key. Optional language models are consulted only when the rule parser returns `unknown`, or to pick between a few close catalogue matches; they can only choose items from the shop's own catalogue and do not bypass catalogue validation or stock confirmation. If the model call fails, the rule-parser answer stands.

### Cloud providers

Create a local `.env` file from `.env.example` and set one of the supported keys:

```bash
cp .env.example .env
```

- Groq is preferred for optional language parsing; Gemini, OpenAI and a ready local model are fallbacks.
- Browser speech is the default. Set `ELEVENLABS_API_KEY` for server transcription on browsers without Web Speech.
- Keep `VOICE_STT_PROVIDER=groq` for development (Groq Whisper via `GROQ_API_KEY`). Set it to `sarvam` only for demo/final testing. ElevenLabs is also selectable with `VOICE_STT_PROVIDER=elevenlabs`.
- `GEMINI_API_KEY` enables Gemini language parsing. `KRISP_API_KEY` is not used by the current audio capture path.
- Do not commit `.env`.

### Local model (no API key)

The repository includes an optional Ollama Compose profile:

```bash
docker compose --profile local-ai up --build
```

The profile starts Ollama and a one-shot model-pull service for `qwen2.5:1.5b` by default. The model and Ollama data are persisted in a separate Docker volume. The first run downloads the model and can take time and disk space.

To stop the optional profile:

```bash
docker compose --profile local-ai down
```

The current application does **not** provide an in-app model download popup or download-progress interface. Settings reports whether the local model is ready and displays the Compose command. The default no-key rule-parser experience remains available without starting the profile.

## Logs and troubleshooting

```bash
docker compose ps
docker compose logs -f api
docker compose logs -f web
```

The API logs a `HEARD` line containing the transcript, parsed fields, selected item/candidates and reply. Use this to investigate speech/parser mismatches:

```bash
docker compose logs api | grep HEARD
```

If the browser cannot use speech recognition, check microphone permissions and use **Type instead**.

## Reset local sample data

**Destructive:** this removes the application data volume.

```bash
docker compose down -v
docker compose up --build
```

Then load the sample shop again from Settings.

## Deploy on Render (optional)

The live demo above runs this way.
`render.yaml` describes two free Docker services. In Render: **New → Blueprint** → this repo.
When asked for `API_URL` (on `munshi-web`), enter the `munshi-api` URL, e.g. `https://munshi-api.onrender.com`
(check the real one on its Render page; no trailing slash). Optional keys go in `munshi-api` → Environment.
Free services sleep after about 15 idle minutes and the SQLite data resets on every restart or deploy,
so load the sample shop again after a deploy.

## Tests

Backend:

```bash
cd api
pip install -r requirements.txt
pytest
```

Frontend:

```bash
cd web
npm ci
npm test
```

## Scope and current limitations

- Talk uses browser speech when available and a server ASR fallback otherwise. See [the voice pipeline](docs/features/voice-pipeline.md) for provider configuration and limitations.
- Browser Speech Synthesis provides spoken replies; there is no external TTS integration in the current voice path.
- An item added by voice starts with no price and zero stock; set the price and stock on the **Stock** screen.
- Bills are simple (items, quantities, catalogue prices). There is no GST, tax invoice or payment handling.
- **No login.** Anyone with the link can read and change all data through the app or the `/api` routes. Use only the fictional sample shop; never enter real customer, supplier or stock data. Login and per-shop data separation are the next step before real use.
- Login, multi-shop hosting, offline synchronization, GST and demand forecasting are outside the current prototype scope.

All sample shop names, people and phone numbers are fictional.
