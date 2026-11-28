# Munshi

A voice stock assistant for small hardware and truck spare-parts shops. The owner speaks one sentence
in Tamil, English or Tanglish while serving a customer; Munshi records stock moves, shortages and the
requests the shop had to turn away ("illa"), then gives a morning briefing, a supplier-wise WhatsApp
reorder list, and a reminder to call customers back when their item arrives.

Built for "India Runs on Voice" (Scaler x Wispr Flow), Round 2.

## Run it

```
git clone https://github.com/Navneshwar/Munshi.git
cd Munshi
docker compose up --build
```

Open http://localhost:8080 in Chrome, tap **Settings**, then **Load sample shop**. Hold the mic button and speak.
No API keys are needed. To try the optional OpenAI parser, copy `.env.example` to `.env` and fill in the key
(Google TTS and Whisper keys are detected but not wired in this prototype).
To start over with an empty shop: `docker compose down -v`.

## Try saying

| Say | Munshi does |
|---|---|
| Murugan truck air filter kettaaru, illa | Saves a turned-away request (Undo for 10 s) |
| Godown-la irundhu anju box anchor bolt 10 mm showcase-ku eduthutu vaa | Reads the move back, saves after "sari" |
| Mukkal inch CPVC elbow theernduchu | Marks the showcase empty, says what is left in the godown |
| Anchor bolt 10 mm evlo irukku | Showcase, godown and total stock |
| Innaikku enna order pannanum, then Ravi-ku anuppu | Briefing, then a WhatsApp order draft for Ravi |

## How it works

```
speech (Chrome Web Speech, ta-IN) -> normalise Tamil numbers and places -> rule parser (or LLM if a key is set)
  -> fuzzy item match -> read back / "Edhu?" -> confirm -> one database transaction -> spoken reply
```

- `web/`: React + Vite + TypeScript, served by nginx on port 8080.
- `api/`: Python 3.12 + FastAPI + SQLAlchemy + SQLite (Docker volume), reached by the web app through `/api`.

## Tests

```
cd api && pip install -r requirements.txt && pytest
cd web && npm ci && npm test
```

All shop names, people and phone numbers in the sample shop are fictional.
