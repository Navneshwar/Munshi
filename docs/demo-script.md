# Demo script

This script is based on the current source implementation and sample shop in `api/app/sample_data.py`. Sample names and phone numbers are fictional.

The intended judge setup is the default Docker Compose profile with no `.env` file and no API keys. The optional `local-ai` profile must not be started for the no-key baseline demo.

## Before the demo

1. Start Docker Desktop / Docker Engine.
2. From the repository root, reset the demo database only if you want a clean sample run:
   ```bash
   docker compose down -v
   docker compose up --build
   ```
   **Warning:** `down -v` deletes the named application data volume. Do not run it if you need to preserve existing shop data.
3. Open `http://localhost:8080` in Chrome and allow microphone access.
4. Open **Settings → Load sample shop**. The loader is idempotent: if a shop is already present, it does not load the sample data again.
5. Return to **Talk**. Keep **Type instead** ready in case the room is noisy or browser speech recognition is unavailable.
6. Turn up the volume if demonstrating browser speech replies.

## Story

“Murugan the mechanic comes to the counter. The owner is busy, hands full. Today every ‘illa’ at the counter is a lost sale nobody remembers. Munshi remembers.”

## Full demo (about 4 minutes)

Run these steps in order. Later steps depend on the request and stock changes made earlier.

| # | Owner says / does | Expected Munshi behaviour | Point to make |
|---|---|---|---|
| 1 | “Murugan truck air filter kettaaru, illa” | Saves a turned-away request. The reply is shown in Tanglish and English; the UI offers Undo for 10 seconds. | A refused request is recorded without changing inventory. |
| 2 | “Godown-la irundhu anju box anchor bolt showcase-ku eduthutu vaa” | If the item is ambiguous, Munshi asks “Edhu?” and offers size choices. Select **10 mm**. | Munshi does not silently guess a size. |
| 3 | “Sari” | Munshi confirms the pending proposal and reports updated balances. With the sample data, the 10 mm anchor bolt balances become showcase 9 and godown 15. | Read-back and confirmation precede the stock write. |
| 4 | “Mukkal inch CPVC elbow theernduchu” | Marks showcase quantity as zero and reports the godown quantity. | `mukkal` is normalized to 3/4 inch; godown stock is not changed. |
| 5 | “Innaikku enna order pannanum” | Gives the briefing: low-stock count, waiting-customer count and known turned-away request value. The sample scenario has 10 low-stock items and one waiting customer; the request value is ₹850. | The value is derived from the sample catalogue price, not guessed. |
| 6 | “Ravi-ku anuppu” | Prepares a supplier-specific WhatsApp order draft. Review the text and open WhatsApp. | WhatsApp opens with a draft; the owner must send it. |
| 7 | **Stock → Receive stock**: Truck air filter, quantity 4, location Godown | The zero-stock item receives stock. The waiting Murugan request changes to `arrived` and appears as a callback. | Arrival is linked to the earlier turned-away request. |
| 8 | Return to **Today** or open **Requests** | The callback is visible; mark the request called after demonstrating the follow-up. | Munshi closes the loop from unmet demand to follow-up. |
| 9 | **More → Sales insights** | Shows turned-away request counts and known catalogue value, called-back requests/value, shortages, deliveries and most-asked items. | These are request and stock-record insights. Munshi does not record actual bills or sales. |

## Three-minute video cut

| Time | Show | Say |
|---|---|---|
| 0:00–0:20 | Title and counter story | Every “illa” can be a lost sale nobody remembers. |
| 0:20–0:40 | Turned-away request | One sentence records the request; Undo is available briefly. |
| 0:40–1:20 | Stock movement and confirmation | Munshi asks which size when needed and reads back before changing stock. |
| 1:20–1:40 | Shortage with “mukkal” | Tamil fractions are normalized; 3/4 inch is not silently changed to 1 inch. |
| 1:40–2:15 | Today briefing and WhatsApp draft | Shows reorder needs and request value; prepares a supplier-specific WhatsApp draft. |
| 2:15–2:45 | Receive stock and callback | Stock arrival changes the waiting request to arrived. |
| 2:45–3:00 | Settings / no-key setup | The default application runs without API keys. |

## Optional safety moments

- Change the proposed quantity with “Thappu, moonu box” and show that Munshi reads back the revised quantity.
- Say “Venaam” to cancel a pending proposal.
- Ask an unclear stock question and show the “Edhu?” candidate chooser.
- Ask for “fan belt” without a model code; Munshi should not choose A38 or A42 without distinguishing evidence.
- Ask for stock and show showcase, godown and total.

## Troubleshooting

- **Microphone not picking up speech:** check Chrome microphone permission; use **Type instead**.
- **Speech recognition unsupported:** the UI offers typed input.
- **Unexpected parser result:** inspect `docker compose logs api` and search for `HEARD`.
- **Page unavailable:** check Docker Desktop is running, then inspect `docker compose ps` and `docker compose logs`.
- **Need a clean sample state:** only if safe to delete current local demo data, run `docker compose down -v`, then `docker compose up --build`, and load the sample shop again.

## Implementation notes for the presenter

- Browser speech recognition is the active default path. The backend has a separate optional `/api/stt` Whisper endpoint, but the current Talk screen does not call it.
- Browser Speech Synthesis is used for spoken replies.
- The optional Ollama model is enabled by a separate Compose profile; it is not required for this demo.
- `add_item` is recognized by the parser but the current action returns “not ready yet”; do not present voice-based item creation as a completed feature.
