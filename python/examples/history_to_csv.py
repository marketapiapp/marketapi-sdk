"""Daily candles of several tickers into CSV files (exact prices, as sent)."""
from marketapi import MarketAPI

api = MarketAPI()
for symbol in ("XAUUSD", "EURUSD", "US500"):
    n = api.bars_csv(f"{symbol}_daily.csv", symbol, "D1", "2015-01-01", "2026-01-01")
    print(f"{symbol}: {n} candles")
