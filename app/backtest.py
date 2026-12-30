from app.signal_engine import generate_signal


def run_backtest(candles, min_quality=60, fee_rate=0.0005):

    if len(candles) < 220:
        return {
            "error": "Need at least 220 candles"
        }

    trades = []

    for i in range(200, len(candles) - 1):

        history = candles[:i + 1]

        signal = generate_signal(
            "BACKTEST",
            history
        )

        direction = signal.get("direction")

        if direction not in ("BUY", "SELL"):
            continue

        quality = signal.get("quality_score", 0)

        if quality < min_quality:
            continue

        entry = signal["entry_price"]
        stop = signal["stop_loss"]
        target = signal["take_profit"][0]

        exit_price = None
        result = "OPEN"

        for candle in candles[i + 1:]:

            high = float(candle["high"])
            low = float(candle["low"])

            if direction == "BUY":

                if low <= stop:
                    exit_price = stop
                    result = "LOSS"
                    break

                if high >= target:
                    exit_price = target
                    result = "WIN"
                    break

            else:

                if high >= stop:
                    exit_price = stop
                    result = "LOSS"
                    break

                if low <= target:
                    exit_price = target
                    result = "WIN"
                    break

        if exit_price is None:
            exit_price = float(candles[-1]["close"])
            result = "OPEN"

        if direction == "BUY":
            profit = (exit_price - entry) / entry
        else:
            profit = (entry - exit_price) / entry

        profit -= fee_rate * 2

        trades.append({
            "direction": direction,
            "entry": entry,
            "exit": exit_price,
            "quality_score": quality,
            "result": result,
            "profit_percent": round(profit * 100, 3)
        })

    closed = [
        trade for trade in trades
        if trade["result"] != "OPEN"
    ]

    wins = sum(
        1 for trade in closed
        if trade["profit_percent"] > 0
    )

    losses = len(closed) - wins

    win_rate = (
        wins / len(closed) * 100
        if closed else 0
    )

    total_return = 1.0

    for trade in closed:
        total_return *= (
            1 + trade["profit_percent"] / 100
        )

    return {
        "total_trades": len(trades),
        "closed_trades": len(closed),
        "winning_trades": wins,
        "losing_trades": losses,
        "win_rate": round(win_rate, 2),
        "total_return_percent": round(
            (total_return - 1) * 100, 2
        ),
        "trades": trades
    }
