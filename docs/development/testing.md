# Testing

## Backend tests

The backend uses pytest and FastAPI's `TestClient`. Test database setup is in `api/tests/conftest.py`.

```bash
cd api
pip install -r requirements.txt
pytest
```

Coverage is organized around:

- Parser and rule behaviour.
- Tamil-script normalization and catalogue resolution.
- Transcript alternatives and shortlist restrictions.
- Follow-up questions and pending proposals.
- Request Undo, forget and alias learning.
- Optional provider behaviour using mocked HTTP responses.

Test fixtures include:

- `api/tests/sentences.csv`
- `api/tests/variants.csv`

These are project-authored test utterances, not a field-study dataset.

## Frontend tests

The frontend uses Vitest, jsdom and Testing Library.

```bash
cd web
npm ci
npm test
```

Screen and API tests cover rendering, user actions, error states and mocked API behaviour.

## PostgreSQL runtime smoke

`api/tests/postgres_runtime_smoke.py` is an opt-in, data-writing integration smoke for a disposable
PostgreSQL database after migrations. Run it from `api/` with the PostgreSQL environment configured:

```bash
python tests/postgres_runtime_smoke.py
```

It creates shop records and exercises purchasing, payment, inventory, and other runtime routes. Never
point it at a live shop database. To check only idempotent sample-store loading, set
`MUNSHI_POSTGRES_SMOKE_SAMPLE_ONLY=1` before running it against a disposable database.

The PostgreSQL workflow tests under `api/tests_postgres/` also require a PostgreSQL test database;
the standard `api/tests/` suite uses the SQLite prototype and does not prove PostgreSQL behavior.

## Before opening a pull request

- Run backend tests.
- Run frontend tests.
- Start a clean default Compose deployment without API keys.
- Load the sample shop and test the main flow.
- Verify that no secret or local database file is staged.
- Update documentation if behaviour, endpoints, schema or configuration changed.
