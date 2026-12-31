
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from app.market_data import get_market_prices
from app.signal_service import scan_markets

from app.candle_data import (
    get_crypto_candles,
    get_forex_candles,
    get_metal_candles
)

from app.backtest import run_backtest


app = FastAPI(
    title="Trade Signal AI",
    version="1.0.0"
)


BACKTEST_CANDLE_LIMIT = 700
DEFAULT_MIN_QUALITY = 83

BASE_DIR = Path(__file__).resolve().parent.parent
INDEX_FILE = BASE_DIR / "index.html"


@app.get("/")
def home():
    if not INDEX_FILE.is_file():
        raise HTTPException(
            status_code=404,
            detail="index.html not found"
        )

    return FileResponse(
        INDEX_FILE,
        media_type="text/html"
    )


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/markets")
def markets():
    return {
        "crypto": True,
        "forex": True,
        "gold": True,
        "silver": True
    }


@app.get("/prices")
async def prices():
    try:
        return await get_market_prices()
    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Market data unavailable"
        )


@app.get("/signals")
async def signals():
    try:
        return await scan_markets()
    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Signal data unavailable"
        )


@app.get("/backtest")
async def backtest(
    symbol: str,
    min_quality: int = DEFAULT_MIN_QUALITY,
    require_candle_confirmation: bool = True,
    compare_candle_confirmation: bool = False
):
    symbol = symbol.upper().strip()

    if not 0 <= min_quality <= 100:
        raise HTTPException(
            status_code=400,
            detail="min_quality must be between 0 and 100"
        )

    try:
        if symbol.endswith("USDT"):
            candles = await get_crypto_candles(
                symbol=symbol,
                interval="1h",
                limit=BACKTEST_CANDLE_LIMIT
            )

        elif symbol in [
            "EUR/USD",
            "GBP/USD",
            "USD/JPY"
        ]:
            candles = await get_forex_candles(
                symbol=symbol,
                interval="1h",
                limit=BACKTEST_CANDLE_LIMIT
            )

        elif symbol in [
            "XAU/USD",
            "XAG/USD"
        ]:
            candles = await get_metal_candles(
                symbol=symbol,
                interval="1h",
                limit=BACKTEST_CANDLE_LIMIT
            )

        else:
            raise HTTPException(
                status_code=400,
                detail="Unsupported market symbol"
            )

        return run_backtest(
            candles,
            min_quality=min_quality,
            symbol=symbol,
            require_candle_confirmation=require_candle_confirmation,
            compare_candle_confirmation=compare_candle_confirmation
        )

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Backtest data unavailable. Please try again later."
        )
