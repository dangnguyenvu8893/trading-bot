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

def _swing_levels(rows: list[dict[str, float]], lookback: int = 48) -> tuple[float, float]:
    sample = rows[-lookback:] if len(rows) >= lookback else rows
    if not sample:
        return 0.0, 0.0
    return min(row["low"] for row in sample), max(row["high"] for row in sample)

def _range_location(current: float, rows: list[dict[str, float]]) -> dict[str, float]:
    swing_low, swing_high = _swing_levels(rows)
    width = swing_high - swing_low
    if current <= 0 or width <= 0:
        return {"range_position_pct": 50.0, "near_low_score": 0.0, "near_high_score": 0.0, "side_location_long": 50.0, "side_location_short": 50.0}
    position = max(0.0, min(100.0, (current - swing_low) / width * 100.0))
    near_low = max(0.0, 100.0 - position)
    near_high = max(0.0, position)
    long_score = near_low
    short_score = near_high
    return {
        "range_position_pct": position,
        "near_low_score": near_low,
        "near_high_score": near_high,
        "side_location_long": long_score,
        "side_location_short": short_score,
    }

def _choose_side(current: float, fast: float, slow: float, rows: list[dict[str, float]]) -> tuple[str, dict[str, float]]:
    location = _range_location(current, rows)
    trend_long = 100.0 if fast >= slow else 35.0
    trend_short = 100.0 if fast < slow else 35.0
    long_total = 0.72 * location["side_location_long"] + 0.28 * trend_long
    short_total = 0.72 * location["side_location_short"] + 0.28 * trend_short
    side = "LONG" if long_total >= short_total else "SHORT"
    location.update({
        "trend_long_score": trend_long,
        "trend_short_score": trend_short,
        "side_score_long": long_total,
        "side_score_short": short_total,
    })
    return side, location

def _stop_from_swing(entry: float, side: str, rows: list[dict[str, float]], atr: float) -> tuple[float, float, str]:
    swing_low, swing_high = _swing_levels(rows)
    buffer_pct = max(min(atr * 0.35, 0.45), 0.06)
    if side == "LONG":
        swing_stop = swing_low * (1 - buffer_pct / 100) if swing_low else entry * (1 - max(atr, 0.25) / 100)
        fallback_stop = entry * (1 - max(min(atr * 1.6, 2.2), 0.35) / 100)
        stop = min(swing_stop, fallback_stop) if swing_stop < entry else fallback_stop
        stop_pct = (entry - stop) / entry * 100
        return stop, stop_pct, "swing_low"
    swing_stop = swing_high * (1 + buffer_pct / 100) if swing_high else entry * (1 + max(atr, 0.25) / 100)
    fallback_stop = entry * (1 + max(min(atr * 1.6, 2.2), 0.35) / 100)
    stop = max(swing_stop, fallback_stop) if swing_stop > entry else fallback_stop
    stop_pct = (stop - entry) / entry * 100
    return stop, stop_pct, "swing_high"

def _entry_candidate(
    current: float,
    side: str,
    atr: float,
    pullback_pct: float,
    rows: list[dict[str, float]],
    spread_score: float,
    depth_score: float,
    volatility_score: float,
) -> dict:
    swing_low, swing_high = _swing_levels(rows)
    if side == "LONG":
        entry = current * (1 - pullback_pct / 100)
        stop, stop_pct, stop_basis = _stop_from_swing(entry, side, rows, atr)
        r = entry - stop
        tps = [entry + r, entry + 2 * r, entry + 3 * r]
        anchor = swing_low or entry
        anchor_distance_pct = abs(entry - anchor) / entry * 100 if entry else 99
    else:
        entry = current * (1 + pullback_pct / 100)
        stop, stop_pct, stop_basis = _stop_from_swing(entry, side, rows, atr)
        r = stop - entry
        tps = [entry - r, entry - 2 * r, entry - 3 * r]
        anchor = swing_high or entry
        anchor_distance_pct = abs(entry - anchor) / entry * 100 if entry else 99

    rr_to_tp2 = abs(tps[1] - entry) / abs(entry - stop) if entry != stop else 0
    fill_probability = max(10, min(92, 84 - pullback_pct * 34 + atr * 6))
    ideal_anchor_distance = max(min(atr * 0.45, 0.55), 0.08)
    price_quality = max(0, min(100, 100 - abs(anchor_distance_pct - ideal_anchor_distance) * 85))
    rr_score = min(100, rr_to_tp2 / 2 * 100)
    orderbook_score = 0.65 * depth_score + 0.35 * spread_score
    risk_distance_score = max(0, min(100, 100 - abs(stop_pct - max(atr * 1.8, 0.45)) * 28))
    if stop_pct < 0.25:
        risk_distance_score *= 0.45
    if stop_pct > 2.8:
        risk_distance_score *= 0.55
    entry_score = (
        0.30 * price_quality
        + 0.16 * fill_probability
        + 0.18 * rr_score
        + 0.15 * orderbook_score
        + 0.13 * risk_distance_score
        + 0.08 * volatility_score
    )
    return {
        "entry": entry,
        "stop_loss": stop,
        "take_profits": tps,
        "pullback_pct": pullback_pct,
        "stop_pct": stop_pct,
        "rr_to_tp2": rr_to_tp2,
        "fill_probability_pct": fill_probability,
        "entry_score": entry_score,
        "price_quality": price_quality,
        "risk_distance_score": risk_distance_score,
        "stop_basis": stop_basis,
        "swing_anchor": anchor,
        "anchor_distance_pct": anchor_distance_pct,
    }

