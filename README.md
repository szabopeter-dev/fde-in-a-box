# FDE-in-a-box 🛰️

**An autonomous data agent over messy business data — with an eval harness that gates every change.**

Non-technical users have questions (*"how much has Acme spent?"*, *"top customers by revenue?"*). The answers live in ugly ERP/CRM exports: countries spelled three ways, dates in four formats, amounts with currency symbols, duplicate customer rows. This is a compact, **zero-dependency** model of the forward-deployed engineering loop:

> **ingest messy exports → expose them as agent tools → answer questions in plain language → measure quality continuously and refuse to ship regressions.**

It runs offline with the Python standard library alone. Drop in a real LLM (Anthropic/OpenAI) and the same eval immediately tells you whether it's actually better.

---

## What it looks like

```
$ python3 -m fdebox.cli demo

Q: What is the total revenue from all orders?
  SQL: SELECT ROUND(SUM(amount), 2) FROM orders
  A: 2892.49

Q: How many orders did Acme place?
  SQL: SELECT COUNT(*) FROM orders WHERE customer_id IN
       (SELECT customer_id FROM customers WHERE name IN ('Acme GmbH', 'Acme Gmbh'))
  A: 5

Q: List the top 3 customers by total order amount.
  A: Wayne Enterprises | 546.9
     Umbrella          | 539.48
     Globex            | 357.97
```

Note the second query: `Acme GmbH` and `Acme Gmbh` are the same customer entered twice. The agent resolves the entity and counts **both**. That kind of messy-data correctness is the whole job.

---

## Why it's built this way

| Decision | Reason |
|---|---|
| **Cleaning happens once, at ingest** | Country/date/amount normalisation is done in `ingest.py`, so the agent never reasons over `Germany` vs `DE` vs `Deutschland`. Messy in, structured out. |
| **The agent only sees narrow, read-only tools** | `get_schema`, `run_sql` (SELECT-only, guarded), `resolve_entity` (fuzzy). Small surface = safe, debuggable, and every answer is grounded in a query you can inspect. |
| **Quality is an eval, not a vibe** | `eval/` runs each question against a trusted gold SQL, compares result sets, and **exits non-zero below the gate** — an eval honest enough to fail your own deploy. It runs in CI on every push. |
| **The planner is swappable** | A deterministic heuristic backend makes the repo reproducible with no API key; an LLM backend is auto-detected if a key is present. The eval is the contract between them. |

---

## Architecture

```
 messy CSVs            SQLite (clean)        tools (MCP-style)        agent
┌───────────┐  ingest ┌───────────────┐    ┌──────────────────┐   ┌──────────┐
│customers  │ ──────▶ │ normalised:   │ ◀─ │ get_schema       │ ◀─│ backend  │
│orders     │  clean  │  DE/ES/NL     │    │ run_sql (RO)     │   │ NL → SQL │
│products   │ country,│  ISO dates    │    │ resolve_entity   │   └────┬─────┘
└───────────┘ date,   │  float amounts│    └──────────────────┘        │
              amount   └───────────────┘                                ▼
                                                              grounded answer + SQL
                                                                        │
                                                       ┌────────────────┴───────────┐
                                                       │ eval/  gold SQL vs agent SQL│
                                                       │ result-set match → gate     │
                                                       └─────────────────────────────┘
```

---

## Quickstart (no dependencies)

```bash
python3 -m fdebox.cli ingest                 # build the clean SQLite db from CSVs
python3 -m fdebox.cli demo                    # sample Q&A
python3 -m fdebox.cli ask "How much has Acme spent in total?"
python3 -m fdebox.cli eval                    # run the eval harness + quality gate
make test                                     # unit + eval tests
```

## Eval & quality gate

`python3 -m fdebox.cli eval` produces `eval/RESULTS.md`. Current run, heuristic backend:

| | |
|---|---|
| Backend | `local-heuristic` |
| Accuracy | **15/15 = 100%** |
| Gate | 60% → **PASS** |

Coverage across 8 categories: aggregate, filter, multi-filter, date-filter, entity-resolution, join-group, top-n, top-n-join. The committed [`eval/RESULTS.md`](eval/RESULTS.md) is regenerated on every run. The gate is what makes this CI-safe: a planner change that breaks retrieval **fails the build** instead of silently shipping.

## Use a real LLM backend

```bash
export ANTHROPIC_API_KEY=...      # or OPENAI_API_KEY
pip install anthropic             # or openai
python3 -m fdebox.cli --backend anthropic eval
```

Same harness, same questions — now you can prove (not assume) the LLM beats the heuristic.

## Layout

```
fdebox/   ingest.py · tools.py · backends.py · agent.py · cli.py
data/     messy customers / orders / products CSVs
eval/     questions.json · run_eval.py  (gold-SQL, result-set comparison, gating)
tests/    unit tests + eval-gate test
.github/  CI that runs tests + eval on every push
```

---

Built by **[Péter Szabó](https://github.com/szabopeter-dev)** · [LinkedIn](https://linkedin.com/in/ptrszabo7) — applied/forward-deployed AI engineer. The same pattern (ingest → tools → agent → eval-gated delivery) is what I ship for real clients at Multiverse Computing.
