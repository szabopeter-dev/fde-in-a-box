"""The agent: question in, grounded answer out.

Loop: read schema -> ask the backend for SQL -> execute it against the
read-only tools -> shape rows into a human answer. Every answer is grounded in
a query you can inspect, which is the whole point for non-technical users who
need to trust the output.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple

from .backends import get_backend
from .tools import Toolbox


@dataclass
class Answer:
    question: str
    sql: Optional[str]
    columns: List[str] = field(default_factory=list)
    rows: List[Tuple[Any, ...]] = field(default_factory=list)
    text: str = ""
    ok: bool = True


class Agent:
    def __init__(self, toolbox: Optional[Toolbox] = None, backend=None):
        self.tb = toolbox or Toolbox()
        self.backend = backend or get_backend()
        self.schema = self.tb.get_schema()

    def ask(self, question: str) -> Answer:
        sql = self.backend.generate_sql(question, self.schema, self.tb)
        if not sql:
            return Answer(question, None, ok=False,
                          text="I couldn't map that question to the data yet.")
        try:
            cols, rows = self.tb.run_sql(sql)
        except Exception as e:  # bad SQL is a failure mode the eval should catch
            return Answer(question, sql, ok=False, text=f"Query failed: {e}")
        return Answer(question, sql, cols, rows, _format(cols, rows), ok=True)


def _format(cols: List[str], rows: List[Tuple[Any, ...]]) -> str:
    if not rows:
        return "No matching rows."
    if len(rows) == 1 and len(rows[0]) == 1:
        return f"{rows[0][0]}"
    header = " | ".join(cols)
    body = "\n".join(" | ".join(str(c) for c in r) for r in rows)
    return f"{header}\n{body}"
