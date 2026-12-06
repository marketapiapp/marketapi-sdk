# MarketAPI

Official clients and tools for **[MarketAPI](https://app.marketapi.app)**: real-time and historical prices for forex, metals, indices, stocks and crypto, plus technical indicators, a screener, the economic calendar and company fundamentals, through one REST API, a WebSocket stream, webhooks and an MCP server for AI agents.

- **Live quotes** with bid, ask and market status (LIVE, MARKET_CLOSED, STALE) on every price
- **OHLC candles** in 21 timeframes, from 1 minute to monthly, and **tick history**
- **Technical indicators** computed on the same candles as the charts (RSI, MACD, moving averages, Bollinger Bands and many more)
- **Screener**: changes from 1 hour to 1 year, RSI, ATR, 52-week range and trend for every ticker
- **Economic calendar**: releases with actual, consensus and previous figures
- **Company fundamentals**: income statement, balance sheet, cash flow, company profile and a DCF valuation
- **WebSocket stream** with live candles, grouped messages and replay of past periods
- **Webhooks** for price alerts, economic releases and a low balance
- **MCP server**: AI assistants and agents use the API directly with your key
- **Spreadsheets**: Google Sheets formulas and an Excel Power Query
- **Free tier**: no credit card, start in a minute

**Website:** https://app.marketapi.app · **Docs:** https://app.marketapi.app/docs · **Reference:** https://app.marketapi.app/developers · **Free API key:** https://app.marketapi.app/signup

## Contents

| Folder | What it is |
| --- | --- |
| [python](python/) | Python client, command line tool and MCP bridge: `pip install marketapi-app` ([PyPI](https://pypi.org/project/marketapi-app/)) |
| [javascript](javascript/) | JavaScript client, one ES module, no dependencies (Node 18+ and browsers) |
| [go](go/) | Go client, one file, standard library only |
| [java](java/) | Java client, one file, Java 11+ `java.net.http` |
| [csharp](csharp/) | C# client, one file, .NET 6+ |
| [spreadsheets](spreadsheets/) | Google Sheets add-on script and Excel Power Query |
| [openapi](openapi/) | OpenAPI 3.1 specification |
| [postman](postman/) | Postman collection and environment |
| [mcp](mcp/) | MCP server settings for AI assistants and agents |

The live specification is always at `https://api.marketapi.app/v1/openapi.json` and the Postman collection at `https://api.marketapi.app/v1/postman.json`.

## Authentication

Create a free account and a key under [Dashboard › API keys](https://app.marketapi.app/dashboard/keys), then send it on every request:

```
Authorization: Bearer YOUR_API_KEY
```

Keep keys on your server. A key used in a web page can be locked to your websites in its settings.

## Quick start

### curl

```bash
curl -H "Authorization: Bearer $API_KEY" "https://api.marketapi.app/v1/prices/latest?symbols=EURUSD,XAUUSD"
```

No key yet? The free tier answers without one for a few tickers:

```bash
curl "https://api.marketapi.app/v1/free/prices/latest?symbols=EURUSD,XAUUSD"
```

### Python

```bash
pip install marketapi-app                    # standard library only (Python 3.9+)
pip install "marketapi-app[pandas,stream]"   # + DataFrames and the live stream
```

```python
from marketapi import MarketAPI, MarketAPIError

api = MarketAPI("YOUR_API_KEY")

print(api.latest(["EURUSD", "XAUUSD"]))                       # live quotes
print(api.price("XAUUSD"))                                     # exact mid price (Decimal)
df = api.bars_df("XAUUSD", "D1", "2015-01-01", "2026-01-01")   # pandas DataFrame

for bar in api.bars("EURUSD", "D1", "2025-01-01", "2026-01-01"):
    print(bar["time"], bar["close"])                           # daily candles, paged for you

rsi = api.indicator("EURUSD", "H1", "rsi", period=14, limit=50)  # indicator values
for row in api.screener(market=["Forex"], min_rsi_d1=70, sort="-change_1d"):
    print(row["symbol"], row["change_1d"])                    # overbought forex, biggest movers first
releases = api.calendar("today", "tomorrow", countries=["US"], importance=3)
income = api.fundamentals("AAPL", period="annual", statement="income")
print(api.valuation("AAPL"))                                   # fair value, gap and verdict
```

### JavaScript

```bash
curl -O https://app.marketapi.app/sdk/marketapi.mjs
npm install ws   # only for the live stream in Node.js
```

```js
import { MarketAPI } from "./marketapi.mjs";

const api = new MarketAPI({ apiKey: process.env.API_KEY });

console.log(await api.latest(["EURUSD", "XAUUSD"]));

for await (const bar of api.bars("EURUSD", "D1", "2025-01-01", "2026-01-01")) {
  console.log(bar.time, bar.close);
}

const rsi = await api.indicator("EURUSD", "H1", "rsi", { params: { period: 14 }, limit: 50 });
for await (const row of api.screener({ market: ["Forex"], filters: { min_rsi_d1: 70 }, sort: "-change_1d" })) {
  console.log(row.symbol, row.change_1d);
}
const company = await api.company("AAPL");
```

### Go, Java and C#

Single-file clients with the same methods (`Latest`, `Bars`, `Ticks`, `Symbols`, `Calendar`, `Indicator`, `Screener`, `Fundamentals`, `Company`, `Valuation`). Copy the file into your project; quick starts are at the top of each file and on the [Developers page](https://app.marketapi.app/developers).

```go
api := marketapi.New(os.Getenv("API_KEY"))
quotes, err := api.Latest(ctx, []string{"EURUSD", "XAUUSD"})
```

## Endpoints

| Endpoint | What it returns |
| --- | --- |
| `GET /prices/latest` | Latest quotes for up to 100 tickers |
| `GET /bars` | OHLC candles, 21 timeframes, paged |
| `GET /ticks` | Tick history, paged |
| `GET /symbols`, `GET /symbols/{name}` | Every ticker with its details and trading hours |
| `GET /market-status` | Open or closed now, and the next open and close |
| `GET /indicators`, `GET /indicator` | The indicators offered, and one indicator's values |
| `GET /screener` | Screener figures for every ticker, filtered and sorted |
| `GET /calendar` | Economic releases with actual, consensus and previous |
| `GET /fundamentals`, `GET /company` | Financial statements and the company profile |
| `GET /valuation` | DCF fair value, gap to the price and verdict |
| `GET /patterns/stats` | Track records of chart patterns |
| `GET /account`, `GET /cost-preview` | Your balance and plan; what a request will cost |
| `GET /free/…` | Free tier: latest prices, symbols, market status |
| `WSS /stream` | Live quotes, live candles, replay |
| `POST /mcp` | MCP server for AI assistants and agents |

Pricing is per credit, shown for every endpoint at https://app.marketapi.app/pricing; `GET /cost-preview` tells you the cost before you call.

## Live stream

Connect to `wss://api.marketapi.app/v1/stream` with the same `Authorization` header, then:

```
> {"action": "subscribe", "symbols": ["EURUSD", "XAUUSD"], "bars": ["M1"]}
< {"type": "subscribed", "symbols": ["EURUSD", "XAUUSD"], "rejected": []}
< {"type": "quote", "symbol": "EURUSD", "bid": "1.08201", "ask": "1.08212", "time": "…", "status": "LIVE"}
< {"type": "bar", "symbol": "EURUSD", "tf": "M1", "open": "1.08201", "close": "1.08224", "complete": false}
> {"action": "options", "batch_ms": 250}
> {"action": "replay", "symbol": "EURUSD", "from": "2026-12-01T13:00:00Z", "to": "2026-12-01T14:00:00Z", "speed": 60}
```

The latest quote arrives right after subscribing; live candles cover M1, M5, M15, M30 and H1; grouped messages arrive every 100 ms to 5 s; replay plays a past period at up to 1,000× speed to test a bot on real prices. Python: `async for q in api.stream(["EURUSD"], bars=["M1"])`.

## Webhooks

Under [Dashboard › Webhooks](https://app.marketapi.app/dashboard/webhooks), add an https address and choose its events: price alerts, economic releases or a low balance. Each event is one JSON POST signed with your webhook's secret (`X-Webhook-Timestamp`, `X-Webhook-Signature: v1=…`, HMAC-SHA256 of `timestamp + "." + body`); failed deliveries are retried.

## AI assistants and agents (MCP)

Add the server to your assistant's MCP settings; give it a key of its own so you can see and revoke its usage:

```json
{
  "mcpServers": {
    "marketapi": {
      "url": "https://api.marketapi.app/v1/mcp",
      "headers": { "Authorization": "Bearer YOUR_API_KEY" }
    }
  }
}
```

Assistants that only start local servers: `npx mcp-remote https://api.marketapi.app/v1/mcp --header "Authorization: Bearer YOUR_API_KEY"`. Every tool is an ordinary API call and costs the same credits. Details in [mcp/](mcp/).

## Spreadsheets

- **Google Sheets**: Extensions › Apps Script, paste [spreadsheets/marketapi.gs](spreadsheets/marketapi.gs), save, reload; then MarketAPI › Set API key. Formulas: `=MARKETAPI_PRICE("EURUSD")`, `=MARKETAPI_PRICES(A2:A20)`, `=MARKETAPI_BARS("EURUSD","D1","2026-01-01","2026-03-31")`, `=MARKETAPI_FUNDAMENTALS("AAPL","income","annual",5)`, `=MARKETAPI_VALUATION("AAPL")`, `=MARKETAPI_CALENDAR("today","tomorrow","US",3)`.
- **Excel**: Data › Get Data › Blank Query › Advanced Editor, paste [spreadsheets/marketapi.pq](spreadsheets/marketapi.pq).

## On-chain price oracle

Signed forex, gold, index and stock prices that smart contracts verify on-chain: `GET /oracle/report?symbols=XAUUSD&chain_id=10` (scope `read:oracle`), then pass the report to the verifier contract. Market status in every report, circuit breakers per feed, a Chainlink-compatible read interface. Docs and contract addresses: https://app.marketapi.app/docs/oracle

## Errors and limits

Errors follow RFC 9457 (`status`, `code`, `detail`, request ID); every client raises them as `MarketAPIError` (`MarketAPIException` in Java and C#). Rate limits (429) and temporary server errors are retried automatically. Common codes: 401 missing or wrong key, 402 balance used up, 403 scope or website not allowed, 429 rate limit (see `X-RateLimit-Reset`).

## Links

- Live prices and charts: https://app.marketapi.app/prices
- Data quality report: https://app.marketapi.app/data-quality
- Changelog: https://app.marketapi.app/changelog
- Learn: https://app.marketapi.app/learn
- Support: https://app.marketapi.app/support

## License

MIT. See [LICENSE](LICENSE).
