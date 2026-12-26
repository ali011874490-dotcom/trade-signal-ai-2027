from fastapi import FastAPI, HTTPException
from app.market_data import get_market_prices
from app.signal_service import scan_markets

app = FastAPI(
    title="Trade Signal AI",
    version="1.0.0"
)

@app.get("/")
def home():
    return {
        "app": "Trade Signal AI",
        "status": "running"
    }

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
    return await scan_markets()
