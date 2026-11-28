# Deck notes (one section per slide)

Draft content for the slides. Numbers about the market or shops need a source before they go on a
slide; anything marked [source?] is a gap to fill or cut.

## 1. Title

Munshi: every "illa" at the counter becomes a sale you can win back.
Voice stock assistant for small hardware and truck spare-parts shops. Tamil, English, Tanglish.

## 2. The problem

- The owner serves customers, answers the phone and checks stock at the same time. Hands are busy.
- When a customer asks for something that is out of stock, the shop says "illa" and the request is forgotten.
- Stock sits in two places (showcase and godown); nobody writes down moves or shortages.
- Reorders to suppliers are made from memory over WhatsApp calls.
- [source?] Any figure on the number of small hardware shops or lost sales.

## 3. Who it is for

A Tamil-speaking owner of a small hardware and truck spare-parts shop. Not a typist, not a spreadsheet user.
Speaks in mixed Tamil and English ("Mukkal inch CPVC elbow theernduchu").

## 4. What Munshi does (the 5 flows)

1. Turned-away request: "Murugan truck air filter kettaaru, illa." Saved instantly.
2. Stock move: "Godown-la irundhu anju box anchor bolt showcase-ku eduthutu vaa." Read back, then saved.
3. Shortage and stock questions: "theernduchu", "evlo irukku".
4. Morning briefing and supplier order: "Innaikku enna order pannanum?" then "Ravi-ku anuppu" opens WhatsApp.
5. Callback: when the item arrives, Munshi says who to call.

## 5. Demo

Live, following `docs/demo-script.md`.

## 6. Safe by design

- Read-back before any stock change; nothing is saved until the owner says "sari".
- "Edhu?" with buttons when an item is unclear; a size is never changed silently.
- "Sariya kekkala" instead of guessing when speech is unclear; typing opens after 2 misses.
- Quantity check above 50 or above what the source has.
- "Idha maranthudu" forgets a wrong note; Munshi learns the shop's own words after an "Edhu?" choice.
- Stock never goes negative; moves happen in one transaction; confirming twice changes nothing.
- Rupee values come only from the catalogue price; unknown prices are shown as unknown.

## 7. How it works

speech -> normalise Tamil numbers, fractions, places -> rule parser (LLM optional) -> fuzzy item match
-> read-back -> confirm -> database transaction -> spoken reply.

- Works with no API keys at all: Chrome speech recognition, a keyword parser, browser voice.
- Optional OpenAI key adds an LLM parser; if it fails, the rule parser takes over.
- WhatsApp through a click-to-chat link: no WhatsApp API, no cost, owner always presses send.
- Stack: React + TypeScript, FastAPI, SQLite, Docker. One command to run.

## 8. What's next (not built in the prototype)

- Login and multiple shops.
- Offline use and sync.
- Billing and GST.
- Demand forecasting from the turned-away requests.
- Adding new items by voice.
- Optional Google voice and Whisper speech input (keys are detected, not wired in the prototype).

## 9. Team

[Names and roles]
