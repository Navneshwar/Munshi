"""Every reply Munshi speaks: Tanglish (spoken) + English (shown underneath).
The Tamil lines must be checked by a fluent speaker before the demo."""
from decimal import Decimal


def _r(ta: str, en: str) -> dict:
    return {"reply_ta": ta, "reply_en": en}


def refused_saved(customer: str | None, item: str) -> dict:
    if customer:
        return _r(f"{customer}-ku {item} illa-nu note pannitten.",
                  f"Noted: {customer} asked for {item} we don't have.")
    return _r(f"{item} illa-nu note pannitten.", f"Noted: a customer asked for {item} we don't have.")


def move_readback(qty: int, unit: str, item: str, to: str, spoken: str | None = None) -> dict:
    """`spoken` ("1 box") is shown only when a configured conversion turned it into `qty` `unit`."""
    said = f" ({spoken})" if spoken else ""
    return _r(f"{qty} {unit}{said} {item} {to}-ku. Sari-ya?", f"Move {qty} {unit} of {item} to {to}{said}. OK?")


def unit_needs_conversion(item: str, spoken_unit: str, base_unit: str) -> dict:
    return _r(f"{item} {base_unit}-la count aagudhu, {spoken_unit}-la illa. Ethana {base_unit}-nu sollunga.",
              f"{item} is counted in {base_unit}, and I don't know how many {base_unit} are in one {spoken_unit}. "
              f"Please tell me the number of {base_unit}.")


def confirm_unclear() -> dict:
    return _r("Sari-nu sollunga confirm panna, vendaam-nu sollunga cancel panna.",
              "I wasn't sure if that was a yes or a no. Say 'sari' to confirm or 'vendaam' to cancel.")


def several_requests(summary_en: list[str]) -> dict:
    listing = "; ".join(f"{i}) {line}" for i, line in enumerate(summary_en, start=1))
    return _r("Indha sentence-la pala seyalgal irukku. Edhuvum innum pannala. Ovvonnaa thaniya sollunga.",
              f"I heard {len(summary_en)} separate requests: {listing}. I have not done any of them. "
              "Please say them one at a time.")


def big_number(qty: int, unit: str, item: str, to: str) -> dict:
    return _r(f"{qty} {unit}-a? {item} {to}-ku. Sari-ya?",
              f"Did you say {qty}? Move {qty} {unit} of {item} to {to}. OK?")


def large_quantity_check(qty, limit: int) -> dict:
    """Read-back prefix when a voice change has a quantity above the shop's "ask above" rule."""
    qty = f"{qty.normalize():f}"  # Decimal("60.000") -> "60"
    return _r(f"{qty}-a? Idhu {limit}-ku mela. Sariya-nu paarunga. ",
              f"Check the quantity: {qty} is more than {limit}. ")


def move_done(showcase: int, godown: int) -> dict:
    return _r(f"Seri, maathitten. Showcase-la {showcase}, godown-la {godown}.",
              f"Done. Showcase {showcase}, godown {godown}.")


def not_enough(location: str, have: Decimal) -> dict:
    have = Decimal(str(have)).normalize()
    return _r(f"{location}-la {have:f} thaan irukku.",
              f"Only {have:f} in the {location}.")


def shortage(godown: Decimal) -> dict:
    godown = Decimal(str(godown)).normalize()
    return _r(f"Seri. Godown-la {godown:f} irukku.",
              f"Noted. {godown:f} left in the godown.")


def stock_answer(showcase: Decimal, godown: Decimal) -> dict:
    showcase = Decimal(str(showcase)).normalize()
    godown = Decimal(str(godown)).normalize()
    total = showcase + godown

    return _r(
        f"Showcase-la {showcase:f}, godown-la {godown:f}, mottham {total:f}.",
        f"Showcase {showcase:f}, godown {godown:f}, total {total:f}.",
    )


def which_one() -> dict:
    return _r("Edhu?", "Which one?")


def not_in_catalogue() -> dict:
    return _r("Catalogue-la illa. Pudhu item-a add pannalaama?", "Not in the catalogue. Add it as a new item?")


def did_not_hear() -> dict:
    # not_understood: the counter rules could not use this sentence, so the app lets Ask Munshi (LLM) try it.
    return {**_r("Sariya kekkala, innoru thadava sollunga.", "I didn't hear clearly, please say it again."), "not_understood": True}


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


def ask_business() -> dict:
    """A report-style question; the app passes it to Ask Munshi. Shown only if Ask Munshi cannot answer."""
    return _r("Indha kelvi-ku Munshi AI venum. Ippo AI kidaikkala, konjam neram kazhichu kelunga.",
              "This question needs Munshi's AI, which is not available right now. Please ask again in a moment.")


def invalid_quantity() -> dict:
    return _r("Quantity positive whole number-aa sollunga.",
              "Quantity must be a positive whole number. Nothing was changed.")


def finance_summary(balance, sales, expenses, profit) -> dict:
    return _r(f"Capital balance ₹{balance:.2f}. Sales ₹{sales:.2f}. Expenses ₹{expenses:.2f}.",
              f"Capital balance ₹{balance:.2f}; sales ₹{sales:.2f}; expenses ₹{expenses:.2f}; profit on known costs ₹{profit:.2f}.")


def balances_summary(receivable, payable, customers, suppliers) -> dict:
    customer_text = ", ".join(f"{name} ₹{amount:.2f}" for name, amount in customers[:5]) or "none"
    supplier_text = ", ".join(f"{name} ₹{amount:.2f}" for name, amount in suppliers[:5]) or "none"
    return _r(f"Customers owe ₹{receivable:.2f}; suppliers-ku ₹{payable:.2f} kudukkanum.",
              f"Receivables ₹{receivable:.2f} ({customer_text}); payables ₹{payable:.2f} ({supplier_text}).")
