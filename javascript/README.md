# MarketAPI client (JavaScript)

One ES module, no dependencies (Node 18+ and browsers). Download it into your project:

```
curl -O https://app.marketapi.app/sdk/marketapi.mjs
npm install ws                     # only for the live stream (Node.js)
```

```js
import { MarketAPI } from "./marketapi.mjs";
const api = new MarketAPI({ apiKey: process.env.API_KEY });
console.log(await api.latest(["EURUSD", "XAUUSD"], { requireLive: true }));
for await (const bar of api.bars("EURUSD", "D1", "2024-01-01", "2026-01-01")) console.log(bar.time, bar.close);
```
Errors throw `MarketAPIError` (`status`, `code`, `detail`, `requestId`). Rate limits and server errors are retried.
Streaming runs on your server: browsers cannot send the key header, and API keys must never be in web pages.

`package.json` is ready for publishing to npm as `@marketapi/client` later (`npm publish --access public`).
Until then, install it by downloading the file as above.
