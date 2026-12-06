# Changelog

## 1.2.0 (2026-12)

- Python: published on PyPI as `marketapi-app` (`pip install marketapi-app`, import `marketapi`).
- Python: `price()` (exact mid price as Decimal), `quote()`, `bars_df()` / `ticks_df()` (pandas), `bars_csv()`.
- Python: the key from `MARKETAPI_KEY`, the `marketapi` command line tool and the `marketapi-mcp` bridge for AI
  assistants that start local servers.
- MCP server: the key can also be sent as `X-API-Key`.

## 1.1.0 (4 December 2026)

- New endpoints, with methods in every client: economic calendar (`/calendar`), technical indicators (`/indicators`, `/indicator`), screener (`/screener`), company fundamentals (`/fundamentals`), company profile (`/company`) and valuation (`/valuation`).
- New clients for Go, Java and C#, and a Google Sheets add-on and Excel Power Query.
- Stream: the latest quote right after subscribing, live candles (M1 to H1), grouped messages and replay of past periods.
- Webhooks for price alerts, economic releases and a low balance.
- MCP server for AI assistants and agents.
- OpenAPI specification and Postman collection updated with every endpoint.

## 1.0.0 (29 November 2026)

- Python and JavaScript clients: latest prices, candles, ticks, symbols, market status, account, free tier, live stream.
- OpenAPI 3.1 specification and Postman collection.
