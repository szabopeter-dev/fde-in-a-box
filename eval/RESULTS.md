# Eval results

**Backend:** `local-heuristic`  
**Accuracy:** 15/15 = 100%  
**Gate:** 60% -> PASS

## By category

| Category | Passed |
|---|---|
| aggregate | 4/4 |
| date-filter | 1/1 |
| entity-resolution | 1/1 |
| filter | 3/3 |
| join-group | 2/2 |
| multi-filter | 1/1 |
| top-n | 1/1 |
| top-n-join | 2/2 |

## Per question

| ID | Category | Question | Result |
|---|---|---|---|
| q1 | aggregate | How many customers do we have? | PASS |
| q2 | filter | How many customers are in Germany? | PASS |
| q3 | aggregate | What is the total revenue from all orders? | PASS |
| q4 | top-n | Which product has the highest unit price? | PASS |
| q5 | entity-resolution | How many orders did Acme place? | PASS |
| q6 | join-group | What is the total quantity sold per category? | PASS |
| q7 | top-n-join | List the top 3 customers by total order amount. | PASS |
| q8 | filter | How many products are in the Hardware category? | PASS |
| q9 | aggregate | What is the average order amount? | PASS |
| q10 | filter | How many customers signed up in 2024? | PASS |
| q11 | multi-filter | How many customers in Spain signed up in 2024? | PASS |
| q12 | date-filter | How many orders were placed in June 2024? | PASS |
| q13 | join-group | What is the average order amount per country? | PASS |
| q14 | top-n-join | Which product generated the most revenue? | PASS |
| q15 | aggregate | How many units have we sold in total? | PASS |
