import pandas as pd
import numpy as np


ADX_PERIOD = 14
MIN_ADX = 20
MIN_QUALITY_SCORE = 83

EMA_SLOPE_LOOKBACK = 5
MAX_ATR_PERCENT = 5
MAX_EMA20_DISTANCE_ATR = 2.0

MAX_BUY_RSI = 75
MIN_SELL_RSI = 25

SR_LOOKBACK = 100
PIVOT_WINDOW = 3
SR_MAX_LEVELS = 5
MIN_SR_DISTANCE_ATR = 0.5

SILVER_MIN_ADX = 25
SILVER_MIN_DI_GAP = 5

FOREX_MIN_ADX = 20
FOREX_MIN_DI_GAP = 3

BREAKOUT_LOOKBACK = 3


def is_silver_symbol(symbol):
    if not symbol:
        return False

    normalized = (
        str(symbol).upper()
        .replace("/", "")
        .replace("-", "")
        .strip()
    )

    return normalized in ("XAGUSD", "XAGUSDT")


def is_forex_symbol(symbol):
    if not symbol:
        return False

    normalized = (
        str(symbol).upper()
        .replace("/", "")
        .replace("-", "")
        .replace("_", "")
        .strip()
    )

    currencies = {
        "USD", "EUR", "GBP", "JPY",
        "CHF", "CAD", "AUD", "NZD"
    }

    if len(normalized) != 6:
        return False

    base = normalized[:3]
    quote = normalized[3:]

    return (
        base in currencies
        and quote in currencies
        and base != quote
    )


def clamp(value, minimum=0, maximum=100):
    return max(minimum, min(maximum, value))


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

    plus_di = (
        100 * smoothed_plus /
        smoothed_tr.replace(0, np.nan)
    )

    minus_di = (
        100 * smoothed_minus /
        smoothed_tr.replace(0, np.nan)
    )

    di_sum = (plus_di + minus_di).replace(0, np.nan)

    dx = (
        100 * (plus_di - minus_di).abs() / di_sum
    )

    adx = dx.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period
    ).mean()

    return adx, plus_di, minus_di


def calculate_silver_quality(
    indicator_score,
    adx,
    di_gap,
    ema_slope_percent,
    candle_body_atr,
    ema_distance_atr
):
    indicator_component = clamp(indicator_score)

    adx_component = clamp(
        ((adx - 25) / 15) * 100
    )

    di_component = clamp(
        ((di_gap - 5) / 15) * 100
    )

    slope_component = clamp(
        (abs(ema_slope_percent) / 0.20) * 100
    )

    candle_component = clamp(
        (candle_body_atr / 0.50) * 100
    )

    distance_component = clamp(
        (1 - (
            ema_distance_atr / MAX_EMA20_DISTANCE_ATR
        )) * 100
    )

    confirmation_component = (
        adx_component
        + di_component
        + slope_component
        + candle_component
        + distance_component
    ) / 5

    final_score = (
        indicator_component * 0.60
        + confirmation_component * 0.40
    )

    return {
        "quality_score": int(round(clamp(final_score))),
        "indicator_score": int(round(indicator_component)),
        "confirmation_score": int(round(confirmation_component)),
        "adx_strength_score": int(round(adx_component)),
        "di_strength_score": int(round(di_component)),
        "ema_slope_score": int(round(slope_component)),
        "candle_strength_score": int(round(candle_component)),
        "ema_distance_score": int(round(distance_component))
    }


def calculate_forex_quality(
    indicator_score,
    adx,
    di_gap,
    ema_slope_percent,
    candle_body_atr,
    ema_distance_atr
):
    indicator_component = clamp(indicator_score)

    adx_component = clamp(
        ((adx - FOREX_MIN_ADX) / 15) * 100
    )

    di_component = clamp(
        ((di_gap - FOREX_MIN_DI_GAP) / 12) * 100
    )

    slope_component = clamp(
        ((abs(ema_slope_percent) - 0.02) / 0.10) * 100
    )

    candle_component = clamp(
        ((candle_body_atr - 0.15) / 0.45) * 100
    )

    distance_component = clamp(
        (1 - (
            ema_distance_atr / MAX_EMA20_DISTANCE_ATR
        )) * 100
    )

    confirmation_component = (
        adx_component
        + di_component
        + slope_component
        + candle_component
        + distance_component
    ) / 5

    final_score = (
        indicator_component * 0.50
        + confirmation_component * 0.50
    )

    return {
        "quality_score": int(round(clamp(final_score))),
        "indicator_score": int(round(indicator_component)),
        "confirmation_score": int(round(confirmation_component)),
        "adx_strength_score": int(round(adx_component)),
        "di_strength_score": int(round(di_component)),
        "ema_slope_score": int(round(slope_component)),
        "candle_strength_score": int(round(candle_component)),
        "ema_distance_score": int(round(distance_component))
    }


