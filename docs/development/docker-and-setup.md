# Docker and local setup

## Default startup

1. Install Docker Desktop or Docker Engine with Compose.
2. Start the Docker engine.
3. From the repository root run:

```bash
docker compose up --build
```

4. Open `http://localhost:8080`.

Default services:

- `api`: FastAPI on internal port 8000.
- `web`: Nginx on host port 8080, proxying `/api/` to `api:8000`.

No `.env` file or API keys are required for default startup.

## Environment configuration

`.env.example` documents optional variables:

- `GROQ_API_KEY`
- `GROQ_MODEL`
- `OPENAI_API_KEY`
- `OLLAMA_MODEL`
- `GOOGLE_TTS_API_KEY`

Copy to `.env` only when configuring optional services. Keep `.env` untracked and never commit secrets.

## Local AI profile

```bash
docker compose --profile local-ai up --build
```

This adds Ollama and a model-pull container. It downloads the configured Ollama model into the `ollama-models` volume. This is separate from the default startup.

## Data volume

SQLite is stored at `/data/munshi.db` in the `munshi-data` named volume. The database survives ordinary container restarts/rebuilds.

To stop without deleting data:

```bash
docker compose down
```

To stop and delete volumes (destructive):

```bash
docker compose down -v
```

## Useful diagnostics

```bash
docker compose ps
docker compose logs -f api
docker compose logs -f web
docker compose logs api | grep HEARD
```

If port 8080 is already in use, stop the conflicting process or adjust the host port mapping in `docker-compose.yml` and update the documented URL.
