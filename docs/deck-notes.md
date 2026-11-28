# Deck notes (one section per slide)

Draft content for the slides. The submission page asks the deck to cover four things; each is marked
**[required]** below. Numbers about the market or shops need a source before they go on a slide;
anything marked [source?] is a gap to fill or cut. Never put a number on a slide without a source.

## 1. Title

Munshi: every "illa" at the counter becomes a sale you can win back.
Voice stock assistant for small hardware and truck spare-parts shops. Tamil, English, Tanglish.

## 2. The problem and the solution **[required: problem and solution]**

Problem:
- The owner serves customers, answers the phone and checks stock at the same time. Hands are busy.
- When a customer asks for something that is out of stock, the shop says "illa" and the request is forgotten.
- Stock sits in two places (showcase and godown); nobody writes down moves or shortages.
- Reorders to suppliers are made from memory over WhatsApp calls.

Solution: the owner says one sentence while serving; Munshi keeps the record, says what to reorder,
drafts the WhatsApp order and says who to call back when the item arrives.

## 3. Who it is for, and how many **[required: users and how many]**

A Tamil-speaking owner of a small hardware and truck spare-parts shop. Not a typist, not a spreadsheet user.
Speaks in mixed Tamil and English ("Mukkal inch CPVC elbow theernduchu").

- [source?] Number of small hardware / auto-parts shops in Tamil Nadu, then India.
- [source?] Share of them that run on paper or memory.
- The same pattern fits any small counter shop with a stock room: electricals, paints, pipes, tyres.

## 4. What Munshi does (the 5 flows)

1. Turned-away request: "Murugan truck air filter kettaaru, illa." Saved instantly.
2. Stock move: "Godown-la irundhu anju box anchor bolt showcase-ku eduthutu vaa." Read back, then saved.
3. Shortage and stock questions: "theernduchu", "evlo irukku".
4. Morning briefing with lost sales in rupees and who to call, then "Ravi-ku anuppu" opens WhatsApp.
5. Callback: when the item arrives, Munshi says who to call.

## 5. Demo

Live, following `docs/demo-script.md` (3-minute cut for the video).

## 6. Safe by design

- Read-back before any stock change; nothing is saved until the owner says "sari".
- "Edhu?" with buttons when an item is unclear; a size or model code is never changed or guessed.
- Even an AI model's choice is accepted only if the owner's words tell that item apart from the others.
- "Sariya kekkala" instead of guessing when speech is unclear; typing opens after 2 misses.
- Quantity check above 50 or above what the source has.
- "Idha maranthudu" forgets a wrong note; Munshi learns the shop's own words after an "Edhu?" choice.
- Stock never goes negative; moves happen in one transaction; confirming twice changes nothing.
- Rupee values come only from the catalogue price; unknown prices are shown as unknown.

## 7. How it understands Tanglish

speech (Chrome, top 3 guesses) -> Tamil script spelled in English letters -> numbers, fractions, places
-> rule parser -> catalogue match -> read-back -> confirm -> database transaction -> spoken reply.

- A shop's vocabulary is closed (its items, codes, sizes, customers, suppliers), so Munshi always asks
  "which thing I know is closest to what I heard?" instead of trying to understand any sentence.
- Spellings are compared by sound: "theernduchu", "theernthuchu", "thernduchu" are one word.
- Of Chrome's 3 guesses, the one that fits the shop is used ("hand belt 838" -> "fan belt A38").
- Measured on test sentences written in Tanglish and Tamil script: 47% -> 100% understood after
  sound matching; Tamil-script sentences 8/12 -> 12/12 on a fresh set. (Our own test sentences, not a
  field study; say so on the slide.)

## 8. What it depends on, and what if it gets costly or stops **[required]**

| Depends on | Cost | If it gets costly or stops working |
|---|---|---|
| Chrome's speech recognition (Google, in the browser) | free | "Type instead" uses the same parser. Next: Sarvam or Wispr Flow speech API, or a local model. |
| Browser voice for spoken replies | free | Replies are always shown as text too. |
| Rule parser + catalogue matching (our code) | free, runs locally | Nothing external; this is the default path. |
| Optional Groq or OpenAI model | Groq free tier; OpenAI paid | Any failure or limit falls back to the rules; nothing breaks. |
| Optional local model (Ollama, `qwen2.5:1.5b`) | free, ~4.5 GB download, ~3 s per sentence | Works offline; switch off any time. |
| WhatsApp click-to-chat link | free, no WhatsApp API | The order text is shown on screen to copy. |
| SQLite database on the shop's own machine | free | No cloud database; data stays with the owner. |

Key line: **every paid or external service is optional, and the app keeps working without it.**

## 9. Launch plan **[required: how you will reach first users and grow]**

Draft, for the team to decide and fill in:
1. First users: [n] shops we can visit in person (relatives, local market street). Set up the catalogue
   with the owner in one sitting; watch one busy hour at the counter.
2. Measure in the pilot: turned-away requests recorded per week, rupee value won back through callbacks.
3. Reach more shops through suppliers: one supplier (like "Ravi") serves many shops and gets cleaner
   WhatsApp orders, so suppliers have a reason to recommend Munshi.
4. Grow by word of mouth in the same market street; Tamil first, then other languages.
5. [Pricing idea, to decide] free for one shop; paid for multi-shop or supplier features.

## 10. What's next (not built in the prototype)

- Better Tamil and Tanglish speech recognition (Sarvam or Wispr Flow API), with Chrome as the free fallback.
- Login and multiple shops (hosted database).
- Offline use and sync.
- Billing and GST.
- Demand forecasting from the turned-away requests.
- Adding new items by voice.

## 11. Team

[Names and roles]
