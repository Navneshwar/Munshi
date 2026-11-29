# Frontend screens and navigation

## 1. Application shell

`web/src/App.tsx` provides five bottom navigation destinations:

1. Talk (default)
2. Today
3. Requests
4. Stock
5. More (Business screen)

Settings is opened from the header and replaces the current screen content.

## 2. Talk

Source: `web/src/screens/Talk.tsx`.

- Hold-to-speak microphone control.
- Transcript display and transcript editing.
- Typed fallback.
- Tanglish reply and English translation.
- Browser speech toggle and replay/stop controls.
- Candidate buttons for ambiguous catalogue matches.
- Confirm / Change / Cancel controls for stock proposals.
- 10-second Undo for newly saved customer requests.

## 3. Today

Source: `web/src/screens/Today.tsx`.

- Daily briefing.
- Low-stock list.
- Turned-away requests and known/unknown request values.
- Callback reminders.
- Supplier-wise reorder groups.
- WhatsApp draft preview and open action.

## 4. Requests

Source: `web/src/screens/Requests.tsx`.

- Request customer/item/quantity/value/status.
- Arrival and called timestamps.
- Call link when a stored phone number exists.
- Mark called and Undo actions where permitted.

## 5. Stock

Source: `web/src/screens/Stock.tsx`.

- Search catalogue.
- Showcase, godown and total quantity.
- Low-stock indication.
- Manual stock receipt by item, quantity and location.
- Displays callbacks returned by the backend after receipt.

## 6. More / Business

Source: `web/src/screens/Business.tsx`.

- Sales insights based on request and movement records.
- Customer directory and request history.
- Supplier directory and associated stock items.

The screen labels include “Sales insights”, but the underlying data is not a sales ledger. It shows turned-away request values and operational counts.

## 7. Settings

Source: `web/src/screens/Settings.tsx`.

- Browser speech input capability.
- Browser speech output capability.
- OpenAI/Groq/local AI/Google TTS configuration status.
- Sample-shop loader.

Current Settings does not download a local model. It displays the Docker Compose command when local AI is not running.
