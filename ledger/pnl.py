from __future__ import annotations

from collections import defaultdict, deque
from decimal import Decimal

from .models import Anomaly, LedgerRow, PnlRow
from .processing import ledger_sort_key


def compute_pnl(
    ledger_rows: list[LedgerRow],
) -> tuple[list[PnlRow], list[Anomaly]]:
    grouped: dict[str, list[LedgerRow]] = defaultdict(list)
    for row in ledger_rows:
        grouped[row.trade.ticker].append(row)

    pnl_rows: list[PnlRow] = []
    anomalies: list[Anomaly] = []

    for ticker in sorted(grouped):
        rows = sorted(grouped[ticker], key=lambda row: ledger_sort_key(row.trade))
        lots: deque[list[Decimal]] = deque()
        buys = 0
        sells = 0
        quantity_bought = Decimal(0)
        quantity_sold = Decimal(0)
        matched_sold = Decimal(0)
        fees = Decimal(0)
        realized = Decimal(0)

        for row in rows:
            trade = row.trade
            fees += row.fee_usd

            if trade.side == "BUY":
                buys += 1
                quantity_bought += trade.quantity
                lots.append([trade.quantity, row.price_usd])
                continue

            sells += 1
            quantity_sold += trade.quantity
            remaining = trade.quantity
            while remaining > 0 and lots:
                lot = lots[0]
                take = min(remaining, lot[0])
                realized += take * (row.price_usd - lot[1])
                lot[0] -= take
                remaining -= take
                matched_sold += take
                if lot[0] == 0:
                    lots.popleft()

            if remaining > 0:
                anomalies.append(
                    Anomaly(
                        trade.source_file,
                        trade.source_row,
                        "sell_exceeds_holdings",
                        trade.raw,
                    )
                )

        realized -= fees
        pnl_rows.append(
            PnlRow(
                ticker=ticker,
                buys=buys,
                sells=sells,
                quantity_bought=quantity_bought,
                quantity_sold=quantity_sold,
                realized_pnl_usd=realized,
                fees_usd=fees,
                open_quantity=quantity_bought - matched_sold,
            )
        )

    return pnl_rows, anomalies
