# Voice pipeline

## Capture and transcription

When the configured server STT provider has a key, Talk records a short clip and transcribes it on the server first. If the key is missing, Talk uses the browser Web Speech API. If server transcription fails during a recording, the next microphone attempt uses browser speech; typing remains available. Browser recognition requests Tamil (`ta-IN`) first, retries in English (`en-IN`) if Tamil is unsupported, shows interim transcript text, and waits for the owner to stop recording. Empty and sub-second recordings are rejected.

If Web Speech is unavailable, Talk records a short clip with `MediaRecorder` and sends it to the API. Browser echo cancellation, noise suppression and automatic gain control are requested. Clips are limited to 29 seconds so they fit the synchronous provider path. Microphone denial, unsupported recording, transcription errors and empty transcripts return a typed-input fallback.

The server ASR provider is selected with `VOICE_STT_PROVIDER`:

| Provider | Configuration | Use |
|---|---|---|
| Groq | `GROQ_API_KEY`, optional `GROQ_STT_MODEL` (default `whisper-large-v3-turbo`) | Development server fallback; Tamil is requested by default |
| ElevenLabs | `ELEVENLABS_API_KEY`, optional `ELEVENLABS_STT_MODEL` (default `scribe_v3`), `VOICE_STT_PROVIDER=elevenlabs` | Alternative server fallback |
| Sarvam | `SARVAM_API_KEY`, `VOICE_STT_PROVIDER=sarvam` | Enable only for demo/final testing |
| OpenAI Whisper | `OPENAI_API_KEY`, `VOICE_STT_PROVIDER=openai` | Optional alternative |

Browser recognition and typed input work without any provider key. Provider credentials stay on the API server.

## Understanding and safe actions

Recognized or typed text is sent to `POST /api/interpret`, where Tamil/Tanglish normalization, deterministic parsing and shop-scoped product resolution run before an action. Voice covers stock questions, transfers, shortages, receipts, sales, turned-away requests, product/contact creation, supplier order drafts, briefings, payment recording, customer/supplier outstanding-balance queries, and proposing weekly or monthly customer credit limits. Ambiguous products return candidates; incomplete requests ask for missing details. Consequential voice actions return a proposal and wait for Confirm or Cancel. The frontend creates an idempotency key for each voice turn and reuses it on retry, preventing a retried request from creating a second proposal or customer request.

The deterministic parser is the no-key path. Optional parser providers are tried in order: Groq, Gemini, OpenAI, then a ready local Ollama model. Provider failures fall through; none of these models writes to the database. Every mutation is executed by the existing module service or guarded voice workflow.

## Replies

The interface shows the recognized transcript, Tanglish reply and English translation. Spoken replies use the browser's speech synthesis, preferring an available Tamil voice and falling back to an English voice. If the browser has no speech synthesis, the written reply remains available.

Krisp credentials alone do not enable audio cleanup: Krisp's real-time audio SDK/API is not part of the current capture path. The recorded-audio fallback uses the browser's built-in audio processing constraints.

## Source files

- `web/src/screens/Talk.tsx`
- `web/src/voice/stt.ts`
- `web/src/voice/tts.ts`
- `web/src/api.ts`
- `api/app/main.py`
- `api/app/postgres_api.py`
- `api/app/parser_rules.py`
- `api/app/parser_llm.py`
- `api/app/normalise.py`
- `api/app/matcher.py`
