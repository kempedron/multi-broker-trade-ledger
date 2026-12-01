import csv
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from ledger.models import Anomaly, LedgerRow, PnlRow, RawTrade
from ledger.output import write_outputs


def make_ledger_row() -> LedgerRow:
    trade = RawTrade(
        broker="B",
        source_file="broker_b.csv",
        source_row=2,
        executed_at=datetime(2026, 4, 1, 12, 0, tzinfo=timezone.utc),
        ticker="SAP",
        side="BUY",
        quantity=Decimal("1"),
        price=Decimal("100"),
        currency="EUR",
        fee=Decimal("1"),
        raw="raw",
    )
    return LedgerRow(
        trade=trade,
        price_usd=Decimal("1.23445"),
        fee_usd=Decimal("2.34555"),
        fx_rate=Decimal("0.1234565"),
        fx_date=date(2026, 3, 31),
    )


def test_output_rounding_and_columns(tmp_path: Path):
    pnl = PnlRow(
        ticker="SAP",
        buys=1,
        sells=0,
        quantity_bought=Decimal("1"),
        quantity_sold=Decimal("0"),
        realized_pnl_usd=Decimal("1.005"),
        fees_usd=Decimal("2.675"),
        open_quantity=Decimal("1"),
    )
    anomalies = [
        Anomaly("broker_c.json", 9, "bad_side", '{"fill":"b"}'),
        Anomaly("broker_a.csv", 3, "bad_date", "x,y"),
    ]

    write_outputs(tmp_path, [make_ledger_row()], [pnl], anomalies)

    with (tmp_path / "ledger.csv").open(newline="", encoding="utf-8") as handle:
        ledger = list(csv.DictReader(handle))
    assert ledger[0]["trade_id"] == "B-2"
    assert ledger[0]["executed_at_utc"] == "2026-04-01T12:00:00Z"
    assert ledger[0]["price_usd"] == "1.2345"
    assert ledger[0]["fee_usd"] == "2.3456"
    assert ledger[0]["fx_rate"] == "0.123457"
    assert ledger[0]["fx_date"] == "2026-03-31"

    with (tmp_path / "pnl.csv").open(newline="", encoding="utf-8") as handle:
        pnl_rows = list(csv.DictReader(handle))
    assert pnl_rows[0]["realized_pnl_usd"] == "1.01"
    assert pnl_rows[0]["fees_usd"] == "2.68"

    with (tmp_path / "anomalies.csv").open(newline="", encoding="utf-8") as handle:
        anomaly_rows = list(csv.DictReader(handle))
    assert [row["source_file"] for row in anomaly_rows] == [
        "broker_a.csv",
        "broker_c.json",
    ]
    assert anomaly_rows[0]["raw"] == "x,y"
