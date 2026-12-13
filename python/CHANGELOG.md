# Changelog

## 1.2.2 (2026-12)
- Listed in the official MCP Registry: `uvx marketapi-app` now starts the MCP server too.

## 1.2.1 (2026-12)
- Links to the website in the README and on PyPI now say where the visit came from.

## 1.2.0 (2026-12)
- Published on PyPI as `marketapi-app` (import `marketapi`).
- `price()` (exact mid price as `Decimal`) and `quote()` for one ticker.
- `bars_df()` / `ticks_df()` (pandas DataFrames, optional `exact=True` decimals) and `bars_csv()`.
- The API key can come from the `MARKETAPI_KEY` environment variable.
- The `marketapi` command line tool and the `marketapi-mcp` bridge for AI assistants.
- Retries also on time-outs and dropped connections, with a little jitter.

## 1.1.0
- Economic calendar, technical indicators, screener, fundamentals, company profile, valuation; live candles in the
  stream.

## 1.0.0
- Latest prices, candles, ticks, tickers, market status, account and the live stream.
