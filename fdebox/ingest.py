"""Ingestion: turn messy CSV exports into a clean, queryable SQLite database.

Real ERP/CRM exports are inconsistent: country names spelled three ways,
dates in four formats, amounts with currency symbols and comma decimals.
The agent should never see that mess — we normalise it here, once, so every
downstream query is reliable. This is the unglamorous half of FDE work.
"""

from __future__ import annotations

import csv
import re
import sqlite3
from pathlib import Path
from typing import Optional

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = Path(__file__).resolve().parent.parent / "fdebox.db"

# Canonical ISO-3166 alpha-2 for the spellings we see in the wild.
_COUNTRY_MAP = {
    "germany": "DE", "deutschland": "DE", "de": "DE",
    "spain": "ES", "españa": "ES", "espana": "ES", "es": "ES",
    "netherlands": "NL", "the netherlands": "NL", "holland": "NL", "nl": "NL",
}


def clean_country(raw: str) -> Optional[str]:
    if not raw:
        return None
    return _COUNTRY_MAP.get(raw.strip().lower(), raw.strip())


def clean_date(raw: str) -> Optional[str]:
    """Normalise to ISO YYYY-MM-DD. Accepts YYYY-MM-DD, DD/MM/YYYY, YYYY/MM/DD."""
    if not raw or not raw.strip():
        return None
    s = raw.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return s
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)  # DD/MM/YYYY
    if m:
        d, mo, y = m.groups()
        return f"{y}-{int(mo):02d}-{int(d):02d}"
    m = re.fullmatch(r"(\d{4})/(\d{1,2})/(\d{1,2})", s)  # YYYY/MM/DD
    if m:
        y, mo, d = m.groups()
        return f"{y}-{int(mo):02d}-{int(d):02d}"
    return s  # leave anything truly unexpected untouched (and visible)


def clean_amount(raw: str) -> Optional[float]:
    """Strip currency noise and normalise decimals. '€199.90', '147,50',
    '19,99 EUR' -> 199.9, 147.5, 19.99."""
    if raw is None or not str(raw).strip():
        return None
    s = re.sub(r"[^\d,.\-]", "", str(raw))  # drop currency symbols/letters/spaces
    if "," in s and "." in s:
        s = s.replace(",", "")          # comma = thousands separator
    elif "," in s:
        s = s.replace(",", ".")         # comma = decimal separator
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def _read_csv(path: Path):
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def build_db(db_path: Path = DB_PATH, data_dir: Path = DATA_DIR) -> Path:
    """(Re)build the SQLite database from the CSV exports. Idempotent."""
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.execute("""CREATE TABLE customers (
        customer_id INTEGER PRIMARY KEY, name TEXT, country TEXT, signup_date TEXT)""")
    cur.execute("""CREATE TABLE products (
        product_id INTEGER PRIMARY KEY, name TEXT, category TEXT, unit_price REAL)""")
    cur.execute("""CREATE TABLE orders (
        order_id INTEGER PRIMARY KEY, customer_id INTEGER, product_id INTEGER,
        quantity INTEGER, order_date TEXT, amount REAL)""")

    for r in _read_csv(data_dir / "customers.csv"):
        cur.execute("INSERT INTO customers VALUES (?,?,?,?)", (
            int(r["customer_id"]), r["name"].strip(),
            clean_country(r["country"]), clean_date(r["signup_date"])))

    for r in _read_csv(data_dir / "products.csv"):
        cur.execute("INSERT INTO products VALUES (?,?,?,?)", (
            int(r["product_id"]), r["name"].strip(),
            r["category"].strip(), float(r["unit_price"])))

    for r in _read_csv(data_dir / "orders.csv"):
        cur.execute("INSERT INTO orders VALUES (?,?,?,?,?,?)", (
            int(r["order_id"]), int(r["customer_id"]), int(r["product_id"]),
            int(r["quantity"]), clean_date(r["order_date"]), clean_amount(r["amount"])))

    conn.commit()
    conn.close()
    return db_path


if __name__ == "__main__":
    path = build_db()
    print(f"Built {path}")
