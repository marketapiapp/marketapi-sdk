# MarketAPI SDK

Official Python and JavaScript clients for **[MarketAPI](https://app.marketapi.app)**: real-time and historical prices for forex, metals, indices, stocks and more through one simple REST API.

- Live quotes (bid, ask, market status)
- Historical OHLC candles from 1 minute to monthly
- Tick history
- A searchable list of every ticker, with market hours
- A live WebSocket stream
- An **on-chain price oracle**: signed forex, gold, index and stock prices your smart contracts verify on-chain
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

## On-chain price oracle (smart contracts)

Bring forex, gold, index and stock prices into your smart contracts, for RWA, tokenized assets and DeFi.

1. Your backend fetches a signed price report: `GET https://api.marketapi.app/v1/oracle/report?symbols=XAUUSD&chain_id=10` (API key with the `read:oracle` scope).
2. Your transaction passes the report to our verifier contract, which checks the EIP-712 signature, expiry, chain and circuit breaker.
3. Your contract reads the verified price with a freshness check (`getPriceNoOlderThan`).

- **Market status** in every report (OPEN, CLOSED, HALTED), so a closing price never passes as live
- **Circuit breakers** per feed: abnormal jumps are never stored
- **Chainlink-compatible** read interface
- Live on **Optimism**; feeds in demand are also pushed on-chain and free to read

Docs, feed IDs and contract addresses: https://app.marketapi.app/docs/oracle · Overview: https://app.marketapi.app/oracle

## Errors and limits

Both clients raise `MarketAPIError` with `status`, `code`, `detail` and the request ID. Rate limits and temporary server errors are retried automatically. Plans and limits: https://app.marketapi.app/pricing

## Links

- Live prices and charts: https://app.marketapi.app/prices
- On-chain oracle: https://app.marketapi.app/oracle
- Learn technical analysis: https://app.marketapi.app/learn
- Blog: https://app.marketapi.app/blog
- Support: https://app.marketapi.app/contact

## License

MIT. See [LICENSE](LICENSE).
