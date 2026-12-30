
from app.signal_engine import generate_signal


MIN_BACKTEST_QUALITY = 83


def valid_candle(candle):
    try:
        open_price = float(candle["open"])
        high = float(candle["high"])
        low = float(candle["low"])
        close = float(candle["close"])

        values = [open_price, high, low, close]

        if any(value <= 0 for value in values):
            return False

        if high < max(open_price, close, low):
            return False

        if low > min(open_price, close, high):
            return False

        return True

    except (KeyError, TypeError, ValueError):
        return False


def run_backtest(
    candles,
    min_quality=MIN_BACKTEST_QUALITY,
    fee_rate=0.0005
):
    if not isinstance(candles, list) or len(candles) < 220:
        return {"error": "Need at least 220 candles"}

    if not isinstance(min_quality, (int, float)) or not 0 <= min_quality <= 100:
        return {"error": "min_quality must be between 0 and 100"}

    if not isinstance(fee_rate, (int, float)) or fee_rate < 0:
        return {"error": "fee_rate cannot be negative"}

    # رفض البيانات غير الصالحة بدلاً من تجاهلها
    for candle in candles:
        if not valid_candle(candle):
            return {"error": "Invalid candle data detected"}

    trades = []
    i = 200

    while i < len(candles) - 1:
        history = candles[:i + 1]

        try:
            signal = generate_signal("BACKTEST", history)
        except Exception:
            i += 1
            continue

        direction = signal.get("direction")
        quality = signal.get("quality_score", 0)

        if direction not in ("BUY", "SELL") or quality < min_quality:
            i += 1
            continue

        try:
            signal_entry = float(signal["entry_price"])
            signal_stop = float(signal["stop_loss"])
            signal_target = float(signal["take_profit"][0])
            entry = float(candles[i + 1]["open"])
        except (KeyError, TypeError, ValueError, IndexError):
            i += 1
            continue

        if min(signal_entry, signal_stop, signal_target, entry) <= 0:
            i += 1
            continue

        if direction == "BUY":
            risk_distance = signal_entry - signal_stop
            reward_distance = signal_target - signal_entry
        else:
            risk_distance = signal_stop - signal_entry
            reward_distance = signal_entry - signal_target

        if risk_distance <= 0 or reward_distance <= 0:
            i += 1
            continue

        # الحفاظ على مسافة الوقف والهدف عند سعر الدخول الفعلي
        if direction == "BUY":
            stop = entry - risk_distance
            target = entry + reward_distance
        else:
            stop = entry + risk_distance
            target = entry - reward_distance

        if stop <= 0 or target <= 0:
            i += 1
            continue

        exit_price = None
        result = "OPEN"
        exit_index = len(candles) - 1

        for j in range(i + 1, len(candles)):
            candle = candles[j]

            open_price = float(candle["open"])
            high = float(candle["high"])
            low = float(candle["low"])

            if direction == "BUY":

                # فجوة سعرية عند الوقف أو الهدف
                if open_price <= stop:
                    exit_price = open_price
                    result = "LOSS"
                    exit_index = j
                    break

                if open_price >= target:
                    exit_price = open_price
                    result = "WIN"
                    exit_index = j
                    break

                # عند لمس الوقف والهدف معاً نفترض الوقف أولاً
                if low <= stop:
                    exit_price = stop
                    result = "LOSS"
                    exit_index = j
                    break

                if high >= target:
                    exit_price = target
                    result = "WIN"
                    exit_index = j
                    break

            else:

                if open_price >= stop:
                    exit_price = open_price
                    result = "LOSS"
                    exit_index = j
                    break

                if open_price <= target:
                    exit_price = open_price
                    result = "WIN"
                    exit_index = j
                    break

                if high >= stop:
                    exit_price = stop
                    result = "LOSS"
                    exit_index = j
                    break

                if low <= target:
                    exit_price = target
                    result = "WIN"
                    exit_index = j
                    break

        if exit_price is None:
            exit_price = float(candles[-1]["close"])
            result = "OPEN"

        if direction == "BUY":
            gross_return = (exit_price - entry) / entry
        else:
            gross_return = (entry - exit_price) / entry

        # رسوم الدخول والخروج
        if result == "OPEN":
            net_return = gross_return - fee_rate
        else:
            net_return = gross_return - (fee_rate * 2)

        trades.append({
            "direction": direction,
            "entry": round(entry, 8),
            "stop_loss": round(stop, 8),
            "take_profit": round(target, 8),
            "exit": round(exit_price, 8),
            "quality_score": quality,
            "result": result,
            "profit_percent": round(net_return * 100, 4)
        })

        if result == "OPEN":
            break

        # لا نفتح صفقة أخرى قبل إغلاق الحالية
        i = exit_index + 1

    closed = [
        trade for trade in trades
        if trade["result"] != "OPEN"
    ]

    open_trades = [
        trade for trade in trades
        if trade["result"] == "OPEN"
    ]

    wins = [
        trade for trade in closed
        if trade["profit_percent"] > 0
    ]

    losses = [
        trade for trade in closed
        if trade["profit_percent"] <= 0
    ]

    win_rate = (
        len(wins) / len(closed) * 100
        if closed else 0
    )

    # العائد المركب للصفقات المغلقة فقط
    total_return = 1.0

    for trade in closed:
        total_return *= (
            1 + trade["profit_percent"] / 100
        )

    gross_wins = sum(
        trade["profit_percent"] for trade in wins
    )

    gross_losses = abs(sum(
        trade["profit_percent"] for trade in losses
    ))

    profit_factor = (
        gross_wins / gross_losses
        if gross_losses > 0 else None
    )

    average_win = (
        sum(t["profit_percent"] for t in wins) / len(wins)
        if wins else 0
    )

    average_loss = (
        sum(t["profit_percent"] for t in losses) / len(losses)
        if losses else 0
    )

    return {
        "minimum_quality": min_quality,
        "total_trades": len(trades),
        "closed_trades": len(closed),
        "open_trades": len(open_trades),
        "winning_trades": len(wins),
        "losing_trades": len(losses),
        "win_rate": round(win_rate, 2),
        "total_return_percent": round(
            (total_return - 1) * 100, 2
        ),
        "profit_factor": (
            round(profit_factor, 2)
            if profit_factor is not None else None
        ),
        "average_win_percent": round(average_win, 3),
        "average_loss_percent": round(average_loss, 3),
        "open_trade_profit_percent": round(
            sum(t["profit_percent"] for t in open_trades), 4
        ),
        "fee_rate_per_side": fee_rate,
        "trades": trades
    }
