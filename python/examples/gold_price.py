"""The latest gold price in five lines. Set MARKETAPI_KEY first."""
from marketapi import MarketAPI

api = MarketAPI()
q = api.quote("XAUUSD")
print(f"Gold: {api.price('XAUUSD')} USD/oz  (bid {q['bid']}, ask {q['ask']}, {q['status']} at {q['time']})")