def calculate_support_resistance(
    df,
    lookback=SR_LOOKBACK
):
    recent = df.tail(lookback).reset_index(drop=True)

    highs = recent["high"].to_numpy(dtype=float)
    lows = recent["low"].to_numpy(dtype=float)

    pivot_highs = []
    pivot_lows = []

    window = PIVOT_WINDOW

    for i in range(window, len(recent) - window):
        local_highs = highs[
            i - window:i + window + 1
        ]

        local_lows = lows[
            i - window:i + window + 1
        ]

        if highs[i] == max(local_highs):
            pivot_highs.append(float(highs[i]))

        if lows[i] == min(local_lows):
            pivot_lows.append(float(lows[i]))

    def merge_levels(levels):
        if not levels:
            return []

        levels = sorted(levels)
        groups = [[levels[0]]]

        for level in levels[1:]:
            previous_average = float(np.mean(groups[-1]))

            tolerance = max(
                abs(previous_average) * 0.001,
                1e-12
            )

            if abs(level - previous_average) <= tolerance:
                groups[-1].append(level)
            else:
                groups.append([level])

        return [
            float(np.mean(group))
            for group in groups
        ]

    resistance_levels = merge_levels(pivot_highs)
    support_levels = merge_levels(pivot_lows)

    current_price = float(recent["close"].iloc[-1])

    supports = sorted(
        [
            level for level in support_levels
            if level < current_price
        ],
        reverse=True
    )[:SR_MAX_LEVELS]

    resistances = sorted(
        [
            level for level in resistance_levels
            if level > current_price
        ]
    )[:SR_MAX_LEVELS]

    return {
        "support_levels": [
            round(level, 8) for level in supports
        ],
        "resistance_levels": [
            round(level, 8) for level in resistances
        ],
        "nearest_support": (
            round(supports[0], 8) if supports else None
        ),
        "nearest_resistance": (
            round(resistances[0], 8) if resistances else None
        )
    }


def check_support_resistance_filter(
    price,
    atr,
    support_resistance
):
    nearest_support = support_resistance.get(
        "nearest_support"
    )

    nearest_resistance = support_resistance.get(
        "nearest_resistance"
    )

    resistance_distance_atr = None
    support_distance_atr = None

    if nearest_resistance is not None:
        resistance_distance_atr = (
            float(nearest_resistance) - price
        ) / atr

    if nearest_support is not None:
        support_distance_atr = (
            price - float(nearest_support)
        ) / atr

    block_buy = (
        resistance_distance_atr is not None
        and 0 <= resistance_distance_atr
        <= MIN_SR_DISTANCE_ATR
    )

    block_sell = (
        support_distance_atr is not None
        and 0 <= support_distance_atr
        <= MIN_SR_DISTANCE_ATR
    )

    return {
        "block_buy": bool(block_buy),
        "block_sell": bool(block_sell),
        "minimum_distance_atr": MIN_SR_DISTANCE_ATR,
        "resistance_distance_atr": (
            round(resistance_distance_atr, 4)
            if resistance_distance_atr is not None
            else None
        ),
        "support_distance_atr": (
            round(support_distance_atr, 4)
            if support_distance_atr is not None
            else None
        )
    }


def detect_market_trend(
    price,
    ema20,
    ema50,
    ema200,
    adx,
    plus_di,
    minus_di
):
    if (
        price > ema20 > ema50 > ema200
        and plus_di > minus_di
        and adx >= MIN_ADX
    ):
        return "UPTREND"

    if (
        price < ema20 < ema50 < ema200
        and minus_di > plus_di
        and adx >= MIN_ADX
    ):
        return "DOWNTREND"

    if adx < MIN_ADX:
        return "SIDEWAYS"

    return "MIXED"


