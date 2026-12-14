"""Compare the rows of the model's query with the rows of the gold query.

Execution accuracy (the BIRD benchmark's metric): two queries match when they
return the same rows, whatever SQL they used. Order is ignored, and so are
column names, because the model picks its own aliases.

  strict   same row count and the same multiset of rows, column for column
  lenient  every gold column appears as some column of the model's result;
           extra columns (say, colorway next to the model name) are allowed

Numbers are rounded before comparing: whole numbers for values of 100 or more
(money, where ROUND(x) and x should count as the same), 2 decimals below that.
"""

import re
from collections import Counter
from datetime import date, datetime
from decimal import Decimal


def normalize(value):
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float, Decimal)):
        number = float(value)
        return round(number) if abs(number) >= 100 else round(number, 2)
    if isinstance(value, (date, datetime)):
        return value.isoformat()[:10]
    text = str(value).strip().lower()
    # A month written as "2026-11" is the same month as the date 2026-11-01
    return f"{text}-01" if re.fullmatch(r"\d{4}-\d{2}", text) else text


def _rows(rows):
    return [tuple(normalize(v) for v in row) for row in rows]


def strict_match(gold_rows, pred_rows) -> bool:
    return Counter(_rows(gold_rows)) == Counter(_rows(pred_rows))


def lenient_match(gold_rows, pred_rows) -> bool:
    gold, pred = _rows(gold_rows), _rows(pred_rows)
    if len(gold) != len(pred):
        return False
    if not gold:
        return True
    gold_cols = list(zip(*gold))
    pred_cols = [Counter(col) for col in zip(*pred)]
    if not pred_cols:
        return False
    # Every gold column must match one column of the prediction, and the rows
    # must still line up: check the multiset of rows projected on those columns.
    chosen = []
    for col in gold_cols:
        wanted = Counter(col)
        found = [i for i, c in enumerate(pred_cols) if c == wanted and i not in chosen]
        if not found:
            return False
        chosen.append(found[0])
    projected = [tuple(row[i] for i in chosen) for row in pred]
    return Counter(projected) == Counter(gold)
