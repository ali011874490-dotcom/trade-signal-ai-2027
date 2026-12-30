
from app.strategy_engine import analyze_market


MIN_QUALITY_SCORE = 83


def generate_signal(symbol, candles):

    analysis = analyze_market(candles)

    if "error" in analysis:
        return {
            "symbol": symbol,
            "status": "insufficient_data",
            "message": analysis["error"]
        }

    direction = analysis["direction"]
    price = analysis["price"]
    quality_score = analysis["quality_score"]

    if direction == "WAIT":
        return {
            "symbol": symbol,
            "direction": "WAIT",
            "price": price,
            "quality_score": quality_score,
            "message": "No clear trading opportunity"
        }

    if quality_score < MIN_QUALITY_SCORE:
        return {
            "symbol": symbol,
            "direction": "WAIT",
            "price": price,
            "quality_score": quality_score,
            "message": "Signal rejected: quality score below 83",
            "rejected_direction": direction
        }

    volatility = (
        abs(candles[-1]["high"] - candles[-1]["low"])
        / price
    )

    stop_distance = max(
        price * 0.01,
        volatility * price * 1.5
    )

    if direction == "BUY":
        stop_loss = price - stop_distance
        take_profit_1 = price + stop_distance
        take_profit_2 = price + (stop_distance * 2)
        take_profit_3 = price + (stop_distance * 3)

    else:
        stop_loss = price + stop_distance
        take_profit_1 = price - stop_distance
        take_profit_2 = price - (stop_distance * 2)
        take_profit_3 = price - (stop_distance * 3)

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
        "quality_score": quality_score,
        "analysis": analysis,
        "status": "generated"
    }