def detect_breakout(
    df,
    support_resistance,
    atr
):
    if len(df) < BREAKOUT_LOOKBACK + 2:
        return {
            "breakout": "NONE",
            "false_breakout": False,
            "message": "Not enough candles for breakout analysis"
        }

    historical_df = df.iloc[:-1]

    historical_levels = calculate_support_resistance(
        historical_df
    )

    recent = df.tail(BREAKOUT_LOOKBACK + 1)
    latest = recent.iloc[-1]

    price = float(latest["close"])
    latest_high = float(latest["high"])
    latest_low = float(latest["low"])

    previous_resistance = historical_levels.get(
        "nearest_resistance"
    )

    previous_support = historical_levels.get(
        "nearest_support"
    )

    breakout = "NONE"
    false_breakout = False
    message = "No confirmed breakout"

    tolerance = max(
        atr * 0.10,
        abs(price) * 0.0001
    )

    if previous_resistance is not None:
        level = float(previous_resistance)

        touched_above = (
            latest_high > level + tolerance
        )

        closed_above = (
            price > level + tolerance
        )

        closed_back_below = (
            price < level - tolerance
        )

        if touched_above and closed_above:
            breakout = "BULLISH"
            message = "Possible bullish resistance breakout"

        elif touched_above and closed_back_below:
            breakout = "FAILED_BULLISH"
            false_breakout = True
            message = "Possible false bullish breakout"

    if previous_support is not None:
        level = float(previous_support)

        touched_below = (
            latest_low < level - tolerance
        )

        closed_below = (
            price < level - tolerance
        )

        closed_back_above = (
            price > level + tolerance
        )

        if touched_below and closed_below:
            breakout = "BEARISH"
            false_breakout = False
            message = "Possible bearish support breakout"

        elif touched_below and closed_back_above:
            breakout = "FAILED_BEARISH"
            false_breakout = True
            message = "Possible false bearish breakout"

    return {
        "breakout": breakout,
        "false_breakout": false_breakout,
        "message": message,
        "reference_resistance": (
            round(float(previous_resistance), 8)
            if previous_resistance is not None else None
        ),
        "reference_support": (
            round(float(previous_support), 8)
            if previous_support is not None else None
        )
    }


