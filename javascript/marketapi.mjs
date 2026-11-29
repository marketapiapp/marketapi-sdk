// Market Data API client for JavaScript (Node 18+ and browsers; streaming runs in Node.js and needs `npm i ws`).
//   import { MarketAPI } from "./marketapi.mjs";
//   const api = new MarketAPI({ apiKey: process.env.API_KEY });
//   console.log(await api.latest(["EURUSD"]));
//   for await (const bar of api.bars("EURUSD", "H1", "2026-09-01", "2026-09-08")) console.log(bar.close);
export const VERSION = "1.0.0";

export class MarketAPIError extends Error {
  constructor(status, code, detail, requestId = "") {
    super(`${status} ${code}: ${detail}`);
    Object.assign(this, { status, code, detail, requestId });
  }
}

const iso = (t) => (t instanceof Date ? t.toISOString().replace(/\.\d{3}Z$/, "Z")
  : String(t).length === 10 ? `${t}T00:00:00Z` : String(t));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export class MarketAPI {
  constructor({ apiKey = null, baseUrl = "https://api.marketapi.app/v1", timeoutMs = 30000, retries = 3 } = {}) {
    Object.assign(this, { apiKey, baseUrl: baseUrl.replace(/\/$/, ""), timeoutMs, retries });
  }

  async get(path, params = {}, auth = true) {
    const q = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) {
      if (v === undefined || v === null || v === false) continue;
      q.set(k, Array.isArray(v) ? v.join(",") : String(v));
    }
    const url = this.baseUrl + path + (q.toString() ? `?${q}` : "");
    const headers = { Accept: "application/json" };
    if (auth) {
      if (!this.apiKey) throw new MarketAPIError(401, "unauthenticated", "an API key is required for this endpoint");
      headers.Authorization = `Bearer ${this.apiKey}`;
    }
    for (let attempt = 0; ; attempt++) {
      let res;
      try {
        res = await fetch(url, { headers, signal: AbortSignal.timeout(this.timeoutMs) });
      } catch (e) {
        if (attempt < this.retries) { await sleep(1000 * 2 ** attempt); continue; }
        throw new MarketAPIError(0, "network_error", String(e));
      }
      if (res.ok) return res.json();
      const body = await res.json().catch(() => ({}));
      if ((res.status === 429 || res.status >= 500) && attempt < this.retries) {
        await sleep(1000 * (Number(res.headers.get("Retry-After")) || 2 ** attempt)); continue;
      }
      throw new MarketAPIError(res.status, body.code || "http_error", body.detail || res.statusText, body.request_id || "");
    }
  }

  async *pages(path, params) {
    const p = { ...params };
    for (;;) {
      const page = await this.get(path, p);
      yield* page.data || [];
      if (!page.next_cursor) return;
      p.cursor = page.next_cursor;
    }
  }

  async latest(symbols, { requireLive = false } = {}) {
    return (await this.get("/prices/latest", { symbols, require_live: requireLive || undefined })).data;
  }
  bars(symbol, timeframe, from, to, limit = 10000) {
    return this.pages("/bars", { symbol, timeframe, from: iso(from), to: iso(to), limit });
  }
  ticks(symbol, from, to, limit = 10000) { return this.pages("/ticks", { symbol, from: iso(from), to: iso(to), limit }); }
  symbols({ q, assetClass } = {}) { return this.pages("/symbols", { q, asset_class: assetClass }); }
  symbol(name) { return this.get(`/symbols/${encodeURIComponent(name)}`); }
  async marketStatus(symbols) { return (await this.get("/market-status", { symbols })).data; }
  account() { return this.get("/account"); }
  async freeLatest(symbols) { return (await this.get("/free/prices/latest", { symbols }, false)).data; }

  // stream(["EURUSD"], quote => ...) -> { close() }. Keep API keys on servers, never in public web pages.
  async stream(symbols, onQuote, onError = console.error) {
    const url = this.baseUrl.replace(/^http/, "ws") + "/stream";
    if (typeof window !== "undefined") {
      // browsers cannot send the Authorization header on a WebSocket, and API keys must not sit in web pages
      throw new MarketAPIError(0, "stream_needs_server", "Stream from your server (Node.js) and forward prices to the page.");
    }
    const WS = (await import("ws")).default;                // npm install ws
    const ws = new WS(url, { headers: { Authorization: `Bearer ${this.apiKey}` } });
    ws.onopen = () => ws.send(JSON.stringify({ action: "subscribe", symbols }));
    ws.onmessage = (ev) => {
      const m = JSON.parse(typeof ev.data === "string" ? ev.data : ev.data.toString());
      if (m.type === "quote") onQuote(m); else if (m.type === "error") onError(new MarketAPIError(400, m.code, m.detail));
    };
    ws.onerror = (e) => onError(e);
    return { close: () => ws.close() };
  }
}
