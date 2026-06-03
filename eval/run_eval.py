"""Eval harness — continuous, gold-SQL-based quality measurement.

For each question we run a trusted gold SQL to get ground truth, run the agent,
and compare result sets (order-insensitive, float-tolerant). The run exits
non-zero below the quality gate — an eval honest enough to fail your own deploy.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

from fdebox.agent import Agent
from fdebox.backends import get_backend
from fdebox.ingest import build_db
from fdebox.tools import Toolbox

QUESTIONS = Path(__file__).resolve().parent / "questions.json"
RESULTS = Path(__file__).resolve().parent / "RESULTS.md"
THRESHOLD = 0.6  # deploy gate


def _cell(x: Any):
    if x is None or isinstance(x, bool):
        return x
    if isinstance(x, (int, float)):
        return round(float(x), 2)
    return str(x).strip()


def _norm(rows: List[Tuple[Any, ...]]):
    normed = [tuple(_cell(c) for c in r) for r in rows]
    return sorted(normed, key=lambda t: tuple(str(x) for x in t))


def _match(pred_rows, gold_rows) -> bool:
    return _norm(pred_rows) == _norm(gold_rows)


def _write_results(backend, acc, passed, total, per_cat, rows):
    lines = ["# Eval results", "",
             f"**Backend:** `{backend}`  ", f"**Accuracy:** {passed}/{total} = {acc:.0%}  ",
             f"**Gate:** {THRESHOLD:.0%} -> {'PASS' if acc >= THRESHOLD else 'FAIL'}", "",
             "## By category", "", "| Category | Passed |", "|---|---|"]
    for cat, (p, n) in sorted(per_cat.items()):
        lines.append(f"| {cat} | {p}/{n} |")
    lines += ["", "## Per question", "", "| ID | Category | Question | Result |",
              "|---|---|---|---|"]
    for rid, cat, q, mark in rows:
        lines.append(f"| {rid} | {cat} | {q} | {mark} |")
    RESULTS.write_text("\n".join(lines) + "\n")


def run(backend_name=None) -> int:
    build_db()
    tb = Toolbox()
    agent = Agent(tb, get_backend(backend_name))
    items: List[Dict] = json.loads(QUESTIONS.read_text())

    per_cat: Dict[str, List[int]] = defaultdict(lambda: [0, 0])
    md_rows, passed = [], 0
    print(f"\nFDE-in-a-box eval — backend: {agent.backend.name}\n" + "=" * 64)
    for it in items:
        _, gold = tb.run_sql(it["gold_sql"])
        ans = agent.ask(it["question"])
        ok = ans.ok and _match(ans.rows, gold)
        passed += int(ok)
        per_cat[it["category"]][0] += int(ok)
        per_cat[it["category"]][1] += 1
        print(f"[{'PASS' if ok else 'FAIL'}] {it['id']:<4} {it['question']}")
        if not ok:
            print(f"        sql:  {ans.sql}")
            print(f"        got:  {ans.rows}\n        gold: {gold}")
        md_rows.append((it["id"], it["category"], it["question"], "PASS" if ok else "FAIL"))

    total = len(items)
    acc = passed / total if total else 0.0
    print("=" * 64)
    print(f"Accuracy: {passed}/{total} = {acc:.0%}   (gate: {THRESHOLD:.0%})")
    for cat, (p, n) in sorted(per_cat.items()):
        print(f"  {cat:<18} {p}/{n}")
    _write_results(agent.backend.name, acc, passed, total, per_cat, md_rows)
    print(f"\nGate: {'PASS' if acc >= THRESHOLD else 'FAIL (below gate)'}  ->  {RESULTS}")
    return 0 if acc >= THRESHOLD else 1


if __name__ == "__main__":
    import sys
    sys.exit(run())
