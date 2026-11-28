"""Every reply Munshi speaks: Tanglish (spoken) + English (shown underneath).
The Tamil lines must be checked by a fluent speaker before the demo."""


def _r(ta: str, en: str) -> dict:
    return {"reply_ta": ta, "reply_en": en}


def refused_saved(customer: str | None, item: str) -> dict:
    if customer:
        return _r(f"{customer}-ku {item} illa-nu note pannitten.",
                  f"Noted: {customer} asked for {item} we don't have.")
    return _r(f"{item} illa-nu note pannitten.", f"Noted: a customer asked for {item} we don't have.")


def move_readback(qty: int, unit: str, item: str, to: str) -> dict:
    return _r(f"{qty} {unit} {item} {to}-ku. Sari-ya?", f"Move {qty} {unit} of {item} to {to}. OK?")


def big_number(qty: int, unit: str, item: str, to: str) -> dict:
    return _r(f"{qty} {unit}-a? {item} {to}-ku. Sari-ya?",
              f"Did you say {qty}? Move {qty} {unit} of {item} to {to}. OK?")


def move_done(showcase: int, godown: int) -> dict:
    return _r(f"Seri, maathitten. Showcase-la {showcase}, godown-la {godown}.",
              f"Done. Showcase {showcase}, godown {godown}.")


def not_enough(location: str, have: int) -> dict:
    return _r(f"{location}-la {have} thaan irukku.", f"Only {have} in the {location}.")


def shortage(godown: int) -> dict:
    return _r(f"Seri. Godown-la {godown} irukku.", f"Noted. {godown} left in the godown.")


def stock_answer(showcase: int, godown: int) -> dict:
    total = showcase + godown
    return _r(f"Showcase-la {showcase}, godown-la {godown}, mottham {total}.",
              f"Showcase {showcase}, godown {godown}, total {total}.")


def which_one() -> dict:
    return _r("Edhu?", "Which one?")


def not_in_catalogue() -> dict:
    return _r("Catalogue-la illa. Pudhu item-a add pannalaama?", "Not in the catalogue. Add it as a new item?")


def did_not_hear() -> dict:
    return _r("Sariya kekkala, innoru thadava sollunga.", "I didn't hear clearly, please say it again.")


def callback(customer: str | None, item: str) -> dict:
    who = customer or "Customer"
    return _r(f"{who} kettha {item} vandhuduchu. Call pannunga.",
              f"The {item} {who} asked for has arrived. Please call them.")


def cancelled() -> dict:
    return _r("Seri, vittudren.", "OK, cancelled.")


def key_missing() -> dict:
    return _r("Indha feature-ku key set pannala.", "Key not set for this feature.")


def briefing_summary(low_count: int, waiting_count: int, value_inr: int = 0, callers: list[str] = ()) -> dict:
    """value_inr: known value of turned-away requests. callers: names of customers whose item has arrived."""
    ta = f"{low_count} item order pannanum. {waiting_count} customer kaathirukkaanga."
    en = (f"{low_count} item{'' if low_count == 1 else 's'} to reorder. "
          f"{waiting_count} customer{'' if waiting_count == 1 else 's'} waiting.")
    if value_inr:
        ta += f" {value_inr} rupees sales thirumbi varalaam."
        en += f" ₹{value_inr} of sales can be won back."
    if callers:
        ta += f" {', '.join(callers)}-ku call pannunga."
        en += f" Call {', '.join(callers)}."
    return _r(ta, en)


def order_ready(supplier: str) -> dict:
    return _r(f"{supplier}-ku order WhatsApp-la ready.", f"Order for {supplier} is ready on WhatsApp.")


def nothing_to_order(supplier: str) -> dict:
    return _r(f"{supplier}-ku order panna edhuvum illa.", f"Nothing to order from {supplier}.")


def no_pending() -> dict:
    return _r("Confirm panna edhuvum illa.", "Nothing waiting for confirmation.")


def forgot(item: str) -> dict:
    return _r(f"Seri, {item} note-a maranthutten.", f"OK, forgot the note about {item}.")


def nothing_to_forget() -> dict:
    return _r("Maraka edhuvum illa.", "Nothing recent to forget.")


def not_supported_yet() -> dict:
    return _r("Idhu innum ready illa.", "This is not ready yet.")
