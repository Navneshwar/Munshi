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

- `db`: PostgreSQL 18 database on the private Compose network.
- `backup`: writes a compressed PostgreSQL backup immediately, then every 24 hours. Backups are
  kept in the separate `munshi-backups` volume for 30 days by default. Set
  `BACKUP_RETENTION_DAYS` to change retention.
- `api`: FastAPI on internal port 8000.
- `web`: Nginx on host port 8080, proxying `/api/` to `api:8000`.

Compose waits for PostgreSQL to become healthy. The API applies Alembic migrations before it starts. Local PostgreSQL credentials have development-only defaults; set `POSTGRES_PASSWORD` in `.env` for a non-local deployment.

## Environment configuration

`.env.example` documents optional variables:

- `POSTGRES_DB`
- `POSTGRES_USER`
- `POSTGRES_PASSWORD`
- `BACKUP_RETENTION_DAYS` (default `30`)
- `GROQ_API_KEY`
- `GROQ_MODEL`
- `GEMINI_API_KEY`
- `GEMINI_MODEL`
- `VOICE_STT_PROVIDER` (default `groq`; use `sarvam` only for demo/final testing)
- `GROQ_STT_MODEL` (default `whisper-large-v3-turbo`)
- `ELEVENLABS_API_KEY`
- `ELEVENLABS_STT_MODEL`
- `SARVAM_API_KEY`
- `KRISP_API_KEY` (not used by the current capture path)
- `OPENAI_API_KEY`
- `OLLAMA_MODEL`

Copy to `.env` only when configuring optional services. Keep `.env` untracked and never commit secrets.

## Local AI profile

```bash
docker compose --profile local-ai up --build
```

This adds Ollama and a model-pull container. It downloads the configured Ollama model into the `ollama-models` volume. This is separate from the default startup.

## Database and data volumes

PostgreSQL data is stored in the `munshi-postgres` named volume. The old SQLite `munshi-data` volume is mounted read-only at `/legacy-data` for the explicit SQLite-to-PostgreSQL transfer command below. The source is not deleted or changed.

The backup service stores timestamped custom-format dumps in `munshi-backups`, separate from the
live database volume. Check recent backups with:

```bash
docker compose exec backup ls -lh /backups
```

Copy one out before storing it somewhere independent of this Docker host:

```bash
docker compose cp backup:/backups/munshi-YYYYMMDDTHHMMSSZ.dump ./munshi-backup.dump
```

For restore, first stop the API and make a separate backup of the target database. Then run
`pg_restore` against the intended database with `--clean --if-exists`; this replaces objects
contained in the selected backup and must not be pointed at a database whose current data you need.
Local Compose backups do not protect against loss of the Docker host or its volumes. Production
PostgreSQL still needs provider-managed backups or off-host backup storage.

To migrate a legacy SQLite database, first start PostgreSQL and apply the schema migrations, then run the importer once:

```bash
docker compose up -d db
docker compose run --rm api alembic upgrade head
docker compose run --rm api python -m app.migrate_legacy_sqlite /legacy-data/munshi.db
```

The importer refuses a populated target database, copies only tables and columns shared with the migrated schema, preserves integer IDs and foreign-key relationships, and leaves the SQLite source untouched. Back up the PostgreSQL volume before production data moves.

To stop without deleting data:

```bash
docker compose down
```

To stop and delete volumes (destructive):

```bash
docker compose down -v
```

This removes both PostgreSQL data and the retained legacy SQLite volume.

## Useful diagnostics

```bash
docker compose ps
docker compose logs -f api
docker compose logs -f web
docker compose logs api | grep HEARD
```

If port 8080 is already in use, stop the conflicting process or adjust the host port mapping in `docker-compose.yml` and update the documented URL.
