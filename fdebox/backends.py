"""Planning backends: turn a natural-language question into a SQL query.

Two interchangeable backends behind one interface (`generate_sql`):

* LocalPlanner  — a deterministic, dependency-free heuristic NL->SQL router.
  Lets the whole project (and its eval) run offline with zero API keys, so the
  repo is reproducible by anyone in seconds.
* LLMBackend    — Anthropic or OpenAI, used automatically if the SDK and an API
  key are present. Same interface; higher ceiling on unseen phrasings.

The point of the project is the *loop* (tools + eval gating), not the planner —
swap in a stronger model and the eval immediately tells you if it's better.
"""

from __future__ import annotations

import os
import re
from typing import List, Optional

# ── country / category vocabularies (shared with ingestion's canonical forms) ──
_COUNTRY_WORDS = {
    "DE": ["germany", "german", "deutschland", " de "],
    "ES": ["spain", "spanish", "españa", "espana", " es "],
    "NL": ["netherlands", "dutch", "holland", " nl "],
}
_CATEGORIES = ["hardware", "saas", "services"]


def _detect_country(q: str) -> Optional[str]:
    padded = f" {q} "
    for iso, words in _COUNTRY_WORDS.items():
        if any(w in padded for w in words):
            return iso
    return None


def _detect_category(q: str) -> Optional[str]:
    for cat in _CATEGORIES:
        if cat in q:
            return {"hardware": "Hardware", "saas": "SaaS", "services": "Services"}[cat]
    return None


def _detect_year(q: str) -> Optional[str]:
    m = re.search(r"\b(20\d{2})\b", q)
    return m.group(1) if m else None


def _detect_top_n(q: str, default: int = 3) -> int:
    m = re.search(r"top\s+(\d+)", q)
    if m:
        return int(m.group(1))
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10}
    for w, n in words.items():
        if f"top {w}" in q:
            return n
    return default


_MONTHS = {"january": "01", "february": "02", "march": "03", "april": "04",
           "may": "05", "june": "06", "july": "07", "august": "08",
           "september": "09", "october": "10", "november": "11", "december": "12"}


def _detect_date_pattern(q: str) -> Optional[str]:
    """SQL LIKE pattern for order_date from phrases like 'June 2024' -> '2024-06%'
    or a bare year -> '2024%'."""
    year = _detect_year(q)
    month = next((mm for name, mm in _MONTHS.items() if name in q), None)
    if month and year:
        return f"{year}-{month}%"
    if year:
        return f"{year}%"
    return None


def _extract_customer_name(question: str, toolbox) -> Optional[List[str]]:
    """Find a customer the user named, via fuzzy resolution on capitalised tokens."""
    tokens = re.findall(r"[A-Z][A-Za-z&]+", question)
    # try multi-word then single-word candidates, skipping the leading word
    candidates = []
    for i in range(len(tokens)):
        candidates.append(tokens[i])
        if i + 1 < len(tokens):
            candidates.append(f"{tokens[i]} {tokens[i+1]}")
    stop = {"How", "What", "Which", "List", "Show", "Who", "The", "Our"}
    for cand in candidates:
        if cand in stop:
            continue
        matches = toolbox.resolve_entity(cand, "customers", "name")
        if matches:
            return matches
    return None


