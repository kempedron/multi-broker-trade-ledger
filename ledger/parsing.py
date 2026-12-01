from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .models import Anomaly, RawTrade

KNOWN_CURRENCIES = {"USD", "EUR", "PLN", "CHF", "GBP"}


class TradeValidationError(ValueError):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def read_text(path: Path) -> str:
    data = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnicodeError(f"cannot decode {path}")


def read_text_lines(path: Path) -> list[str]:
    return read_text(path).splitlines()


def normalize_ticker(value: object) -> str:
    text = "" if value is None else str(value)
    text = text.replace("\ufeff", "").strip()
    if not text:
        return ""
    return text.split(".", 1)[0].strip().upper()


def normalize_side(value: object) -> str | None:
    text = "" if value is None else str(value).strip().upper()
    if text in {"B", "BUY", "BOT", "BOUGHT"}:
        return "BUY"
    if text in {"S", "SELL", "SLD", "SOLD"}:
        return "SELL"
    return None


def parse_number(value: object, decimal_comma: bool | None = None) -> Decimal:
    if value is None:
        raise ValueError("missing number")
    if isinstance(value, bool):
        raise ValueError("boolean is not a number")

    text = str(value).strip()
    for space in ("\u00a0", "\u202f", "\u2009"):
        text = text.replace(space, "")
    text = text.replace(" ", "")
    if not text:
        raise ValueError("empty number")

    if decimal_comma is True:
        text = text.replace(".", "").replace(",", ".")
    elif decimal_comma is False:
        text = text.replace(",", "")
    elif "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")

    try:
        number = Decimal(text)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("bad number") from exc
    if not number.is_finite():
        raise ValueError("non-finite number")
    return number


def parse_us_date(value: str) -> datetime:
    parsed = datetime.strptime(value.strip(), "%m/%d/%Y")
    return parsed.replace(tzinfo=timezone.utc)


def parse_eu_date(value: str) -> datetime:
    parsed = datetime.strptime(value.strip(), "%d.%m.%Y")
    return parsed.replace(tzinfo=timezone.utc)


def parse_iso_utc(value: str) -> datetime:
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).replace(microsecond=0)


def build_trade(
    *,
    broker: str,
    source_file: str,
    source_row: int,
    raw: str,
    date_value: object,
    date_parser,
    ticker_value: object,
    side_value: object,
    quantity_value: object,
    price_value: object,
    currency_value: object,
    fee_value: object,
    decimal_comma: bool = False,
) -> RawTrade:
    try:
        executed_at = date_parser("" if date_value is None else str(date_value))
    except (ValueError, TypeError):
        raise TradeValidationError("bad_date")

    ticker = normalize_ticker(ticker_value)
    if not ticker:
        raise TradeValidationError("missing_ticker")

    side = normalize_side(side_value)
    if side is None:
        raise TradeValidationError("bad_side")

    try:
        quantity = parse_number(quantity_value, decimal_comma)
    except ValueError:
        raise TradeValidationError("unparseable_number")
    if quantity <= 0:
        raise TradeValidationError("non_positive_quantity")

    try:
        price = parse_number(price_value, decimal_comma)
    except ValueError:
        raise TradeValidationError("unparseable_number")
    if price <= 0:
        raise TradeValidationError("non_positive_price")

    currency = "" if currency_value is None else str(currency_value).strip().upper()
    if currency not in KNOWN_CURRENCIES:
        raise TradeValidationError("unknown_currency")

    if fee_value is None or str(fee_value).strip() == "":
        fee = Decimal("0")
    else:
        try:
            fee = parse_number(fee_value, decimal_comma)
        except ValueError:
            raise TradeValidationError("unparseable_number")

    return RawTrade(
        broker=broker,
        source_file=source_file,
        source_row=source_row,
        executed_at=executed_at,
        ticker=ticker,
        side=side,
        quantity=quantity,
        price=price,
        currency=currency,
        fee=fee,
        raw=raw,
    )


def _parse_csv(
    path: Path,
    *,
    broker: str,
    delimiter: str,
    date_parser,
    columns: dict[str, int],
    decimal_comma: bool,
) -> tuple[list[RawTrade], list[Anomaly]]:
    trades: list[RawTrade] = []
    anomalies: list[Anomaly] = []
    source_file = path.name

    for line_number, line in enumerate(read_text_lines(path), start=1):
        if line_number == 1:
            continue
        raw = line.lstrip("\ufeff")
        if not raw.strip():
            continue

        try:
            cells = next(csv.reader([raw], delimiter=delimiter))
        except csv.Error:
            anomalies.append(Anomaly(source_file, line_number, "unparseable_number", raw))
            continue

        def cell(name: str) -> str:
            index = columns[name]
            if index >= len(cells):
                return ""
            return cells[index]

        try:
            trade = build_trade(
                broker=broker,
                source_file=source_file,
                source_row=line_number,
                raw=raw,
                date_value=cell("date"),
                date_parser=date_parser,
                ticker_value=cell("ticker"),
                side_value=cell("side"),
                quantity_value=cell("quantity"),
                price_value=cell("price"),
                currency_value=cell("currency") if "currency" in columns else "USD",
                fee_value=cell("fee") if "fee" in columns else None,
                decimal_comma=decimal_comma,
            )
        except TradeValidationError as exc:
            anomalies.append(Anomaly(source_file, line_number, exc.reason, raw))
            continue
        trades.append(trade)

    return trades, anomalies


def parse_broker_a(path: Path) -> tuple[list[RawTrade], list[Anomaly]]:
    return _parse_csv(
        path,
        broker="A",
        delimiter=",",
        date_parser=parse_us_date,
        columns={
            "date": 0,
            "ticker": 1,
            "side": 2,
            "quantity": 3,
            "price": 4,
            "fee": 5,
        },
        decimal_comma=False,
    )


def parse_broker_b(path: Path) -> tuple[list[RawTrade], list[Anomaly]]:
    return _parse_csv(
        path,
        broker="B",
        delimiter=";",
        date_parser=parse_eu_date,
        columns={
            "date": 0,
            "ticker": 1,
            "side": 2,
            "quantity": 3,
            "price": 4,
            "currency": 5,
            "fee": 6,
        },
        decimal_comma=True,
    )


def parse_broker_c(path: Path) -> tuple[list[RawTrade], list[Anomaly]]:
    trades: list[RawTrade] = []
    anomalies: list[Anomaly] = []
    source_file = path.name
    document = json.loads(read_text(path))

    fill_number = 0
    for order in document.get("orders", []):
        if not isinstance(order, dict):
            continue
        for fill in order.get("fills", []) or []:
            fill_number += 1
            if not isinstance(fill, dict):
                raw = json.dumps(fill, ensure_ascii=False)
                anomalies.append(
                    Anomaly(source_file, fill_number, "unparseable_number", raw)
                )
                continue

            raw = json.dumps(fill, ensure_ascii=False)
            try:
                trade = build_trade(
                    broker="C",
                    source_file=source_file,
                    source_row=fill_number,
                    raw=raw,
                    date_value=fill.get("executed_at"),
                    date_parser=parse_iso_utc,
                    ticker_value=order.get("symbol"),
                    side_value=order.get("side"),
                    quantity_value=fill.get("quantity"),
                    price_value=fill.get("price"),
                    currency_value=order.get("currency"),
                    fee_value=fill.get("fee"),
                    decimal_comma=False,
                )
            except TradeValidationError as exc:
                anomalies.append(Anomaly(source_file, fill_number, exc.reason, raw))
                continue
            trades.append(trade)

    return trades, anomalies
