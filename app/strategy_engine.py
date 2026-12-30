
import pandas as pd
import numpy as np


def calculate_rsi(close, period=14):
    delta = close.diff()

    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period
    ).mean()

    avg_loss = loss.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period
    ).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)

    rsi = 100 - (100 / (1 + rs))

    # Handle markets with no losses or no gains.
    rsi = rsi.mask(
        (avg_loss == 0) & (avg_gain > 0),
        100
    )

    rsi = rsi.mask(
        (avg_gain == 0) & (avg_loss > 0),
        0
    )

    rsi = rsi.mask(
        (avg_gain == 0) & (avg_loss == 0),
        50
    )

    return rsi


def analyze_market(candles):

    df = pd.DataFrame(candles)

    required = ["close", "high", "low"]

    if not all(col in df.columns for col in required):
        return {"error": "Invalid candle data"}

    if len(df) < 200:
        return {"error": "Need at least 200 candles"}

    close = pd.to_numeric(
        df["close"],
        errors="coerce"
    )

    high = pd.to_numeric(
        df["high"],
        errors="coerce"
    )

    low = pd.to_numeric(
        df["low"],
        errors="coerce"
    )

    if not (
        np.isfinite(close).all()
        and np.isfinite(high).all()
        and np.isfinite(low).all()
        and (close > 0).all()
        and (high > 0).all()
        and (low > 0).all()
    ):
        return {"error": "Invalid market prices"}

    if not (
        (high >= low).all()
        and (high >= close).all()
        and (low <= close).all()
    ):
        return {"error": "Invalid candle high/low values"}

    # Exponential moving averages
    ema20 = close.ewm(
        span=20,
        adjust=False
    ).mean()

    ema50 = close.ewm(
        span=50,
        adjust=False
    ).mean()

    ema200 = close.ewm(
        span=200,
        adjust=False
    ).mean()

    # Relative Strength Index
    rsi = calculate_rsi(close)

    # MACD
    ema12 = close.ewm(
        span=12,
        adjust=False
    ).mean()

    ema26 = close.ewm(
        span=26,
        adjust=False
    ).mean()

    macd = ema12 - ema26

    macd_signal = macd.ewm(
        span=9,
        adjust=False
    ).mean()

    macd_histogram = macd - macd_signal

    # Bollinger Bands
    middle = close.rolling(
        window=20
    ).mean()

    std = close.rolling(
        window=20
    ).std(ddof=0)

    upper = middle + (2 * std)
    lower = middle - (2 * std)

    current_price = float(close.iloc[-1])
    current_rsi = float(rsi.iloc[-1])

    current_ema20 = float(ema20.iloc[-1])
    current_ema50 = float(ema50.iloc[-1])
    current_ema200 = float(ema200.iloc[-1])

    current_macd = float(macd.iloc[-1])
    current_macd_signal = float(macd_signal.iloc[-1])
    current_histogram = float(macd_histogram.iloc[-1])

    current_upper = float(upper.iloc[-1])
    current_lower = float(lower.iloc[-1])
    current_middle = float(middle.iloc[-1])

    if not np.isfinite([
        current_rsi,
        current_ema20,
        current_ema50,
        current_ema200,
        current_macd,
        current_macd_signal,
        current_histogram,
        current_upper,
        current_lower,
        current_middle
    ]).all():
        return {"error": "Indicator calculation unavailable"}

    buy = 0
    sell = 0

    # Strategy 1: EMA trend alignment (2 points)
    if (
        current_ema20 > current_ema50
        and current_ema50 > current_ema200
    ):
        buy += 2

    elif (
        current_ema20 < current_ema50
        and current_ema50 < current_ema200
    ):
        sell += 2

    # Strategy 2: RSI momentum (1 point)
    if 50 < current_rsi < 70:
        buy += 1

    elif 30 < current_rsi < 50:
        sell += 1

    # Strategy 3: MACD momentum (2 points)
    if (
        current_macd > current_macd_signal
        and current_histogram > 0
    ):
        buy += 2

    elif (
        current_macd < current_macd_signal
        and current_histogram < 0
    ):
        sell += 2

    # Strategy 4: Bollinger Bands (1 point)
    if current_price > current_upper:
        buy += 1

    elif current_price < current_lower:
        sell += 1

    # Determine signal direction
    if buy >= 4 and buy >= sell + 2:
        direction = "BUY"

    elif sell >= 4 and sell >= buy + 2:
        direction = "SELL"

    else:
        direction = "WAIT"

    winning_score = max(buy, sell)

    quality_score = round(
        (winning_score / 6) * 100
    )

    return {
        "direction": direction,
        "quality_score": min(quality_score, 100),
        "price": current_price,

        "rsi": round(current_rsi, 2),

        "ema20": round(current_ema20, 6),
        "ema50": round(current_ema50, 6),
        "ema200": round(current_ema200, 6),

        "macd": round(current_macd, 8),
        "macd_signal": round(current_macd_signal, 8),
        "macd_histogram": round(current_histogram, 8),

        "bollinger_upper": round(current_upper, 8),
        "bollinger_middle": round(current_middle, 8),
        "bollinger_lower": round(current_lower, 8),

        "buy_score": buy,
        "sell_score": sell,

        "analysis_status": "completed"
    }
