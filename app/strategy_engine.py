import pandas as pd
import numpy as np


def calculate_rsi(close, period=14):
    delta = close.diff()

    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(
        alpha=1 / period,
        adjust=False
    ).mean()

    avg_loss = loss.ewm(
        alpha=1 / period,
        adjust=False
    ).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)

    return 100 - (100 / (1 + rs))


def analyze_market(candles):

    df = pd.DataFrame(candles)

    required = ["close", "high", "low"]

    if not all(col in df.columns for col in required):
        return {"error": "Invalid candle data"}

    if len(df) < 200:
        return {"error": "Need at least 200 candles"}

    close = pd.to_numeric(df["close"], errors="coerce")
    high = pd.to_numeric(df["high"], errors="coerce")
    low = pd.to_numeric(df["low"], errors="coerce")

    if not (
        np.isfinite(close).all()
        and np.isfinite(high).all()
        and np.isfinite(low).all()
        and (close > 0).all()
    ):
        return {"error": "Invalid market prices"}

    ema20 = close.ewm(span=20).mean()
    ema50 = close.ewm(span=50).mean()
    ema200 = close.ewm(span=200).mean()

    rsi = calculate_rsi(close)

    macd = (
        close.ewm(span=12).mean()
        - close.ewm(span=26).mean()
    )

    signal = macd.ewm(span=9).mean()

    middle = close.rolling(20).mean()
    std = close.rolling(20).std()

    upper = middle + (2 * std)
    lower = middle - (2 * std)

    buy = 0
    sell = 0

    if ema20.iloc[-1] > ema50.iloc[-1] > ema200.iloc[-1]:
        buy += 2

    if ema20.iloc[-1] < ema50.iloc[-1] < ema200.iloc[-1]:
        sell += 2

    if rsi.iloc[-1] < 30:
        buy += 2
    elif rsi.iloc[-1] > 70:
        sell += 2

    if macd.iloc[-1] > signal.iloc[-1]:
        buy += 1
    else:
        sell += 1

    if close.iloc[-1] < lower.iloc[-1]:
        buy += 1

    if close.iloc[-1] > upper.iloc[-1]:
        sell += 1

    if buy >= 4 and buy > sell:
        direction = "BUY"
    elif sell >= 4 and sell > buy:
        direction = "SELL"
    else:
        direction = "WAIT"

    score = round(
        max(buy, sell) / 6 * 100
    )

    return {
        "direction": direction,
        "quality_score": min(score, 100),
        "price": float(close.iloc[-1]),
        "rsi": round(float(rsi.iloc[-1]), 2),
        "ema20": round(float(ema20.iloc[-1]), 6),
        "ema50": round(float(ema50.iloc[-1]), 6),
        "ema200": round(float(ema200.iloc[-1]), 6),
        "buy_score": buy,
        "sell_score": sell
    }
