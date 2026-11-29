# Munshi — Deck notes

One section per slide. This is submission-facing content, not developer documentation.

Numbers are explicitly labelled as third-party directory estimates or internal prototype tests. Pilot targets are targets, not achieved results.

## 1. Title

**Munshi: every “illa” at the counter becomes a sale the shop can try to win back.**

A voice-first stock and customer-request assistant for small hardware and truck spare-parts shops. Owners can speak Tamil, English or Tanglish.

## 2. The problem and solution [required]

### Problem

- The owner serves customers, answers calls and checks stock at the same time. Their hands are often busy.
- When an item is unavailable, the shop says “illa” and the customer’s request can be forgotten.
- Stock is split between the showcase and godown; movements and shortages may not be recorded consistently.
- Reordering is often coordinated manually with suppliers.

These are the problem observations the product is designed around; do not present them as quantified research findings unless a separate source is added.

### Solution

The owner speaks a short sentence while serving a customer. Munshi records turned-away requests, stock movements and shortages; provides stock and reorder information; prepares supplier-wise WhatsApp order drafts; and identifies customers to call when requested stock arrives.

## 3. Who it is for, and how many [required]

### Primary users

Owners and staff of small hardware and truck spare-parts shops, especially Tamil-speaking owners who work at a busy counter and cannot always stop to type.

### Market context — hardware-store directory listings

- **India:** 509,797 hardware-store listings.
- **Tamil Nadu:** 23,531 hardware-store listings.
- **Reference date:** August 2025.
- **Source:** POI Data directory reports:
  - India: https://poidata.io/report/hardware-store/india
  - Tamil Nadu: https://poidata.io/report/hardware-store/india/tamil-nadu

**Qualification:** These are third-party directory/listing counts, not an official government census, verified active-shop count or estimate of the entire addressable market. The Tamil Nadu figure is a subset of the India figure. These figures refer to hardware stores; they do not separately quantify truck spare-parts shops.

No reliable source has been identified for the percentage of shops operating on paper or memory. That percentage is intentionally omitted rather than estimated.

## 4. What Munshi does — core flows

1. **Turned-away request:** “Murugan truck air filter kettaaru, illa.” Saves a customer request without changing stock. The UI offers a 10-second Undo.
2. **Stock movement:** “Godown-la irundhu anju box anchor bolt 10 mm showcase-ku eduthutu vaa.” Munshi reads the proposed movement back and changes stock only after confirmation.
3. **Shortage and stock questions:** A shortage sets showcase quantity to zero while leaving godown quantity unchanged; stock questions report showcase, godown and total balances.
4. **Briefing and supplier order:** The briefing lists low-stock items, waiting requests and callbacks. Supplier orders are prepared as WhatsApp drafts.
5. **Callback:** When an item's total stock changes from zero to above zero, its waiting requests become arrived and are shown for follow-up.

## 5. Demo

Follow `docs/demo-script.md`. The three-minute video cut is designed to show the key flow using the no-key default setup.

## 6. Safe by design

- Stock movement is proposed and read back before the owner confirms.
- The source quantity is checked when proposing and checked again at confirmation.
- Stock cannot become negative; the database also has a non-negative quantity constraint.
- A repeated confirmation with the same idempotency key does not apply the movement twice.
- Ambiguous catalogue matches produce an “Edhu?” choice rather than a silent selection.
- An optional LLM may only select from a catalogue shortlist, and its choice is accepted only when the spoken words distinguish it from nearby alternatives.
- Unclear speech produces a retry response; typed input is available.
- Unknown item prices remain unknown; Munshi does not invent a value.
- Customer phone numbers are optional and the model comment specifies that they are stored only with consent.
- WhatsApp is opened with a prepared message; Munshi does not send it automatically.

## 7. How it understands Tamil and Tanglish

Current implementation path:

Browser speech recognition (Tamil `ta-IN`, with English `en-IN` fallback if Tamil is unsupported) → transcript alternatives → Tamil-script replacement/transliteration → number, fraction, size and location normalization → rule parser → catalogue matching → clarification or proposal → owner confirmation → database operation → Tanglish and English reply → browser speech synthesis.

