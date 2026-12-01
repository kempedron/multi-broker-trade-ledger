from __future__ import annotations

import bisect
import json
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from .models import LedgerRow, RawTrade

API_BASE = "https://api.frankfurter.dev/v1"


class FxUnavailable(RuntimeError):
    pass


class FxRates:
    def __init__(self, usd_per_unit: dict[str, dict[date, Decimal]] | None = None):
        self._rates = usd_per_unit or {}
        self._dates = {
            currency: sorted(series) for currency, series in self._rates.items()
        }

    @classmethod
    def empty(cls) -> "FxRates":
        return cls({})

    @classmethod
    def from_payload(
        cls, payload: dict, wanted: set[str]
    ) -> "FxRates":
        data: dict[str, dict[date, Decimal]] = defaultdict(dict)
        for date_text, quotes in payload.get("rates", {}).items():
            rate_date = date.fromisoformat(date_text)
            for currency, quote in quotes.items():
                if currency not in wanted or not quote:
                    continue
                data[currency][rate_date] = Decimal(1) / Decimal(str(quote))
        return cls(dict(data))

    @classmethod
    def fetch(
        cls,
        start: date,
        end: date,
        currencies: set[str],
        *,
        api_base: str = API_BASE,
        timeout: float = 30.0,
    ) -> "FxRates":
        wanted = sorted(c for c in currencies if c != "USD")
        if not wanted:
            return cls.empty()

        start = start - timedelta(days=14)
        query = urllib.parse.urlencode(
            {"base": "USD", "symbols": ",".join(wanted)}
        )
        url = f"{api_base}/{start.isoformat()}..{end.isoformat()}?{query}"
        request = urllib.request.Request(
            url, headers={"User-Agent": "multi-broker-ledger/0.1"}
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.load(response)
        except Exception as exc:  # network and JSON errors are both fatal here
            raise FxUnavailable(f"could not fetch FX rates from {url}: {exc}") from exc

        return cls.from_payload(payload, set(wanted))

    def lookup(self, currency: str, target: date) -> tuple[Decimal, date]:
        if currency == "USD":
            return Decimal(1), target

        series = self._rates.get(currency, {})
        if not series:
            raise FxUnavailable(f"no {currency} rates available")

        dates = self._dates[currency]
        index = bisect.bisect_right(dates, target) - 1
        if index < 0:
            raise FxUnavailable(
                f"no {currency} rate on or before {target.isoformat()}"
            )
        rate_date = dates[index]
        return series[rate_date], rate_date


def apply_fx(trades: list[RawTrade], rates: FxRates) -> list[LedgerRow]:
    rows: list[LedgerRow] = []
    for trade in trades:
        rate, rate_date = rates.lookup(
            trade.currency, trade.executed_at.date()
        )
        rows.append(
            LedgerRow(
                trade=trade,
                price_usd=trade.price * rate,
                fee_usd=trade.fee * rate,
                fx_rate=rate,
                fx_date=rate_date,
            )
        )
    return rows
