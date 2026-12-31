import math
from datetime import datetime, timezone

from app.signal_engine import generate_signal


MIN_BACKTEST_QUALITY = 83
MIN_CANDLES = 220
START_INDEX = 200

MAX_ENTRY_DEVIATION = 0.002
DEFAULT_SLIPPAGE = 0.0002

TARGET_NAMES = {
    0: "target_1",
    1: "target_2",
    2: "target_3"
}


def parse_candle_timestamp(value):
    if isinstance(value, datetime):
        timestamp = value
    elif isinstance(value, (int, float)):
        if not math.isfinite(value):
            raise ValueError("Invalid timestamp")
        timestamp = datetime.fromtimestamp(
            value,
            tz=timezone.utc
        )
    elif isinstance(value, str):
        timestamp = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )
    else:
        raise ValueError("Unsupported timestamp format")

    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)

    return timestamp.astimezone(timezone.utc)


def valid_candle(candle):
    try:
        if not isinstance(candle, dict):
            return False

        values = [
            float(candle["open"]),
            float(candle["high"]),
            float(candle["low"]),
            float(candle["close"])
        ]

        if not all(
            math.isfinite(value) and value > 0
            for value in values
        ):
            return False

        open_price, high, low, close = values

        if high < max(open_price, close, low):
            return False

        if low > min(open_price, close, high):
            return False

        volume = float(candle.get("volume", 0) or 0)

        if not math.isfinite(volume) or volume < 0:
            return False

        return True

    except (KeyError, TypeError, ValueError, OverflowError):
        return False


def validate_candle_sequence(candles):
    previous_timestamp = None

    for index, candle in enumerate(candles):
        if not valid_candle(candle):
            return f"Invalid candle at index {index}"

        try:
            timestamp = parse_candle_timestamp(
                candle["timestamp"]
            )
        except (
            KeyError,
            TypeError,
            ValueError,
            OverflowError
        ):
            return f"Invalid timestamp at index {index}"

        if previous_timestamp is not None:
            if timestamp <= previous_timestamp:
                return (
                    "Candles must be in strictly ascending "
                    "timestamp order without duplicates"
                )

        previous_timestamp = timestamp

    return None


def safe_float(value):
    try:
        result = float(value)

        if math.isfinite(result):
            return result

    except (TypeError, ValueError, OverflowError):
        pass

    return None


def simulate_target(
    candles,
    symbol,
    target_index,
    min_quality,
    fee_rate,
    slippage_rate,
    max_entry_deviation,
    require_candle_confirmation=True
):
    trades = []
    rejected_entries = 0
    invalid_signals = 0
    same_candle_stop_first_count = 0

    i = START_INDEX

    while i < len(candles) - 1:
        history = candles[:i + 1]

        try:
            signal = generate_signal(
                symbol,
                history,
                require_candle_confirmation=require_candle_confirmation
            )

            if not isinstance(signal, dict):
                invalid_signals += 1
                i += 1
                continue

            direction = signal.get("direction")
            quality = safe_float(
                signal.get("quality_score", 0)
            )

            if quality is None:
                invalid_signals += 1
                i += 1
                continue

            if (
                direction not in ("BUY", "SELL")
                or quality < min_quality
            ):
                i += 1
                continue

            signal_entry = safe_float(
                signal.get("entry_price")
            )
            signal_stop = safe_float(
                signal.get("stop_loss")
            )

            take_profits = signal.get("take_profit")

            if (
                signal_entry is None
                or signal_stop is None
                or not isinstance(take_profits, (list, tuple))
                or len(take_profits) <= target_index
            ):
                invalid_signals += 1
                i += 1
                continue

            signal_target = safe_float(
                take_profits[target_index]
            )

            next_open = safe_float(
                candles[i + 1]["open"]
            )

        except Exception:
            invalid_signals += 1
            i += 1
            continue

        prices = [
            signal_entry,
            signal_stop,
            signal_target,
            next_open
        ]

        if any(price is None or price <= 0 for price in prices):
            invalid_signals += 1
            i += 1
            continue

        if direction == "BUY":
            risk_distance = signal_entry - signal_stop
            reward_distance = signal_target - signal_entry
        else:
            risk_distance = signal_stop - signal_entry
            reward_distance = signal_entry - signal_target

        if risk_distance <= 0 or reward_distance <= 0:
            invalid_signals += 1
            i += 1
            continue

        deviation = (
            abs(next_open - signal_entry) / signal_entry
        )

        if deviation > max_entry_deviation:
            rejected_entries += 1
            i += 1
            continue

        if direction == "BUY":
            entry = next_open * (1 + slippage_rate)
        else:
            entry = next_open * (1 - slippage_rate)

        if entry <= 0:
            invalid_signals += 1
            i += 1
            continue

        # Keep the original signal's stop and target distances.
        if direction == "BUY":
            stop = entry - risk_distance
            target = entry + reward_distance
        else:
            stop = entry + risk_distance
            target = entry - reward_distance

        if stop <= 0 or target <= 0:
            invalid_signals += 1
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
                    exit_price = open_price
                    exit_reason = "TAKE_PROFIT"
                    exit_index = j
                    break

                hit_stop = low <= stop
                hit_target = high >= target

            else:
                if open_price >= stop:
                    exit_price = open_price
                    exit_reason = "STOP_LOSS"
                    exit_index = j
                    break

                if open_price <= target:
                    exit_price = open_price
                    exit_reason = "TAKE_PROFIT"
                    exit_index = j
                    break

                hit_stop = high >= stop
                hit_target = low <= target

            # Conservative assumption when both levels are touched.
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
            if direction == "BUY":
                exit_price *= (1 - slippage_rate)
            else:
                exit_price *= (1 + slippage_rate)

        if direction == "BUY":
            gross_return = (exit_price - entry) / entry
        else:
            gross_return = (entry - exit_price) / entry

        if is_open:
            net_return = gross_return - fee_rate
            result = "OPEN"
        else:
            net_return = gross_return - (fee_rate * 2)
            result = "WIN" if net_return > 0 else "LOSS"

        effective_risk = abs(entry - stop) / entry
        effective_reward = abs(target - entry) / entry

        risk_reward = (
            effective_reward / effective_risk
            if effective_risk > 0 else 0
        )

        trades.append({
            "direction": direction,
            "entry": round(entry, 8),
            "stop_loss": round(stop, 8),
            "take_profit": round(target, 8),
            "exit": round(exit_price, 8),
            "quality_score": round(quality, 2),
            "risk_reward": round(risk_reward, 2),
            "entry_deviation_percent": round(
                deviation * 100, 4
            ),
            "exit_reason": exit_reason,
            "result": result,
            "gross_profit_percent": round(
                gross_return * 100, 4
            ),
            "profit_percent": round(
                net_return * 100, 4
            )
        })

        if is_open:
            break

        # Do not open another trade before this one closes.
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

    equity = 1.0
    peak_equity = 1.0
    max_drawdown = 0.0

    for trade in closed:
        equity *= 1 + trade["profit_percent"] / 100

        peak_equity = max(peak_equity, equity)

        drawdown = (
            (peak_equity - equity) / peak_equity
        ) * 100

        max_drawdown = max(
            max_drawdown,
            drawdown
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
        sum(
            trade["profit_percent"] for trade in wins
        ) / len(wins)
        if wins else 0
    )

    average_loss = (
        sum(
            trade["profit_percent"] for trade in losses
        ) / len(losses)
        if losses else 0
    )

    return {
        "target_number": target_index + 1,
        "candle_confirmation_required": (
            require_candle_confirmation
        ),
        "total_trades": len(trades),
        "closed_trades": len(closed),
        "open_trades": len(open_trades),
        "rejected_entries": rejected_entries,
        "invalid_signals": invalid_signals,
        "same_candle_stop_first_count": (
            same_candle_stop_first_count
        ),
        "winning_trades": len(wins),
        "losing_trades": len(losses),
        "win_rate": round(win_rate, 2),
        "total_return_percent": round(
            (equity - 1) * 100, 2
        ),
        "profit_factor": (
            round(profit_factor, 2)
            if profit_factor is not None else None
        ),
        "average_win_percent": round(
            average_win, 3
        ),
        "average_loss_percent": round(
            average_loss, 3
        ),
        "max_drawdown_percent": round(
            max_drawdown, 2
        ),
        "open_trade_profit_percent": round(
            sum(
                trade["profit_percent"]
                for trade in open_trades
            ),
            4
        ),
        "trades": trades
    }

