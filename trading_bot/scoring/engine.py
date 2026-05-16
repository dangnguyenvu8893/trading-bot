from __future__ import annotations

from statistics import median
from typing import Iterable

from trading_bot.config import BotConfig
from trading_bot.scoring.models import EntryPlan


def _num(value, default=0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


def _klines_to_rows(klines: list[dict]) -> list[dict[str, float]]:
    rows = []
    for k in klines:
        rows.append({
            "open": _num(k.get("open")),
            "high": _num(k.get("high")),
            "low": _num(k.get("low")),
            "close": _num(k.get("close")),
            "volume": _num(k.get("volume")),
        })
    return [r for r in rows if r["close"] > 0]


def atr_pct(rows: list[dict[str, float]], period: int = 14) -> float:
    if len(rows) < 2:
        return 0.0
    trs = []
    prev = rows[0]["close"]
    for row in rows[1:]:
        tr = max(row["high"] - row["low"], abs(row["high"] - prev), abs(row["low"] - prev))
        trs.append(tr)
        prev = row["close"]
    sample = trs[-period:] if len(trs) >= period else trs
    last = rows[-1]["close"]
    return (sum(sample) / len(sample) / last) * 100 if sample and last else 0.0


def ema(values: list[float], period: int) -> float:
    if not values:
        return 0.0
    alpha = 2 / (period + 1)
    result = values[0]
    for value in values[1:]:
        result = alpha * value + (1 - alpha) * result
    return result


def spread_pct(ticker: dict, fallback_price: float) -> float:
    bid = _num(ticker.get("bidPrice") or ticker.get("bid"))
    ask = _num(ticker.get("askPrice") or ticker.get("ask"))
    if bid > 0 and ask > 0 and ask >= bid:
        return (ask - bid) / ((ask + bid) / 2) * 100
    return 0.05 if fallback_price else 99.0


def depth_notional(depth: dict, side: str, levels: int = 5) -> float:
    book_side = "bids" if side == "LONG" else "asks"
    total = 0.0
    for level in (depth.get(book_side) or [])[:levels]:
        if isinstance(level, dict):
            price = _num(level.get("price") or level.get("p"))
            qty = _num(level.get("quantity") or level.get("qty") or level.get("q"))
        else:
            price = _num(level[0] if len(level) > 0 else 0)
            qty = _num(level[1] if len(level) > 1 else 0)
        total += price * qty
    return total


def score_symbol(symbol: str, ticker: dict, depth: dict, klines_15m: list[dict], config: BotConfig | None = None) -> EntryPlan:
    config = config or BotConfig()
    rows = _klines_to_rows(klines_15m)
    if len(rows) < 30:
        return EntryPlan(symbol, "NONE", "SAFE_TARGET_MODE", 0, 0, 0, [], [], 0, {}, 0, 0, 0, ["insufficient_klines"], "REJECT", "Not enough kline data")

    closes = [r["close"] for r in rows]
    current = _num(ticker.get("lastPrice") or ticker.get("price") or closes[-1], closes[-1])
    fast = ema(closes[-30:], 10)
    slow = ema(closes[-60:] if len(closes) >= 60 else closes, 30)
    side = "LONG" if fast >= slow else "SHORT"
    atr = atr_pct(rows, 14)
    spread = spread_pct(ticker, current)
    depth_value = depth_notional(depth, side)

    # Conservative limit near a shallow pullback from current price.
    pullback_pct = max(min(atr * 0.45, 0.8), 0.08)
    stop_pct = max(min(atr * 1.25, 1.8), 0.25)
    if side == "LONG":
        entry = current * (1 - pullback_pct / 100)
        stop = entry * (1 - stop_pct / 100)
        r = entry - stop
        tps = [entry + r, entry + 2 * r, entry + 3 * r]
    else:
        entry = current * (1 + pullback_pct / 100)
        stop = entry * (1 + stop_pct / 100)
        r = stop - entry
        tps = [entry - r, entry - 2 * r, entry - 3 * r]

    rr_to_tp2 = abs(tps[1] - entry) / abs(entry - stop) if entry != stop else 0

    volatility_score = max(0, min(100, 100 - abs(atr - 0.8) * 45))
    spread_score = max(0, min(100, 100 - spread * 900))
    depth_score = 100 if depth_value > 500_000 else 70 if depth_value > 100_000 else 40 if depth_value > 25_000 else 10
    trend_score = 70 + min(20, abs(fast - slow) / current * 1000) if current else 0
    fill_probability = max(20, min(95, 80 - pullback_pct * 35 + atr * 10))
    rr_score = min(100, rr_to_tp2 / 2 * 100)

    market_setup = 0.35 * trend_score + 0.25 * volatility_score + 0.20 * fill_probability + 0.20 * rr_score
    execution_readiness = 0.4 * spread_score + 0.4 * depth_score + 20
    risk_context = 0.7 * volatility_score + 30
    learning_confidence = 50
    tradingagents_score = 50
    final = 0.35 * market_setup + 0.25 * execution_readiness + 0.20 * risk_context + 0.10 * learning_confidence + 0.10 * tradingagents_score

    blockers = []
    if spread > 0.08:
        blockers.append("wide_spread")
    if atr <= 0.05:
        blockers.append("too_quiet")
    if atr >= 2.5:
        blockers.append("too_volatile")
    if rr_to_tp2 < 1.5:
        blockers.append("rr_too_low")

    action = "PLACE_LIMIT" if final >= config.min_entry_score and not blockers else "WATCH" if final >= 70 else "REJECT"
    return EntryPlan(
        symbol=symbol,
        side=side,
        mode="SAFE_TARGET_MODE",
        current_price=round(current, 8),
        entry=round(entry, 8),
        stop_loss=round(stop, 8),
        take_profits=[round(x, 8) for x in tps],
        tp_split=[0.4, 0.4, 0.2] if final >= 85 else [0.5, 0.3, 0.2],
        final_entry_score=round(final, 2),
        score_groups={
            "market_setup": round(market_setup, 2),
            "execution_readiness": round(execution_readiness, 2),
            "risk_context": round(risk_context, 2),
            "learning_confidence": learning_confidence,
            "tradingagents": tradingagents_score,
            "spread": round(spread, 4),
            "atr_15m_pct": round(atr, 4),
            "depth_notional": round(depth_value, 2),
        },
        fill_probability_pct=round(fill_probability, 2),
        rr_to_tp2=round(rr_to_tp2, 2),
        risk_pct_equity=round(config.base_risk_pct * 100, 4),
        blockers=blockers,
        action=action,
        reason=f"{side} bias from EMA10/EMA30; limit pullback {pullback_pct:.3f}%, stop {stop_pct:.3f}%.",
    )
