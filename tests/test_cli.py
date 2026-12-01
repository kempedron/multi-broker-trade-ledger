import csv
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from ledger.cli import run
from ledger.fx import FxRates


def test_run_end_to_end_with_injected_fx(tmp_path: Path, monkeypatch):
    input_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    input_dir.mkdir()
    (input_dir / "broker_a.csv").write_text(
        "Date,Symbol,Side,Quantity,Price,Commission\n"
        "04/01/2026,AAPL,BUY,2,100,1\n",
        encoding="utf-8",
    )
    (input_dir / "broker_b.csv").write_text(
        "Trade Date;Instrument;Direction;Quantity;Price;Currency;Fee\n"
        "01.04.2026;SAP.DE;Buy;1;100,00;EUR;2,00\n",
        encoding="utf-8",
    )
    (input_dir / "broker_c.json").write_text(
        json.dumps(
            {
                "orders": [
                    {
                        "symbol": "AAPL",
                        "side": "S",
                        "currency": "USD",
                        "fills": [
                            {
                                "executed_at": "2026-04-02T10:00:00Z",
                                "quantity": "1",
                                "price": 110,
                                "fee": 0.5,
                            }
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    rates = FxRates({"EUR": {date(2026, 4, 1): Decimal("1.1")}})
    monkeypatch.setattr(FxRates, "fetch", classmethod(lambda cls, *args, **kwargs: rates))

    kept, anomalies = run(input_dir, output_dir)

    assert kept == 3
    assert anomalies == 0

    with (output_dir / "ledger.csv").open(newline="", encoding="utf-8") as handle:
        ledger = list(csv.DictReader(handle))
    assert [row["trade_id"] for row in ledger] == ["A-2", "B-2", "C-1"]
    assert ledger[1]["price_usd"] == "110.0000"
    assert ledger[1]["fee_usd"] == "2.2000"
    assert ledger[1]["fx_rate"] == "1.100000"
    assert ledger[1]["fx_date"] == "2026-04-01"

    with (output_dir / "pnl.csv").open(newline="", encoding="utf-8") as handle:
        pnl = list(csv.DictReader(handle))
    by_ticker = {row["ticker"]: row for row in pnl}
    assert by_ticker["AAPL"]["realized_pnl_usd"] == "8.50"
    assert by_ticker["AAPL"]["fees_usd"] == "1.50"
    assert by_ticker["AAPL"]["open_quantity"] == "1"
    assert by_ticker["SAP"]["realized_pnl_usd"] == "-2.20"
    assert by_ticker["SAP"]["open_quantity"] == "1"


ROOT = Path(__file__).resolve().parents[1]


def test_committed_outputs_match_pipeline_with_fixture(tmp_path: Path, monkeypatch):
    payload = json.loads(
        (ROOT / "tests" / "fixtures" / "fx_payload.json").read_text(encoding="utf-8")
    )
    rates = FxRates.from_payload(payload, {"EUR", "PLN", "CHF", "GBP"})
    monkeypatch.setattr(FxRates, "fetch", classmethod(lambda cls, *args, **kwargs: rates))

    kept, anomalies = run(ROOT / "data", tmp_path)

    assert kept == 159
    assert anomalies == 14
    for name in ("ledger.csv", "pnl.csv", "anomalies.csv"):
        assert (tmp_path / name).read_text(encoding="utf-8") == (
            ROOT / "output" / name
        ).read_text(encoding="utf-8")
