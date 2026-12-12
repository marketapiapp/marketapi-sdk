# MarketAPI SDKs (Python and JavaScript)

Official clients for [MarketAPI](https://app.marketapi.app/?utm_source=github&utm_medium=listing&utm_campaign=sdk-repo&utm_content=home): live and historical prices for **forex, gold and other metals, indices, stocks and more**, from one simple REST API.

- **Live quotes** with bid, ask and market status (`LIVE`, `MARKET_CLOSED` …)
- **Historical candles** from 1 minute to 1 month, and every tick, paged for you
- **Exact prices** as strings with each ticker's own digits, and every time in UTC
- **Live stream** over WebSocket
- **On-chain oracle**: signed prices that smart contracts can verify
- **AI assistants**: a built-in MCP server for Claude, Cursor and others
- **Free credits** on sign-up, then pay as you go or a monthly plan: [pricing](https://app.marketapi.app/pricing?utm_source=github&utm_medium=listing&utm_campaign=sdk-repo&utm_content=pricing)

Get a free API key: [app.marketapi.app/signup](https://app.marketapi.app/signup?utm_source=github&utm_medium=listing&utm_campaign=sdk-repo&utm_content=signup)

## Try it without a key

```bash
curl "https://api.marketapi.app/v1/free/prices/latest?symbols=EURUSD,XAUUSD"
```

The free endpoint has limits per visitor. For history, more tickers and higher limits, use an API key.

## Python

Python 3.9+, no required dependencies. Published on PyPI as [`marketapi-app`](https://pypi.org/project/marketapi-app/).

```bash
pip install marketapi-app            # the client and the `marketapi` command
pip install "marketapi-app[pandas]"  # + DataFrames
pip install "marketapi-app[stream]"  # + the live stream
```

```python
from marketapi import MarketAPI

api = MarketAPI()                    # reads MARKETAPI_KEY from the environment

print(api.price("XAUUSD"))           # the latest mid price of gold, as a Decimal

for q in api.latest(["EURUSD", "XAUUSD", "US500"]):
    print(q["symbol"], q["bid"], q["ask"], q["status"])

df = api.bars_df("EURUSD", "H1", "2026-01-01", "2026-02-01")
print(df["close"].pct_change().describe())
```

The full guide is in [python/README.md](python/README.md).

## JavaScript

One ES module, no dependencies (Node 18+ and modern browsers):

```bash
curl -O https://app.marketapi.app/sdk/marketapi.mjs
npm install ws                       # only for the live stream (Node.js)
```

```js
import { MarketAPI } from "./marketapi.mjs";

const api = new MarketAPI({ apiKey: process.env.MARKETAPI_KEY });
console.log(await api.latest(["EURUSD", "XAUUSD"], { requireLive: true }));
for await (const bar of api.bars("EURUSD", "D1", "2024-01-01", "2026-01-01")) console.log(bar.time, bar.close);
```

More in [javascript/README.md](javascript/README.md).

Both clients raise `MarketAPIError` (status, code, detail, request id) and retry rate limits and short server
outages automatically. Keep your API key on your server: never put it in a web page.

## AI assistants (MCP)

Let Claude, Cursor and other assistants read real prices. Add this to your assistant's MCP configuration:

```json
{
  "mcpServers": {
    "marketapi": {
      "command": "uvx",
      "args": ["--from", "marketapi-app", "marketapi-mcp"],
      "env": { "MARKETAPI_KEY": "YOUR_API_KEY" }
    }
  }
}
```

Assistants that connect to remote servers can use `https://api.marketapi.app/v1/mcp` with the header
`Authorization: Bearer YOUR_API_KEY`.

## On-chain oracle

Signed forex, gold, index and stock prices for smart contracts. Your backend fetches a signed EIP-712 report from
`https://api.marketapi.app/v1/oracle/report` and passes it to the verifier contract, which checks the signature,
expiry, chain and circuit breaker. Every report includes the market status, so a contract can tell a weekend from a
crash. Details: [oracle](https://app.marketapi.app/oracle?utm_source=github&utm_medium=listing&utm_campaign=sdk-repo&utm_content=oracle) ·
[oracle documentation](https://app.marketapi.app/docs/oracle?utm_source=github&utm_medium=listing&utm_campaign=sdk-repo&utm_content=oracle-docs).

## Links

[Documentation](https://app.marketapi.app/docs?utm_source=github&utm_medium=listing&utm_campaign=sdk-repo&utm_content=docs) ·
[API reference](https://app.marketapi.app/developers?utm_source=github&utm_medium=listing&utm_campaign=sdk-repo&utm_content=developers) ·
[Pricing](https://app.marketapi.app/pricing?utm_source=github&utm_medium=listing&utm_campaign=sdk-repo&utm_content=pricing-footer) ·
[Contact](https://app.marketapi.app/contact?utm_source=github&utm_medium=listing&utm_campaign=sdk-repo&utm_content=contact)

## License

MIT, see [LICENSE](LICENSE).
