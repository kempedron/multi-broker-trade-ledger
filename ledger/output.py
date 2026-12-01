from __future__ import annotations

import csv
from datetime import timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from .models import Anomaly, LedgerRow, PnlRow
from .processing import ledger_sort_key

LEDGER_COLUMNS = [
    "trade_id",
    "broker",
    "executed_at_utc",
    "ticker",
    "side",
    "quantity",
    "price",
    "currency",
    "fee",
    "price_usd",
    "fee_usd",
    "fx_rate",
    "fx_date",
    "source_file",
    "source_row",
]

PNL_COLUMNS = [
    "ticker",
    "buys",
    "sells",
    "quantity_bought",
    "quantity_sold",
    "realized_pnl_usd",
    "fees_usd",
    "open_quantity",
]

ANOMALY_COLUMNS = ["source_file", "source_row", "reason", "raw"]


def plain(value: Decimal) -> str:
    return format(value, "f")


def fixed(value: Decimal, places: int) -> str:
    quantum = Decimal(1).scaleb(-places)
    rounded = value.quantize(quantum, rounding=ROUND_HALF_UP)
    if rounded == 0:
        rounded = abs(rounded)
    return f"{rounded:.{places}f}"


def utc_text(row: LedgerRow) -> str:
    return row.trade.executed_at.astimezone(timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


def _write_csv(path: Path, columns: list[str], rows: list[list[str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(rows)


def write_outputs(
    out_dir: Path,
    ledger_rows: list[LedgerRow],
    pnl_rows: list[PnlRow],
    anomalies: list[Anomaly],
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    ledger_rows = sorted(ledger_rows, key=lambda row: ledger_sort_key(row.trade))
    ledger_data: list[list[str]] = []
    for row in ledger_rows:
        trade = row.trade
        ledger_data.append(
            [
                trade.trade_id,
                trade.broker,
                utc_text(row),
                trade.ticker,
                trade.side,
                plain(trade.quantity),
                plain(trade.price),
                trade.currency,
                plain(trade.fee),
                fixed(row.price_usd, 4),
                fixed(row.fee_usd, 4),
                fixed(row.fx_rate, 6),
                row.fx_date.isoformat(),
                trade.source_file,
                str(trade.source_row),
            ]
        )
    _write_csv(out_dir / "ledger.csv", LEDGER_COLUMNS, ledger_data)

    pnl_data: list[list[str]] = []
    for row in sorted(pnl_rows, key=lambda item: item.ticker):
        pnl_data.append(
            [
                row.ticker,
                str(row.buys),
                str(row.sells),
                plain(row.quantity_bought),
                plain(row.quantity_sold),
                fixed(row.realized_pnl_usd, 2),
                fixed(row.fees_usd, 2),
                plain(row.open_quantity),
            ]
        )
    _write_csv(out_dir / "pnl.csv", PNL_COLUMNS, pnl_data)

    anomaly_data: list[list[str]] = []
    for anomaly in sorted(
        anomalies, key=lambda item: (item.source_file, item.source_row, item.reason)
    ):
        anomaly_data.append(
            [
                anomaly.source_file,
                str(anomaly.source_row),
                anomaly.reason,
                anomaly.raw,
            ]
        )
    _write_csv(out_dir / "anomalies.csv", ANOMALY_COLUMNS, anomaly_data)
