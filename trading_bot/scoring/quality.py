from __future__ import annotations


def _num(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


def swing_pullback_fill_lesson(plan) -> dict[str, float | list[str]]:
    groups = plan.score_groups
    side = str(plan.side).upper()
    trend = _num(groups.get("trend_alignment_score")) if "trend_alignment_score" in groups else None
    pullback = _num(groups.get("best_entry_pullback_pct")) if "best_entry_pullback_pct" in groups else None
    anchor = _num(groups.get("anchor_distance_pct")) if "anchor_distance_pct" in groups else None
    risk = _num(groups.get("risk_distance_score")) if "risk_distance_score" in groups else None
    stop_pct = _num(groups.get("stop_pct")) if "stop_pct" in groups else None
    execution = _num(groups.get("execution_readiness")) if "execution_readiness" in groups else None
    best = _num(groups.get("best_entry_score"), plan.final_entry_score)
    range_pos = _num(groups.get("range_position_pct")) if "range_position_pct" in groups else None

    bonus = 0.0
    penalty = 0.0
    hits: list[str] = []
    misses: list[str] = []

    if trend is not None and trend >= 95:
        bonus += 6
        hits.append("trend_aligned")
    if pullback is not None and 0.30 <= pullback <= 0.85:
        bonus += 5
        hits.append("sweet_pullback")
    if anchor is not None and anchor <= 0.14:
        bonus += 1
        hits.append("close_to_swing_anchor_secondary")
    if risk is not None and risk >= 92:
        bonus += 5
        hits.append("tight_structural_risk")
    if stop_pct is not None and 0.35 <= stop_pct <= 0.75:
        bonus += 4
        hits.append("tight_stop_band")
    if execution is not None and execution >= 85:
        bonus += 3
        hits.append("strong_execution")
    if best >= 86:
        bonus += 3
        hits.append("high_best_entry_score")

    if pullback is not None and pullback > 1.2:
        penalty += 5
        misses.append("pullback_too_far")
    if anchor is not None and anchor > 0.22:
        penalty += 4
        misses.append("far_from_swing_anchor")
    if stop_pct is not None and stop_pct > 1.0:
        penalty += 5
        misses.append("stop_too_wide")
    if execution is not None and execution < 60:
        penalty += 4
        misses.append("weak_execution")
    if range_pos is not None and side == "SHORT" and range_pos < 45:
        penalty += 5
        misses.append("short_not_premium_location")
    if range_pos is not None and side == "LONG" and range_pos > 55:
        penalty += 5
        misses.append("long_not_premium_location")

    net = max(-20.0, min(20.0, bonus - penalty))
    return {
        "lesson_swing_pullback_fill_bonus": round(bonus, 2),
        "lesson_swing_pullback_fill_penalty": round(penalty, 2),
        "lesson_swing_pullback_fill_net": round(net, 2),
        "lesson_swing_pullback_fill_hits": hits,
        "lesson_swing_pullback_fill_misses": misses,
    }


def zone_confluence_lesson(plan) -> dict[str, float | list[str]]:
    groups = plan.score_groups
    zone = groups.get("selected_trade_zone") if isinstance(groups.get("selected_trade_zone"), dict) else {}
    strength = _num(zone.get("strength"), 0.0)
    distance = _num(groups.get("zone_entry_distance_pct"), _num(zone.get("distance_pct"), 99.0))
    zone_score = _num(groups.get("zone_entry_score"), 0.0)

    bonus = 0.0
    penalty = 0.0
    hits: list[str] = []
    misses: list[str] = []

    if not zone and zone_score <= 0:
        return {
            "lesson_zone_confluence_bonus": 0.0,
            "lesson_zone_confluence_penalty": 0.0,
            "lesson_zone_confluence_net": 0.0,
            "lesson_zone_confluence_hits": [],
            "lesson_zone_confluence_misses": [],
        }

    if strength >= 4.5:
        bonus += 9
        hits.append("very_strong_trade_zone")
    elif strength >= 3.5:
        bonus += 6
        hits.append("strong_trade_zone")
    elif strength >= 2.5:
        bonus += 2
        hits.append("moderate_trade_zone")
    else:
        penalty += 5
        misses.append("weak_trade_zone")

    if distance <= 0.12:
        bonus += 7
        hits.append("entry_very_near_trade_zone")
    elif distance <= 0.35:
        bonus += 4
        hits.append("entry_near_trade_zone")
    else:
        penalty += 5
        misses.append("entry_far_from_trade_zone")

    if zone_score >= 80:
        bonus += 4
        hits.append("high_zone_entry_score")
    elif zone_score and zone_score < 55:
        penalty += 3
        misses.append("low_zone_entry_score")

    net = max(-15.0, min(18.0, bonus - penalty))
    return {
        "lesson_zone_confluence_bonus": round(bonus, 2),
        "lesson_zone_confluence_penalty": round(penalty, 2),
        "lesson_zone_confluence_net": round(net, 2),
        "lesson_zone_confluence_hits": hits,
        "lesson_zone_confluence_misses": misses,
    }

def stopout_cluster_penalty(plan) -> dict[str, float | list[str]]:
    groups = plan.score_groups
    side = str(plan.side).upper()
    stop_pct = _num(groups.get("stop_pct"))
    atr_15m = _num(groups.get("atr_15m_pct"))
    atr_1h = _num(groups.get("atr_1h_pct"))
    opposite = groups.get("nearest_opposite_zone") if isinstance(groups.get("nearest_opposite_zone"), dict) else {}
    opposite_distance = _num(opposite.get("distance_pct"), 99.0)
    opposite_strength = _num(opposite.get("strength"), 0.0)
    selected = groups.get("selected_trade_zone") if isinstance(groups.get("selected_trade_zone"), dict) else {}
    selected_strength = _num(selected.get("strength"), 0.0)
    portfolio_positions = _num(groups.get("portfolio_positions"))
    portfolio_open_orders = _num(groups.get("portfolio_open_orders"))
    active_symbols = str(groups.get("portfolio_active_symbols", ""))

    penalty = 0.0
    misses: list[str] = []

    if stop_pct and atr_15m and stop_pct < atr_15m * 1.25:
        penalty += 5
        misses.append("stop_thin_vs_15m_atr")
    if stop_pct and atr_1h and stop_pct < atr_1h * 0.85:
        penalty += 4
        misses.append("stop_thin_vs_1h_atr")
    if opposite_distance <= 0.25 and opposite_strength >= 4.0:
        penalty += 5
        misses.append("strong_opposite_zone_too_close")
    if selected_strength and selected_strength < 3.0:
        penalty += 4
        misses.append("weak_selected_trade_zone")
    if portfolio_positions >= 3 and portfolio_open_orders >= 12:
        penalty += 3
        misses.append("portfolio_crowded")
    if side == "SHORT" and portfolio_positions >= 3 and active_symbols.count("-USDT") >= 6:
        penalty += 3
        misses.append("many_concurrent_usdt_shorts_context")

    return {
        "stopout_cluster_penalty": round(min(18.0, penalty), 2),
        "stopout_cluster_misses": misses,
    }

def hard_entry_blockers(plan, config) -> list[str]:
    groups = plan.score_groups
    blockers: list[str] = []
    best = _num(groups.get("best_entry_score"), plan.final_entry_score)
    rr = _num(plan.rr_to_tp2)
    stop_pct = _num(groups.get("stop_pct"))
    anchor = _num(groups.get("anchor_distance_pct"), 99.0)
    if best < config.hard_entry_min_best_score:
        blockers.append("best_entry_score_too_low")
    if rr < config.hard_entry_min_rr:
        blockers.append("rr_too_low")
    if stop_pct < config.hard_entry_min_stop_pct:
        blockers.append("stop_too_tight")
    if stop_pct > config.hard_entry_max_stop_pct:
        blockers.append("stop_too_wide")
    if anchor > config.hard_entry_max_anchor_distance_pct:
        blockers.append("entry_far_from_anchor")
    return blockers

def hard_entry_passes(plan, config) -> bool:
    return not hard_entry_blockers(plan, config)

def hard_entry_penalty(plan, config=None) -> dict[str, float | list[str]]:
    if config is None:
        from trading_bot.config import BotConfig
        config = BotConfig()
    groups = plan.score_groups
    best = _num(groups.get("best_entry_score"), plan.final_entry_score)
    rr = _num(plan.rr_to_tp2)
    stop_pct = _num(groups.get("stop_pct"))
    anchor = _num(groups.get("anchor_distance_pct"), 99.0)
    penalty = 0.0
    misses: list[str] = []

    if best < config.hard_entry_min_best_score:
        penalty += min(18.0, (config.hard_entry_min_best_score - best) * 1.5)
        misses.append("best_entry_score_too_low")
    if rr < config.hard_entry_min_rr:
        penalty += min(18.0, (config.hard_entry_min_rr - rr) * 12.0)
        misses.append("rr_too_low")
    if stop_pct < config.hard_entry_min_stop_pct:
        penalty += min(14.0, (config.hard_entry_min_stop_pct - stop_pct) * 45.0)
        misses.append("stop_too_tight")
    if stop_pct > config.hard_entry_max_stop_pct:
        penalty += min(18.0, (stop_pct - config.hard_entry_max_stop_pct) * 18.0)
        misses.append("stop_too_wide")
    if anchor > config.hard_entry_max_anchor_distance_pct:
        penalty += min(20.0, (anchor - config.hard_entry_max_anchor_distance_pct) * 75.0)
        misses.append("entry_far_from_anchor")

    return {
        "hard_entry_penalty": round(min(45.0, penalty), 2),
        "hard_entry_misses": misses,
    }

def candidate_quality(plan, config=None) -> float:
    groups = plan.score_groups
    best = _num(groups.get("best_entry_score"), plan.final_entry_score)
    debate = _num(groups.get("debate_score"), plan.final_entry_score)
    risk = _num(groups.get("risk_distance_score"), plan.final_entry_score)
    anchor = _num(groups.get("anchor_distance_pct"), 99)
    anchor_score = max(0.0, min(100.0, 100.0 - anchor * 250.0))
    zone_score = _num(groups.get("zone_entry_score"), 0.0)
    price_location_score = zone_score if zone_score > 0 else anchor_score
    execution = _num(groups.get("execution_readiness"), plan.final_entry_score)
    score = 0.26 * debate + 0.30 * best + 0.18 * price_location_score + 0.14 * risk + 0.08 * execution + 0.04 * anchor_score
    lesson = swing_pullback_fill_lesson(plan)
    zone_lesson = zone_confluence_lesson(plan)
    stopout = stopout_cluster_penalty(plan)
    hard = hard_entry_penalty(plan, config)
    score += _num(lesson.get("lesson_swing_pullback_fill_net"))
    score += _num(zone_lesson.get("lesson_zone_confluence_net"))
    score -= _num(stopout.get("stopout_cluster_penalty"))
    score -= _num(hard.get("hard_entry_penalty"))
    return round(max(0.0, min(100.0, score)), 2)


def quality_score_groups(plan, config=None) -> dict:
    lesson = swing_pullback_fill_lesson(plan)
    zone_lesson = zone_confluence_lesson(plan)
    stopout = stopout_cluster_penalty(plan)
    hard = hard_entry_penalty(plan, config)
    return {
        **lesson,
        **zone_lesson,
        **stopout,
        **hard,
        "candidate_quality": candidate_quality(plan, config),
    }
