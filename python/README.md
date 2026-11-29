# marketapi (Python)

One file, standard library only (Python 3.9+). Download it into your project:

```
curl -O https://app.marketapi.app/sdk/marketapi.py
pip install websockets             # only if you use the live stream
```

```python
from marketapi import MarketAPI, MarketAPIError
api = MarketAPI("mdp_live_...")
print(api.latest(["EURUSD", "XAUUSD"], require_live=True))
for bar in api.bars("EURUSD", "D1", "2024-01-01", "2026-01-01"):
    print(bar["time"], bar["close"])
```
Errors raise `MarketAPIError` with `status`, `code`, `detail`, `request_id`. Rate limits and server errors are retried.

This folder also holds `pyproject.toml`, so the same file can be published to PyPI as `marketapi` later
(`python -m build && twine upload dist/*`). Until then, install it by downloading the file as above.
