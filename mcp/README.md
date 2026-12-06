# MarketAPI MCP server

A remote MCP server (Streamable HTTP) at `https://api.marketapi.app/v1/mcp`. AI assistants and agents use it to find tickers and read live prices, candles, ticks, indicators, the screener, the economic calendar and company fundamentals with your API key.

## Connect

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

Assistants that only start local servers:

```bash
npx mcp-remote https://api.marketapi.app/v1/mcp --header "Authorization: Bearer YOUR_API_KEY"
```

Or with Python, through the bridge in our package (`pip install marketapi-app`):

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

Gateways that cannot add "Bearer" may send the key as `X-API-Key: YOUR_API_KEY` instead.

Give the assistant a key of its own (Dashboard › API keys): you see its usage and can revoke it at any time. The key's scopes, IP addresses and limits apply. Each tool is an ordinary API call and costs the same credits.

`server.json` in this folder is the listing for the MCP Registry.
