
import asyncio
from datetime import datetime, timezone, timedelta

from app.candle_data import (
    get_crypto_candles,
    get_forex_candles,
    get_metal_candles
)

from app.signal_engine import generate_signal


SIGNAL_CANDLE_LIMIT = 300
MIN_REQUIRED_CANDLES = 220

MAX_CANDLE_AGE_MINUTES = {
    "crypto": 150,
    "forex": 180,
    "metal": 180
}

# Limit simultaneous external data requests.
CRYPTO_SEMAPHORE = asyncio.Semaphore(4)
FOREX_METAL_SEMAPHORE = asyncio.Semaphore(1)


def parse_candle_time(value):
    timestamp = datetime.fromisoformat(
        str(value).replace("Z", "+00:00")
    )

    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(
            tzinfo=timezone.utc
        )

    return timestamp.astimezone(timezone.utc)


async def analyze_symbol(symbol, market):

    try:
        if market == "crypto":
            async with CRYPTO_SEMAPHORE:
                candles = await get_crypto_candles(
                    symbol=symbol,
                    interval="1h",
                    limit=SIGNAL_CANDLE_LIMIT
                )

        elif market == "metal":
            if symbol.upper().replace("/", "") == "XAGUSD":
                candles = await get_metal_candles(
                    symbol=symbol,
                    interval="1h",
                    limit=SIGNAL_CANDLE_LIMIT
                )
            else:
                async with FOREX_METAL_SEMAPHORE:
                    candles = await get_metal_candles(
                        symbol=symbol,
                        interval="1h",
                        limit=SIGNAL_CANDLE_LIMIT
                    )

        else:
            async with FOREX_METAL_SEMAPHORE:
                candles = await get_forex_candles(
                    symbol=symbol,
                    interval="1h",
                    limit=SIGNAL_CANDLE_LIMIT
                )

        if (
            not isinstance(candles, list)
            or len(candles) < MIN_REQUIRED_CANDLES
        ):
            return {
                "symbol": symbol,
                "market": market,
                "status": "insufficient_data",
                "message": (
                    f"Need at least {MIN_REQUIRED_CANDLES} "
                    f"candles; received "
                    f"{len(candles) if isinstance(candles, list) else 0}"
                )
            }

        last_candle = candles[-1]

        if "timestamp" not in last_candle:
            return {
                "symbol": symbol,
                "market": market,
                "status": "unavailable",
                "message": "Candle timestamp missing"
            }

        last_candle_time = parse_candle_time(
            last_candle["timestamp"]
        )

        age = datetime.now(timezone.utc) - last_candle_time

        max_age = timedelta(
            minutes=MAX_CANDLE_AGE_MINUTES.get(
                market,
                180
            )
        )

        if age < timedelta(0):
            return {
                "symbol": symbol,
                "market": market,
                "status": "unavailable",
                "message": "Candle timestamp is in the future"
            }

        if age > max_age:
            return {
                "symbol": symbol,
                "market": market,
                "status": "stale_data",
                "message": "Latest candle is too old",
                "last_candle_time": last_candle_time.isoformat(),
                "candle_age_minutes": round(
                    age.total_seconds() / 60,
                    2
                )
            }

        result = generate_signal(
            symbol,
            candles
        )

        result["market"] = market
        result["data_status"] = "fresh"
        result["last_candle_time"] = (
            last_candle_time.isoformat()
        )
        result["candle_count"] = len(candles)

        result["candle_age_minutes"] = round(
            age.total_seconds() / 60,
            2
        )

        return result

    except Exception as error:
        return {
            "symbol": symbol,
            "market": market,
            "status": "unavailable",
            "message": str(error)
        }


async def scan_markets():

    crypto_symbols = [
        "BTCUSDT",
        "ETHUSDT",
        "BNBUSDT",
        "SOLUSDT",
        "XRPUSDT",
        "ADAUSDT",
        "DOGEUSDT"
    ]

    forex_symbols = [
        "EUR/USD",
        "GBP/USD",
        "USD/JPY"
    ]

    metal_symbols = [
        "XAU/USD",
        "XAG/USD"
    ]

    tasks = []

    for symbol in crypto_symbols:
        tasks.append(
            analyze_symbol(symbol, "crypto")
        )

    for symbol in forex_symbols:
        tasks.append(
            analyze_symbol(symbol, "forex")
        )

    for symbol in metal_symbols:
        tasks.append(
            analyze_symbol(symbol, "metal")
        )

    results = await asyncio.gather(*tasks)

    fresh_count = sum(
        1 for item in results
        if item.get("data_status") == "fresh"
    )

    unavailable_count = sum(
        1 for item in results
        if item.get("status") in (
            "unavailable",
            "stale_data",
            "insufficient_data"
        )
    )

    return {
        "total_scanned": len(results),
        "fresh_data_count": fresh_count,
        "unavailable_count": unavailable_count,
        "signals": results
    }
