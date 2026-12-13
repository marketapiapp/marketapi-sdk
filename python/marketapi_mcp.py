"""MarketAPI for AI assistants (MCP): a small bridge for assistants that start local MCP servers (stdio), such as
Claude Desktop. It passes each message to the hosted MarketAPI MCP server with your API key and prints the answer;
nothing else is stored or sent. Assistants that connect to remote servers directly can use
https://api.marketapi.app/v1/mcp instead (see the README).

    MARKETAPI_KEY=mdp_live_... marketapi-mcp

Standard library only. Every tool is one API call made with your key and costs the same credits."""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

try:
    from marketapi import DEFAULT_BASE, __version__
except ImportError:  # pragma: no cover - run as a lone file
    DEFAULT_BASE, __version__ = "https://api.marketapi.app/v1", "1.2.2"


def _error(mid, code: int, text: str) -> dict:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": text}}


def forward(line: str, url: str, key: str, timeout: float = 60) -> str | None:
    """One message (a JSON line) to the server; -> the answer line, or None for a notification."""
    try:
        msg = json.loads(line)
    except ValueError:
        return json.dumps(_error(None, -32700, "Parse error"))
    ids = [m.get("id") for m in (msg if isinstance(msg, list) else [msg]) if isinstance(m, dict) and "id" in m]
    req = urllib.request.Request(url, data=line.encode(), method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
        "Authorization": f"Bearer {key}", "User-Agent": f"marketapi-mcp/{__version__}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            if r.status == 202 or not body:
                return None
            return json.dumps(json.loads(body), ensure_ascii=False, separators=(",", ":"))
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read() or b"{}").get("detail") or str(e)
        except ValueError:
            detail = str(e)
        text = f"MarketAPI answered {e.code}: {detail}"
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        text = f"MarketAPI could not be reached: {getattr(e, 'reason', e)}"
    if not ids:
        return None
    errs = [_error(i, -32000, text) for i in ids]
    return json.dumps(errs if isinstance(msg, list) else errs[0])


def main() -> int:
    key = os.environ.get("MARKETAPI_KEY", "").strip()
    if not key:
        print("marketapi-mcp: set MARKETAPI_KEY to your MarketAPI key (https://app.marketapi.app/dashboard/keys?utm_source=mcp&utm_medium=tool&utm_campaign=mcp-server)",
              file=sys.stderr)
        return 2
    url = (os.environ.get("MARKETAPI_BASE_URL") or DEFAULT_BASE).rstrip("/") + "/mcp"
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        out = forward(line, url, key)
        if out is not None:
            sys.stdout.write(out + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
