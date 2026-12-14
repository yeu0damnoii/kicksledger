from datetime import date
from decimal import Decimal

from eval.score import lenient_match, normalize, strict_match


def test_normalize_rounds_money_and_ratios():
    assert normalize(Decimal("2899691.489")) == normalize(2899691) == 2899691
    assert normalize(Decimal("14.2857")) == 14.29
    assert normalize(date(2026, 11, 1)) == "2026-11-01"
    assert normalize("2026-11-01") == "2026-11-01"
    assert normalize(" Nike ") == "nike"


def test_strict_ignores_row_order_and_aliases():
    gold = [("Nike", Decimal("10.00")), ("Adidas", Decimal("5.00"))]
    assert strict_match(gold, [["Adidas", 5], ["Nike", 10]])
    assert not strict_match(gold, [["Nike", 10]])
    assert not strict_match(gold, [["Nike", 10], ["Adidas", 6]])


def test_strict_counts_duplicates():
    assert not strict_match([(1,), (1,)], [[1]])


def test_lenient_allows_extra_columns():
    gold = [("Kobe 6 Protro", Decimal("35590000"))]
    pred = [["Nike", "Kobe 6 Protro", "Mambacita", 35590000]]
    assert not strict_match(gold, pred)
    assert lenient_match(gold, pred)


def test_lenient_keeps_rows_together():
    gold = [("a", 1), ("b", 2)]
    # Columns hold the same values, but paired the wrong way round
    assert not lenient_match(gold, [["a", 2], ["b", 1]])
    assert lenient_match(gold, [["x", "b", 2], ["y", "a", 1]])


def test_lenient_needs_same_row_count():
    assert not lenient_match([(1,)], [[1], [2]])
    assert lenient_match([], [])


def test_month_text_equals_month_date():
    assert strict_match([(date(2026, 11, 1), 5)], [["2026-11", 5]])
