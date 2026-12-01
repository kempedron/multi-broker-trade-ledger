from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from .fx import FxRates, apply_fx
from .models import Anomaly, RawTrade
from .output import write_outputs
from .parsing import parse_broker_a, parse_broker_b, parse_broker_c
from .pnl import compute_pnl
from .processing import remove_duplicates


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ledger",
        description="Merge broker exports into a normalized trade ledger.",
    )
    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help="Folder containing broker_a.csv, broker_b.csv and broker_c.json",
    )
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Folder where ledger.csv, pnl.csv and anomalies.csv are written",
    )
    return parser


def run(input_dir: Path, out_dir: Path) -> tuple[int, int]:
    paths = {
        "a": input_dir / "broker_a.csv",
        "b": input_dir / "broker_b.csv",
        "c": input_dir / "broker_c.json",
    }
    missing = [str(path) for path in paths.values() if not path.is_file()]
    if missing:
        raise FileNotFoundError("missing input file(s): " + ", ".join(missing))

    trades: list[RawTrade] = []
    anomalies: list[Anomaly] = []
    for parser, key in (
        (parse_broker_a, "a"),
        (parse_broker_b, "b"),
        (parse_broker_c, "c"),
    ):
        parsed_trades, parsed_anomalies = parser(paths[key])
        trades.extend(parsed_trades)
        anomalies.extend(parsed_anomalies)

    kept, duplicate_anomalies = remove_duplicates(trades)
    anomalies.extend(duplicate_anomalies)

    currencies = {trade.currency for trade in kept}
    if currencies - {"USD"}:
        start = min(trade.executed_at.date() for trade in kept)
        end = max(trade.executed_at.date() for trade in kept)
        rates = FxRates.fetch(start, end, currencies)
    else:
        rates = FxRates.empty()

    ledger_rows = apply_fx(kept, rates)
    pnl_rows, pnl_anomalies = compute_pnl(ledger_rows)
    anomalies.extend(pnl_anomalies)

    write_outputs(out_dir, ledger_rows, pnl_rows, anomalies)
    return len(ledger_rows), len(anomalies)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        kept, anomalies = run(args.input, args.out)
    except Exception as exc:
        print(f"ledger: error: {exc}", file=sys.stderr)
        return 1
    print(f"ledger: wrote {kept} trades and {anomalies} anomalies to {args.out}")
    return 0
