# Coding conventions and safe changes

These notes describe conventions visible in the current codebase and the safety properties that should be preserved.

## Backend

- Keep HTTP request/response handling in `api/app/main.py`.
- Keep orchestration and business operations in `api/app/actions.py`.
- Keep deterministic language normalization and rules in their dedicated modules.
- Keep optional model-provider calls behind `api/app/parser_llm.py`.
- Use SQLAlchemy models from `api/app/models.py`.
- Preserve explicit validation and domain exceptions (`NotFound`, `Conflict`, `ValueError` mapping).
- Do not allow an LLM response to write to the database directly.

## Frontend

- Keep screen components in `web/src/screens/`.
- Keep HTTP calls and shared response types in `web/src/api.ts`.
- Keep speech recognition and speech synthesis adapters in `web/src/voice/`.
- Provide loading, empty and error states for data screens.
- Keep typed input as a fallback to voice input.

## Business invariants

- Never allow inventory quantity below zero.
- Stock movement requires owner confirmation.
- Recheck source stock at confirmation time.
- Keep stock decrement/increment and movement/proposal/idempotency records in one database transaction.
- Preserve idempotency for confirmed operations.
- Do not silently choose between different item sizes or model codes.
- Unknown prices remain unknown.
- Refused requests must not alter inventory.
- WhatsApp draft creation must not send the message.

## Documentation discipline

- Document code that exists, not planned functionality as completed.
- When documenting a behaviour, identify its source file/function and test where possible.
- Update API, schema and feature documentation when their implementation changes.
- Label measured results, estimates, assumptions and pilot targets distinctly.
- Do not put secrets, personal customer data or real shop data in examples.

## Git discipline

The repository's `CLAUDE.md` specifies that each contributor commits under their own Git account and opens a PR into `main`. It also asks contributors to configure the repository commit-msg hook:

```bash
git config core.hooksPath .githooks
```

Never commit `.env` or API credentials. Check the final commit author before pushing.
