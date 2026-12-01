from datetime import date, datetime, timezone
from decimal import Decimal

from ledger.models import LedgerRow, RawTrade
from ledger.pnl import compute_pnl


def make_row(row: int, side: str, qty: str, price: str, fee: str) -> LedgerRow:
    trade = RawTrade(
        broker="A",
        source_file="broker_a.csv",
        source_row=row,
        executed_at=datetime(2026, 4, row, 12, 0, tzinfo=timezone.utc),
        ticker="AAPL",
        side=side,
        quantity=Decimal(qty),
        price=Decimal(price),
        currency="USD",
        fee=Decimal(fee),
        raw=f"row {row}",
    )
    return LedgerRow(
        trade=trade,
        price_usd=Decimal(price),
        fee_usd=Decimal(fee),
        fx_rate=Decimal("1"),
        fx_date=date(2026, 4, row),
    )


def test_fifo_realized_pnl_and_oversell():
    rows = [
        make_row(1, "BUY", "10", "100", "1"),
        make_row(2, "BUY", "10", "120", "1"),
        make_row(3, "SELL", "15", "130", "1"),
        make_row(4, "SELL", "10", "140", "1"),
    ]

    pnl, anomalies = compute_pnl(rows)

    assert len(pnl) == 1
    result = pnl[0]
    assert result.ticker == "AAPL"
    assert result.buys == 2
    assert result.sells == 2
    assert result.quantity_bought == Decimal("20")
    assert result.quantity_sold == Decimal("25")
    assert result.open_quantity == Decimal("0")
    assert result.fees_usd == Decimal("4")
    assert result.realized_pnl_usd == Decimal("446")
    assert [(a.source_row, a.reason) for a in anomalies] == [
        (4, "sell_exceeds_holdings")
    ]


def test_fifo_partial_open_quantity():
    rows = [
        make_row(1, "BUY", "8", "100", "0"),
        make_row(2, "BUY", "2", "110", "0"),
        make_row(3, "SELL", "5", "120", "0"),
    ]

    pnl, anomalies = compute_pnl(rows)

    assert pnl[0].open_quantity == Decimal("5")
    assert pnl[0].realized_pnl_usd == Decimal("100")
    assert anomalies == []
