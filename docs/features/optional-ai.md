# Optional AI providers and local model

## 1. Default behaviour

The application is designed to work without API keys. `actions.parse()` always calls the local rule parser first. An optional model is considered only when the rule parser returns `unknown`.

The optional model is not allowed to perform database writes. Its output is cleaned and validated; business operations remain in `actions.py`.

## 2. Provider precedence

`api/app/parser_llm.py::provider()` checks:

1. Groq (`GROQ_API_KEY`)
2. OpenAI (`OPENAI_API_KEY`)
3. Local Ollama model, if the local profile is running and the configured model is downloaded

If a Groq key and local model are both available, Groq wins. If an OpenAI key is configured and Groq is not, OpenAI wins over local Ollama.

## 3. Local model setup

The optional Compose profile starts:

- `ollama`: Ollama server.
- `ollama-pull`: one-shot container that downloads the configured model.
- `ollama-models`: named volume that stores downloaded model data.

Default command:

```bash
docker compose --profile local-ai up --build
```

Default model: `qwen2.5:1.5b`, overridable with `OLLAMA_MODEL`.

The API checks Ollama's `/api/tags` endpoint and caches readiness checks for a short interval. If the service is not reachable or the model is not downloaded, the provider is treated as unavailable and the application continues without it.

## 4. Optional model uses

- Parse a sentence when the rule parser returns `unknown`.
- Choose an item from a bounded catalogue shortlist when deterministic matching is ambiguous.

For item selection, the model may only return an ID from the provided shortlist. The backend additionally checks that the utterance contains distinguishing evidence. A model guess that cannot be justified from the spoken words is rejected and the normal “Edhu?” clarification remains.

## 5. Current UI status

The current Settings screen reports whether a local model is ready and displays the command to start the profile. The codebase does **not** implement an in-app popup, download button, download progress or model lifecycle controls.

If a first-run local-model offer is added later, document it as a new UI feature and preserve the default no-key path. Do not describe it as already implemented.

## 6. Failure and fallback

- No provider: return no optional parse result; keep the rule parser's `unknown`.
- HTTP/provider/JSON failure: return `None`; retain the rule parser result.
- Local model still downloading or unavailable: do not call it.
- Invalid model output: clean/reject unsupported values.
- Model cannot safely distinguish catalogue variants: ask the owner.

## 7. Configuration

See `.env.example`. Never commit `.env` or real credentials.
