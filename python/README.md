# marketapi (Python)

One file, standard library only (Python 3.9+). Download it into your project:

```
curl -O https://app.marketapi.app/sdk/marketapi.py
pip install websockets             # only if you use the live stream
```

```python
from marketapi import MarketAPI, MarketAPIError
api = MarketAPI("mdp_live_...")
print(api.latest(["EURUSD", "XAUUSD"], require_live=True))
for bar in api.bars("EURUSD", "D1", "2024-01-01", "2026-01-01"):
    print(bar["time"], bar["close"])
```
Errors raise `MarketAPIError` with `status`, `code`, `detail`, `request_id`. Rate limits and server errors are retried.

This folder also holds `pyproject.toml`, so the same file can be published to PyPI as `marketapi` later
(`python -m build && twine upload dist/*`). Until then, install it by downloading the file as above.

Version 1.1 adds the economic calendar, technical indicators, the screener, company fundamentals, the company
profile and the valuation, and live candles in the stream:

```python
api.calendar("today", "tomorrow", countries=["US"], importance=3)
api.indicator("EURUSD", "H1", "rsi", period=14, limit=50)
for row in api.screener(market=["Forex"], min_rsi_d1=70): print(row["symbol"])
api.fundamentals("AAPL", statement="income"); api.company("AAPL"); api.valuation("AAPL")
async for msg in api.stream(["EURUSD"], bars=["M1"]): print(msg)
```
