"""Invoice validation shared by typed and voice sales."""
import re
from decimal import Decimal


def require_hsn(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{6}", value):
        raise ValueError("A six-digit HSN code is required for every purchase and sale product. Edit the product first.")
    return value


def sale_price(product, tier):
    if tier not in ("retail", "wholesale"):
        raise ValueError("price tier must be retail or wholesale")
    value = product["wholesale_price" if tier == "wholesale" else "current_selling_price"]
    if value is None:
        raise ValueError(f"{tier.capitalize()} price is not set for {product['name']}. Edit the product first.")
    return Decimal(value)


def gst_rate(product, override):
    rate = Decimal(override if override is not None else product.get("tax_rate") or 0)
    if not rate.is_finite() or not 0 <= rate <= 100:
        raise ValueError("GST rate must be between 0 and 100")
    return rate
