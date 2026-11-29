# Voice pipeline

## 1. Overview

The voice pipeline converts a shop owner's Tamil, English or Tanglish speech into a safe business response. The current default path uses browser speech recognition, backend normalization and parsing, catalogue matching, action handling, and browser speech synthesis.

## 2. Stage-by-stage mapping

| Stage | Input | Implementation | Output |
|---|---|---|---|
| Voice capture | Owner's speech | `web/src/screens/Talk.tsx` microphone controls | Recognition session |
| Speech recognition | Audio from microphone | `web/src/voice/stt.ts` | Transcript and up to two alternative hypotheses (three total recognition alternatives including primary) |
| Transcript selection | Primary transcript + alternatives | `api/app/actions.py::_best_guess()` | Best-fitting transcript for this shop |
| Text normalization | Tamil script / Tanglish / English text | `api/app/normalise.py` | Latin/Tanglish-normalized text, digits, fractions and canonical locations/sizes |
| Intent/entity parsing | Normalized sentence, pending state, known names | `api/app/parser_rules.py`; optional `parser_llm.py` only for `unknown` | Intent JSON |
| Catalogue resolution | Parsed item phrase and size | `api/app/matcher.py`, then guarded optional shortlist picker | Item, candidates or no match |
| Action handling | Intent + entities + matched item | `api/app/actions.py` | Immediate result, clarification or proposal |
| Persistence | Confirmed/recordable operation | SQLAlchemy models and `actions.py` | Database rows and updated balances |
| Response | Action result | `api/app/replies.py` and action/briefing functions | Tanglish `reply_ta` and English `reply_en` |
| Spoken output | Reply text | `web/src/voice/tts.ts` | Browser speech output when available |

## 3. Speech recognition

`web/src/voice/stt.ts` wraps `SpeechRecognition` / `webkitSpeechRecognition`.

- It starts with `ta-IN`.
- If the browser reports `language-not-supported`, it retries with `en-IN`.
- `interimResults` and `continuous` are disabled.
- `maxAlternatives` is set to 3.
- It rejects sessions shorter than one second and empty transcripts.
- It surfaces microphone-permission, no-speech and generic recognition errors.
- `Talk.tsx` exposes typed input as a fallback and switches to the typed input after two consecutive speech errors.

The current Talk screen uses this browser path. `POST /api/stt` exists for optional Whisper transcription, but the current frontend does not call it.

## 4. Transcript alternatives

The frontend sends the primary transcript and alternative hypotheses to `POST /api/interpret`. The API allows at most five alternatives in the request schema; the browser wrapper currently provides at most two alternatives in addition to the primary transcript.

`actions._best_guess()` scores each hypothesis using the rule parser and catalogue matching. The first browser hypothesis wins ties. This is intended to prefer the hypothesis that best fits the shop's known vocabulary.

## 5. Response and speech

Backend responses include `reply_ta` and `reply_en`. The UI shows both. `web/src/voice/tts.ts` chooses an available Tamil browser voice first, then an `en-IN` voice. If a Tamil voice is available, it speaks the Tanglish/Tamil reply; otherwise it speaks the English reply.

Google Cloud TTS is not used by this current frontend implementation.

## 6. Error handling

- Unsupported browser speech recognition: typed input is shown.
- Microphone denied: user-facing permission message.
- No speech or short recording: retry message; no action is submitted.
- API/network error: frontend shows a connection error.
- Unclear parser output: did-not-hear reply or clarification.
- Ambiguous catalogue match: “Edhu?” candidate list.
- Provider failure: rule-parser answer remains; optional model failure does not block the no-key path.

## 7. Source files

- `web/src/screens/Talk.tsx`
- `web/src/voice/stt.ts`
- `web/src/voice/tts.ts`
- `web/src/api.ts`
- `api/app/main.py`
- `api/app/actions.py`
- `api/app/normalise.py`
- `api/app/parser_rules.py`
- `api/app/parser_llm.py`
- `api/app/matcher.py`
- `api/app/replies.py`
