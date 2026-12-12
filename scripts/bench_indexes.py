"""Measure the two dashboard indexes with EXPLAIN ANALYZE, before and after.

Build a bigger copy of the database first (10,000 sales), then run this:
    DB_NAME=kicksledger_bench SEED_PAIRS=15000 SEED_SALES=10000 ./scripts/reset_db.sh
    .venv/bin/python scripts/bench_indexes.py

It drops the indexes from db/005_indexes.sql, times each query, creates the
indexes again, times again, and prints a Markdown table for docs/benchmarks.md.
"""

import os
import statistics
from pathlib import Path

import psycopg

DATABASE_URL = os.environ.get("DATABASE_URL", "dbname=kicksledger_bench")
RUNS = 15
ROOT = Path(__file__).resolve().parent.parent
INDEX_FILE = ROOT / "db" / "005_indexes.sql"

QUERIES = {
    "Sales in a 30-day window": """
        SELECT count(*), sum(sale_price)
        FROM sales
        WHERE sold_at >= CURRENT_DATE - 37 AND sold_at < CURRENT_DATE - 7
    """,
    "Sales in a 7-day window": """
        SELECT count(*), sum(sale_price)
        FROM sales
        WHERE sold_at >= CURRENT_DATE - 14 AND sold_at < CURRENT_DATE - 7
    """,
    "Returned pairs (6 of 15,000)": """
        SELECT pair_id, purchase_price FROM pairs WHERE status = 'returned'
    """,
    "In-stock pairs (about 1 in 9)": """
        SELECT pair_id, purchase_price FROM pairs WHERE status = 'in_stock'
    """,
    "Sold pairs (about 2 in 3)": """
        SELECT pair_id, purchase_price FROM pairs WHERE status = 'sold'
    """,
}


def scan_nodes(plan):
    """Return the scan node names in a JSON plan, e.g. ['Seq Scan']."""
    found = []
    if "Scan" in plan["Node Type"]:
        found.append(plan["Node Type"])
    for child in plan.get("Plans", []):
        found.extend(scan_nodes(child))
    return found


def measure(cur, query):
    """Run EXPLAIN ANALYZE several times; return (scan nodes, median ms, rows)."""
    times = []
    for _ in range(RUNS):
        cur.execute("EXPLAIN (ANALYZE, FORMAT JSON) " + query)
        result = cur.fetchone()[0][0]
        times.append(result["Execution Time"])
    plan = result["Plan"]
    rows = plan["Actual Rows"] if "Scan" in plan["Node Type"] else plan["Plans"][0]["Actual Rows"]
    return ", ".join(scan_nodes(plan)), statistics.median(times), rows


def run_all(cur):
    return {name: measure(cur, query) for name, query in QUERIES.items()}


def main():
    with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
        cur = conn.cursor()
        counts = cur.execute(
            "SELECT (SELECT count(*) FROM pairs), (SELECT count(*) FROM sales)"
        ).fetchone()

        cur.execute("DROP INDEX IF EXISTS sales_sold_at_idx, pairs_status_idx")
        cur.execute("ANALYZE pairs, sales")
        before = run_all(cur)

        cur.execute(INDEX_FILE.read_text())
        cur.execute("ANALYZE pairs, sales")
        after = run_all(cur)

    print(f"pairs: {counts[0]}, sales: {counts[1]}, median of {RUNS} runs\n")
    print("| Query | Rows | Before: plan | Before: ms | After: plan | After: ms |")
    print("|---|---:|---|---:|---|---:|")
    for name in QUERIES:
        b_plan, b_ms, rows = before[name]
        a_plan, a_ms, _ = after[name]
        print(f"| {name} | {rows} | {b_plan} | {b_ms:.3f} | {a_plan} | {a_ms:.3f} |")


if __name__ == "__main__":
    main()
