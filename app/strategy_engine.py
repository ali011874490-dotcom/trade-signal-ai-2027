
import pandas as pd
import numpy as np


ADX_PERIOD = 14
MIN_ADX = 20
MIN_QUALITY_SCORE = 83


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

    rsi = rsi.mask(
        (avg_loss == 0) & (avg_gain > 0), 100
    )

    rsi = rsi.mask(
        (avg_gain == 0) & (avg_loss > 0), 0
    )

    rsi = rsi.mask(
        (avg_gain == 0) & (avg_loss == 0), 50
    )

    return rsi


def calculate_adx(high, low, close, period=ADX_PERIOD):

    upward = high.diff()
    downward = -low.diff()

    plus_dm = pd.Series(
        np.where(
            (upward > downward) & (upward > 0),
            upward,
            0.0
        ),
        index=high.index
    )

    minus_dm = pd.Series(
        np.where(
            (downward > upward) & (downward > 0),
            downward,
            0.0
        ),
        index=low.index
    )

    previous_close = close.shift(1)

    true_range = pd.concat(
        [
            high - low,
            (high - previous_close).abs(),
            (low - previous_close).abs()
        ],
        axis=1
    ).max(axis=1)

    smoothed_tr = true_range.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period
    ).mean()

    smoothed_plus = plus_dm.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period
    ).mean()

    smoothed_minus = minus_dm.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period
    ).mean()

    plus_di = 100 * smoothed_plus / smoothed_tr.replace(0, np.nan)
    minus_di = 100 * smoothed_minus / smoothed_tr.replace(0, np.nan)

    di_sum = (plus_di + minus_di).replace(0, np.nan)

    dx = (
        100
        * (plus_di - minus_di).abs()
        / di_sum
    )

    adx = dx.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period
    ).mean()

    return adx, plus_di, minus_di


def analyze_market(candles):

    if not isinstance(candles, list) or len(candles) < 220:
        return {"error": "Need at least 220 candles"}

    df = pd.DataFrame(candles)

    required = ["open", "close", "high", "low"]

    if not all(col in df.columns for col in required):
        return {"error": "Invalid candle data"}

    for col in required:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    if not np.isfinite(
        df[required].to_numpy(dtype=float)
    ).all():
        return {"error": "Invalid market prices"}

    if (df[required] <= 0).any().any():
        return {"error": "Market prices must be positive"}

    if not (
        (df["high"] >= df["low"]).all()
        and (df["high"] >= df["open"]).all()
        and (df["high"] >= df["close"]).all()
        and (df["low"] <= df["open"]).all()
        and (df["low"] <= df["close"]).all()
    ):
        return {"error": "Invalid candle high/low values"}

    close = df["close"]
    high = df["high"]
    low = df["low"]

    # Moving averages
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

    # RSI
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

    histogram = macd - macd_signal

    # Bollinger Bands
    middle = close.rolling(20).mean()

    std = close.rolling(20).std(ddof=0)

    upper = middle + (2 * std)
    lower = middle - (2 * std)

    # ATR
    previous_close = close.shift(1)

    true_range = pd.concat(
        [
            high - low,
            (high - previous_close).abs(),
            (low - previous_close).abs()
        ],
        axis=1
    ).max(axis=1)

    atr = true_range.ewm(
        alpha=1 / 14,
        adjust=False,
        min_periods=14
    ).mean()

    # ADX and directional indicators
    adx, plus_di, minus_di = calculate_adx(
        high,
        low,
        close
    )

    # Latest values
    price = float(close.iloc[-1])

    current_rsi = float(rsi.iloc[-1])

    current_ema20 = float(ema20.iloc[-1])
    current_ema50 = float(ema50.iloc[-1])
    current_ema200 = float(ema200.iloc[-1])

    current_macd = float(macd.iloc[-1])
    current_macd_signal = float(macd_signal.iloc[-1])
    current_histogram = float(histogram.iloc[-1])

    current_upper = float(upper.iloc[-1])
    current_middle = float(middle.iloc[-1])
    current_lower = float(lower.iloc[-1])

    current_atr = float(atr.iloc[-1])

    current_adx = float(adx.iloc[-1])
    current_plus_di = float(plus_di.iloc[-1])
    current_minus_di = float(minus_di.iloc[-1])

    values = [
        current_rsi,
        current_ema20,
        current_ema50,
        current_ema200,
        current_macd,
        current_macd_signal,
        current_histogram,
        current_upper,
        current_middle,
        current_lower,
        current_atr,
        current_adx,
        current_plus_di,
        current_minus_di
    ]

    if not np.isfinite(values).all():
        return {"error": "Indicator calculation unavailable"}

    if current_atr <= 0:
        return {"error": "Invalid volatility calculation"}

    # Volatility filter
    atr_percent = (current_atr / price) * 100

    if atr_percent > 5:
        return {
            "direction": "WAIT",
            "quality_score": 0,
            "price": price,
            "atr": round(current_atr, 8),
            "atr_percent": round(atr_percent, 4),
            "adx": round(current_adx, 2),
            "message": "Volatility too high",
            "analysis_status": "completed"
        }

    buy = 0
    sell = 0

    # 1. Main trend
    if (
        current_ema20 > current_ema50
        and current_ema50 > current_ema200
        and price > current_ema20
    ):
        buy += 2

    elif (
        current_ema20 < current_ema50
        and current_ema50 < current_ema200
        and price < current_ema20
    ):
        sell += 2

    # 2. RSI momentum
    if 52 <= current_rsi <= 68:
        buy += 1

    elif 32 <= current_rsi <= 48:
        sell += 1

    # 3. MACD confirmation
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

    # 4. Bollinger position
    if current_middle < price < current_upper:
        if current_ema20 > current_ema50:
            buy += 1

    elif current_lower < price < current_middle:
        if current_ema20 < current_ema50:
            sell += 1

    # Initial decision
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

    # ADX trend-strength filter
    if direction != "WAIT":

        if current_adx < MIN_ADX:
            direction = "WAIT"
            rejection_message = "Trend strength is too weak"

        elif direction == "BUY" and current_plus_di <= current_minus_di:
            direction = "WAIT"
            rejection_message = "Directional movement does not confirm BUY"

        elif direction == "SELL" and current_minus_di <= current_plus_di:
            direction = "WAIT"
            rejection_message = "Directional movement does not confirm SELL"

        else:
            rejection_message = None

    else:
        rejection_message = None

    result = {
        "direction": direction,
        "quality_score": min(quality_score, 100),
        "price": round(price, 8),

        "rsi": round(current_rsi, 2),

        "ema20": round(current_ema20, 8),
        "ema50": round(current_ema50, 8),
        "ema200": round(current_ema200, 8),

        "macd": round(current_macd, 8),
        "macd_signal": round(current_macd_signal, 8),
        "macd_histogram": round(current_histogram, 8),

        "bollinger_upper": round(current_upper, 8),
        "bollinger_middle": round(current_middle, 8),
        "bollinger_lower": round(current_lower, 8),

        "atr": round(current_atr, 8),
        "atr_percent": round(atr_percent, 4),

        "adx": round(current_adx, 2),
        "plus_di": round(current_plus_di, 2),
        "minus_di": round(current_minus_di, 2),

        "buy_score": buy,
        "sell_score": sell,

        "analysis_status": "completed"
    }

    if rejection_message:
        result["message"] = rejection_message

    return result
