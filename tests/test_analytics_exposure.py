from datetime import date
from decimal import Decimal

from builders import d

from gibbon_finance.analytics.exposure import look_through
from gibbon_finance.analytics.market import MarketHolding
from gibbon_finance.exposure.config import Fund, Share

A = "XX0DEMOWRLD1"
B = "XX0DEMOEMRG7"


def holding(isin: str, value: str | None) -> MarketHolding:
    return MarketHolding(
        isin=isin,
        name=isin,
        qty=d("1"),
        cost=None,
        market_value=None if value is None else d(value),
        value_source=None if value is None else "price",
        value_date=None,
        statement_value=None,
        gain=None,
        gain_pct=None,
        weight_pct=None,
    )


def fund(isin: str, as_of: date = date(2026, 9, 30), **kinds: list[tuple[str, str]]) -> Fund:
    lists = {
        kind: [Share(name=name, pct=d(pct)) for name, pct in items] for kind, items in kinds.items()
    }
    return Fund(isin=isin, as_of=as_of, **lists)


def rows(view) -> list[tuple[str, Decimal, Decimal]]:
    return [(item.label, item.value, item.weight_pct) for item in view.slices]


def test_two_funds_are_weighted_by_value_and_the_rest_is_other() -> None:
    funds = [
        fund(A, countries=[("United States", "60"), ("Japan", "10")]),
        fund(B, date(2026, 6, 30), countries=[("China", "50"), ("japan", "30")]),
    ]

    view = look_through([holding(A, "300"), holding(B, "100")], funds, "countries")

    # A: US 180, Japan 30, rest 90. B: China 50, Japan 30, rest 20.
    assert rows(view) == [
        ("United States", d("180"), d("45")),
        ("Japan", d("60"), d("15")),
        ("China", d("50"), d("12.5")),
        ("Other", d("110"), d("27.5")),
    ]
    assert view.oldest_as_of == date(2026, 6, 30)
    assert view.covered_pct == d("100")
    assert view.missing_isins == []


def test_a_holding_without_data_of_this_kind_is_no_data() -> None:
    funds = [fund(A, sectors=[("Energy", "100")]), fund(B, countries=[("China", "100")])]
    held = [holding(A, "75"), holding(B, "25"), holding("XX0DEMOBOND8", None)]

    view = look_through(held, funds, "sectors")

    # B has countries only. The holding without a value is left out.
    assert rows(view) == [("Energy", d("75"), d("75")), ("No data", d("25"), d("25"))]
    assert [item.kind for item in view.slices] == ["item", "no_data"]
    assert view.covered_pct == d("75")
    assert view.missing_isins == [B]


def test_a_share_called_other_joins_the_rest() -> None:
    funds = [fund(A, sectors=[("Energy", "50"), ("Other", "20")])]

    view = look_through([holding(A, "100")], funds, "sectors")

    assert rows(view) == [("Energy", d("50"), d("50")), ("Other", d("50"), d("50"))]
    assert [(item.kind, item.count) for item in view.slices] == [("item", None), ("other", None)]


def test_small_slices_fold_into_other_but_no_data_stays() -> None:
    countries = [(f"C{n}", str(n)) for n in range(1, 10)]
    funds = [fund(A, countries=countries)]

    view = look_through([holding(A, "100"), holding(B, "1")], funds, "countries")

    # 6 named + No data + Other = 8 slices. Other holds C1..C3 (6) and the unlisted 55.
    assert [item.label for item in view.slices] == [
        "C9",
        "C8",
        "C7",
        "C6",
        "C5",
        "C4",
        "No data",
        "Other",
    ]
    assert view.slices[-1].value == d("61")
    assert view.slices[-2].value == d("1")


def test_without_any_data_everything_is_no_data() -> None:
    view = look_through([holding(A, "10")], [], "countries")

    assert rows(view) == [("No data", d("10"), d("100"))]
    assert (view.oldest_as_of, view.covered_pct, view.missing_isins) == (None, d("0"), [A])


def test_without_any_value_there_is_nothing() -> None:
    view = look_through([holding(A, None)], [], "countries")

    assert (view.slices, view.covered_pct) == ([], None)
