"""Command-line entry point.

    python -m fdebox.cli ingest            # (re)build the database from CSVs
    python -m fdebox.cli ask "question"    # ask one question
    python -m fdebox.cli demo              # run a few sample questions
    python -m fdebox.cli eval              # run the eval harness (gates on quality)
"""

from __future__ import annotations

import argparse
import sys

from .agent import Agent
from .backends import get_backend
from .ingest import build_db
from .tools import Toolbox

DEMO_QUESTIONS = [
    "How many customers do we have?",
    "How many customers are in Germany?",
    "What is the total revenue from all orders?",
    "Which product has the highest unit price?",
    "How many orders did Acme place?",
    "List the top 3 customers by total order amount.",
]


def _agent(backend_name=None) -> Agent:
    return Agent(Toolbox(), get_backend(backend_name))


def cmd_ingest(_args):
    print(f"Built {build_db()}")


def cmd_ask(args):
    a = _agent(args.backend).ask(args.question)
    print(f"Q: {a.question}")
    if a.sql:
        print(f"SQL: {a.sql}")
    print(f"A: {a.text}")
    sys.exit(0 if a.ok else 1)


def cmd_demo(args):
    agent = _agent(args.backend)
    print(f"Backend: {agent.backend.name}\n")
    for q in DEMO_QUESTIONS:
        a = agent.ask(q)
        print(f"Q: {q}\n  SQL: {a.sql}\n  A: {a.text}\n")


def cmd_eval(args):
    from eval.run_eval import run  # local import; eval is a sibling package
    sys.exit(run(backend_name=args.backend))


def main(argv=None):
    p = argparse.ArgumentParser(prog="fdebox", description="Autonomous data agent demo")
    p.add_argument("--backend", choices=["local", "anthropic", "openai"], default=None,
                   help="Force a planning backend (default: auto-detect).")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ingest").set_defaults(func=cmd_ingest)
    ask = sub.add_parser("ask"); ask.add_argument("question"); ask.set_defaults(func=cmd_ask)
    sub.add_parser("demo").set_defaults(func=cmd_demo)
    sub.add_parser("eval").set_defaults(func=cmd_eval)
    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
