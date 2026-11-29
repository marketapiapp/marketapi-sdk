# MarketAPI SDK

Official Python and JavaScript clients for **[MarketAPI](https://app.marketapi.app)**: real-time and historical prices for forex, metals, indices, stocks and more through one simple REST API.

- Live quotes (bid, ask, market status)
- Historical OHLC candles from 1 minute to monthly
- Tick history
- A searchable list of every ticker, with market hours
- A live WebSocket stream
- **Free tier**: no credit card, start in a minute

👉 **Website:** https://app.marketapi.app  
📘 **Docs:** https://app.marketapi.app/docs  
🔑 **Free API key:** https://app.marketapi.app/signup

## Python

One file, standard library only (Python 3.9+).

```bash
curl -O https://app.marketapi.app/sdk/marketapi.py
pip install websockets   # only for the live stream
```

```python
from marketapi import MarketAPI, MarketAPIError

api = MarketAPI("YOUR_API_KEY")

# latest prices
print(api.latest(["EURUSD", "XAUUSD"]))

# daily candles
for bar in api.bars("EURUSD", "D1", "2024-01-01", "2026-01-01"):
    print(bar["time"], bar["close"])
```

More in [python/README.md](python/README.md).

## JavaScript

One ES module, no dependencies (Node 18+ and modern browsers).

```bash
curl -O https://app.marketapi.app/sdk/marketapi.mjs
npm install ws   # only for the live stream in Node.js
```

```js
import { MarketAPI } from "./marketapi.mjs";

const api = new MarketAPI({ apiKey: process.env.API_KEY });

console.log(await api.latest(["EURUSD", "XAUUSD"]));

for await (const bar of api.bars("EURUSD", "D1", "2024-01-01", "2026-01-01")) {
  console.log(bar.time, bar.close);
}
```

More in [javascript/README.md](javascript/README.md). Keep your API key on your server, never in a web page.

## No key? Try the free endpoint

```bash
curl "https://api.marketapi.app/v1/free/prices/latest?symbols=EURUSD,XAUUSD"
```

## Errors and limits

Both clients raise `MarketAPIError` with `status`, `code`, `detail` and the request ID. Rate limits and temporary server errors are retried automatically. Plans and limits: https://app.marketapi.app/pricing

## Links

- Live prices and charts: https://app.marketapi.app/prices
- Learn technical analysis: https://app.marketapi.app/learn
- Blog: https://app.marketapi.app/blog
- Support: https://app.marketapi.app/contact

## License

MIT. See [LICENSE](LICENSE).
