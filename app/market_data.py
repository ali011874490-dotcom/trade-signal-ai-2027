
import os
import math
import asyncio
import time
import httpx
from datetime import datetime, timezone

COINGECKO_URL = "https://api.coingecko.com/api/v3/coins/markets"
TWELVE_DATA_URL = "https://api.twelvedata.com/price"

API_KEY = (os.getenv("TWELVE_DATA_API_KEY") or "").strip()
COINGECKO_API_KEY = (
    os.getenv("COINGECKO_API_KEY") or ""
).strip()

PRICE_CACHE_TTL = 300

# Increase spacing to reduce Twelve Data rate-limit pressure.
TWELVE_REQUEST_INTERVAL = 15

_price_cache = {}
_price_cache_lock = asyncio.Lock()
_twelve_request_lock = asyncio.Lock()
_last_twelve_request = 0.0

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
    """Fetch cryptocurrency prices from CoinGecko."""

    if not COINGECKO_API_KEY:
        return [{
            "symbol": "COINGECKO",
            "market": "crypto",
            "error": "CoinGecko API key required"
        }]

    try:
        COINGECKO_API_KEY.encode("ascii")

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
            "error": "Invalid CoinGecko API key characters"
        }]

    except httpx.HTTPStatusError as exc:
        return [{
            "symbol": "COINGECKO",
            "market": "crypto",
            "error": f"HTTP {exc.response.status_code}: request failed"
        }]

    except Exception:
        return [{
            "symbol": "COINGECKO",
            "market": "crypto",
            "error": "Could not retrieve cryptocurrency prices"
        }]


async def get_twelve_price(symbol):
    """Fetch Twelve Data prices with caching and rate control."""

    global _last_twelve_request

    if not API_KEY:
        return {
            "symbol": symbol,
            "error": "Twelve Data API key required"
        }

    now = time.monotonic()

    async with _price_cache_lock:
        cached = _price_cache.get(symbol)

        if cached and now - cached["time"] < PRICE_CACHE_TTL:
            return cached["data"].copy()

    async with _twelve_request_lock:

        now = time.monotonic()

        async with _price_cache_lock:
            cached = _price_cache.get(symbol)

            if cached and now - cached["time"] < PRICE_CACHE_TTL:
                return cached["data"].copy()

        elapsed = now - _last_twelve_request
        wait_time = TWELVE_REQUEST_INTERVAL - elapsed

        if wait_time > 0:
            await asyncio.sleep(wait_time)

        _last_twelve_request = time.monotonic()

        try:
            async with httpx.AsyncClient(timeout=25) as client:
                response = await client.get(
                    TWELVE_DATA_URL,
                    params={
                        "symbol": symbol,
                        "apikey": API_KEY
                    }
                )

                response.raise_for_status()
                data = response.json()

            if not isinstance(data, dict):
                return {
                    "symbol": symbol,
                    "error": "Unexpected response from Twelve Data"
                }

            if data.get("status") == "error":
                return {
                    "symbol": symbol,
                    "error": "Twelve Data request rejected"
                }

            price = valid_price(data.get("price"))

            if price is None:
                return {
                    "symbol": symbol,
                    "error": "Price unavailable from Twelve Data"
                }

            result = {
                "symbol": symbol,
                "price": price,
                "source": "Twelve Data"
            }

            async with _price_cache_lock:
                _price_cache[symbol] = {
                    "time": time.monotonic(),
                    "data": result.copy()
                }

            return result

        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code

            if status_code == 429:
                error = "Twelve Data rate limit exceeded (HTTP 429)"
            else:
                error = f"Twelve Data HTTP error ({status_code})"

            return {
                "symbol": symbol,
                "error": error
            }

        except httpx.RequestError:
            return {
                "symbol": symbol,
                "error": "Twelve Data connection error"
            }

        except Exception:
            return {
                "symbol": symbol,
                "error": "Twelve Data price temporarily unavailable"
            }


async def get_market_prices():
    """Collect cryptocurrency, forex and metal prices."""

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
