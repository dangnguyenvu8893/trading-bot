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


def _cluster_zones(levels: list[float], current: float, atr: float, max_zones: int = 5) -> list[dict[str, float | int | str]]:
    levels = sorted(x for x in levels if x > 0)
    if not levels or current <= 0:
        return []
    width_pct = max(atr * 0.45, 0.18)
    clusters: list[list[float]] = []
    for level in levels:
        if not clusters or abs(level - median(clusters[-1])) / current * 100 > width_pct:
            clusters.append([level])
        else:
            clusters[-1].append(level)
    zones = []
    for cluster in clusters:
        low = min(cluster)
        high = max(cluster)
        mid = median(cluster)
        distance = abs(mid - current) / current * 100
        touches = len(cluster)
        strength = max(1.0, min(5.0, 1.5 + touches * 0.65 + max(0.0, 2.0 - distance) * 0.35))
        zones.append({
            "low": round(low, 8),
            "high": round(high, 8),
            "mid": round(mid, 8),
            "touches": touches,
            "strength": round(strength, 2),
            "distance_pct": round(distance, 4),
            "side": "resistance" if mid >= current else "support",
        })
    zones.sort(key=lambda z: (-float(z["strength"]), float(z["distance_pct"])))
    return zones[:max_zones]

def _pivot_levels(rows: list[dict[str, float]], left_right: int = 2) -> tuple[list[float], list[float]]:
    supports: list[float] = []
    resistances: list[float] = []
    if len(rows) < left_right * 2 + 1:
        return supports, resistances
    for idx in range(left_right, len(rows) - left_right):
        window = rows[idx - left_right : idx + left_right + 1]
        low = rows[idx]["low"]
        high = rows[idx]["high"]
        if low <= min(row["low"] for row in window):
            supports.append(low)
        if high >= max(row["high"] for row in window):
            resistances.append(high)
    return supports, resistances

def _zone_context(current: float, side: str, rows_1h: list[dict[str, float]], rows_4h: list[dict[str, float]], atr_1h: float, atr_4h: float) -> dict:
    supports_1h, resistances_1h = _pivot_levels(rows_1h[-96:])
    supports_4h, resistances_4h = _pivot_levels(rows_4h[-90:])
    support_zones = [z for z in _cluster_zones(supports_1h + supports_4h, current, max(atr_1h, atr_4h)) if z.get("side") == "support"]
    resistance_zones = [z for z in _cluster_zones(resistances_1h + resistances_4h, current, max(atr_1h, atr_4h)) if z.get("side") == "resistance"]
    trade_zones = resistance_zones if side == "SHORT" else support_zones
    selected = None
    if trade_zones:
        selected = sorted(trade_zones, key=lambda z: (float(z["distance_pct"]), -float(z["strength"])))[0]
    opposite = support_zones if side == "SHORT" else resistance_zones
    return {
        "support_zones": support_zones[:3],
        "resistance_zones": resistance_zones[:3],
        "selected_trade_zone": selected or {},
        "nearest_opposite_zone": (sorted(opposite, key=lambda z: float(z["distance_pct"]))[0] if opposite else {}),
    }

