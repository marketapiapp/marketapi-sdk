"""MarketAPI client for Python: live and historical prices for forex, metals, indices, stocks, crypto and
commodities. Standard library only; `pip install "marketapi-app[pandas]"` for DataFrames, `[stream]` for the live
stream.

    from marketapi import MarketAPI
    api = MarketAPI("mdp_live_...")                  # or set MARKETAPI_KEY and call MarketAPI()
    print(api.price("XAUUSD"))                       # the latest mid price of gold
    print(api.latest(["EURUSD", "XAUUSD"]))
    for bar in api.bars("EURUSD", "H1", "2026-09-01", "2026-09-08"):   # pages automatically
        print(bar["time"], bar["close"])
    df = api.bars_df("XAUUSD", "D1", "2015-01-01", "2026-01-01")     # pandas DataFrame

Command line: `marketapi latest EURUSD XAUUSD`, `marketapi bars XAUUSD D1 2024-01-01 2025-01-01 --csv gold.csv`,
`marketapi account`. AI assistants: `marketapi-mcp` (see the README)."""
from __future__ import annotations

import csv
import datetime as _dt
import json
import os
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal
from typing import Any, Iterable, Iterator

__version__ = "1.2.1"
__all__ = ["MarketAPI", "MarketAPIError", "DEFAULT_BASE", "TIMEFRAMES", "__version__"]
DEFAULT_BASE = "https://api.marketapi.app/v1"
TIMEFRAMES = ("M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1", "MN1")
PRICE_FIELDS = ("bid", "ask", "last", "open", "high", "low", "close", "spread")


class MarketAPIError(Exception):
    """An error answer of the API: `status` (HTTP code, 0 = network), `code` (e.g. "insufficient_balance"),
    `detail` (a sentence for people) and `request_id` (quote it to support)."""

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


def _list(v) -> list[str]:
    return [v] if isinstance(v, str) else list(v)


