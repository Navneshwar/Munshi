# Demo script

Every reply below is what the app returned on 28 Nov (late night) with a freshly loaded sample shop and
no API keys, which is exactly what the judges run.
Run the steps in this order: later steps depend on earlier ones (stock numbers, the waiting request).

## Before the demo

- [ ] Fresh start: `docker compose down -v`, then `docker compose up --build` (no `.env`, no profile).
- [ ] Chrome, http://localhost:8080. Allow the microphone. Turn the volume up: replies are spoken by default.
- [ ] Settings -> **Load sample shop** -> back to Talk.
- [ ] Have the typed input ready as a fallback ("Type instead") in case the room is noisy.
- [ ] Phone with WhatsApp logged in, or WhatsApp Web open, for step 7.

## The story

"Murugan the mechanic comes to the counter. The owner is busy, hands full. Today every 'illa' at the
counter is a lost sale nobody remembers. Munshi remembers."

## Steps (full demo, about 4 minutes)

| # | Owner says (hold the mic) | Munshi says | Point to make |
|---|---|---|---|
| 1 | Murugan truck air filter kettaaru, illa | Murugan-ku Truck air filter illa-nu note pannitten. | Saved instantly, Undo for 10 s. No forms. |
| 2 | Godown-la irundhu anju box anchor bolt showcase-ku eduthutu vaa | Edhu? (buttons: 8 mm, 10 mm, 12 mm) | It never guesses a size. |
| 3 | 10 mm (or tap the button) | 5 box Anchor bolt 10 mm showcase-ku. Sari-ya? | Read-back before anything changes. |
| 4 | Sari | Seri, maathitten. Showcase-la 9, godown-la 15. | One transaction, new balances spoken. |
| 5 | Mukkal inch CPVC elbow theernduchu | Seri. Godown-la 10 irukku. | "Mukkal" = 3/4 inch, never swapped for 1 inch. |
| 6 | Innaikku enna order pannanum | 10 item order pannanum. 1 customer kaathirukkaanga. 850 rupees sales thirumbi varalaam. | The lost sale has a rupee value. Open **Today** to show it. |
| 7 | Ravi-ku anuppu | Ravi-ku order WhatsApp-la ready. | WhatsApp opens with the order typed. Nothing is sent without the owner. |
| 8 | (Stock tab -> Receive stock: Truck air filter, 4, Godown) | Customers to call: Murugan | The "illa" from step 1 comes back as a sale. |
| 9 | Innaikku enna order pannanum | … Murugan-ku call pannunga. | Munshi now says who to call. |
| 10 | Open **Requests** | Murugan's request shows "arrived" -> Mark called | Close the loop. |
| 11 | Open **More** -> Sales insights | Turned-away rupees, most-asked items | Every number comes from what the owner said. |

## 3-minute video cut (the submission video must be 3 minutes or less)

| Time | Show | Say over it |
|---|---|---|
| 0:00-0:20 | Title, then the counter story | The problem: every "illa" is a sale nobody remembers. |
| 0:20-0:40 | Step 1 | One sentence, saved. No typing. |
| 0:40-1:20 | Steps 2-4 | "Edhu?" never guesses a size; read-back before stock changes. |
| 1:20-1:40 | Step 5 | Tanglish fractions: mukkal = 3/4. |
| 1:40-2:20 | Steps 6-7 | Briefing with lost rupees; WhatsApp order drafted for Ravi. |
| 2:20-2:50 | Steps 8-9 | Stock arrives; Munshi says "Murugan-ku call pannunga". |
| 2:50-3:00 | Settings screen | Runs with no keys; one `docker compose up`. |

Record with no keys and no `local-ai` profile, so the video shows what the judges will see.

## Optional safety moments (if time allows)

| Owner says | Munshi says |
|---|---|
| (after step 3, instead of Sari) Thappu, moonu box | 3 box Anchor bolt 10 mm showcase-ku. Sari-ya? |
| Venaam | Seri, vittudren. |
| (a cough or "hmm") | Sariya kekkala, innoru thadava sollunga. |
| Anchor bolt 10 mm evlo irukku | Showcase-la 9, godown-la 15, mottham 24. |
| (right after a wrong "illa" note) Idha maranthudu | Seri, {item} note-a maranthutten. |
| Lorry filter evlo irukku -> tap Truck oil filter -> say it again | 1st time "Edhu?", 2nd time the answer: Munshi learned the shop's word. |
| Fan belt evlo irukku -> "A38" | "Edhu?" A38 / A42, then the A38 stock. Model codes are understood. |

## Good to know

- "You said" can show a slightly different sentence from what Chrome first heard: Chrome gives up to
  3 guesses and Munshi keeps the one that fits the shop.
- Saying exactly 50 does not trigger the "Anju-va, aimbadhu-va?" check; it only asks above 50.

## If something goes wrong

- Mic not picking up Tamil: use "Type instead" and type the same sentence. The same parser runs.
- Munshi misread a sentence: `docker compose logs api | grep HEARD` shows what it heard and understood.
- Page blank: `docker compose up --build` again; the shop data stays in the Docker volume.
