import asyncio

from app.candle_data import (
    get_crypto_candles,
    get_forex_candles,
    get_metal_candles
)

from app.signal_engine import generate_signal


async def analyze_symbol(symbol, market):

    try:
        if market == "crypto":
            candles = await get_crypto_candles(symbol)

        elif market == "metal":
            candles = await get_metal_candles(symbol)

        else:
            candles = await get_forex_candles(symbol)

        result = generate_signal(symbol, candles)
        result["market"] = market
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
        tasks.append(analyze_symbol(symbol, "crypto"))

    for symbol in forex_symbols:
        tasks.append(analyze_symbol(symbol, "forex"))

    for symbol in metal_symbols:
        tasks.append(analyze_symbol(symbol, "metal"))

    results = await asyncio.gather(*tasks)

    return {
        "total_scanned": len(results),
        "signals": results
    }
