"""Tools the agent can call over the database.

These are the MCP-style surface: small, typed, side-effect-free functions the
agent composes to answer a question. Keeping them narrow (schema / read-only
SQL / fuzzy entity resolution) is what makes the agent safe and debuggable.
"""

from __future__ import annotations

import difflib
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .ingest import DB_PATH, build_db


class Toolbox:
    def __init__(self, db_path: Path = DB_PATH):
        if not Path(db_path).exists():
            build_db(Path(db_path))
        self.db_path = Path(db_path)

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    # ── tool: list_tables ────────────────────────────────────────────────
    def list_tables(self) -> List[str]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            ).fetchall()
        return [r[0] for r in rows]

    # ── tool: get_schema ─────────────────────────────────────────────────
    def get_schema(self) -> str:
        lines: List[str] = []
        with self._conn() as c:
            for t in self.list_tables():
                cols = c.execute(f"PRAGMA table_info({t})").fetchall()
                col_str = ", ".join(f"{col[1]} {col[2]}" for col in cols)
                lines.append(f"{t}({col_str})")
        return "\n".join(lines)

    # ── tool: run_sql (read-only) ────────────────────────────────────────
    def run_sql(self, sql: str) -> Tuple[List[str], List[Tuple[Any, ...]]]:
        if not _is_read_only(sql):
            raise ValueError("Only read-only SELECT queries are allowed.")
        with self._conn() as c:
            cur = c.execute(sql)
            cols = [d[0] for d in cur.description] if cur.description else []
            rows = cur.fetchall()
        return cols, rows

    # ── tool: resolve_entity ─────────────────────────────────────────────
    def resolve_entity(self, name: str, table: str = "customers",
                       column: str = "name") -> List[str]:
        """Fuzzy-match a user-typed name against real values (handles the
        'Acme GmbH' vs 'Acme Gmbh' duplicate-spelling problem)."""
        with self._conn() as c:
            values = [r[0] for r in c.execute(
                f"SELECT DISTINCT {column} FROM {table}").fetchall() if r[0]]
        low = name.strip().lower()
        prefix = [v for v in values if v.lower().startswith(low) or low in v.lower()]
        if prefix:
            return sorted(prefix)
        return difflib.get_close_matches(name, values, n=5, cutoff=0.6)


def _is_read_only(sql: str) -> bool:
    s = sql.strip().lower().rstrip(";")
    if not s.startswith(("select", "with")):
        return False
    forbidden = ("insert", "update", "delete", "drop", "alter",
                 "create", "attach", "pragma", "replace")
    return not any(f in s.split() for f in forbidden)


# MCP-style tool descriptions — what an LLM backend is told it can call.
TOOL_SPEC: List[Dict[str, Any]] = [
    {"name": "list_tables", "description": "List available tables.", "args": {}},
    {"name": "get_schema", "description": "Return the schema of all tables.", "args": {}},
    {"name": "run_sql", "description": "Run a read-only SQL SELECT and return rows.",
     "args": {"sql": "string"}},
    {"name": "resolve_entity",
     "description": "Fuzzy-match a user-typed name to real values in a column.",
     "args": {"name": "string", "table": "string", "column": "string"}},
]
