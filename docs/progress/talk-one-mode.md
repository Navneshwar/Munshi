# Talk: one mode instead of Operations + Ask Munshi

Branch: `frontend/talk-one-mode` (from main 7a525f5). Started 12 Dec 2026.
Anyone can pick this up from the checklist below; tick items as they land.

## Why
The Talk panel has two tabs, Operations and Ask Munshi. The owner should not have to choose
before speaking. Operations already falls back to Ask Munshi when the rules do not understand a
sentence, so one input can do both.

## How it will work
1. Every sentence goes to `/api/interpret` first (rule parser; LLM only if the rules say unknown).
2. If the result is `unknown`, the same sentence goes to `/api/ask` (Ask Munshi, Groq), as today.
3. New: report-style questions about the past ("last week evlo vithom", "who owes", "this month
   sales", "report") are sent straight to Ask Munshi. The rule parser returns intent `ask_business`
   for them so they are never read as a new sale. This decision lives in the backend
   (`parser_rules.py`), not in React.
4. Every change still needs the Confirm card; turned-away requests still save instantly with Undo.

## Checklist
- [x] Branch created; CLAUDE.md: "freeze Sat 12 Dec, 4 pm" removed (there is no freeze)
- [x] `parser_rules.py`: `ask_business` intent for report-style questions + rows in `api/tests/sentences.csv`
- [x] Postgres Talk route (`postgres_api.py`) and legacy route answer `ask_business` like `unknown`
- [x] `Talk.tsx`: remove the mode tabs; one input; fall back to Ask on `unknown`/`ask_business`
- [x] Talk UI polish: clearer empty state, example sentences that fill the type box (never auto-send)
- [ ] Tests: `pytest` (api/tests: 540 pass after the backend step) (api/tests), `npx vitest run`, `npm run build`
- [ ] Check in Chrome with `docker compose up --build` (no .env), Talk open beside a page
- [ ] PR to main, merge
