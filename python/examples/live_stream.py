"""Live quotes and 1-minute candles: pip install "marketapi-app[stream]"."""
import asyncio

from marketapi import MarketAPI


async def main():
    async for msg in MarketAPI().stream(["EURUSD", "XAUUSD"], bars=["M1"]):
        if msg["type"] == "quote":
            print(msg["symbol"], msg.get("bid"), msg.get("ask"))
        else:
            print("candle", msg)

asyncio.run(main())