def _best_entry_candidate(current: float, side: str, atr: float, rows: list[dict[str, float]], spread_score: float, depth_score: float, volatility_score: float) -> tuple[dict, list[dict]]:
    swing_low, swing_high = _swing_levels(rows)
    if side == "LONG" and swing_low and swing_low < current:
        base_pullback = (current - swing_low) / current * 100
    elif side == "SHORT" and swing_high and swing_high > current:
        base_pullback = (swing_high - current) / current * 100
    else:
        base_pullback = max(min(atr * 0.95, 1.4), 0.18)
    base_pullback = max(min(base_pullback, 2.4), 0.12)
    multipliers = [0.85, 0.95, 1.0, 1.05, 1.15, 1.3, 1.55]
    candidates = []
    for multiplier in multipliers:
        pullback_pct = max(min(base_pullback * multiplier, 2.2), 0.08)
        candidates.append(_entry_candidate(current, side, atr, pullback_pct, rows, spread_score, depth_score, volatility_score))
    candidates.sort(key=lambda item: item["entry_score"], reverse=True)
    return candidates[0], candidates


def score_symbol(symbol: str, ticker: dict, depth: dict, klines_15m: list[dict], config: BotConfig | None = None) -> EntryPlan:
    config = config or BotConfig()
    rows = _klines_to_rows(klines_15m)
    if len(rows) < 30:
        return EntryPlan(symbol, "NONE", "SAFE_TARGET_MODE", 0, 0, 0, [], [], 0, {}, 0, 0, 0, ["insufficient_klines"], "REJECT", "Not enough kline data")

    closes = [r["close"] for r in rows]
    current = _num(ticker.get("lastPrice") or ticker.get("price") or closes[-1], closes[-1])
    fast = ema(closes[-30:], 10)
    slow = ema(closes[-60:] if len(closes) >= 60 else closes, 30)
    side, location = _choose_side(current, fast, slow, rows)
    atr = atr_pct(rows, 14)
    spread = spread_pct(ticker, current)
    depth_value = depth_notional(depth, side)

    volatility_score = max(0, min(100, 100 - abs(atr - 0.8) * 45))
    spread_score = max(0, min(100, 100 - spread * 900))
    depth_score = 100 if depth_value > 500_000 else 70 if depth_value > 100_000 else 40 if depth_value > 25_000 else 10
    trend_score = 70 + min(20, abs(fast - slow) / current * 1000) if current else 0
    location_score = location["side_location_long"] if side == "LONG" else location["side_location_short"]
    best, candidates = _best_entry_candidate(current, side, atr, rows, spread_score, depth_score, volatility_score)
    entry = best["entry"]
    stop = best["stop_loss"]
    tps = best["take_profits"]
    pullback_pct = best["pullback_pct"]
    stop_pct = best["stop_pct"]
    rr_to_tp2 = best["rr_to_tp2"]
    fill_probability = best["fill_probability_pct"]
    rr_score = min(100, rr_to_tp2 / 2 * 100)

    market_setup = 0.18 * trend_score + 0.28 * location_score + 0.16 * volatility_score + 0.16 * fill_probability + 0.12 * rr_score + 0.10 * best["entry_score"]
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
    if stop_pct < 0.20:
        blockers.append("stop_too_tight")
    if stop_pct > 3.2:
        blockers.append("stop_too_wide")

    swing_trap_ready = (
        best["entry_score"] >= config.min_best_entry_score
        and best["anchor_distance_pct"] <= 0.20
        and fill_probability >= 55
        and not blockers
    )
    action = "PLACE_LIMIT" if (final >= config.min_entry_score and not blockers) or swing_trap_ready else "WATCH" if final >= 70 else "REJECT"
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
            "best_entry_score": round(best["entry_score"], 2),
            "best_entry_pullback_pct": round(pullback_pct, 4),
            "stop_pct": round(stop_pct, 4),
            "stop_basis": best["stop_basis"],
            "swing_anchor": round(best["swing_anchor"], 8),
            "anchor_distance_pct": round(best["anchor_distance_pct"], 4),
            "risk_distance_score": round(best["risk_distance_score"], 2),
            "range_position_pct": round(location["range_position_pct"], 2),
            "near_low_score": round(location["near_low_score"], 2),
            "near_high_score": round(location["near_high_score"], 2),
            "side_score_long": round(location["side_score_long"], 2),
            "side_score_short": round(location["side_score_short"], 2),
            "location_score": round(location_score, 2),
        },
        fill_probability_pct=round(fill_probability, 2),
        rr_to_tp2=round(rr_to_tp2, 2),
        risk_pct_equity=round(config.base_risk_pct * 100, 4),
        blockers=blockers,
        action=action,
        reason=f"{side} bias from range location + EMA10/EMA30; range position {location['range_position_pct']:.1f}% (near low favors LONG, near high favors SHORT); entry near {best['stop_basis']} anchor distance {best['anchor_distance_pct']:.3f}%, stop {stop_pct:.3f}% beyond swing. Swing trap ready={swing_trap_ready}.",
        entry_candidates=[
            {
                "entry": round(item["entry"], 8),
                "score": round(item["entry_score"], 2),
                "pullback_pct": round(item["pullback_pct"], 4),
                "fill_probability_pct": round(item["fill_probability_pct"], 2),
                "rr_to_tp2": round(item["rr_to_tp2"], 2),
                "stop_loss": round(item["stop_loss"], 8),
                "stop_pct": round(item["stop_pct"], 4),
                "swing_anchor": round(item["swing_anchor"], 8),
                "anchor_distance_pct": round(item["anchor_distance_pct"], 4),
                "risk_distance_score": round(item["risk_distance_score"], 2),
            }
            for item in candidates[:5]
        ],
    )
