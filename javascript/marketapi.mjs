// Market Data API client for JavaScript (Node 18+ and browsers; streaming runs in Node.js and needs `npm i ws`).
//   import { MarketAPI } from "./marketapi.mjs";
//   const api = new MarketAPI({ apiKey: process.env.API_KEY });
//   console.log(await api.latest(["EURUSD"]));
//   for await (const bar of api.bars("EURUSD", "H1", "2026-09-01", "2026-09-08")) console.log(bar.close);
export const VERSION = "1.1.0";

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
  /** Economic calendar releases (when offered; credits per record). from/to: "YYYY-MM-DD", a Date, or
   *  "yesterday" | "today" | "tomorrow"; importance: the lowest wanted (3 = high only). An async iterator. */
  calendar({ from = "today", to = null, countries = null, importance = null, fields = null, limit = 500 } = {}) {
    const day = (d) => (d instanceof Date ? d.toISOString().slice(0, 10) : d);
    return this.pages("/calendar", { from: day(from), to: to ? day(to) : null, country: countries, importance, fields, limit });
  }

  /** Technical indicators offered (when offered), with their parameters and defaults. Free. */
  async indicators() { return (await this.get("/indicators")).data; }

  /** One indicator's values per candle, as the charts draw them (when offered; credits per 1,000 candles), e.g.
   *  indicator("EURUSD", "H1", "rsi", { params: { period: 14 } }). Parameters by key: see indicators(). */
  indicator(symbol, timeframe, id, { params = {}, limit = 100, until = null } = {}) {
    return this.get("/indicator", { ...params, symbol, timeframe, id, limit, until: until ? iso(until) : null });
  }

  /** Screener figures for every ticker (when offered; credits per ticker returned). An async iterator. Filters:
   *  min_<figure> / max_<figure>, e.g. screener({ market: ["Forex"], filters: { min_rsi_d1: 70 }, sort: "-change_1d" }). */
  screener({ market = null, symbols = null, trend = null, sort = null, filters = {}, limit = 100 } = {}) {
    return this.pages("/screener", { ...filters, market, symbols, trend, sort, limit });
  }

  /** A company's statements (when offered; credits per call): income, balance and cash flow, newest last. */
  fundamentals(symbol, { period = "annual", statement = null, limit = 5 } = {}) {
    return this.get("/fundamentals", { symbol, period, statement, limit });
  }

  /** A company's reference data and latest filings (when offered; credits per call). */
  company(symbol) { return this.get("/company", { symbol }); }

  /** The cash-flow (DCF) fair value, gap and verdict at the live price (when offered; credits per call). */
  valuation(symbol) { return this.get("/valuation", { symbol }); }

  async freeLatest(symbols) { return (await this.get("/free/prices/latest", { symbols }, false)).data; }

  // stream(["EURUSD"], quote => ...) -> { close() }. Keep API keys on servers, never in public web pages.
  // stream(symbols, onQuote, onError, { bars: ["M1"] }): live candles too (when offered), as messages of type "bar"
  async stream(symbols, onQuote, onError = console.error, { bars = null } = {}) {
    const url = this.baseUrl.replace(/^http/, "ws") + "/stream";
    if (typeof window !== "undefined") {
      // browsers cannot send the Authorization header on a WebSocket, and API keys must not sit in web pages
      throw new MarketAPIError(0, "stream_needs_server", "Stream from your server (Node.js) and forward prices to the page.");
    }
    const WS = (await import("ws")).default;                // npm install ws
    const ws = new WS(url, { headers: { Authorization: `Bearer ${this.apiKey}` } });
    ws.onopen = () => ws.send(JSON.stringify(bars ? { action: "subscribe", symbols, bars } : { action: "subscribe", symbols }));
    ws.onmessage = (ev) => {
      const msg = JSON.parse(typeof ev.data === "string" ? ev.data : ev.data.toString());
      for (const m of msg.type === "batch" ? msg.data : [msg]) {
        if (m.type === "quote" || m.type === "bar") onQuote(m); else if (m.type === "error") onError(new MarketAPIError(400, m.code, m.detail));
      }
    };
    ws.onerror = (e) => onError(e);
    return { close: () => ws.close() };
  }
}
