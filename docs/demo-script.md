# Demo script (about 4 minutes)

Every reply below is what the app returned on 28 Nov with a freshly loaded sample shop.
Run the steps in this order: later steps depend on earlier ones (stock numbers, the waiting request).

## Before the demo

- [ ] Fresh start: `docker compose down -v`, then `docker compose up --build`.
- [ ] Chrome, http://localhost:8080. Allow the microphone. Turn the volume up.
- [ ] Settings -> **Load sample shop** -> back to Talk.
- [ ] Have the typed input ready as a fallback ("Type instead") in case the room is noisy.
- [ ] Phone with WhatsApp logged in, or WhatsApp Web open, for step 6.

## The story

"Murugan the mechanic comes to the counter. The owner is busy, hands full. Today every 'illa' at the
counter is a lost sale nobody remembers. Munshi remembers."

## Steps

| # | Owner says (hold the mic) | Munshi says | Point to make |
|---|---|---|---|
| 1 | Murugan truck air filter kettaaru, illa | Murugan-ku Truck air filter illa-nu note pannitten. | Saved instantly, Undo for 10 s. No forms. |
| 2 | Godown-la irundhu anju box anchor bolt showcase-ku eduthutu vaa | Edhu? (buttons: 8 mm, 10 mm, 12 mm) | It never guesses a size. |
| 3 | 10 mm (or tap the button) | 5 box Anchor bolt 10 mm showcase-ku. Sari-ya? | Read-back before anything changes. |
| 4 | Sari | Seri, maathitten. Showcase-la 9, godown-la 15. | One transaction, new balances spoken. |
| 5 | Mukkal inch CPVC elbow theernduchu | Seri. Godown-la 10 irukku. | "Mukkal" = 3/4 inch, never swapped for 1 inch. |
| 6 | Innaikku enna order pannanum | 10 item order pannanum. 1 customer kaathirukkaanga. | Open **Today**: low stock, turned-away value in rupees. |
| 7 | Ravi-ku anuppu | Ravi-ku order WhatsApp-la ready. | WhatsApp opens with the order typed. Nothing is sent without the owner. |
| 8 | (Stock tab -> Receive stock: Truck air filter, 4, Godown) | Customers to call: Murugan | The "illa" from step 1 comes back as a sale. |
| 9 | Open **Requests** | Murugan's request shows "arrived" -> Mark called | Close the loop. |
| 10 | Open **More** -> Sales insights | Turned-away rupees, most-asked items | Every number comes from what the owner said. |

## Optional safety moments (if time allows)

| Owner says | Munshi says |
|---|---|
| (after step 3, instead of Sari) Thappu, moonu box | 3 box Anchor bolt 10 mm showcase-ku. Sari-ya? |
| Venaam | Seri, vittudren. |
| (a cough or "hmm") | Sariya kekkala, innoru thadava sollunga. |
| Anchor bolt 10 mm evlo irukku | Showcase-la 9, godown-la 15, mottham 24. |
| (right after a wrong "illa" note) Idha maranthudu | Seri, {item} note-a maranthutten. |
| Lorry filter evlo irukku -> tap Truck oil filter -> say it again | 1st time "Edhu?", 2nd time the answer: Munshi learned the shop's word. |

## Avoid during the demo

- Saying exactly 50 does not trigger the "Anju-va, aimbadhu-va?" check; it only asks above 50.

## If something goes wrong

- Mic not picking up Tamil: use "Type instead" and type the same sentence. The same parser runs.
- Page blank: `docker compose up --build` again; the shop data stays in the Docker volume.
