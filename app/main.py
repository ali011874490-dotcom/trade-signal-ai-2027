from fastapi import FastAPI
from datetime import datetime, timezone

app = FastAPI(
    title="Trade Signal AI",
    description="AI Trading Signals Platform",
    version="1.0.0"
)

MARKETS = {
    "crypto": {
        "name": "Cryptocurrency",
        "enabled": True
    },
    "forex": {
        "name": "Forex",
        "enabled": True
    },
    "gold": {
        "name": "Gold",
        "enabled": True
    },
    "silver": {
        "name": "Silver",
        "enabled": True
    }
}

@app.get("/")
def home():
    return {
        "app": "Trade Signal AI",
        "status": "running",
        "time": datetime.now(timezone.utc).isoformat()
    }

@app.get("/health")
def health():
    return {"status": "healthy"}

@app.get("/markets")
def get_markets():
    return MARKETS

@app.get("/signals")
def get_signals():
    return {
        "message": "Signal engine is being developed",
        "signals": []
    }
