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
No API keys are needed. To start over with an empty shop: `docker compose down -v`.

## Try saying

| Say | Munshi does |
|---|---|
| Murugan truck air filter kettaaru, illa | Saves a turned-away request (Undo for 10 s) |
| Godown-la irundhu anju box anchor bolt 10 mm showcase-ku eduthutu vaa | Reads the move back, saves after "sari" |
| Mukkal inch CPVC elbow theernduchu | Marks the showcase empty, says what is left in the godown |
| Anchor bolt 10 mm evlo irukku | Showcase, godown and total stock |
| Innaikku enna order pannanum, then Ravi-ku anuppu | Briefing with lost sales in rupees, then a WhatsApp order for Ravi |

Tamil script works too: Chrome's Tamil speech writes most words in Tamil letters, and Munshi reads them.

## Optional: smarter understanding

Every sentence goes to the rule parser first. Only sentences it cannot settle go to a language model, and the
model may only pick from the closest catalogue items. Without any of these, everything above still works.

| Option | How | Cost |
|---|---|---|
| Groq (free tier) | `GROQ_API_KEY=...` in `.env` (key from console.groq.com) | free, rate limited |
| OpenAI | `OPENAI_API_KEY=...` in `.env` | paid |
| Local model, no key | `docker compose --profile local-ai up --build` | first run downloads ~4.5 GB (Ollama image 3.45 GB + model ~1 GB); ~3 s per sentence on a laptop CPU |

To see what Munshi heard and understood for each sentence: `docker compose logs api | grep HEARD`.
Stop the local model with `docker compose --profile local-ai down` (adding `-v` also deletes the model).

## How it works

```
speech (Chrome, ta-IN, top 3 guesses) -> Tamil script to English letters -> numbers, fractions, places
  -> rule parser (spellings matched by sound) -> catalogue match -> optional model pick from the shortlist
  -> read back / "Edhu?" -> confirm -> one database transaction -> spoken reply
```

- `web/`: React + Vite + TypeScript, served by nginx on port 8080.
- `api/`: Python 3.12 + FastAPI + SQLAlchemy + SQLite (Docker volume), reached by the web app through `/api`.

## Tests

```
cd api && pip install -r requirements.txt && pytest
cd web && npm ci && npm test
```

All shop names, people and phone numbers in the sample shop are fictional.
