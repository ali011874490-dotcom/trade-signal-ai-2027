
from app.strategy_engine import analyze_market


MIN_QUALITY_SCORE = 83
ATR_PERIOD = 14

ATR_STOP_MULTIPLIER = 1.5
MIN_STOP_PERCENT = 0.001


def calculate_atr(candles, period=ATR_PERIOD):
    if len(candles) < period + 1:
        raise ValueError("Insufficient candles for ATR")

    true_ranges = []

    for i in range(1, len(candles)):
        current = candles[i]
        previous = candles[i - 1]

        high = float(current["high"])
        low = float(current["low"])
        previous_close = float(previous["close"])

        true_range = max(
            high - low,
            abs(high - previous_close),
            abs(low - previous_close)
        )

        true_ranges.append(true_range)

    recent_ranges = true_ranges[-period:]

    return sum(recent_ranges) / period


def generate_signal(symbol, candles):

    # Pass the symbol so the strategy can apply
    # the silver-only filter to XAG/USD.
    analysis = analyze_market(
        candles,
        symbol=symbol
    )

    if "error" in analysis:
        return {
            "symbol": symbol,
            "status": "insufficient_data",
            "message": analysis["error"]
        }

    direction = analysis["direction"]
    price = float(analysis["price"])
    quality_score = analysis["quality_score"]

    # Timestamp of the latest completed candle.
    candle_time = candles[-1].get("timestamp")

    if direction == "WAIT":
        return {
            "symbol": symbol,
            "direction": "WAIT",
            "price": price,
            "candle_time": candle_time,
            "quality_score": quality_score,
            "message": analysis.get(
                "message",
                "No clear trading opportunity"
            ),
            "analysis": analysis
        }

    if quality_score < MIN_QUALITY_SCORE:
        return {
            "symbol": symbol,
            "direction": "WAIT",
            "price": price,
            "candle_time": candle_time,
            "quality_score": quality_score,
            "message": "Signal rejected: quality score below 83",
            "rejected_direction": direction,
            "analysis": analysis
        }

    if price <= 0:
        return {
            "symbol": symbol,
            "status": "invalid_price",
            "message": "Invalid market price"
        }

    try:
        atr = calculate_atr(candles)

        stop_distance = max(
            atr * ATR_STOP_MULTIPLIER,
            price * MIN_STOP_PERCENT
        )

    except (ValueError, KeyError, TypeError):
        return {
            "symbol": symbol,
            "status": "invalid_volatility",
            "message": "Unable to calculate ATR"
        }

    if direction == "BUY":
        stop_loss = price - stop_distance

        take_profit_1 = price + stop_distance
        take_profit_2 = price + (stop_distance * 2)
        take_profit_3 = price + (stop_distance * 3)

    elif direction == "SELL":
        stop_loss = price + stop_distance

        take_profit_1 = price - stop_distance
        take_profit_2 = price - (stop_distance * 2)
        take_profit_3 = price - (stop_distance * 3)

    else:
        return {
            "symbol": symbol,
            "direction": "WAIT",
            "price": price,
            "candle_time": candle_time,
            "quality_score": quality_score,
            "message": "Unsupported signal direction"
        }

    return {
        "symbol": symbol,
        "direction": direction,
        "entry_price": round(price, 8),
        "stop_loss": round(stop_loss, 8),
        "take_profit": [
            round(take_profit_1, 8),
            round(take_profit_2, 8),
            round(take_profit_3, 8)
        ],
        "atr": round(atr, 8),
        "stop_distance": round(stop_distance, 8),
        "risk_reward": [1, 2, 3],
        "candle_time": candle_time,
        "quality_score": quality_score,
        "analysis": analysis,
        "status": "generated"
    }
