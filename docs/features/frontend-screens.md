# Frontend screens and navigation

## 1. Application shell

`web/src/App.tsx` provides these bottom navigation destinations:

1. Home (default)
2. Talk
3. Billing
4. Stock
5. Requests
6. People
7. Modules
8. Settings

Talk opens in a desktop side-by-side workspace with a draggable divider (50/50 by default). Both panes keep their own scrolling; the business screen remains mounted when Talk opens or closes. On narrow screens, Talk becomes a full-width single-panel view. Settings is also available from the header.

## 2. Talk

Source: `web/src/screens/Talk.tsx`.

- Tap to start and tap again to stop browser speech recognition; a cancel action discards the recording.
- Transcript display and transcript editing.
- Typed fallback.
- Tanglish reply and English translation.
- Browser speech toggle and replay/stop controls.
- Candidate buttons for ambiguous catalogue matches.
- Confirm / Change / Cancel controls for stock proposals.
- 10-second Undo for newly saved customer requests.

## 3. Home

Source: `web/src/screens/Today.tsx`.

- Daily briefing.
- Low-stock list.
- Turned-away requests and known/unknown request values.
- Callback reminders.
- Sales totals from posted bills, recent activity and current stock/customer-request priorities.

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

## 6. People and Modules

People source: `web/src/screens/People.tsx`. Modules source: `web/src/screens/Modules.tsx`.

- People supports customer and supplier add, edit, deactivate and contact details.
- Modules provides Catalogue, Purchasing, Payments & credit, and Import & export.

Home sales totals are based on posted bills. The separate `/insights` API reports demand and stock activity rather than sales revenue.

## 7. Settings

Source: `web/src/screens/Settings.tsx`.

- Shop name, browser speech input capability and browser speech output capability.
- Browser speech output capability.
- OpenAI/Groq/local AI/Google TTS configuration status.
- Sample-shop loader.

Current Settings does not download a local model. It displays the Docker Compose command when local AI is not running.