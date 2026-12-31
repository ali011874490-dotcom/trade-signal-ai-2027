
import os
import asyncio
import time
from datetime import datetime, timedelta, timezone

import httpx
import dukascopy_python
from dukascopy_python import instruments as duka_instruments
from app.twelve_data_client import request_twelve_data as shared_twelve_request

KRAKEN_OHLC = "https://api.kraken.com/0/public/OHLC"
KRAKEN_PAIRS = "https://api.kraken.com/0/public/AssetPairs"
TWELVE_DATA_URL = "https://api.twelvedata.com/time_series"

CACHE_TTL_SECONDS = 300
TWELVE_DATA_MIN_REQUEST_INTERVAL = 15

_candle_cache = {}
_cache_lock = asyncio.Lock()

_last_twelve_request = 0.0
_twelve_lock = asyncio.Lock()


def utc_now():
    return datetime.now(timezone.utc)


def parse_timestamp(value):
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)

    timestamp = datetime.fromisoformat(
        str(value).replace("Z", "+00:00")
    )

    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)

    return timestamp.astimezone(timezone.utc)


def convert_crypto_symbol(symbol):
    symbol = symbol.upper().replace("/", "")

    if symbol.endswith("USDT"):
        base = symbol[:-4]
    elif symbol.endswith("USD"):
        base = symbol[:-3]
    else:
        raise ValueError(f"Unsupported crypto symbol: {symbol}")

    aliases = {
        "BTC": "XBT",
        "DOGE": "XDG"
    }

    return aliases.get(base, base)


def convert_interval(interval):
    intervals = {
        "1m": 1,
        "5m": 5,
        "15m": 15,
        "30m": 30,
        "1h": 60,
        "4h": 240,
        "1d": 1440
    }

    if isinstance(interval, int):
        if interval not in intervals.values():
            raise ValueError("Unsupported candle interval")
        return interval

    if interval not in intervals:
        raise ValueError("Unsupported candle interval")

    return intervals[interval]


def validate_candle(candle):
    try:
        open_price = float(candle["open"])
        high = float(candle["high"])
        low = float(candle["low"])
        close = float(candle["close"])
        volume = float(candle.get("volume", 0) or 0)

        if not all(
            value > 0
            for value in (open_price, high, low, close)
        ):
            return None

        if high < max(open_price, close, low):
            return None

        if low > min(open_price, close, high):
            return None

        if volume < 0:
            return None

        return {
            "timestamp": candle["timestamp"],
            "open": open_price,
            "high": high,
            "low": low,
            "close": close,
            "volume": volume
        }

    except (KeyError, TypeError, ValueError):
        return None


async def get_cached_candles(cache_key):
    async with _cache_lock:
        cached = _candle_cache.get(cache_key)

        if cached is None:
            return None

        saved_at, candles = cached

        if time.monotonic() - saved_at > CACHE_TTL_SECONDS:
            _candle_cache.pop(cache_key, None)
            return None

        return [dict(candle) for candle in candles]


async def save_cached_candles(cache_key, candles):
    async with _cache_lock:
        _candle_cache[cache_key] = (
            time.monotonic(),
            [dict(candle) for candle in candles]
        )
async def request_twelve_data(params):
    data = await shared_twelve_request(
        TWELVE_DATA_URL,
        params,
        timeout=30
    )

    if "values" not in data:
        raise ValueError(
            "Twelve Data candle data unavailable"
        )

    return data

    global _last_twelve_request

    async with _twelve_lock:
        elapsed = time.monotonic() - _last_twelve_request
        wait_time = (
            TWELVE_DATA_MIN_REQUEST_INTERVAL - elapsed
        )

        if wait_time > 0:
            await asyncio.sleep(wait_time)

        _last_twelve_request = time.monotonic()

        async with httpx.AsyncClient(timeout=30) as client:
            try:
                response = await client.get(
                    TWELVE_DATA_URL,
                    params=params
                )
                response.raise_for_status()

            except httpx.HTTPStatusError as exc:
                status_code = exc.response.status_code

                if status_code == 429:
                    raise ValueError(
                        "Twelve Data rate limit exceeded (HTTP 429)"
                    ) from None

                raise ValueError(
                    f"Twelve Data HTTP error ({status_code})"
                ) from None

            except httpx.RequestError:
                raise ValueError(
                    "Twelve Data connection error"
                ) from None

            try:
                data = response.json()
            except ValueError:
                raise ValueError(
                    "Twelve Data returned invalid JSON"
                ) from None

    if not isinstance(data, dict) or "values" not in data:
        message = (
            data.get(
                "message",
                data.get("status", "Candle data unavailable")
            )
            if isinstance(data, dict)
            else "Invalid response"
        )

        raise ValueError(f"Twelve Data error: {message}")

    return data


