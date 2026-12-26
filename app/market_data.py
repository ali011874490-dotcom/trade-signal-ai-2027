import os
import httpx
from datetime import datetime, timezone

BINANCE_URL = "https://api.binance.com/api/v3/ticker/price"
TWELVE_DATA_URL = "https://api.twelvedata.com/price"

API_KEY = os.getenv("TWELVE_DATA_API_KEY")


async def get_crypto_prices():
    """Fetch live cryptocurrency prices from Binance."""

    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(BINANCE_URL)
        response.raise_for_status()
        data = response.json()

    prices = []

    for item in data:
        symbol = item["symbol"]

        if symbol.endswith("USDT"):
            prices.append({
                "symbol": symbol,
                "price": float(item["price"]),
                "market": "crypto"
            })

    return prices


async def get_twelve_price(symbol):
    """Fetch forex and precious metal prices."""

    if not API_KEY:
        return {
            "symbol": symbol,
            "error": "API key required"
        }

    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(
            TWELVE_DATA_URL,
            params={
                "symbol": symbol,
                "apikey": API_KEY
            }
        )

        response.raise_for_status()
        data = response.json()

    if "price" not in data:
        return {
            "symbol": symbol,
            "error": data.get("message", "Price unavailable")
        }

    return {
        "symbol": symbol,
        "price": float(data["price"])
    }


async def get_market_prices():

    crypto = await get_crypto_prices()

    forex_symbols = [
        "EUR/USD",
        "GBP/USD",
        "USD/JPY",
        "USD/CHF",
        "AUD/USD",
        "USD/CAD",
        "NZD/USD"
    ]

    forex = []

    for symbol in forex_symbols:
        forex.append(await get_twelve_price(symbol))

    gold = await get_twelve_price("XAU/USD")
    silver = await get_twelve_price("XAG/USD")

    return {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "crypto": crypto,
        "forex": forex,
        "gold": gold,
        "silver": silver
    }