def run_backtest(
    candles,
    min_quality=MIN_BACKTEST_QUALITY,
    fee_rate=0.0005,
    slippage_rate=DEFAULT_SLIPPAGE,
    max_entry_deviation=MAX_ENTRY_DEVIATION,
    symbol="BACKTEST",
    require_candle_confirmation=True,
    compare_candle_confirmation=False
):
    if not isinstance(symbol, str) or not symbol.strip():
        return {"error": "Invalid symbol"}

    if not isinstance(require_candle_confirmation, bool):
        return {"error": "require_candle_confirmation must be boolean"}

    if not isinstance(compare_candle_confirmation, bool):
        return {"error": "compare_candle_confirmation must be boolean"}

    symbol = symbol.strip().upper()

    if not isinstance(candles, list) or len(candles) < MIN_CANDLES:
        return {"error": "Need at least 220 candles"}

    parameters = [
        min_quality,
        fee_rate,
        slippage_rate,
        max_entry_deviation
    ]

    if not all(
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        for value in parameters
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

    validation_error = validate_candle_sequence(candles)

    if validation_error:
        return {"error": validation_error}

    def run_mode(confirmation):
        results = {}

        for target_index, target_name in TARGET_NAMES.items():
            results[target_name] = simulate_target(
                candles=candles,
                symbol=symbol,
                target_index=target_index,
                min_quality=min_quality,
                fee_rate=fee_rate,
                slippage_rate=slippage_rate,
                max_entry_deviation=max_entry_deviation,
                require_candle_confirmation=confirmation
            )

        return results

    common_info = {
        "symbol": symbol,
        "minimum_quality": min_quality,
        "fee_rate_per_side": fee_rate,
        "slippage_rate_per_side": slippage_rate,
        "max_entry_deviation_percent": round(
            max_entry_deviation * 100, 3
        ),
        "candles_used": len(candles),
        "first_candle_time": candles[0]["timestamp"],
        "last_candle_time": candles[-1]["timestamp"]
    }

    if compare_candle_confirmation:
        return {
            **common_info,
            "comparison": {
                "same_candles": True,
                "confirmation_enabled": run_mode(True),
                "confirmation_disabled": run_mode(False)
            }
        }

    return {
        **common_info,
        "candle_confirmation_required": require_candle_confirmation,
        "target_comparison": run_mode(
            require_candle_confirmation
        )
    }