def orderbook_imbalance(depth: dict, current: float, band_pct: float = 1.0) -> dict[str, float]:
    bid_notional = 0.0
    ask_notional = 0.0
    max_bid_wall = 0.0
    max_ask_wall = 0.0
    max_bid_wall_distance = 99.0
    max_ask_wall_distance = 99.0
    for level in depth.get("bids") or []:
        if isinstance(level, dict):
            price = _num(level.get("price") or level.get("p"))
            qty = _num(level.get("quantity") or level.get("qty") or level.get("q"))
        else:
            price = _num(level[0] if len(level) > 0 else 0)
            qty = _num(level[1] if len(level) > 1 else 0)
        if current and price > 0 and abs(price - current) / current * 100 <= band_pct:
            notional = price * qty
            bid_notional += notional
            if notional > max_bid_wall:
                max_bid_wall = notional
                max_bid_wall_distance = abs(price - current) / current * 100
    for level in depth.get("asks") or []:
        if isinstance(level, dict):
            price = _num(level.get("price") or level.get("p"))
            qty = _num(level.get("quantity") or level.get("qty") or level.get("q"))
        else:
            price = _num(level[0] if len(level) > 0 else 0)
            qty = _num(level[1] if len(level) > 1 else 0)
        if current and price > 0 and abs(price - current) / current * 100 <= band_pct:
            notional = price * qty
            ask_notional += notional
            if notional > max_ask_wall:
                max_ask_wall = notional
                max_ask_wall_distance = abs(price - current) / current * 100
    total = bid_notional + ask_notional
    return {
        "bid_notional_1pct": round(bid_notional, 2),
        "ask_notional_1pct": round(ask_notional, 2),
        "imbalance_pct": round((bid_notional - ask_notional) / total * 100, 2) if total else 0.0,
        "max_bid_wall": round(max_bid_wall, 2),
        "max_ask_wall": round(max_ask_wall, 2),
        "max_bid_wall_distance_pct": round(max_bid_wall_distance, 4),
        "max_ask_wall_distance_pct": round(max_ask_wall_distance, 4),
    }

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
    trend_side = "LONG" if fast >= slow else "SHORT"
    trend_strength = abs(fast - slow) / current * 100 if current else 0.0
    trend_long = 100.0 if trend_side == "LONG" else 15.0
    trend_short = 100.0 if trend_side == "SHORT" else 15.0
    long_total = 0.35 * location["side_location_long"] + 0.65 * trend_long
    short_total = 0.35 * location["side_location_short"] + 0.65 * trend_short
    side = trend_side
    location.update({
        "trend_side": trend_side,
        "trend_strength_pct": trend_strength,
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

def _zone_entry_quality(entry: float, zone: dict | None) -> dict[str, float]:
    if not zone or entry <= 0:
        return {"zone_entry_distance_pct": 99.0, "zone_entry_score": 0.0}
    low = _num(zone.get("low"))
    high = _num(zone.get("high"))
    mid = _num(zone.get("mid"))
    strength = _num(zone.get("strength"))
    if low <= 0 and high <= 0 and mid > 0:
        low = high = mid
    if low <= 0 or high <= 0 or strength <= 0:
        return {"zone_entry_distance_pct": 99.0, "zone_entry_score": 0.0}
    if low <= entry <= high:
        distance = 0.0
    else:
        distance = min(abs(entry - low), abs(entry - high)) / entry * 100
    strength_score = max(0.0, min(100.0, strength / 5.0 * 100.0))
    proximity_score = max(0.0, min(100.0, 100.0 - distance * 140.0))
    return {
        "zone_entry_distance_pct": round(distance, 4),
        "zone_entry_score": round(0.65 * strength_score + 0.35 * proximity_score, 2),
    }

def _entry_candidate(
    current: float,
    side: str,
    atr: float,
    pullback_pct: float,
    rows: list[dict[str, float]],
    spread_score: float,
    depth_score: float,
    volatility_score: float,
    selected_zone: dict | None = None,
) -> dict:
    swing_low, swing_high = _swing_levels(rows)
    if side == "LONG":
        entry = current * (1 - pullback_pct / 100)
        stop, stop_pct, stop_basis = _stop_from_swing(entry, side, rows, atr)
        r = entry - stop
        tps = [entry + 1 * r, entry + 2 * r, entry + 4 * r]
        anchor = swing_low or entry
        anchor_distance_pct = abs(entry - anchor) / entry * 100 if entry else 99
    else:
        entry = current * (1 + pullback_pct / 100)
        stop, stop_pct, stop_basis = _stop_from_swing(entry, side, rows, atr)
        r = stop - entry
        tps = [entry - 1 * r, entry - 2 * r, entry - 4 * r]
        anchor = swing_high or entry
        anchor_distance_pct = abs(entry - anchor) / entry * 100 if entry else 99

    rr_to_tp2 = abs(tps[1] - entry) / abs(entry - stop) if entry != stop else 0
    fill_probability = max(10, min(92, 84 - pullback_pct * 34 + atr * 6))
    ideal_anchor_distance = max(min(atr * 0.45, 0.55), 0.08)
    anchor_quality = max(0, min(100, 100 - abs(anchor_distance_pct - ideal_anchor_distance) * 85))
    zone_quality = _zone_entry_quality(entry, selected_zone)
    price_quality = 0.78 * zone_quality["zone_entry_score"] + 0.22 * anchor_quality
    rr_score = min(100, rr_to_tp2 / 2 * 100)
    orderbook_score = 0.65 * depth_score + 0.35 * spread_score
    risk_distance_score = max(0, min(100, 100 - abs(stop_pct - max(atr * 2.4, 0.65)) * 22))
    if stop_pct < 0.35:
        risk_distance_score *= 0.45
    if stop_pct > 2.8:
        risk_distance_score *= 0.55
    entry_score = (
        0.44 * price_quality
        + 0.20 * rr_score
        + 0.16 * risk_distance_score
        + 0.10 * orderbook_score
        + 0.10 * volatility_score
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
        **zone_quality,
    }

def _best_entry_candidate(current: float, side: str, atr: float, rows: list[dict[str, float]], spread_score: float, depth_score: float, volatility_score: float, selected_zone: dict | None = None) -> tuple[dict, list[dict]]:
    swing_low, swing_high = _swing_levels(rows)
    if side == "LONG" and swing_low and swing_low < current:
        base_pullback = (current - swing_low) / current * 100
    elif side == "SHORT" and swing_high and swing_high > current:
        base_pullback = (swing_high - current) / current * 100
    else:
        base_pullback = max(min(atr * 0.95, 1.4), 0.18)
    base_pullback = max(min(base_pullback, 5.0), 0.12)
    max_pullback = max(2.2, min(base_pullback * 1.15, 5.0))
    multipliers = [0.85, 0.95, 1.0, 1.03, 1.06, 1.1, 1.15]
    candidates = []
    for multiplier in multipliers:
        pullback_pct = max(min(base_pullback * multiplier, max_pullback), 0.08)
        candidates.append(_entry_candidate(current, side, atr, pullback_pct, rows, spread_score, depth_score, volatility_score, selected_zone))
    candidates.sort(key=lambda item: item["entry_score"], reverse=True)
    return candidates[0], candidates


def score_symbol(symbol: str, ticker: dict, depth: dict, klines_15m: list[dict], config: BotConfig | None = None, klines_1h: list[dict] | None = None, klines_4h: list[dict] | None = None, market_meta: dict | None = None) -> EntryPlan:
    config = config or BotConfig()
    rows_15m = _klines_to_rows(klines_15m)
    rows_1h = _klines_to_rows(klines_1h or [])
    rows_4h = _klines_to_rows(klines_4h or [])
    trend_rows = rows_1h if len(rows_1h) >= 30 else rows_15m
    entry_rows = rows_15m or trend_rows
    if len(trend_rows) < 30 or len(entry_rows) < 30:
        return EntryPlan(symbol, "NONE", "SAFE_TARGET_MODE", 0, 0, 0, [], [], 0, {}, 0, 0, 0, ["insufficient_klines"], "Not enough kline data")

    closes = [r["close"] for r in trend_rows]
    current = _num(ticker.get("lastPrice") or ticker.get("price") or closes[-1], closes[-1])
    fast = ema(closes[-30:], 10)
    slow = ema(closes[-60:] if len(closes) >= 60 else closes, 30)
    side, location = _choose_side(current, fast, slow, entry_rows)
    atr_trend = atr_pct(trend_rows, 14)
    atr_entry = atr_pct(entry_rows, 14)
    atr_4h = atr_pct(rows_4h, 14) if rows_4h else 0.0
    spread = spread_pct(ticker, current)
    depth_value = depth_notional(depth, side)
    book_context = orderbook_imbalance(depth, current)
    zone_context = _zone_context(current, side, rows_1h or rows_15m, rows_4h, atr_trend, atr_4h) if rows_4h else {"support_zones": [], "resistance_zones": [], "selected_trade_zone": {}, "nearest_opposite_zone": {}}
    meta = market_meta or {}

    volatility_score = max(0, min(100, 100 - abs(atr_entry - 0.8) * 45))
    spread_score = max(0, min(100, 100 - spread * 900))
    depth_score = 100 if depth_value > 500_000 else 70 if depth_value > 100_000 else 40 if depth_value > 25_000 else 10
    trend_score = 70 + min(20, abs(fast - slow) / current * 1000) if current else 0
    location_score = location["side_location_long"] if side == "LONG" else location["side_location_short"]
    trend_alignment_score = location["trend_long_score"] if side == "LONG" else location["trend_short_score"]
    selected_zone = zone_context.get("selected_trade_zone") or {}
    best, candidates = _best_entry_candidate(current, side, atr_entry, entry_rows, spread_score, depth_score, volatility_score, selected_zone)
    entry = best["entry"]
    stop = best["stop_loss"]
    tps = best["take_profits"]
    pullback_pct = best["pullback_pct"]
    stop_pct = best["stop_pct"]
    rr_to_tp2 = best["rr_to_tp2"]
    fill_probability = best["fill_probability_pct"]
    rr_score = min(100, rr_to_tp2 / 2 * 100)

    market_setup = 0.36 * trend_alignment_score + 0.24 * location_score + 0.18 * best["entry_score"] + 0.12 * rr_score + 0.10 * volatility_score
    execution_readiness = 0.4 * spread_score + 0.4 * depth_score + 20
    risk_context = 0.7 * volatility_score + 30
    learning_confidence = 50
    tradingagents_score = 50
    final = 0.35 * market_setup + 0.25 * execution_readiness + 0.20 * risk_context + 0.10 * learning_confidence + 0.10 * tradingagents_score

    # Deterministic scanner ranks candidates only. TradingAgents owns trade blocking.
    blockers = []

    return EntryPlan(
        symbol=symbol,
        side=side,
        mode="SAFE_TARGET_MODE",
        current_price=round(current, 8),
        entry=round(entry, 8),
        stop_loss=round(stop, 8),
        take_profits=[round(x, 8) for x in tps],
        tp_split=[0.6, 0.25, 0.15],
        final_entry_score=round(final, 2),
        score_groups={
            "market_setup": round(market_setup, 2),
            "execution_readiness": round(execution_readiness, 2),
            "risk_context": round(risk_context, 2),
            "learning_confidence": learning_confidence,
            "tradingagents": tradingagents_score,
            "spread": round(spread, 4),
            "atr_15m_pct": round(atr_entry, 4),
            "atr_1h_pct": round(atr_trend, 4),
            "atr_4h_pct": round(atr_4h, 4),
            "swing_timeframe": "15m",
            "trend_timeframe": "1h" if len(rows_1h) >= 30 else "15m_fallback",
            "depth_notional": round(depth_value, 2),
            "best_entry_score": round(best["entry_score"], 2),
            "best_entry_pullback_pct": round(pullback_pct, 4),
            "stop_pct": round(stop_pct, 4),
            "stop_basis": best["stop_basis"],
            "swing_anchor": round(best["swing_anchor"], 8),
            "anchor_distance_pct": round(best["anchor_distance_pct"], 4),
            "zone_entry_distance_pct": round(best.get("zone_entry_distance_pct", 99.0), 4),
            "zone_entry_score": round(best.get("zone_entry_score", 0.0), 2),
            "risk_distance_score": round(best["risk_distance_score"], 2),
            "range_position_pct": round(location["range_position_pct"], 2),
            "near_low_score": round(location["near_low_score"], 2),
            "near_high_score": round(location["near_high_score"], 2),
            "side_score_long": round(location["side_score_long"], 2),
            "side_score_short": round(location["side_score_short"], 2),
            "location_score": round(location_score, 2),
            "trend_side": location["trend_side"],
            "trend_alignment_score": round(trend_alignment_score, 2),
            "trend_strength_pct": round(location["trend_strength_pct"], 4),
            **book_context,
            "funding_rate": _num(meta.get("funding_rate")),
            "open_interest": _num(meta.get("open_interest")),
            "long_short_ratio": _num(meta.get("long_short_ratio")),
            "support_zones": zone_context["support_zones"],
            "resistance_zones": zone_context["resistance_zones"],
            "selected_trade_zone": zone_context["selected_trade_zone"],
            "nearest_opposite_zone": zone_context["nearest_opposite_zone"],
        },
        fill_probability_pct=round(fill_probability, 2),
        rr_to_tp2=round(rr_to_tp2, 2),
        risk_pct_equity=round(config.base_risk_pct * 100, 4),
        blockers=blockers,
        reason=f"{side} with 1h EMA10/EMA30 trend filter ({location['trend_side']}); entry quality prioritizes selected support/resistance zone strength and proximity before 15m swing anchor. Range position {location['range_position_pct']:.1f}%. Zone entry score {best.get('zone_entry_score', 0):.1f}, zone distance {best.get('zone_entry_distance_pct', 99):.3f}%, swing anchor distance {best['anchor_distance_pct']:.3f}%, stop {stop_pct:.3f}% beyond 15m swing, TP ladder 1R/2R/4R.",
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
                "zone_entry_distance_pct": round(item.get("zone_entry_distance_pct", 99.0), 4),
                "zone_entry_score": round(item.get("zone_entry_score", 0.0), 2),
                "risk_distance_score": round(item["risk_distance_score"], 2),
            }
            for item in candidates[:5]
        ],
    )