class MarketAPI:
    """The API client. `api_key`: your key (default: the MARKETAPI_KEY environment variable); `retries`: how often
    a rate limit (429), a server error or a network error is tried again, waiting as the server asks."""

    def __init__(self, api_key: str | None = None, base_url: str | None = None, timeout: float = 30,
                 retries: int = 3):
        self.api_key = api_key if api_key is not None else (os.environ.get("MARKETAPI_KEY") or None)
        self.base_url = (base_url or os.environ.get("MARKETAPI_BASE_URL") or DEFAULT_BASE).rstrip("/")
        self.timeout, self.retries = timeout, retries
        self.last_cost: dict = {}                     # what the last call cost, from the answer's headers

    # ---- low level
    def get(self, path: str, params: dict | None = None, auth: bool = True) -> dict:
        """One GET request; the answer as a dict. Errors raise MarketAPIError."""
        q = {k: (",".join(v) if isinstance(v, (list, tuple)) else ("true" if v is True else v))
             for k, v in (params or {}).items() if v is not None and v is not False}
        url = f"{self.base_url}{path}" + (f"?{urllib.parse.urlencode(q)}" if q else "")
        return self._request(url, auth=auth)

    def _request(self, url: str, auth: bool = True, body: bytes | None = None,
                 headers: dict | None = None) -> Any:
        h = {"Accept": "application/json", "User-Agent": f"marketapi-python/{__version__}", **(headers or {})}
        if auth:
            if not self.api_key:
                raise MarketAPIError(401, "unauthenticated", "an API key is required for this endpoint (pass it "
                                                             "or set MARKETAPI_KEY)")
            h["Authorization"] = f"Bearer {self.api_key}"
        for attempt in range(self.retries + 1):
            try:
                req = urllib.request.Request(url, data=body, headers=h, method="POST" if body is not None else "GET")
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    self.last_cost = {k.lower(): v for k, v in r.headers.items() if k.lower().startswith("x-credits")}
                    raw = r.read()
                    return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as e:
                try:
                    err = json.loads(e.read() or b"{}")
                except ValueError:
                    err = {}
                if (e.code == 429 or e.code >= 500) and attempt < self.retries:
                    time.sleep(self._wait(e.headers.get("Retry-After"), attempt))
                    continue
                raise MarketAPIError(e.code, err.get("code", "http_error"), err.get("detail", str(e)),
                                     err.get("request_id", "")) from None
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                if attempt < self.retries:
                    time.sleep(self._wait(None, attempt))
                    continue
                raise MarketAPIError(0, "network_error", str(getattr(e, "reason", e))) from None
        raise MarketAPIError(0, "network_error", "no response")

    @staticmethod
    def _wait(retry_after, attempt: int) -> float:
        try:
            return max(0.0, float(retry_after))
        except (TypeError, ValueError):
            return min(30.0, 2 ** attempt) + random.random() / 4

    def _pages(self, path: str, params: dict) -> Iterator[dict]:
        params = dict(params)
        while True:
            page = self.get(path, params)
            yield from page.get("data", [])
            if not page.get("next_cursor"):
                return
            params["cursor"] = page["next_cursor"]

    # ---- prices
    def latest(self, symbols: Iterable[str] | str, require_live: bool = False) -> list[dict]:
        """Latest bid/ask of up to 100 tickers: symbol, bid, ask, time (UTC), age_ms and status (LIVE,
        MARKET_CLOSED, STALE ...). Prices are strings, exact to the ticker's digits."""
        return self.get("/prices/latest", {"symbols": _list(symbols), "require_live": require_live})["data"]

    def quote(self, symbol: str) -> dict:
        """The latest quote of one ticker (a dict as in latest())."""
        rows = self.latest([symbol])
        if not rows:
            raise MarketAPIError(404, "unknown_symbol", f"no price for {symbol}")
        return rows[0]

    def price(self, symbol: str) -> Decimal:
        """The latest mid price ((bid + ask) / 2) of one ticker, as an exact Decimal."""
        q = self.quote(symbol)
        bid, ask = Decimal(str(q["bid"])), Decimal(str(q["ask"]))
        return (bid + ask) / 2

    def free_latest(self, symbols: Iterable[str] | str) -> list[dict]:
        """The no-key free tier (when offered): delayed or limited, for trying the API."""
        return self.get("/free/prices/latest", {"symbols": _list(symbols)}, auth=False)["data"]

    def market_status(self, symbols: Iterable[str] | str) -> list[dict]:
        return self.get("/market-status", {"symbols": _list(symbols)})["data"]

    # ---- history
    def bars(self, symbol: str, timeframe: str, start, end, limit: int = 10000) -> Iterator[dict]:
        """OHLC candles from start to end (dates, datetimes or ISO strings, UTC), all pages: time, open, high,
        low, close, tick_volume, real_volume, spread, complete. Timeframes: M1 ... MN1 (see TIMEFRAMES)."""
        return self._pages("/bars", {"symbol": symbol, "timeframe": timeframe, "from": _iso(start), "to": _iso(end),
                                     "limit": limit})

    def ticks(self, symbol: str, start, end, limit: int = 10000) -> Iterator[dict]:
        """Every quote change from start to end, all pages."""
        return self._pages("/ticks", {"symbol": symbol, "from": _iso(start), "to": _iso(end), "limit": limit})

    def bars_df(self, symbol: str, timeframe: str, start, end, exact: bool = False):
        """The candles as a pandas DataFrame indexed by time (UTC). exact=True keeps prices as Decimal (no
        floating-point rounding) instead of float. Needs `pip install pandas`."""
        return _frame(self.bars(symbol, timeframe, start, end), exact)

    def ticks_df(self, symbol: str, start, end, exact: bool = False):
        """The ticks as a pandas DataFrame indexed by time (UTC). Needs pandas."""
        return _frame(self.ticks(symbol, start, end), exact)

    def bars_csv(self, path: str, symbol: str, timeframe: str, start, end) -> int:
        """Writes the candles to a CSV file (prices exactly as sent); -> how many rows."""
        return _write_csv(path, self.bars(symbol, timeframe, start, end))

    # ---- reference
    def symbols(self, q: str | None = None, asset_class: str | None = None) -> Iterator[dict]:
        """The tickers offered (search by name or description with q, e.g. "gold"). Free."""
        return self._pages("/symbols", {"q": q, "asset_class": asset_class})

    def symbol(self, name: str) -> dict:
        """One ticker's details: digits, contract and trading hours."""
        return self.get(f"/symbols/{urllib.parse.quote(name)}")

    def account(self) -> dict:
        """Your balance, plan and limits. Free."""
        return self.get("/account")

    def cost_preview(self, endpoint: str, **params) -> dict:
        """What a call would cost, without making it. endpoint: "prices_latest", "bars" or "ticks", e.g.
        api.cost_preview("bars", symbol="XAUUSD", timeframe="M1", **{"from": "2025-01-01", "to": "2025-02-01"})."""
        return self.get("/cost-preview", {"endpoint": endpoint, **params})

    # ---- more data (each when offered)
    def calendar(self, start="today", end=None, countries=None, importance: int | None = None, fields=None,
                 limit: int = 500) -> Iterator[dict]:
        """Economic calendar releases. start/end: YYYY-MM-DD, a date, or "yesterday" / "today" / "tomorrow";
        importance: the lowest wanted (3 = high only)."""
        day = lambda d: d.isoformat() if hasattr(d, "isoformat") else d  # noqa: E731
        return self._pages("/calendar", {"from": day(start), "to": day(end) if end else None,
                                         "country": ",".join(countries) if countries else None,
                                         "importance": importance, "fields": ",".join(fields) if fields else None,
                                         "limit": limit})

    def indicators(self) -> list[dict]:
        """Technical indicators offered, with their parameters and defaults. Free."""
        return self.get("/indicators")["data"]

    def indicator(self, symbol: str, timeframe: str, id: str, limit: int = 100, until=None, **params) -> dict:
        """One indicator's values per candle, e.g. api.indicator("EURUSD", "H1", "rsi", period=14)["data"]."""
        return self.get("/indicator", {**params, "symbol": symbol, "timeframe": timeframe, "id": id, "limit": limit,
                                       "until": _iso(until) if until is not None else None})

    def screener(self, market=None, symbols=None, trend: str | None = None, sort: str | None = None,
                 limit: int = 100, **filters) -> Iterator[dict]:
        """Screener figures for every ticker, all pages. Filters: min_<figure>= / max_<figure>=, e.g.
        api.screener(market=["Forex"], min_rsi_d1=70, sort="-change_1d")."""
        return self._pages("/screener", {**filters, "market": market, "symbols": symbols, "trend": trend,
                                         "sort": sort, "limit": limit})

    def fundamentals(self, symbol: str, period: str = "annual", statement: str | None = None, limit: int = 5) -> dict:
        """A company's statements: income, balance and cash flow, newest last."""
        return self.get("/fundamentals", {"symbol": symbol, "period": period, "statement": statement, "limit": limit})

    def company(self, symbol: str) -> dict:
        """A company's reference data and latest filings."""
        return self.get("/company", {"symbol": symbol})

    def valuation(self, symbol: str) -> dict:
        """The cash-flow (DCF) fair value, gap and verdict at the live price."""
        return self.get("/valuation", {"symbol": symbol})

    # ---- live stream
    async def stream(self, symbols, bars=None):
        """Async generator of live messages: `async for q in api.stream(["EURUSD"]): ...`.
        bars=["M1"]: live candles too; they arrive with "type": "bar". Needs `pip install websockets`."""
        import websockets  # pip install "marketapi-app[stream]"
        url = self.base_url.replace("https://", "wss://").replace("http://", "ws://") + "/stream"
        hdr = {"Authorization": f"Bearer {self.api_key}", "User-Agent": f"marketapi-python/{__version__}"}
        try:
            new_api = int(websockets.__version__.split(".")[0]) >= 14
        except (AttributeError, ValueError):
            new_api = True
        # websockets 14+ calls it additional_headers; older versions extra_headers
        opts = {"additional_headers": hdr} if new_api else {"extra_headers": hdr}
        async with websockets.connect(url, **opts) as ws:
            await ws.send(json.dumps({"action": "subscribe", "symbols": _list(symbols),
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


def _frame(rows: Iterable[dict], exact: bool = False):
    try:
        import pandas as pd
    except ImportError:  # pragma: no cover - depends on the user's setup
        raise ImportError('pandas is needed for DataFrames: pip install "marketapi-app[pandas]"') from None
    df = pd.DataFrame(list(rows))
    if df.empty:
        return df
    for col in PRICE_FIELDS:
        if col in df:
            df[col] = df[col].map(lambda v: None if v is None else Decimal(str(v))) if exact else \
                pd.to_numeric(df[col], errors="coerce")
    df["time"] = pd.to_datetime(df["time"], utc=True)
    return df.set_index("time")


def _write_csv(path: str, rows: Iterable[dict]) -> int:
    n, w = 0, None
    with open(path, "w", newline="", encoding="utf-8") as f:
        for row in rows:
            if w is None:
                w = csv.DictWriter(f, fieldnames=list(row), extrasaction="ignore")
                w.writeheader()
            w.writerow(row)
            n += 1
    return n


# ---------------------------------------------------------------------------------------------- command line
def main(argv: list[str] | None = None) -> int:
    """`marketapi latest EURUSD XAUUSD` · `marketapi bars XAUUSD D1 2024-01-01 2025-01-01 [--csv file]` ·
    `marketapi ticks EURUSD 2026-01-05T10:00:00Z 2026-01-05T10:05:00Z` · `marketapi symbols gold` ·
    `marketapi account` · `marketapi mcp` (the bridge for AI assistants). The key comes from MARKETAPI_KEY."""
    import argparse
    p = argparse.ArgumentParser(prog="marketapi", description="MarketAPI from the command line. Set MARKETAPI_KEY "
                                                              "to your API key first.")
    p.add_argument("--version", action="version", version=f"marketapi {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("latest", help="latest prices")
    s.add_argument("symbols", nargs="+")
    s = sub.add_parser("bars", help="OHLC candles (all pages)")
    for a in ("symbol", "timeframe", "start", "end"):
        s.add_argument(a)
    s.add_argument("--csv", help="write to this CSV file instead of printing")
    s = sub.add_parser("ticks", help="ticks (all pages)")
    for a in ("symbol", "start", "end"):
        s.add_argument(a)
    s.add_argument("--csv")
    s = sub.add_parser("symbols", help="find tickers")
    s.add_argument("query", nargs="?")
    sub.add_parser("account", help="balance, plan and limits")
    sub.add_parser("mcp", help="the MCP bridge for AI assistants (stdio)")
    a = p.parse_args(argv)
    if a.cmd == "mcp":
        from marketapi_mcp import main as mcp_main
        return mcp_main()
    api = MarketAPI()
    try:
        if a.cmd == "latest":
            for q in api.latest(a.symbols):
                print(f"{q['symbol']:<12} bid {q.get('bid')}  ask {q.get('ask')}  {q.get('time')}  {q.get('status')}")
        elif a.cmd in ("bars", "ticks"):
            rows = (api.bars(a.symbol, a.timeframe, a.start, a.end) if a.cmd == "bars"
                    else api.ticks(a.symbol, a.start, a.end))
            if a.csv:
                print(f"{_write_csv(a.csv, rows)} rows written to {a.csv}")
            else:
                _write_csv_stdout(rows)
        elif a.cmd == "symbols":
            for row in api.symbols(q=a.query):
                print(f"{row.get('symbol', ''):<14} {row.get('description', '')}")
        elif a.cmd == "account":
            print(json.dumps(api.account(), indent=2))
    except MarketAPIError as e:
        print(f"error: {e}" + (f" (request {e.request_id})" if e.request_id else ""), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


def _write_csv_stdout(rows: Iterable[dict]) -> None:
    w = None
    for row in rows:
        if w is None:
            w = csv.DictWriter(sys.stdout, fieldnames=list(row), extrasaction="ignore")
            w.writeheader()
        w.writerow(row)


if __name__ == "__main__":
    sys.exit(main())