class LocalPlanner:
    """Heuristic NL->SQL. Honest about its scope: high precision on the
    domain's common question shapes, returns None when it isn't sure."""

    name = "local-heuristic"

    def generate_sql(self, question: str, schema: str = "", toolbox=None) -> Optional[str]:
        q = question.lower().strip()
        country = _detect_country(q)
        category = _detect_category(q)
        year = _detect_year(q)
        date_pat = _detect_date_pattern(q)
        counting = any(k in q for k in ["how many", "number of", "count"])

        # Specific, multi-clause shapes first; generic aggregates last, so that
        # e.g. "top customers by total amount" is not swallowed by the revenue rule.

        # A. orders / spend attributed to a named customer (entity resolution)
        spend_verbs = ["order", "spent", "spend", "paid", "pay", "bought", "buy", "purchase"]
        if toolbox is not None and "top" not in q and any(w in q for w in spend_verbs):
            names = _extract_customer_name(question, toolbox)
            if names:
                in_list = ", ".join("'" + n.replace("'", "''") + "'" for n in names)
                money = any(w in q for w in ["total", "spend", "spent", "paid", "pay",
                                             "revenue", "much", "amount"])
                agg = "ROUND(SUM(amount), 2)" if money else "COUNT(*)"
                return (f"SELECT {agg} FROM orders WHERE customer_id IN "
                        f"(SELECT customer_id FROM customers WHERE name IN ({in_list}))")

        # A2. orders placed in a given month/year
        if counting and "order" in q and date_pat:
            return f"SELECT COUNT(*) FROM orders WHERE order_date LIKE '{date_pat}'"

        # B. top customers by spend (join + group + order + limit)
        if "top" in q and "customer" in q and any(
            w in q for w in ["amount", "revenue", "spend", "order"]
        ):
            n = _detect_top_n(q)
            return ("SELECT c.name, ROUND(SUM(o.amount), 2) AS total "
                    "FROM customers c JOIN orders o ON c.customer_id = o.customer_id "
                    f"GROUP BY c.customer_id ORDER BY total DESC LIMIT {n}")

        # B2. average order amount per country (join + group)
        if ("average" in q or "avg" in q) and any(
            w in q for w in ["per country", "by country", "each country"]
        ):
            return ("SELECT c.country, ROUND(AVG(o.amount), 2) AS avg_amount "
                    "FROM customers c JOIN orders o ON c.customer_id = o.customer_id "
                    "GROUP BY c.country")

        # C. quantity per category (join + group by)
        if "quantity" in q and "categor" in q:
            return ("SELECT p.category, SUM(o.quantity) AS qty "
                    "FROM orders o JOIN products p ON o.product_id = p.product_id "
                    "GROUP BY p.category ORDER BY qty DESC")

        # C2. total units sold (no category split)
        if "unit" in q and ("sold" in q or "total" in q or counting):
            return "SELECT SUM(quantity) FROM orders"

        # D. counting customers (supports country AND year together)
        if counting and "customer" in q:
            conds = []
            if country:
                conds.append(f"country = '{country}'")
            if year:
                conds.append(f"signup_date LIKE '{year}%'")
            where = (" WHERE " + " AND ".join(conds)) if conds else ""
            return f"SELECT COUNT(*) FROM customers{where}"

        # E. counting products
        if counting and "product" in q:
            if category:
                return f"SELECT COUNT(*) FROM products WHERE category = '{category}'"
            return "SELECT COUNT(*) FROM products"

        # F2. product that generated the most revenue (join + group)
        if "product" in q and ("revenue" in q or "generated" in q or "most sales" in q):
            return ("SELECT p.name FROM products p JOIN orders o ON p.product_id = o.product_id "
                    "GROUP BY p.product_id ORDER BY SUM(o.amount) DESC LIMIT 1")

        # F. most expensive product
        if ("highest" in q or "most expensive" in q or "max" in q) and (
            "price" in q or "product" in q
        ):
            return "SELECT name FROM products ORDER BY unit_price DESC LIMIT 1"

        # G. average order amount (overall)
        if ("average" in q or "avg" in q) and ("order" in q or "amount" in q):
            return "SELECT ROUND(AVG(amount), 2) FROM orders"

        # H. total revenue (generic SUM, last)
        if "revenue" in q or ("total" in q and any(w in q for w in ["amount", "order", "sales"])):
            return "SELECT ROUND(SUM(amount), 2) FROM orders"

        return None


class LLMBackend:
    """Anthropic/OpenAI text-to-SQL. Used only if the SDK + API key are present."""

    def __init__(self, provider: str):
        self.provider = provider
        self.name = f"llm:{provider}"

    def generate_sql(self, question: str, schema: str = "", toolbox=None) -> Optional[str]:
        prompt = (
            "You translate questions into a single SQLite SELECT query.\n"
            f"Schema:\n{schema}\n\n"
            "Rules: return ONLY the SQL, no prose, no code fences. Read-only SELECT.\n"
            f"Question: {question}"
        )
        if self.provider == "anthropic":
            import anthropic  # lazy import
            client = anthropic.Anthropic()
            msg = client.messages.create(
                model=os.environ.get("FDEBOX_MODEL", "claude-sonnet-4-6"),
                max_tokens=400,
                messages=[{"role": "user", "content": prompt}],
            )
            text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        else:  # openai
            from openai import OpenAI  # lazy import
            client = OpenAI()
            resp = client.chat.completions.create(
                model=os.environ.get("FDEBOX_MODEL", "gpt-4o"),
                messages=[{"role": "user", "content": prompt}],
            )
            text = resp.choices[0].message.content
        return _strip_sql(text)


def _strip_sql(text: str) -> str:
    text = re.sub(r"```(?:sql)?", "", text).strip().rstrip(";")
    return text


def get_backend(prefer: Optional[str] = None):
    """Pick a backend. Default to whichever LLM is configured, else LocalPlanner."""
    prefer = prefer or os.environ.get("FDEBOX_BACKEND")
    if prefer == "local":
        return LocalPlanner()
    if prefer == "anthropic" or (prefer is None and os.environ.get("ANTHROPIC_API_KEY")):
        try:
            import anthropic  # noqa: F401
            return LLMBackend("anthropic")
        except Exception:
            pass
    if prefer == "openai" or (prefer is None and os.environ.get("OPENAI_API_KEY")):
        try:
            import openai  # noqa: F401
            return LLMBackend("openai")
        except Exception:
            pass
    return LocalPlanner()
