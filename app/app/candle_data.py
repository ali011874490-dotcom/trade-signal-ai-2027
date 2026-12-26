import os
import httpx

BINANCE_KLINES = "https://api.binance.com/api/v3/klines"


async def get_crypto_candles(symbol="BTCUSDT", interval="1h", limit=200):

    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(
            BINANCE_KLINES,
            params={
                "symbol": symbol,
                "interval": interval,
                "limit": limit
            }
        )

        response.raise_for_status()
        data = response.json()

    return [
        {
            "open": float(c[1]),
            "high": float(c[2]),
            "low": float(c[3]),
            "close": float(c[4]),
            "volume": float(c[5])
        }
        for c in data
    ]


async def get_forex_candles(symbol="EUR/USD", interval="1h", limit=200):

    api_key = os.getenv("TWELVE_DATA_API_KEY")

    if not api_key:
        raise ValueError("Twelve Data API key required")

    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(
            "https://api.twelvedata.com/time_series",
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
        raise ValueError("Candle data unavailable")

    return [
        {
            "open": float(c["open"]),
            "high": float(c["high"]),
            "low": float(c["low"]),
            "close": float(c["close"]),
            "volume": float(c.get("volume") or 0)
        }
        for c in reversed(data["values"])
    ]
async def get_metal_candles(symbol="XAU/USD", interval="1h", limit=200):

    return await get_forex_candles(
        symbol=symbol,
        interval=interval,
        limit=limit
    )
