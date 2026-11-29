# Tamil and Tanglish review checklist

## Review status

**Status: pending fluent-speaker sign-off.**

The source of truth for spoken reply templates is `api/app/replies.py`. Tamil-script word mappings and transliteration rules are also present in `api/app/normalise.py`. The parser's recognized vocabulary is in `api/app/parser_rules.py`.

This checklist is a review aid. Do not mark the Tamil as approved until a fluent Tamil speaker has listened to the spoken output in the application and checked the context, register and pronunciation.

## Spoken replies

| # | When | Tanglish currently generated | English shown | Review |
|---|---|---|---|---|
| 1 | Request saved with customer | `{customer}-ku {item} illa-nu note pannitten.` | Noted: {customer} asked for {item} we don't have. | Pending fluent-speaker review |
| 2 | Request saved without customer | `{item} illa-nu note pannitten.` | Noted: a customer asked for {item} we don't have. | Pending |
| 3 | Move read-back | `{qty} {unit} {item} {to}-ku. Sari-ya?` | Move {qty} {unit} of {item} to {to}. OK? | Pending |
| 4 | Large quantity check | `{qty} {unit}-a? {item} {to}-ku. Sari-ya?` | Did you say {qty}? Move ... OK? | Pending |
| 5 | Move completed | `Seri, maathitten. Showcase-la {n}, godown-la {n}.` | Done. Showcase {n}, godown {n}. | Pending |
| 6 | Not enough stock | `{location}-la {n} thaan irukku.` | Only {n} in the {location}. | Pending |
| 7 | Shortage | `Seri. Godown-la {n} irukku.` | Noted. {n} left in the godown. | Pending |
| 8 | Stock answer | `Showcase-la {n}, godown-la {n}, mottham {total}.` | Showcase {n}, godown {n}, total {total}. | Pending |
| 9 | Ambiguous item | `Edhu?` | Which one? | Pending |
| 10 | Item not in catalogue | `Catalogue-la illa. Pudhu item-a add pannalaama?` | Not in the catalogue. Add it as a new item? | Pending |
| 11 | Speech unclear | `Sariya kekkala, innoru thadava sollunga.` | I didn't hear clearly, please say it again. | Pending |
| 12 | Callback | `{customer} kettha {item} vandhuduchu. Call pannunga.` | The {item} {customer} asked for has arrived. Please call them. | Pending |
| 13 | Cancelled | `Seri, vittudren.` | OK, cancelled. | Pending |
| 14 | Key missing | `Indha feature-ku key set pannala.` | Key not set for this feature. | Pending |
| 15 | Briefing | `{n} item order pannanum. {n} customer kaathirukkaanga.` | {n} items to reorder. {n} customers waiting. | Pending |
| 16 | Order ready | `{supplier}-ku order WhatsApp-la ready.` | Order for {supplier} is ready on WhatsApp. | Pending |
| 17 | Nothing to order | `{supplier}-ku order panna edhuvum illa.` | Nothing to order from {supplier}. | Pending |
| 18 | Nothing to confirm | `Confirm panna edhuvum illa.` | Nothing waiting for confirmation. | Pending |
| 19 | Not implemented | `Idhu innum ready illa.` | This is not ready yet. | Pending |
| 20 | Forgot a note | `Seri, {item} note-a maranthutten.` | OK, forgot the note about {item}. | Pending |
| 21 | Nothing to forget | `Maraka edhuvum illa.` | Nothing recent to forget. | Pending |
| 22 | Briefing value | `{n} rupees sales thirumbi varalaam.` | ₹{n} of sales can be won back. | Pending |
| 23 | Callback names | `{names}-ku call pannunga.` | Call {names}. | Pending |

### Zero waiting customers

`briefing_summary()` currently always includes the waiting-customer count, including zero. A fluent speaker should recommend whether the zero-count clause should be omitted or rephrased. No change is made without review.

## Tamil-script normalization review

Please review the mappings in `api/app/normalise.py`, especially:

- Customer request and refusal verbs.
- Stock movement verbs and location suffixes.
- Shortage expressions.
- Stock questions and briefing phrases.
- Yes / no / cancellation / forget expressions.
- Number words and fractions.
- Product loanwords and model codes.

The implementation has explicit whole-word mappings and a fallback letter-by-letter transliterator. A mapping that is linguistically inaccurate can affect parsing, not just pronunciation.

## Parser vocabulary currently represented

| Meaning | Current examples in parser/tests | Reviewer notes |
|---|---|---|
| Turned away | `illa`, `illai`, `kettaar`, `kettaaru`, `kettaanga`, `kekkuraanga`, `asked` | Add genuinely different spoken forms, not spelling-only variants |
| Move | `eduthutu vaa`, `kondu vaa`, `move`, `shift` | Check colloquial forms and politeness variants |
| Ran out | `theernduchu`, `theerndhu pochu`, `khatam`, `finished`, `out of stock`, `kaali` | Check local usage |
| How many / stock | `evlo`, `evvalo`, `evalo`, `evvalavu`, `ethana`, `irukka`, `how many`, `how much`, `stock enna` | Check common question forms |
| Briefing | `enna order`, `order pannanum`, `briefing`, `innaikku enna` | Check natural phrasing |
| Send order | `anuppu`, `send`, supplier name | Check name suffixes such as `-ku` |
| Yes | `sari`, `seri`, `aama`, `aamam`, `ok`, `okay`, `confirm` | Check contextual usage |
| No | `illa`, `illai`, `venaam`, `venam`, `vendam`, `vendaam`, `thappu`, `cancel` | “No” is only treated as proposal rejection while a proposal is pending |
| Forget | `maranthudu`, `forget` | Check natural imperative variants |
| Numbers | `onnu`, `oru`, `rendu`, `moonu`, `naalu`, `anju`, `aaru`, `ezhu`, `ettu`, `ombodhu`, `pathu`, `aimbadhu` | Confirm regional variants |
| Fractions | `kaal` (1/4), `arai` (1/2), `mukkal` (3/4) | Confirm product-size phrasing |
| Locations | `godown`, `store`, `showcase`, `munnadi` and suffix forms | Confirm real counter usage |

## Sign-off

- Fluent Tamil reviewer: **[Name required]**
- Date reviewed: **[Date required]**
- Review performed against: `api/app/replies.py`, `api/app/normalise.py`, `api/app/parser_rules.py`
- Spoken output listened to in the running app: **[Yes / No]**
- Outstanding corrections: **[List or None]**

Do not change this status to approved until the reviewer completes the sign-off.
