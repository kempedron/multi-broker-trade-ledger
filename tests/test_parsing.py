import json
from decimal import Decimal
from pathlib import Path

from ledger.parsing import (
    normalize_side,
    normalize_ticker,
    parse_broker_a,
    parse_broker_b,
    parse_broker_c,
    parse_eu_date,
    parse_iso_utc,
    parse_number,
    parse_us_date,
)


def test_parse_number_decimal_comma_and_spaces():
    assert parse_number("1 179,46", decimal_comma=True) == Decimal("1179.46")
    assert parse_number("82,80", decimal_comma=True) == Decimal("82.80")
    assert parse_number("1.234,56") == Decimal("1234.56")
    assert parse_number("1,234.56") == Decimal("1234.56")


def test_parse_number_uses_broker_specific_thousands_separator():
    assert parse_number("1,234", decimal_comma=False) == Decimal("1234")
    assert parse_number("1.234", decimal_comma=True) == Decimal("1234")
    assert parse_number("1 234", decimal_comma=False) == Decimal("1234")


def test_normalization():
    assert normalize_ticker(" aapl.us ") == "AAPL"
    assert normalize_ticker("SAP.DE") == "SAP"
    assert normalize_side("b") == "BUY"
    assert normalize_side("Sell") == "SELL"
    assert normalize_side("hold") is None


def test_date_formats():
    assert parse_us_date("04/01/2026").isoformat() == "2026-04-01T00:00:00+00:00"
    assert parse_eu_date("01.04.2026").isoformat() == "2026-04-01T00:00:00+00:00"


def test_broker_a_physical_rows_and_invalid_rows(tmp_path: Path):
    path = tmp_path / "broker_a.csv"
    path.write_text(
        "\ufeffDate,Symbol,Side,Quantity,Price,Commission\n"
        "04/01/2026,AAPL,BUY,80,231.29,1.00\n"
        "\n"
        "13/45/2026,NVDA,BUY,12,148.24,1.00\n"
        "04/02/2026,AAPL,BUY,0,231.29,1.00\n",
        encoding="utf-8",
    )

    trades, anomalies = parse_broker_a(path)

    assert [trade.trade_id for trade in trades] == ["A-2"]
    assert trades[0].source_row == 2
    assert trades[0].fee == Decimal("1.00")
    assert [(a.source_row, a.reason) for a in anomalies] == [
        (4, "bad_date"),
        (5, "non_positive_quantity"),
    ]


def test_broker_b_semicolon_decimal_comma_and_ticker_suffix(tmp_path: Path):
    path = tmp_path / "broker_b.csv"
    path.write_text(
        "Trade Date;Instrument;Direction;Quantity;Price;Currency;Fee\n"
        "01.04.2026;ASML.NL;Buy;78;1 179,46;EUR;82,80\n"
        "11.05.2026;SAP.DE;Buy;7;277,83;XYZ;2,50\n",
        encoding="utf-8",
    )

    trades, anomalies = parse_broker_b(path)

    assert len(trades) == 1
    trade = trades[0]
    assert trade.ticker == "ASML"
    assert trade.quantity == Decimal("78")
    assert trade.price == Decimal("1179.46")
    assert trade.fee == Decimal("82.80")
    assert [(a.source_row, a.reason) for a in anomalies] == [(3, "unknown_currency")]


def test_broker_c_fill_numbering_and_bad_side(tmp_path: Path):
    path = tmp_path / "broker_c.json"
    path.write_text(
        json.dumps(
            {
                "orders": [
                    {
                        "symbol": "MSFT",
                        "side": "buy",
                        "currency": "USD",
                        "fills": [
                            {
                                "executed_at": "2026-04-02T11:16:04Z",
                                "quantity": "34",
                                "price": 411.57,
                                "fee": 5.6,
                            },
                            {
                                "executed_at": "2026-04-02T11:16:10Z",
                                "quantity": "1O",
                                "price": 413.94,
                                "fee": 1.32,
                            },
                        ],
                    },
                    {
                        "symbol": "AZN",
                        "side": "hold",
                        "currency": "GBP",
                        "fills": [
                            {
                                "executed_at": "2026-04-13T12:49:02+02:00",
                                "quantity": "10",
                                "price": 104.98,
                                "fee": 0.42,
                            }
                        ],
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    trades, anomalies = parse_broker_c(path)

    assert [trade.trade_id for trade in trades] == ["C-1"]
    assert trades[0].executed_at.isoformat() == "2026-04-02T11:16:04+00:00"
    assert [(a.source_row, a.reason) for a in anomalies] == [
        (2, "unparseable_number"),
        (3, "bad_side"),
    ]


def test_broker_c_converts_timestamp_offset_to_utc(tmp_path: Path):
    path = tmp_path / "broker_c.json"
    path.write_text(
        json.dumps(
            {
                "orders": [
                    {
                        "symbol": "ADS",
                        "side": "B",
                        "currency": "EUR",
                        "fills": [
                            {
                                "executed_at": "2026-05-05T00:40:00+02:00",
                                "quantity": "52",
                                "price": 194.52,
                                "fee": 4.05,
                            }
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    trades, anomalies = parse_broker_c(path)

    assert anomalies == []
    assert trades[0].executed_at.isoformat() == "2026-05-04T22:40:00+00:00"


def test_iso_timestamp_is_normalized_to_whole_utc_seconds():
    assert (
        parse_iso_utc("2026-04-01T12:00:00.987Z").isoformat()
        == "2026-04-01T12:00:00+00:00"
    )
