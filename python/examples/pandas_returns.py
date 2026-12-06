"""Hourly returns and volatility with pandas: pip install "marketapi-app[pandas]"."""
from marketapi import MarketAPI

api = MarketAPI()
df = api.bars_df("EURUSD", "H1", "2026-01-01", "2026-02-01")
returns = df["close"].pct_change().dropna()
print(df.tail())
print(f"hourly volatility: {returns.std():.5%}, best hour: {returns.max():.3%}, worst hour: {returns.min():.3%}")
