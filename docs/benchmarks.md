# Index benchmarks

Two indexes from `db/005_indexes.sql`, measured with `EXPLAIN ANALYZE` on a copy of the database with 15,000 pairs and 10,000 sales.
Each number is the median execution time of 15 runs, on a MacBook Air M1 (8 GB) with PostgreSQL 17, data fully cached in memory.

| Query | Rows | Before: plan | Before: ms | After: plan | After: ms |
|---|---:|---|---:|---|---:|
| Sales in a 30-day window | 1597 | Seq Scan | 0.664 | Bitmap Heap Scan, Bitmap Index Scan | 0.186 |
| Sales in a 7-day window | 485 | Seq Scan | 0.540 | Bitmap Heap Scan, Bitmap Index Scan | 0.073 |
| Returned pairs (6 of 15,000) | 6 | Seq Scan | 0.763 | Index Scan | 0.005 |
| In-stock pairs (about 1 in 9) | 1662 | Seq Scan | 0.807 | Bitmap Heap Scan, Bitmap Index Scan | 0.172 |
| Sold pairs (about 2 in 3) | 10000 | Seq Scan | 1.130 | Seq Scan | 1.098 |

## What the numbers say

- The fewer rows a filter keeps, the more an index helps: about 3.5x for a 30-day window of sales, about 150x for the 6 returned pairs.
- For `status = 'sold'` (two thirds of the table) the planner ignores the index and still scans the whole table, because reading most of the table in order is cheaper than jumping through an index. The index is not wrong there; it is just not useful for that value.
- At this size every query is already under 2 ms. The index matters as the table grows, since a sequential scan grows with the table and an index lookup barely does.

## Reproduce

```bash
DB_NAME=kicksledger_bench SEED_PAIRS=15000 SEED_SALES=10000 ./scripts/reset_db.sh
.venv/bin/python scripts/bench_indexes.py
```
