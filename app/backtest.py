
import math

from app.signal_engine import generate_signal


MIN_BACKTEST_QUALITY = 83
MIN_CANDLES = 220
START_INDEX = MIN_CANDLES - 1

MAX_ENTRY_DEVIATION = 0.002
DEFAULT_SLIPPAGE = 0.0002


def valid_candle(candle):
    try:
        values = [
            float(candle["open"]),
            float(candle["high"]),
            float(candle["low"]),
            float(candle["close"])
        ]

        if not all(math.isfinite(v) and v > 0 for v in values):
            return False

        open_price, high, low, close = values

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
    fee_rate=0.0005,
    slippage_rate=DEFAULT_SLIPPAGE,
    max_entry_deviation=MAX_ENTRY_DEVIATION
):
    if not isinstance(candles, list) or len(candles) < MIN_CANDLES:
        return {"error": "Need at least 220 candles"}

    parameters = [
        min_quality,
        fee_rate,
        slippage_rate,
        max_entry_deviation
    ]

    if not all(
        isinstance(v, (int, float))
        and math.isfinite(v)
        for v in parameters
    ):
        return {"error": "Invalid numeric parameters"}

    if not 0 <= min_quality <= 100:
        return {"error": "min_quality must be between 0 and 100"}

    if fee_rate < 0:
        return {"error": "fee_rate cannot be negative"}

    if not 0 <= slippage_rate < 1:
        return {"error": "Invalid slippage_rate"}

    if not 0 <= max_entry_deviation < 1:
        return {"error": "Invalid max_entry_deviation"}

    for candle in candles:
        if not valid_candle(candle):
            return {"error": "Invalid candle data detected"}

    trades = []
    rejected_entries = 0
    same_candle_stop_first_count = 0

    i = START_INDEX

    while i < len(candles) - 1:

        history = candles[:i + 1]

        try:
            signal = generate_signal("BACKTEST", history)

            if not isinstance(signal, dict):
                i += 1
                continue

            direction = signal.get("direction")
            quality = float(signal.get("quality_score", 0))

            if not math.isfinite(quality):
                i += 1
                continue

            if direction not in ("BUY", "SELL") or quality < min_quality:
                i += 1
                continue

            signal_entry = float(signal["entry_price"])
            signal_stop = float(signal["stop_loss"])

            take_profits = signal["take_profit"]

            if not isinstance(take_profits, (list, tuple)) or not take_profits:
                i += 1
                continue

            signal_target = float(take_profits[0])
            next_open = float(candles[i + 1]["open"])

        except (KeyError, TypeError, ValueError, IndexError):
            i += 1
            continue

        prices = [
            signal_entry,
            signal_stop,
            signal_target,
            next_open
        ]

        if not all(math.isfinite(v) and v > 0 for v in prices):
            i += 1
            continue

        deviation = abs(next_open - signal_entry) / signal_entry

        if deviation > max_entry_deviation:
            rejected_entries += 1
            i += 1
            continue

        if direction == "BUY":
            risk_distance = signal_entry - signal_stop
            reward_distance = signal_target - signal_entry

            entry = next_open * (1 + slippage_rate)

        else:
            risk_distance = signal_stop - signal_entry
            reward_distance = signal_entry - signal_target

            entry = next_open * (1 - slippage_rate)

        if risk_distance <= 0 or reward_distance <= 0:
            i += 1
            continue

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
        exit_reason = "END_OF_DATA"
        exit_index = len(candles) - 1

        for j in range(i + 1, len(candles)):

            candle = candles[j]

            open_price = float(candle["open"])
            high = float(candle["high"])
            low = float(candle["low"])

            if direction == "BUY":

                if open_price <= stop:
                    exit_price = open_price
                    exit_reason = "STOP_LOSS"
                    exit_index = j
                    break

                if open_price >= target:
                    exit_price = target
                    exit_reason = "TAKE_PROFIT"
                    exit_index = j
                    break

                hit_stop = low <= stop
                hit_target = high >= target

                if hit_stop and hit_target:
                    exit_price = stop
                    exit_reason = "STOP_LOSS"
                    exit_index = j
                    same_candle_stop_first_count += 1
                    break

                if hit_stop:
                    exit_price = stop
                    exit_reason = "STOP_LOSS"
                    exit_index = j
                    break

                if hit_target:
                    exit_price = target
                    exit_reason = "TAKE_PROFIT"
                    exit_index = j
                    break

            else:

                if open_price >= stop:
                    exit_price = open_price
                    exit_reason = "STOP_LOSS"
                    exit_index = j
                    break

                if open_price <= target:
                    exit_price = target
                    exit_reason = "TAKE_PROFIT"
                    exit_index = j
                    break

                hit_stop = high >= stop
                hit_target = low <= target

                if hit_stop and hit_target:
                    exit_price = stop
                    exit_reason = "STOP_LOSS"
                    exit_index = j
                    same_candle_stop_first_count += 1
                    break

                if hit_stop:
                    exit_price = stop
                    exit_reason = "STOP_LOSS"
                    exit_index = j
                    break

                if hit_target:
                    exit_price = target
                    exit_reason = "TAKE_PROFIT"
                    exit_index = j
                    break

        is_open = exit_price is None

        if is_open:
            exit_price = float(candles[-1]["close"])
        else:
            # انزلاق سعري عند الخروج فقط للصفقات المغلقة
            if direction == "BUY":
                exit_price *= (1 - slippage_rate)
            else:
                exit_price *= (1 + slippage_rate)

        if direction == "BUY":
            gross_return = (exit_price - entry) / entry
        else:
            gross_return = (entry - exit_price) / entry

        # الصفقة المفتوحة تخصم رسوم الدخول فقط
        if is_open:
            net_return = gross_return - fee_rate
            result = "OPEN"
        else:
            net_return = gross_return - (fee_rate * 2)
            result = "WIN" if net_return > 0 else "LOSS"

        risk_reward = reward_distance / risk_distance

        trades.append({
            "direction": direction,
            "entry": round(entry, 8),
            "stop_loss": round(stop, 8),
            "take_profit": round(target, 8),
            "exit": round(exit_price, 8),
            "quality_score": round(quality, 2),
            "risk_reward": round(risk_reward, 2),
            "entry_deviation_percent": round(deviation * 100, 4),
            "exit_reason": exit_reason,
            "result": result,
            "gross_profit_percent": round(gross_return * 100, 4),
            "profit_percent": round(net_return * 100, 4)
        })

        if is_open:
            break

        # لا نفتح صفقة جديدة قبل إغلاق الصفقة الحالية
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
        if trade["result"] == "WIN"
    ]

    losses = [
        trade for trade in closed
        if trade["result"] == "LOSS"
    ]

    win_rate = (
        len(wins) / len(closed) * 100
        if closed else 0
    )

    total_return = 1.0
    equity = 1.0
    peak_equity = 1.0
    max_drawdown = 0.0

    for trade in closed:

        equity *= 1 + trade["profit_percent"] / 100

        peak_equity = max(peak_equity, equity)

        drawdown = (
            (peak_equity - equity) / peak_equity
        ) * 100

        max_drawdown = max(max_drawdown, drawdown)

    total_return = equity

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

    open_profit = sum(
        trade["profit_percent"] for trade in open_trades
    )

    return {
        "minimum_quality": min_quality,
        "total_trades": len(trades),
        "closed_trades": len(closed),
        "open_trades": len(open_trades),
        "rejected_entries": rejected_entries,
        "same_candle_stop_first_count": same_candle_stop_first_count,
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
        "max_drawdown_percent": round(max_drawdown, 2),
        "open_trade_profit_percent": round(open_profit, 4),
        "fee_rate_per_side": fee_rate,
        "slippage_rate_per_side": slippage_rate,
        "max_entry_deviation_percent": round(
            max_entry_deviation * 100, 3
        ),
        "trades": trades
    }
