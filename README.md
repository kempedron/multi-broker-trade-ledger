# Multi-broker trade ledger

Requires Python 3.11+. No runtime dependencies.

```bash
python -m ledger --input data/ --out output/
python -m pytest        # tests (requires pytest)
```

Makes one ECB FX request to `api.frankfurter.dev`; writes `ledger.csv`, `pnl.csv`, `anomalies.csv`.
