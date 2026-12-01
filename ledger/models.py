from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal


@dataclass(frozen=True)
class RawTrade:
    broker: str
    source_file: str
    source_row: int
    executed_at: datetime
    ticker: str
    side: str
    quantity: Decimal
    price: Decimal
    currency: str
    fee: Decimal
    raw: str

    @property
    def trade_id(self) -> str:
        return f"{self.broker}-{self.source_row}"


@dataclass(frozen=True)
class Anomaly:
    source_file: str
    source_row: int
    reason: str
    raw: str


@dataclass(frozen=True)
class LedgerRow:
    trade: RawTrade
    price_usd: Decimal
    fee_usd: Decimal
    fx_rate: Decimal
    fx_date: date

    @property
    def trade_id(self) -> str:
        return self.trade.trade_id


@dataclass(frozen=True)
class PnlRow:
    ticker: str
    buys: int
    sells: int
    quantity_bought: Decimal
    quantity_sold: Decimal
    realized_pnl_usd: Decimal
    fees_usd: Decimal
    open_quantity: Decimal
