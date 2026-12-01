from datetime import date, datetime, timezone
from decimal import Decimal

from ledger.fx import FxRates
from ledger.models import RawTrade
from ledger.processing import remove_duplicates


def make_trade(row: int, second: int, *, qty: str = "10", price: str = "100") -> RawTrade:
    return RawTrade(
        broker="A",
        source_file="broker_a.csv",
        source_row=row,
        executed_at=datetime(2026, 4, 1, 12, 0, second, tzinfo=timezone.utc),
        ticker="AAPL",
        side="BUY",
        quantity=Decimal(qty),
        price=Decimal(price),
        currency="USD",
        fee=Decimal("0"),
        raw=f"row {row}",
    )


def test_duplicates_keep_first_input_row_and_compare_within_one_second():
    trades = [
        make_trade(4, 2),
        make_trade(3, 0),
        make_trade(2, 0),
        make_trade(5, 1),
    ]

    kept, anomalies = remove_duplicates(trades)

    assert [trade.trade_id for trade in kept] == ["A-3", "A-4"]
    assert [(a.source_row, a.reason) for a in anomalies] == [
        (2, "duplicate"),
        (5, "duplicate"),
    ]


def test_exact_copies_are_duplicates_too():
    trades = [make_trade(1, 0), make_trade(2, 0), make_trade(3, 0, qty="11")]

    kept, anomalies = remove_duplicates(trades)

    assert [trade.trade_id for trade in kept] == ["A-1", "A-3"]
    assert [(a.source_row, a.reason) for a in anomalies] == [(2, "duplicate")]


def test_fx_uses_latest_earlier_rate():
    rates = FxRates(
        {
            "EUR": {
                date(2026, 4, 2): Decimal("1.1"),
                date(2026, 4, 7): Decimal("1.2"),
            }
        }
    )

    rate, rate_date = rates.lookup("EUR", date(2026, 4, 6))
    assert rate == Decimal("1.1")
    assert rate_date == date(2026, 4, 2)

    usd_rate, usd_date = rates.lookup("USD", date(2026, 4, 4))
    assert usd_rate == Decimal("1")
    assert usd_date == date(2026, 4, 4)