The rule parser is the default and does not need an API key. An optional Groq/OpenAI/local model is consulted only when the rule parser returns `unknown`; optional model output is validated before use.

The project test suite includes Tanglish variants and Tamil-script examples. Do not claim a general 47%→100% accuracy improvement or a field-study accuracy result unless the exact evaluation set, denominator and method are included with the result. Those figures are not established by the inspected implementation alone.

## 8. What it depends on, and what if it gets costly or stops [required]

| Component | Default / optional status | Failure or fallback |
|---|---|---|
| Browser Web Speech API | Default, no API key | Use “Type instead”; browser support and microphone permission are required |
| Backend `/api/stt` Whisper endpoint | Optional; requires `OPENAI_API_KEY`; not used by the current Talk screen | Current frontend continues to use browser speech recognition |
| Tamil/Tanglish normalization and rule parser | Default, local application code | This is the no-key understanding path |
| Groq / OpenAI parser | Optional; requires corresponding API key | If unavailable or call fails, the rule-parser result remains |
| Ollama local model (`qwen2.5:1.5b`) | Optional; no API key; started with `--profile local-ai` | If model is not ready, parser continues without it |
| Browser Speech Synthesis | Default spoken-reply path | Written Tanglish and English replies remain visible |
| Google TTS key | Listed in configuration/status, but no Google TTS call is wired into the current frontend | Do not describe Google TTS as an implemented active provider |
| WhatsApp click-to-chat | No WhatsApp API key | Order text is shown and can be copied/opened; user sends it |
| SQLite in Docker volume | Default local persistence | Data remains in the Docker volume until explicitly removed |

**Key line:** The default application can be started and used without API keys. Optional AI services are enhancements, not prerequisites.

## 9. Launch plan [required]

### Initial pilot

- **Pilot size:** 20 hardware and truck spare-parts shops in Tamil Nadu.
- **Pilot duration:** 8 weeks.
- **Onboarding:** Visit each shop, configure its catalogue with the owner, and observe a real counter-work period.
- **Baseline:** Record the first two weeks of each shop’s top-50-item stockout experience and the request/callback activity captured during the pilot.
- **Measure:** Track turned-away requests, follow-up attempts, callback conversions, known request value and stockouts in the top 50 items.

### Pilot targets — not achieved results

1. **Callback conversion:** Target at least 20% of eligible turned-away requests becoming sales after callback.
2. **Stock availability:** Target 30% fewer stockouts among each shop’s top 50 items compared with that shop’s first two weeks.
3. **Recovered-value estimate:**  
   `requests logged × share called back × share converted × average sale value`

   Use actual recorded values where available. If the item price is unknown, do not estimate that request’s value.
4. **Willingness to pay:** In week 8, ask each owner whether they would pay for Munshi and what price/plan would be acceptable. Pricing remains undecided until this validation.

### Distribution and growth

- Start with direct onboarding and observation in the pilot market.
- Test supplier referrals: suppliers may benefit from clearer, itemised WhatsApp order drafts and can introduce the tool to shops they serve.
- Expand through referrals within the same market streets.
- Keep Tamil as the first supported market language; consider other languages after validating the Tamil workflow.

## 10. What's next — not currently implemented

- A first-run in-app prompt offering optional local-model setup. The current app does **not** show this popup; Settings currently explains the Docker Compose command.
- In-app model download/progress management. Current local model setup is performed through Docker Compose and Ollama.
- Login and multiple shops.
- Hosted database and offline sync.
- Billing and GST.
- Demand forecasting.
- Voice-based item creation (the parser recognises `add_item`, but the action currently returns “not ready yet”).
- Production-grade multilingual speech support.

## 11. Team

The codebase identifies workstreams but does not contain the team members’ real names. Confirm names with the team before submission.

| Team member | Workstream / responsibility | Name |
|---|---|---|
| Person A | Backend and business logic | **[Confirm actual name]** |
| Person B | Frontend and user experience | **[Confirm actual name]** |
| Person C | Technical documentation and handoff | **[Confirm actual name]** |

Do not infer a person’s name from a GitHub repository owner or commit metadata without team confirmation.
