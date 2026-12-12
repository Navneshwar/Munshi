"""Ask Munshi's 'ask anything' tool: the model writes one SELECT over this shop's data.

Guards (all of them, every time):
- one statement, SELECT or WITH only; no writes, no catalog or schema-qualified names, no functions
  that reach outside the database;
- every allowed table is replaced by a CTE that holds only this shop's rows, so the query cannot see
  another shop; tables that are not allowed are refused by name;
- runs in a READ ONLY transaction with a 3 s statement timeout and at most 200 rows.
SQL computes the numbers; the model only explains them.
"""
import re
from functools import lru_cache

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

# Business tables the model may read (each has shop_id). Logs, approvals, memberships, raw
# conversation text and import/export internals are left out on purpose.
ALLOWED = (
    "products", "product_aliases", "product_price_history", "categories", "stock_locations",
    "stock_batches", "stock_batch_allocations", "stock_movements", "inventory_balances",
    "inventory_reorder_thresholds", "customers", "customer_requests", "customer_credit_policies",
    "suppliers", "supplier_products", "supplier_product_price_history", "sales_bills",
    "sales_bill_lines", "purchase_bills", "purchase_bill_lines", "payments", "payment_allocations",
    "reminders", "capital_entries",
)
MAX_ROWS = 200
_WRITE = re.compile(r"\b(insert|update|delete|merge|upsert|drop|alter|create|truncate|grant|revoke|copy|call|do|"
                    r"execute|prepare|listen|notify|vacuum|analyze|cluster|reindex|lock|set|reset|comment|security|"
                    r"into)\b", re.I)
_OUTSIDE = re.compile(r"pg_|information_schema|\bpublic\s*\.|current_setting|set_config|dblink|lo_\w+|"
                      r"\bnextval\b|\bsetval\b|\$\$|;", re.I)


@lru_cache(maxsize=1)
def _all_tables() -> tuple[str, ...]:
    from .db import engine
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema='public'"))
        return tuple(row[0] for row in rows)


def check(sql: str) -> str:
    """The cleaned query, or HTTPException(422) saying why it is refused."""
    query = re.sub(r"--[^\n]*|/\*.*?\*/", " ", sql or "", flags=re.S).strip().rstrip(";").strip()
    if not query:
        raise HTTPException(422, "Write one SELECT query.")
    if not re.match(r"(?is)^(select|with)\b", query):
        raise HTTPException(422, "Only SELECT queries are allowed.")
    if _WRITE.search(query) or _OUTSIDE.search(query):
        raise HTTPException(422, "Only a single read-only SELECT over the shop tables is allowed.")
    blocked = [name for name in _all_tables() if name not in ALLOWED and re.search(rf"\b{re.escape(name)}\b", query, re.I)]
    if blocked:
        raise HTTPException(422, f"These tables are not available: {', '.join(sorted(blocked))}.")
    return query


def run(db: Session, sql: str) -> dict:
    query = check(sql)
    shop = db.info.get("shop_id")
    if not shop:
        raise HTTPException(403, "Shop context is required.")
    used = [name for name in ALLOWED if re.search(rf"\b{name}\b", query, re.I)]
    if not used:
        raise HTTPException(422, "Use at least one shop table.")
    scoped = ", ".join(f"{name} AS (SELECT * FROM public.{name} WHERE shop_id = :shop)" for name in used)
    # A model's own WITH goes after ours, so its CTEs can still use the shop-only tables.
    body = re.sub(r"(?is)^with\s+(recursive\s+)?", "", query) if query.lower().startswith("with") else None
    wrapped = f"WITH {scoped}, {body}" if body is not None else f"WITH {scoped} {query}"
    db.execute(text("SET TRANSACTION READ ONLY"))
    db.execute(text("SET LOCAL statement_timeout = '3s'"))
    result = db.execute(text(f"SELECT * FROM ({wrapped}) AS answer LIMIT {MAX_ROWS + 1}"), {"shop": shop})
    columns = list(result.keys())
    rows = [list(row) for row in result.fetchall()]
    return {"columns": columns, "rows": rows[:MAX_ROWS], "truncated": len(rows) > MAX_ROWS}


def schema(db: Session) -> dict:
    """Allowed tables and their columns (shop_id hidden: every table is already this shop only)."""
    rows = db.execute(text("""SELECT table_name, string_agg(column_name || ' ' || data_type, ', ' ORDER BY ordinal_position)
        FROM information_schema.columns WHERE table_schema='public' AND table_name = ANY(:names) AND column_name <> 'shop_id'
        GROUP BY table_name ORDER BY table_name"""), {"names": list(ALLOWED)}).all()
    return {"tables": {name: columns for name, columns in rows},
            "notes": "Amounts are rupees. Sales count only sales_bills with bill_status='posted'. "
                     "Stock per product per location is inventory_balances.quantity."}