async def get_crypto_candles(
    symbol="BTCUSDT",
    interval="1h",
    limit=200
):
    if limit < 200:
        raise ValueError("At least 200 candles are required")

    limit = min(limit, 720)

    base = convert_crypto_symbol(symbol)
    minutes = convert_interval(interval)

    async with httpx.AsyncClient(timeout=30) as client:
        pairs_response = await client.get(
            KRAKEN_PAIRS,
            params={"assetVersion": 1}
        )
        pairs_response.raise_for_status()

        pairs_data = pairs_response.json()

        if pairs_data.get("error"):
            raise ValueError(
                f"Kraken pairs error: {pairs_data['error']}"
            )

        available_pairs = pairs_data.get("result", {})
        pair_key = None
        expected = f"{base}/USD"

        for key, pair_info in available_pairs.items():
            wsname = pair_info.get("wsname", "")

            if (
                wsname.upper() == expected.upper()
                and pair_info.get("status") == "online"
            ):
                pair_key = key
                break

        if not pair_key:
            raise ValueError(
                f"Kraken does not provide an online USD pair for {symbol}"
            )

        response = await client.get(
            KRAKEN_OHLC,
            params={
                "pair": pair_key,
                "interval": minutes
            }
        )
        response.raise_for_status()
        data = response.json()

    if data.get("error"):
        raise ValueError(f"Kraken OHLC error: {data['error']}")

    result = data.get("result", {})
    candle_key = next(
        (key for key in result if key != "last"),
        None
    )

    if not candle_key:
        raise ValueError("No crypto candles returned")

    rows = result[candle_key][:-1]

    interval_seconds = minutes * 60
    now = utc_now()
    candles = []

    for row in rows:
        timestamp = datetime.fromtimestamp(
            float(row[0]),
            tz=timezone.utc
        )

        if timestamp.timestamp() + interval_seconds > now.timestamp():
            continue

        candle = {
            "timestamp": timestamp.isoformat(),
            "open": row[1],
            "high": row[2],
            "low": row[3],
            "close": row[4],
            "volume": row[6]
        }

        valid = validate_candle(candle)

        if valid:
            candles.append(valid)

    candles = candles[-limit:]

    if len(candles) < 200:
        raise ValueError(
            f"Only {len(candles)} completed valid crypto candles available"
        )

    return candles


async def get_forex_candles(
    symbol="EUR/USD",
    interval="1h",
    limit=200
):
    api_key = (
        os.getenv("TWELVE_DATA_API_KEY") or ""
    ).strip()

    if not api_key:
        raise ValueError("Twelve Data API key required")

    if limit < 200:
        raise ValueError("At least 200 candles are required")

    cache_key = (
        "twelve_data",
        symbol.upper(),
        interval,
        limit
    )

    cached = await get_cached_candles(cache_key)

    if cached is not None:
        return cached

    interval_minutes = convert_interval(interval)
    interval_seconds = interval_minutes * 60

    data = await request_twelve_data({
        "symbol": symbol,
        "interval": interval,
        "outputsize": min(limit + 5, 5000),
        "timezone": "UTC",
        "apikey": api_key
    })

    values = data["values"]
    now = utc_now()
    candles = []

    for item in reversed(values):
        try:
            timestamp = parse_timestamp(item["datetime"])

            if timestamp.timestamp() + interval_seconds > now.timestamp():
                continue

            candle = {
                "timestamp": timestamp.isoformat(),
                "open": item["open"],
                "high": item["high"],
                "low": item["low"],
                "close": item["close"],
                "volume": item.get("volume") or 0
            }

            valid = validate_candle(candle)

            if valid:
                candles.append(valid)

        except (
            KeyError,
            TypeError,
            ValueError,
            OverflowError
        ):
            continue

    candles = candles[-limit:]

    if len(candles) < 200:
        raise ValueError(
            f"Only {len(candles)} completed valid candles available"
        )

    await save_cached_candles(cache_key, candles)

    return candles


async def get_silver_candles(
    interval="1h",
    limit=200
):
    if limit < 200:
        raise ValueError("At least 200 candles are required")

    if interval != "1h":
        raise ValueError(
            "Dukascopy silver candles currently support 1h only"
        )

    instrument = duka_instruments.INSTRUMENT_FX_METALS_XAG_USD
    interval_value = dukascopy_python.INTERVAL_HOUR_1
    offer_side = dukascopy_python.OFFER_SIDE_BID

    end = utc_now().replace(
        minute=0,
        second=0,
        microsecond=0
    )

    lookback_hours = max(limit * 4, limit + 72)
    start = end - timedelta(hours=lookback_hours)

    df = await asyncio.to_thread(
        dukascopy_python.fetch,
        instrument,
        interval_value,
        offer_side,
        start,
        end
    )

    if df is None or df.empty:
        raise ValueError("Dukascopy returned no silver candles")

    if "timestamp" in df.columns:
        df = df.set_index("timestamp")

    df.columns = [str(column).lower() for column in df.columns]

    required = ["open", "high", "low", "close"]

    if not all(column in df.columns for column in required):
        raise ValueError("Invalid Dukascopy candle format")

    df = df.sort_index()

    now = utc_now()
    candles = []

    for index, row in df.iterrows():
        try:
            timestamp = parse_timestamp(index)

            if timestamp.timestamp() + 3600 > now.timestamp():
                continue

            candle = {
                "timestamp": timestamp.isoformat(),
                "open": row["open"],
                "high": row["high"],
                "low": row["low"],
                "close": row["close"],
                "volume": row.get("volume", 0) or 0
            }

            valid = validate_candle(candle)

            if valid:
                candles.append(valid)

        except (
            KeyError,
            TypeError,
            ValueError,
            OverflowError
        ):
            continue

    candles = candles[-limit:]

    if len(candles) < limit:
        raise ValueError(
            f"Dukascopy returned only {len(candles)} completed valid silver candles"
        )

    return candles


async def get_metal_candles(
    symbol="XAU/USD",
    interval="1h",
    limit=200
):
    normalized = symbol.upper().replace("/", "")

    if normalized == "XAGUSD":
        return await get_silver_candles(
            interval=interval,
            limit=limit
        )

    if normalized == "XAUUSD":
        return await get_forex_candles(
            symbol="XAU/USD",
            interval=interval,
            limit=limit
        )

    raise ValueError(f"Unsupported metal symbol: {symbol}")
