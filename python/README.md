# MarketAPI for Python

<!-- mcp-name: io.github.marketapiapp/marketapi -->

Live and historical prices for **forex, gold and other metals, indices, stocks, crypto and commodities**, from one
simple API. This is the official Python client of [MarketAPI](https://marketapi.app): a library, a command-line tool
and a bridge for AI assistants (MCP).

- **No dependencies**: the standard library only (pandas and websockets are optional extras)
- **Exact prices**: quotes arrive as strings with the ticker's own digits; `price()` returns a `Decimal`
- **History made easy**: candles from 1 minute to 1 month and every tick, paged for you
- **Reliable**: rate limits and short outages are retried automatically, waiting as the server asks
- **Pay as you go or monthly plans**, with free credits on sign-up: [pricing](https://app.marketapi.app/pricing?utm_source=sdk-readme&utm_medium=listing&utm_campaign=python-sdk&utm_content=pricing)

```bash
pip install marketapi-app            # the client and the `marketapi` command
pip install "marketapi-app[pandas]"  # + DataFrames
pip install "marketapi-app[stream]"  # + the live stream
```

Get a free API key at [app.marketapi.app](https://app.marketapi.app/signup?utm_source=sdk-readme&utm_medium=listing&utm_campaign=python-sdk&utm_content=signup), then:

```python
from marketapi import MarketAPI

api = MarketAPI("mdp_live_...")      # or set MARKETAPI_KEY and call MarketAPI()

print(api.price("XAUUSD"))           # the latest mid price of gold, e.g. Decimal('2650.415')

for q in api.latest(["EURUSD", "XAUUSD", "US500"]):
    print(q["symbol"], q["bid"], q["ask"], q["status"])     # status: LIVE, MARKET_CLOSED ...
```

## History

```python
# daily gold candles since 2012, every page fetched for you
for bar in api.bars("XAUUSD", "D1", "2012-01-01", "2026-01-01"):
    print(bar["time"], bar["open"], bar["high"], bar["low"], bar["close"])

# as a pandas DataFrame indexed by time (UTC)
df = api.bars_df("EURUSD", "H1", "2026-01-01", "2026-02-01")
print(df["close"].pct_change().describe())

# exact decimals instead of floats
df = api.bars_df("EURUSD", "M1", "2026-01-05", "2026-01-06", exact=True)

# straight into a CSV file
api.bars_csv("gold_daily.csv", "XAUUSD", "D1", "2015-01-01", "2026-01-01")

# every tick of five minutes
for t in api.ticks("EURUSD", "2026-01-05T10:00:00Z", "2026-01-05T10:05:00Z"):
    print(t)
```

Timeframes: `M1 M5 M15 M30 H1 H4 D1 W1 MN1`. Dates can be `"YYYY-MM-DD"`, ISO times or `datetime` objects
(UTC). A ticker's digits, contract and trading hours: `api.symbol("XAUUSD")`.

## Find tickers

```python
for s in api.symbols(q="gold"):
    print(s["symbol"], s["description"])
```

## Live stream

```python
import asyncio
from marketapi import MarketAPI

async def main():
    api = MarketAPI()
    async for msg in api.stream(["EURUSD", "XAUUSD"], bars=["M1"]):
        print(msg)                   # quotes, and live 1-minute candles with "type": "bar"

asyncio.run(main())
```

## More data (when your plan offers it)

```python
api.calendar("today", "tomorrow", countries=["US"], importance=3)     # economic calendar
api.indicator("EURUSD", "H1", "rsi", period=14, limit=50)             # technical indicators
for row in api.screener(market=["Forex"], min_rsi_d1=70):             # screener
    print(row["symbol"])
api.fundamentals("AAPL", statement="income"); api.company("AAPL"); api.valuation("AAPL")
api.account()                                                         # balance, plan and limits (free)
```

## Errors

Every error raises `MarketAPIError` with `status`, `code`, `detail` and `request_id`:

```python
from marketapi import MarketAPI, MarketAPIError

try:
    MarketAPI().latest(["EURUSD"])
except MarketAPIError as e:
    if e.code == "insufficient_balance":
        print("Top up at https://app.marketapi.app/dashboard/billing")
    else:
        print(e.status, e.code, e.detail, e.request_id)
```

## Command line

```bash
export MARKETAPI_KEY=mdp_live_...
marketapi latest EURUSD XAUUSD BTCUSD
marketapi bars XAUUSD D1 2024-01-01 2025-01-01 --csv gold_2024.csv
marketapi ticks EURUSD 2026-01-05T10:00:00Z 2026-01-05T10:01:00Z
marketapi symbols oil
marketapi account
```

## AI assistants (MCP)

Let Claude, ChatGPT, Cursor and other AI assistants that support the Model Context Protocol read live and
historical prices with your key. Each tool call is an ordinary API call and costs the same credits.

**Assistants that connect to remote servers** (Cursor, Claude, VS Code and others): add the hosted server
`https://api.marketapi.app/v1/mcp` with the header `Authorization: Bearer YOUR_API_KEY`.

**Assistants that start local servers** (for example Claude Desktop's configuration file): use the bridge that
comes with this package.

```json
{
  "mcpServers": {
    "marketapi": {
      "command": "uvx",
      "args": ["--from", "marketapi-app", "marketapi-mcp"],
      "env": { "MARKETAPI_KEY": "mdp_live_..." }
    }
  }
}
```

(With the package installed by pip, `"command": "marketapi-mcp"` and no `args` works too.)

## Links

[Documentation](https://app.marketapi.app/docs?utm_source=sdk-readme&utm_medium=listing&utm_campaign=python-sdk&utm_content=docs) ·
[API reference and OpenAPI](https://app.marketapi.app/developers?utm_source=sdk-readme&utm_medium=listing&utm_campaign=python-sdk&utm_content=developers) ·
[Pricing](https://app.marketapi.app/pricing?utm_source=sdk-readme&utm_medium=listing&utm_campaign=python-sdk&utm_content=pricing) ·
[Changelog](https://app.marketapi.app/changelog?utm_source=sdk-readme&utm_medium=listing&utm_campaign=python-sdk&utm_content=changelog) ·
Support: team@marketapi.app

MIT licence.
