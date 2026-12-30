
import os
import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import dukascopy_python
from dukascopy_python import instruments as duka_instruments


KRAKEN_OHLC = "https://api.kraken.com/0/public/OHLC"
KRAKEN_PAIRS = "https://api.kraken.com/0/public/AssetPairs"
TWELVE_DATA_URL = "https://api.twelvedata.com/time_series"


def convert_crypto_symbol(symbol):
    symbol = symbol.upper().replace("/", "")

    if symbol.endswith("USDT"):
        base = symbol[:-4]
    elif symbol.endswith("USD"):
        base = symbol[:-3]
    else:
        raise ValueError(f"Unsupported crypto symbol: {symbol}")

    aliases = {"BTC": "XBT"}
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


async def get_crypto_candles(
    symbol="BTCUSDT",
    interval="1h",
    limit=200
):
    if limit < 200:
        raise ValueError("At least 200 candles are required")

    if limit > 720:
        limit = 720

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

        for key, pair_info in available_pairs.items():
            wsname = pair_info.get("wsname", "")
            expected = f"{base}/USD"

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
        raise ValueError(
            f"Kraken OHLC error: {data['error']}"
        )

    result = data.get("result", {})
    candle_key = next(
        (key for key in result if key != "last"),
        None
    )

    if not candle_key:
        raise ValueError("No crypto candles returned")

    rows = result[candle_key]
    rows = rows[:-1]

    if len(rows) < 200:
        raise ValueError(
            f"Only {len(rows)} completed candles available"
        )

    rows = rows[-limit:]

    return [
        {
            "open": float(c[1]),
            "high": float(c[2]),
            "low": float(c[3]),
            "close": float(c[4]),
            "volume": float(c[6])
        }
        for c in rows
    ]


async def get_forex_candles(
    symbol="EUR/USD",
    interval="1h",
    limit=200
):
    api_key = os.getenv("TWELVE_DATA_API_KEY")

    if not api_key:
        raise ValueError("Twelve Data API key required")

    if limit < 200:
        raise ValueError("At least 200 candles are required")

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(
            TWELVE_DATA_URL,
            params={
                "symbol": symbol,
                "interval": interval,
                "outputsize": limit,
                "apikey": api_key
            }
        )
        response.raise_for_status()
        data = response.json()

    if "values" not in data:
        raise ValueError(
            f"Twelve Data error: {data.get('message', 'Candle data unavailable')}"
        )

    values = data["values"]

    if len(values) < 200:
        raise ValueError(
            f"Only {len(values)} candles available"
        )

    return [
        {
            "open": float(c["open"]),
            "high": float(c["high"]),
            "low": float(c["low"]),
            "close": float(c["close"]),
            "volume": float(c.get("volume") or 0)
        }
        for c in reversed(values[-limit:])
    ]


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

    end = datetime.now(timezone.utc).replace(
        minute=0,
        second=0,
        microsecond=0
    )

    # Request a longer historical period to cover market closures.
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

    df.columns = [
        str(column).lower()
        for column in df.columns
    ]

    required = ["open", "high", "low", "close"]

    if not all(column in df.columns for column in required):
        raise ValueError("Invalid Dukascopy candle format")

    df = df.sort_index()

    if len(df) < limit:
        raise ValueError(
            f"Dukascopy returned only {len(df)} silver candles"
        )

    df = df.tail(limit)

    return [
        {
            "open": float(row["open"]),
            "high": float(row["high"]),
            "low": float(row["low"]),
            "close": float(row["close"]),
            "volume": float(row.get("volume", 0) or 0)
        }
        for _, row in df.iterrows()
    ]


async def get_metal_candles(
    symbol="XAU/USD",
    interval="1h",
    limit=200
):
    if symbol.upper().replace("/", "") == "XAGUSD":
        return await get_silver_candles(
            interval=interval,
            limit=limit
        )

    return await get_forex_candles(
        symbol=symbol,
        interval=interval,
        limit=limit
    )
