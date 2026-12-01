# Notes

## Assumptions forced by the data

- CSV physical lines are counted from the header (`header = 1`). Blank lines are skipped but still count; the BOM in `broker_a.csv` is stripped.
- Broker B uses `;`, decimal commas and space thousands separators. Broker A/C use dot decimals. Tickers are upper-cased and cut at the first dot (`AAPL.US` -> `AAPL`).
- Broker C stores symbol/side/currency at order level; each fill inherits them. Order/fill side aliases are normalized (`B`, `buy`, `BUY`, `S`, `Sell`, ...).
- Duplicate matching is on broker + ticker + side + quantity + price, comparing against already kept rows within 1 second. "First" means first in input order (A/B/C, physical row/fill order); kept rows are then sorted for the ledger. Exact copies are logged too. The data has duplicates in all three brokers.
- Invalid rows are rejected in this order: date, ticker, side, quantity, price, currency, fee. That yields one reason per bad row.
- A sell larger than current FIFO holdings stays in the ledger and counts in `quantity_sold`; only the matched part enters P&L. The row gets `sell_exceeds_holdings`. All of a ticker's fees are still subtracted.
- FX is fetched in one range request (base USD) and inverted to USD per unit. Weekends/holidays use the latest earlier ECB date. Fees are converted with the same trade-date rate.
- P&L is FIFO per ticker across brokers, using USD prices, in ledger order.

## What I would do next

- Add a persistent/on-disk FX cache with retry/backoff and an offline fixture mode.
- Make broker schemas configurable instead of fixed files/columns.
- Add a golden-file end-to-end test against the provided fixture (current CLI test isolates FX).
- Decide explicitly whether short positions or partial fill corrections need support; current spec leaves unmatched sells out of P&L.
- Add CI (pytest + ruff) and a `--strict` mode that exits non-zero when anomalies exist.

## Time spent

About 2.5 hours: parsing/normalization, FX + FIFO P&L, tests, outputs and docs.
