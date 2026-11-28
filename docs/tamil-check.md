# Tamil check list

CLAUDE.md requires a fluent Tamil speaker to check every spoken line before the demo.
Source of truth: `api/app/replies.py`. Words in {braces} are filled in by the app.
Mark each row OK, or write the better wording in the last column; the backend will update `replies.py`.

## Spoken replies

| # | When | Tanglish (spoken) | English (shown) | OK? | Better wording |
|---|---|---|---|---|---|
| 1 | Request saved | {customer}-ku {item} illa-nu note pannitten. | Noted: {customer} asked for {item} we don't have. | | |
| 2 | Request saved, no name | {item} illa-nu note pannitten. | Noted: a customer asked for {item} we don't have. | | |
| 3 | Move read-back | {qty} {unit} {item} {to}-ku. Sari-ya? | Move {qty} {unit} of {item} to {to}. OK? | | |
| 4 | Number above 50 | {qty} {unit}-a? {item} {to}-ku. Sari-ya? | Did you say {qty}? Move ... OK? | | |
| 5 | Move done | Seri, maathitten. Showcase-la {n}, godown-la {n}. | Done. Showcase {n}, godown {n}. | | |
| 6 | Not enough stock | {location}-la {n} thaan irukku. | Only {n} in the {location}. | | |
| 7 | Shortage | Seri. Godown-la {n} irukku. | Noted. {n} left in the godown. | | |
| 8 | Stock answer | Showcase-la {n}, godown-la {n}, mottham {total}. | Showcase {n}, godown {n}, total {total}. | | |
| 9 | Which one | Edhu? | Which one? | | |
| 10 | Not in catalogue | Catalogue-la illa. Pudhu item-a add pannalaama? | Not in the catalogue. Add it as a new item? | | |
| 11 | Did not hear | Sariya kekkala, innoru thadava sollunga. | I didn't hear clearly, please say it again. | | |
| 12 | Callback | {customer} kettha {item} vandhuduchu. Call pannunga. | The {item} {customer} asked for has arrived. Please call them. | | |
| 13 | Cancelled | Seri, vittudren. | OK, cancelled. | | |
| 14 | Key missing | Indha feature-ku key set pannala. | Key not set for this feature. | | |
| 15 | Briefing | {n} item order pannanum. {n} customer kaathirukkaanga. | {n} items to reorder. {n} customers waiting. | | |
| 16 | Order ready | {supplier}-ku order WhatsApp-la ready. | Order for {supplier} is ready on WhatsApp. | | |
| 17 | Nothing to order | {supplier}-ku order panna edhuvum illa. | Nothing to order from {supplier}. | | |
| 18 | Nothing to confirm | Confirm panna edhuvum illa. | Nothing waiting for confirmation. | | |
| 19 | Not built yet (add item) | Idhu innum ready illa. | This is not ready yet. | | |
| 20 | Forgot a note | Seri, {item} note-a maranthutten. | OK, forgot the note about {item}. | | |
| 21 | Nothing to forget | Maraka edhuvum illa. | Nothing recent to forget. | | |
| 22 | Briefing, money part | {n} rupees sales thirumbi varalaam. | ₹{n} of sales can be won back. | | |
| 23 | Briefing, who to call | {names}-ku call pannunga. | Call {names}. | | |

Already noticed: after every waiting customer has been handled, row 15 says "0 customer kaathirukkaanga".
Please suggest a better line for zero (or the backend can leave that part out).

## Words Munshi listens for

Please also check these are how an owner would really say it, and add common variants.
Spelling variants are matched by sound ("theernthuchu" = "theernduchu"), so list different *words*, not
different spellings.

| Meaning | Words the parser knows | Missing variants? |
|---|---|---|
| Turned away | illa + kettaar / kettaaru / kettaanga / kekkuraanga / asked | |
| Move | eduthutu vaa, kondu vaa, move | |
| Ran out | theernduchu, theerndhu pochu, khatam, finished, out of stock | |
| How many | evlo irukku, irukka, how many, stock enna | |
| Briefing | enna order, order pannanum, briefing, innaikku enna | |
| Send order | {supplier}-ku anuppu, send | |
| Yes | sari, seri, aama, ok, okay, confirm | |
| No | venaam, venam, vendam, vendaam, thappu, cancel, illa, illai | |
| Forget | maranthudu, forget | |
| Numbers | onnu, rendu, moonu, naalu, anju, aaru, ezhu, ettu, ombodhu, pathu, aimbadhu | |
| Fractions | kaal (1/4), arai (1/2), mukkal (3/4) | |
| Places | godown-la, store-la (godown); showcase-ku, munnadi (showcase) | |

Checked by: ______________  Date: ________
