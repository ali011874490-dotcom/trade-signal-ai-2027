
import os
import re
import math
import httpx
from datetime import datetime, timezone

BINANCE_URL = "https://api.binance.com/api/v3/ticker/price"
COINGECKO_URL = "https://api.coingecko.com/api/v3/coins/markets"
TWELVE_DATA_URL = "https://api.twelvedata.com/price"

API_KEY = os.getenv("TWELVE_DATA_API_KEY")

STABLECOINS = {
    "usdt", "usdc", "usde", "dai", "usds",
    "tusd", "fdusd", "usdd", "usdp", "frax",
    "lusd", "pyusd", "susd", "rlusd", "usdg",
    "usyc", "usdy", "bfusd", "u", "usdf"
}


def valid_price(value):
    try:
        price = float(value)
        if math.isfinite(price) and price > 0:
            return price
        return None
    except (TypeError, ValueError):
        return None


async def get_crypto_prices():
    """Fetch major cryptocurrencies without stablecoins or duplicate tickers."""

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                COINGECKO_URL,
                params={
                    "vs_currency": "usd",
                    "order": "market_cap_desc",
                    "per_page": 250,
                    "page": 1,
                    "sparkline": "false"
                }
            )
            response.raise_for_status()
            data = response.json()

        prices = []
        seen = set()

        for item in data:
            symbol = (item.get("symbol") or "").strip().lower()
            price = valid_price(item.get("current_price"))

            if not symbol or symbol in STABLECOINS:
                continue

            if not re.fullmatch(r"[a-z0-9]+", symbol):
                continue

            if price is None or symbol in seen:
                continue

            seen.add(symbol)

            prices.append({
                "symbol": symbol.upper() + "USDT",
                "price": price,
                "market": "crypto"
            })

        if prices:
            return prices[:250]

    except Exception:
        pass

    # Binance fallback
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(BINANCE_URL)
            response.raise_for_status()
            data = response.json()

        prices = []
        seen = set()

        for item in data:
            symbol = item.get("symbol", "")

            if not isinstance(symbol, str) or not symbol.endswith("USDT"):
                continue

            base = symbol[:-4].lower()
            price = valid_price(item.get("price"))

            if not base or base in STABLECOINS or price is None:
                continue

            if base in seen:
                continue

            seen.add(base)

            prices.append({
                "symbol": symbol,
                "price": price,
                "market": "crypto"
            })

        return prices[:250]

    except Exception:
        return []


async def get_twelve_price(symbol):
    """Fetch forex and precious metal prices."""

    if not API_KEY:
        return {"symbol": symbol, "error": "API key required"}

    try:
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

        price = valid_price(data.get("price"))

        if price is None:
            return {
                "symbol": symbol,
                "error": data.get("message", "Price unavailable")
            }

        return {
            "symbol": symbol,
            "price": price
        }

    except httpx.HTTPStatusError as exc:
        return {
            "symbol": symbol,
            "error": f"HTTP {exc.response.status_code}: price unavailable"
        }

    except Exception:
        return {
            "symbol": symbol,
            "error": "Price temporarily unavailable"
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

    # Alternative silver price source
    if "error" in silver:
        try:
            async with httpx.AsyncClient(timeout=20) as client:
                response = await client.get(
                    "https://xaus.com/api/v1/spot"
                )
                response.raise_for_status()
                silver_data = response.json()

            silver_price = valid_price(
                silver_data.get("silver_usd_oz")
            )

            if silver_price is not None:
                silver = {
                    "symbol": "XAG/USD",
                    "price": silver_price,
                    "source": "xaus.com",
                    "updated_at": silver_data.get("updated_at")
                }

        except Exception:
            pass

    return {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "crypto": crypto,
        "forex": forex,
        "gold": gold,
        "silver": silver
    }
