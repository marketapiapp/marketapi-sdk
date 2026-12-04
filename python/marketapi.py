"""Market Data API client for Python (standard library only; `pip install websockets` for streaming).

    from marketapi import MarketAPI
    api = MarketAPI("mdp_live_...")
    print(api.latest(["EURUSD", "XAUUSD"]))
    for bar in api.bars("EURUSD", "H1", "2026-09-01", "2026-09-08"):   # pages automatically
        print(bar["time"], bar["close"])
"""
from __future__ import annotations

import datetime as _dt
import json
import time
import urllib.error
import urllib.parse
import urllib.request

__version__ = "1.1.0"
DEFAULT_BASE = "https://api.marketapi.app/v1"


class MarketAPIError(Exception):
    def __init__(self, status: int, code: str, detail: str, request_id: str = ""):
        super().__init__(f"{status} {code}: {detail}")
        self.status, self.code, self.detail, self.request_id = status, code, detail, request_id


def _iso(t) -> str:
    if isinstance(t, _dt.datetime):
        t = t if t.tzinfo else t.replace(tzinfo=_dt.timezone.utc)
        return t.astimezone(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if isinstance(t, _dt.date):
        return f"{t.isoformat()}T00:00:00Z"
    s = str(t)
    return f"{s}T00:00:00Z" if len(s) == 10 else s


class MarketAPI:
    def __init__(self, api_key: str | None = None, base_url: str = DEFAULT_BASE, timeout: float = 30, retries: int = 3):
        self.api_key, self.base_url, self.timeout, self.retries = api_key, base_url.rstrip("/"), timeout, retries

    # ---- low level
    def get(self, path: str, params: dict | None = None, auth: bool = True) -> dict:
        q = {k: (",".join(v) if isinstance(v, (list, tuple)) else ("true" if v is True else v))
             for k, v in (params or {}).items() if v is not None and v is not False}
        url = f"{self.base_url}{path}" + (f"?{urllib.parse.urlencode(q)}" if q else "")
        headers = {"Accept": "application/json", "User-Agent": f"marketapi-python/{__version__}"}
        if auth:
            if not self.api_key:
                raise MarketAPIError(401, "unauthenticated", "an API key is required for this endpoint")
            headers["Authorization"] = f"Bearer {self.api_key}"
        for attempt in range(self.retries + 1):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=self.timeout) as r:
                    return json.loads(r.read() or b"{}")
            except urllib.error.HTTPError as e:
                try:
                    body = json.loads(e.read() or b"{}")
                except ValueError:
                    body = {}
                if (e.code == 429 or e.code >= 500) and attempt < self.retries:
                    time.sleep(float(e.headers.get("Retry-After") or 2 ** attempt))
                    continue
                raise MarketAPIError(e.code, body.get("code", "http_error"), body.get("detail", str(e)),
                                     body.get("request_id", "")) from None
            except urllib.error.URLError as e:
                if attempt < self.retries:
                    time.sleep(2 ** attempt)
                    continue
                raise MarketAPIError(0, "network_error", str(e.reason)) from None
        raise MarketAPIError(0, "network_error", "no response")

    def _pages(self, path: str, params: dict):
        params = dict(params)
        while True:
            page = self.get(path, params)
            yield from page.get("data", [])
            if not page.get("next_cursor"):
                return
            params["cursor"] = page["next_cursor"]

    # ---- endpoints
    def latest(self, symbols, require_live: bool = False) -> list[dict]:
        return self.get("/prices/latest", {"symbols": list(symbols), "require_live": require_live})["data"]

    def bars(self, symbol: str, timeframe: str, start, end, limit: int = 10000):
        return self._pages("/bars", {"symbol": symbol, "timeframe": timeframe, "from": _iso(start), "to": _iso(end),
                                     "limit": limit})

    def ticks(self, symbol: str, start, end, limit: int = 10000):
        return self._pages("/ticks", {"symbol": symbol, "from": _iso(start), "to": _iso(end), "limit": limit})

    def symbols(self, q: str | None = None, asset_class: str | None = None):
        return self._pages("/symbols", {"q": q, "asset_class": asset_class})

    def symbol(self, name: str) -> dict:
        return self.get(f"/symbols/{urllib.parse.quote(name)}")

    def market_status(self, symbols) -> list[dict]:
        return self.get("/market-status", {"symbols": list(symbols)})["data"]

    def account(self) -> dict:
        return self.get("/account")

    def calendar(self, start="today", end=None, countries=None, importance: int | None = None, fields=None,
                 limit: int = 500):
        """Economic calendar releases (when offered; credits per record). start/end: YYYY-MM-DD, a date, or
        "yesterday" / "today" / "tomorrow"; importance: the lowest wanted (3 = high only)."""
        day = lambda d: d.isoformat() if hasattr(d, "isoformat") else d  # noqa: E731
        return self._pages("/calendar", {"from": day(start), "to": day(end) if end else None,
                                         "country": ",".join(countries) if countries else None,
                                         "importance": importance, "fields": ",".join(fields) if fields else None,
                                         "limit": limit})

    def indicators(self) -> list[dict]:
        """Technical indicators offered (when offered), with their parameters and defaults. Free."""
        return self.get("/indicators")["data"]

    def indicator(self, symbol: str, timeframe: str, id: str, limit: int = 100, until=None, **params) -> dict:
        """One indicator's values per candle, as the charts draw them (when offered; credits per 1,000 candles),
        e.g. api.indicator("EURUSD", "H1", "rsi", period=14)["data"]. Parameters by key: see indicators()."""
        return self.get("/indicator", {**params, "symbol": symbol, "timeframe": timeframe, "id": id, "limit": limit,
                                       "until": _iso(until) if until is not None else None})

    def screener(self, market=None, symbols=None, trend: str | None = None, sort: str | None = None,
                 limit: int = 100, **filters):
        """Screener figures for every ticker (when offered; credits per ticker returned), all pages. Filters:
        min_<figure>= / max_<figure>=, e.g. api.screener(market=["Forex"], min_rsi_d1=70, sort="-change_1d")."""
        return self._pages("/screener", {**filters, "market": market, "symbols": symbols, "trend": trend,
                                         "sort": sort, "limit": limit})

    def fundamentals(self, symbol: str, period: str = "annual", statement: str | None = None, limit: int = 5) -> dict:
        """A company's statements (when offered; credits per call): income, balance and cash flow, newest last."""
        return self.get("/fundamentals", {"symbol": symbol, "period": period, "statement": statement, "limit": limit})

    def company(self, symbol: str) -> dict:
        """A company's reference data and latest filings (when offered; credits per call)."""
        return self.get("/company", {"symbol": symbol})

    def valuation(self, symbol: str) -> dict:
        """The cash-flow (DCF) fair value, gap and verdict at the live price (when offered; credits per call)."""
        return self.get("/valuation", {"symbol": symbol})

    def free_latest(self, symbols) -> list[dict]:
        return self.get("/free/prices/latest", {"symbols": list(symbols)}, auth=False)["data"]

    async def stream(self, symbols, bars=None):
        """Async generator of quote messages: async for q in api.stream(["EURUSD"]): ...
        bars=["M1"]: live candles too (when offered); they arrive as messages with "type": "bar"."""
        import websockets  # pip install websockets
        url = self.base_url.replace("https://", "wss://").replace("http://", "ws://") + "/stream"
        hdr = {"Authorization": f"Bearer {self.api_key}"}
        try:
            new_api = int(websockets.__version__.split(".")[0]) >= 14
        except (AttributeError, ValueError):
            new_api = True
        # websockets 14+ calls it additional_headers; older versions extra_headers
        opts = {"additional_headers": hdr} if new_api else {"extra_headers": hdr}
        async with websockets.connect(url, **opts) as ws:
            await ws.send(json.dumps({"action": "subscribe", "symbols": list(symbols),
                                      **({"bars": list(bars)} if bars else {})}))
            async for raw in ws:
                msg = json.loads(raw)
                for m in msg["data"] if msg.get("type") == "batch" else [msg]:
                    if m.get("type") in ("quote", "bar"):
                        yield m
                if msg.get("type") in ("quote", "bar", "batch"):
                    continue
                elif msg.get("type") == "error":
                    raise MarketAPIError(400, msg.get("code", "stream_error"), msg.get("detail", ""))
