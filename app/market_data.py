
import os
import math
import httpx
from datetime import datetime, timezone

COINGECKO_URL = "https://api.coingecko.com/api/v3/coins/markets"
TWELVE_DATA_URL = "https://api.twelvedata.com/price"

API_KEY = (os.getenv("TWELVE_DATA_API_KEY") or "").strip()
COINGECKO_API_KEY = (
    os.getenv("COINGECKO_API_KEY") or ""
).strip()

STABLECOINS = {
    "USDT", "USDC", "USDE", "DAI", "USDS",
    "TUSD", "FDUSD", "USDD", "USDP", "FRAX",
    "LUSD", "PYUSD", "SUSD", "RLUSD", "USDG",
    "USYC", "USDY", "BFUSD", "U", "USDF",
    "GUSD", "USX", "AUSD", "UUSD", "CASH",
    "FRXUSD", "EURC", "EURI"
}

LEVERAGED_SUFFIXES = ("UP", "DOWN", "BULL", "BEAR")


def valid_price(value):
    try:
        price = float(value)
        if math.isfinite(price) and price > 0:
            return price
        return None
    except (TypeError, ValueError):
        return None


async def get_crypto_prices():
    """Fetch cryptocurrency prices from CoinGecko in USD."""

    if not COINGECKO_API_KEY:
        return [{
            "symbol": "COINGECKO",
            "market": "crypto",
            "error": "CoinGecko API key required"
        }]

    # Check that the API key can be sent in an HTTP header.
    try:
        COINGECKO_API_KEY.encode("ascii")
    except UnicodeEncodeError:
        return [{
            "symbol": "COINGECKO",
            "market": "crypto",
            "error": "API key contains invalid characters. Check Railway variable."
        }]

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                COINGECKO_URL,
                headers={
                    "x-cg-demo-api-key": COINGECKO_API_KEY
                },
                params={
                    "vs_currency": "usd",
                    "order": "market_cap_desc",
                    "per_page": 100,
                    "page": 1,
                    "sparkline": "false"
                }
            )
            response.raise_for_status()
            data = response.json()

        if not isinstance(data, list):
            return [{
                "symbol": "COINGECKO",
                "market": "crypto",
                "error": "Unexpected response from CoinGecko"
            }]

        prices = []

        for item in data:
            symbol = str(item.get("symbol", "")).upper()
            coin_id = item.get("id")
            name = item.get("name")
            price = valid_price(item.get("current_price"))

            if not symbol or not coin_id or price is None:
                continue

            if symbol in STABLECOINS:
                continue

            if symbol.endswith(LEVERAGED_SUFFIXES):
                continue

            prices.append({
                "id": coin_id,
                "symbol": symbol,
                "name": name,
                "price": price,
                "currency": "USD",
                "market": "crypto",
                "source": "CoinGecko"
            })

        if not prices:
            return [{
                "symbol": "COINGECKO",
                "market": "crypto",
                "error": "No eligible cryptocurrency prices returned"
            }]

        return prices

    except UnicodeEncodeError:
        return [{
            "symbol": "COINGECKO",
            "market": "crypto",
            "error": "Invalid characters in API request header"
        }]

    except httpx.HTTPStatusError as exc:
        return [{
            "symbol": "COINGECKO",
            "market": "crypto",
            "error": f"HTTP {exc.response.status_code}: CoinGecko request failed"
        }]

    except httpx.RequestError:
        return [{
            "symbol": "COINGECKO",
            "market": "crypto",
            "error": "Could not connect to CoinGecko"
        }]

    except Exception as exc:
        return [{
            "symbol": "COINGECKO",
            "market": "crypto",
            "error": f"{type(exc).__name__}: request failed"
        }]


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