def analyze_market(
    candles,
    symbol=None,
    require_candle_confirmation=True
):

    if not isinstance(candles, list) or len(candles) < 220:
        return {"error": "Need at least 220 candles"}

    if not isinstance(require_candle_confirmation, bool):
        return {"error": "Invalid candle confirmation setting"}

    silver_mode = is_silver_symbol(symbol)
    forex_mode = is_forex_symbol(symbol)

    df = pd.DataFrame(candles)

    required = ["open", "close", "high", "low"]

    if not all(col in df.columns for col in required):
        return {"error": "Invalid candle data"}

    for col in required:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    prices = df[required].to_numpy(dtype=float)

    if not np.isfinite(prices).all():
        return {"error": "Invalid candle data"}

    if (df[required] <= 0).any().any():
        return {"error": "Market prices must be positive"}

    valid_candles = (
        (df["high"] >= df["low"]) &
        (df["high"] >= df["open"]) &
        (df["high"] >= df["close"]) &
        (df["low"] <= df["open"]) &
        (df["low"] <= df["close"])
    )

    if not valid_candles.all():
        return {"error": "Invalid candle high/low values"}

    open_price = df["open"]
    close = df["close"]
    high = df["high"]
    low = df["low"]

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

    rsi = calculate_rsi(close)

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

    middle = close.rolling(20).mean()
    std = close.rolling(20).std(ddof=0)

    upper = middle + (2 * std)
    lower = middle - (2 * std)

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

    adx, plus_di, minus_di = calculate_adx(
        high,
        low,
        close
    )

    price = float(close.iloc[-1])
    previous_candle_close = float(close.iloc[-2])
    current_open = float(open_price.iloc[-1])

    current_rsi = float(rsi.iloc[-1])

    current_ema20 = float(ema20.iloc[-1])
    current_ema50 = float(ema50.iloc[-1])
    current_ema200 = float(ema200.iloc[-1])

    previous_ema50 = float(
        ema50.iloc[-1 - EMA_SLOPE_LOOKBACK]
    )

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
        price,
        previous_candle_close,
        current_open,
        current_rsi,
        current_ema20,
        current_ema50,
        current_ema200,
        previous_ema50,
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
        return {
            "error": "Indicator calculation unavailable"
        }

    if current_atr <= 0:
        return {
            "error": "Invalid volatility calculation"
        }

    atr_percent = (current_atr / price) * 100

    rsi_filter = {
        "max_buy_rsi": MAX_BUY_RSI,
        "min_sell_rsi": MIN_SELL_RSI,
        "buy_overbought": bool(
            current_rsi >= MAX_BUY_RSI
        ),
        "sell_oversold": bool(
            current_rsi <= MIN_SELL_RSI
        )
    }

    support_resistance = calculate_support_resistance(df)

    sr_filter = check_support_resistance_filter(
        price,
        current_atr,
        support_resistance
    )

    market_trend = detect_market_trend(
        price,
        current_ema20,
        current_ema50,
        current_ema200,
        current_adx,
        current_plus_di,
        current_minus_di
    )

    breakout_analysis = detect_breakout(
        df,
        support_resistance,
        current_atr
    )

    if atr_percent > MAX_ATR_PERCENT:
        result = {
            "direction": "WAIT",
            "quality_score": 0,
            "raw_quality_score": 0,
            "price": round(price, 8),
            "rsi": round(current_rsi, 2),
            "rsi_filter": rsi_filter,
            "atr": round(current_atr, 8),
            "atr_percent": round(atr_percent, 4),
            "adx": round(current_adx, 2),
            "market_trend": market_trend,
            "support_resistance": support_resistance,
            "support_resistance_filter": sr_filter,
            "breakout_analysis": breakout_analysis,
            "message": "Volatility too high",
            "analysis_status": "completed"
        }

        if silver_mode:
            result["silver_filter_applied"] = True

        if forex_mode:
            result["forex_filter_applied"] = True

        return result

    ema50_slope_percent = (
        (current_ema50 - previous_ema50)
        / previous_ema50
    ) * 100

    buy_slope_confirmed = ema50_slope_percent > 0
    sell_slope_confirmed = ema50_slope_percent < 0

    bullish_candle = (
        price > current_open
        and price > previous_candle_close
    )

    bearish_candle = (
        price < current_open
        and price < previous_candle_close
    )

    candle_body_atr = (
        abs(price - current_open) / current_atr
    )

    ema20_distance_atr = (
        abs(price - current_ema20) / current_atr
    )

    price_not_overextended = (
        ema20_distance_atr <= MAX_EMA20_DISTANCE_ATR
    )

    di_gap = abs(current_plus_di - current_minus_di)

    buy = 0
    sell = 0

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

    if 52 <= current_rsi <= 68:
        buy += 1

    elif 32 <= current_rsi <= 48:
        sell += 1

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

    if (
        current_middle < price < current_upper
        and current_ema20 > current_ema50
    ):
        buy += 1

    elif (
        current_lower < price < current_middle
        and current_ema20 < current_ema50
    ):
        sell += 1

    if buy >= 4 and buy >= sell + 2:
        direction = "BUY"

    elif sell >= 4 and sell >= buy + 2:
        direction = "SELL"

    else:
        direction = "WAIT"

    winning_score = max(buy, sell)

    raw_quality_score = min(
        round((winning_score / 6) * 100),
        100
    )

    quality_score = raw_quality_score

    silver_quality_details = None
    forex_quality_details = None
    rejection_message = None

    if direction == "BUY":

        if silver_mode and current_adx < SILVER_MIN_ADX:
            direction = "WAIT"
            rejection_message = "Silver trend strength is too weak"

        elif silver_mode and di_gap < SILVER_MIN_DI_GAP:
            direction = "WAIT"
            rejection_message = "Silver directional movement is too weak"

        elif current_adx < MIN_ADX:
            direction = "WAIT"
            rejection_message = "Trend strength is too weak"

        elif current_plus_di <= current_minus_di:
            direction = "WAIT"
            rejection_message = "Directional movement does not confirm BUY"

        elif not buy_slope_confirmed:
            direction = "WAIT"
            rejection_message = "EMA50 slope does not confirm BUY"

        elif (
            require_candle_confirmation
            and not bullish_candle
            and not forex_mode
        ):
            direction = "WAIT"
            rejection_message = "Latest candle does not confirm BUY"

        elif current_rsi >= MAX_BUY_RSI:
            direction = "WAIT"
            rejection_message = "BUY rejected: RSI is overbought"

        elif not price_not_overextended:
            direction = "WAIT"
            rejection_message = "Price is too far from EMA20"

        elif sr_filter["block_buy"]:
            direction = "WAIT"
            rejection_message = (
                "BUY rejected: resistance is too close"
            )

    elif direction == "SELL":

        if silver_mode and current_adx < SILVER_MIN_ADX:
            direction = "WAIT"
            rejection_message = "Silver trend strength is too weak"

        elif silver_mode and di_gap < SILVER_MIN_DI_GAP:
            direction = "WAIT"
            rejection_message = "Silver directional movement is too weak"

        elif current_adx < MIN_ADX:
            direction = "WAIT"
            rejection_message = "Trend strength is too weak"

        elif current_minus_di <= current_plus_di:
            direction = "WAIT"
            rejection_message = "Directional movement does not confirm SELL"

        elif not sell_slope_confirmed:
            direction = "WAIT"
            rejection_message = "EMA50 slope does not confirm SELL"

        elif (
            require_candle_confirmation
            and not bearish_candle
            and not forex_mode
        ):
            direction = "WAIT"
            rejection_message = "Latest candle does not confirm SELL"

        elif current_rsi <= MIN_SELL_RSI:
            direction = "WAIT"
            rejection_message = "SELL rejected: RSI is oversold"

        elif not price_not_overextended:
            direction = "WAIT"
            rejection_message = "Price is too far from EMA20"

        elif sr_filter["block_sell"]:
            direction = "WAIT"
            rejection_message = (
                "SELL rejected: support is too close"
            )

    if silver_mode and direction in ("BUY", "SELL"):

        silver_quality_details = calculate_silver_quality(
            indicator_score=raw_quality_score,
            adx=current_adx,
            di_gap=di_gap,
            ema_slope_percent=ema50_slope_percent,
            candle_body_atr=candle_body_atr,
            ema_distance_atr=ema20_distance_atr
        )

        quality_score = silver_quality_details["quality_score"]

    elif forex_mode and direction in ("BUY", "SELL"):

        forex_quality_details = calculate_forex_quality(
            indicator_score=raw_quality_score,
            adx=current_adx,
            di_gap=di_gap,
            ema_slope_percent=ema50_slope_percent,
            candle_body_atr=candle_body_atr,
            ema_distance_atr=ema20_distance_atr
        )

        quality_score = forex_quality_details["quality_score"]

    if direction == "WAIT":
        quality_score = 0

    indicator_bias = (
        "BULLISH" if buy > sell
        else "BEARISH" if sell > buy
        else "NEUTRAL"
    )

    strategy_agreement = (
        "BUY" if buy > sell
        else "SELL" if sell > buy
        else "MIXED"
    )

    result = {
        "direction": direction,
        "quality_score": int(quality_score),
        "raw_quality_score": int(raw_quality_score),

        "price": round(price, 8),

        "rsi": round(current_rsi, 2),
        "rsi_filter": rsi_filter,

        "ema20": round(current_ema20, 8),
        "ema50": round(current_ema50, 8),
        "ema200": round(current_ema200, 8),

        "ema50_slope_percent": round(
            ema50_slope_percent, 5
        ),

        "ema20_distance_atr": round(
            ema20_distance_atr, 4
        ),

        "bullish_candle": bullish_candle,
        "bearish_candle": bearish_candle,

        "candle_confirmation_required": require_candle_confirmation,

        "candle_body_atr": round(
            candle_body_atr, 4
        ),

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
        "di_gap": round(di_gap, 2),

        "market_trend": market_trend,

        "support_resistance": support_resistance,
        "support_resistance_filter": sr_filter,
        "breakout_analysis": breakout_analysis,

        "indicator_bias": indicator_bias,
        "strategy_agreement": strategy_agreement,

        "silver_filter_applied": silver_mode,
        "forex_filter_applied": forex_mode,

        "buy_score": buy,
        "sell_score": sell,

        "analysis_status": "completed"
    }

    if silver_quality_details:
        result["silver_quality_details"] = silver_quality_details

    if forex_quality_details:
        result["forex_quality_details"] = forex_quality_details

    if rejection_message:
        result["message"] = rejection_message

    elif direction == "WAIT":
        result["message"] = "No confirmed trading opportunity"

    elif direction == "BUY":
        result["message"] = (
            "BUY conditions confirmed by the current strategy"
        )

    elif direction == "SELL":
        result["message"] = (
            "SELL conditions confirmed by the current strategy"
        )

    return result
