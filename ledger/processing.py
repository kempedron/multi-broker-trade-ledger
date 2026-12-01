from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from decimal import Decimal

from .models import Anomaly, RawTrade


def ledger_sort_key(trade: RawTrade) -> tuple[datetime, str]:
    return (trade.executed_at, trade.trade_id)


def remove_duplicates(
    trades: list[RawTrade],
) -> tuple[list[RawTrade], list[Anomaly]]:
    ordered = sorted(trades, key=ledger_sort_key)
    kept: list[RawTrade] = []
    anomalies: list[Anomaly] = []
    seen: dict[tuple[str, str, str, Decimal, Decimal], list[datetime]] = defaultdict(list)

    for trade in ordered:
        key = (trade.broker, trade.ticker, trade.side, trade.quantity, trade.price)
        is_duplicate = any(
            abs((trade.executed_at - previous).total_seconds()) <= 1.0
            for previous in seen[key]
        )
        if is_duplicate:
            anomalies.append(
                Anomaly(trade.source_file, trade.source_row, "duplicate", trade.raw)
            )
            continue
        seen[key].append(trade.executed_at)
        kept.append(trade)

    return kept, anomalies
