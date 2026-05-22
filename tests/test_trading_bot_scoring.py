from trading_bot.config import BotConfig
from trading_bot.scoring.engine import score_symbol


def _klines(n=120):
    rows = []
    price = 100.0
    for i in range(n):
        price += 0.05
        rows.append({"open": str(price - 0.1), "high": str(price + 0.2), "low": str(price - 0.2), "close": str(price), "volume": "1000"})
    return rows


def test_score_symbol_returns_entry_plan():
    plan = score_symbol(
        "BTC-USDT",
        {"lastPrice": "106", "bidPrice": "105.99", "askPrice": "106.01"},
        {"bids": [[105.9, 10]], "asks": [[106.1, 10]]},
        _klines(),
        BotConfig(),
    )
    assert plan.symbol == "BTC-USDT"
    assert plan.side in {"LONG", "SHORT"}
    assert plan.entry > 0
    assert len(plan.take_profits) == 3
    assert plan.final_entry_score >= 0


def test_score_symbol_uses_early_profit_tp_ladder_and_split():
    plan = score_symbol(
        "BTC-USDT",
        {"lastPrice": "106", "bidPrice": "105.99", "askPrice": "106.01"},
        {"bids": [[105.9, 10]], "asks": [[106.1, 10]]},
        _klines(),
        BotConfig(),
    )
    risk = abs(plan.entry - plan.stop_loss)
    assert plan.tp_split == [0.6, 0.25, 0.15]
    assert abs(abs(plan.take_profits[0] - plan.entry) - risk) < 1e-6
    assert abs(abs(plan.take_profits[1] - plan.entry) - 2 * risk) < 1e-6
    assert abs(abs(plan.take_profits[2] - plan.entry) - 4 * risk) < 1e-6



def test_swing_pullback_fill_lesson_rewards_today_profile():
    from trading_bot.scoring.models import EntryPlan
    from trading_bot.scoring.quality import candidate_quality, swing_pullback_fill_lesson

    plan = EntryPlan(
        symbol="DOGE-USDT",
        side="SHORT",
        mode="SAFE_TARGET_MODE",
        current_price=0.10459,
        entry=0.105372,
        stop_loss=0.10607225,
        take_profits=[0.10467175, 0.10397149, 0.10257099],
        tp_split=[0.6, 0.25, 0.15],
        final_entry_score=80.15,
        score_groups={
            "debate_score": 82,
            "best_entry_score": 89.11,
            "risk_distance_score": 92.69,
            "anchor_distance_pct": 0.131,
            "best_entry_pullback_pct": 0.7477,
            "execution_readiness": 93.12,
            "stop_pct": 0.6646,
            "range_position_pct": 45.88,
            "trend_alignment_score": 100,
        },
        fill_probability_pct=61.07,
        rr_to_tp2=2,
        risk_pct_equity=0.25,
    )

    lesson = swing_pullback_fill_lesson(plan)

    assert lesson["lesson_swing_pullback_fill_net"] >= 30 - 20
    assert "sweet_pullback" in lesson["lesson_swing_pullback_fill_hits"]
    assert "tight_stop_band" in lesson["lesson_swing_pullback_fill_hits"]
    assert candidate_quality(plan) > plan.final_entry_score


def test_swing_pullback_lesson_penalizes_far_anchor_short():
    from trading_bot.scoring.models import EntryPlan
    from trading_bot.scoring.quality import candidate_quality, swing_pullback_fill_lesson

    plan = EntryPlan(
        symbol="DOGE-USDT",
        side="SHORT",
        mode="SAFE_TARGET_MODE",
        current_price=0.10332,
        entry=0.106697,
        stop_loss=0.10763763,
        take_profits=[0.10481574, 0.10293449, 0.10105323],
        tp_split=[0.6, 0.25, 0.15],
        final_entry_score=69.93,
        score_groups={
            "debate_score": 70.2,
            "best_entry_score": 81.51,
            "risk_distance_score": 90.3,
            "anchor_distance_pct": 0.2877,
            "best_entry_pullback_pct": 3.2685,
            "execution_readiness": 93.03,
            "stop_pct": 0.8816,
            "range_position_pct": 13.28,
            "trend_alignment_score": 100,
        },
        fill_probability_pct=10,
        rr_to_tp2=2,
        risk_pct_equity=0.25,
    )

    lesson = swing_pullback_fill_lesson(plan)

    assert lesson["lesson_swing_pullback_fill_penalty"] >= 14
    assert "far_from_swing_anchor" in lesson["lesson_swing_pullback_fill_misses"]
    assert "short_not_premium_location" in lesson["lesson_swing_pullback_fill_misses"]
    assert candidate_quality(plan) < 70


def test_stopout_cluster_penalty_only_subtracts_quality_not_action():
    from trading_bot.scoring.models import EntryPlan
    from trading_bot.scoring.quality import candidate_quality, quality_score_groups, stopout_cluster_penalty

    plan = EntryPlan(
        symbol="AVAX-USDT",
        side="SHORT",
        mode="SAFE_TARGET_MODE",
        current_price=9.193,
        entry=9.2032,
        stop_loss=9.24403638,
        take_profits=[9.16236362, 9.12152723, 9.03985446],
        tp_split=[0.6, 0.25, 0.15],
        final_entry_score=82.8,
        score_groups={
            "debate_score": 82,
            "best_entry_score": 87.95,
            "risk_distance_score": 95.12,
            "anchor_distance_pct": 0.0196,
            "best_entry_pullback_pct": 0.111,
            "execution_readiness": 80.17,
            "stop_pct": 0.4437,
            "atr_15m_pct": 0.2773,
            "atr_1h_pct": 0.5446,
            "range_position_pct": 91.89,
            "trend_alignment_score": 100,
            "selected_trade_zone": {"strength": 4.68},
            "nearest_opposite_zone": {"distance_pct": 0.0544, "strength": 5.0},
            "portfolio_positions": 3,
            "portfolio_open_orders": 18,
            "portfolio_active_symbols": "AVAX-USDT,BCH-USDT,BNB-USDT,ETH-USDT,NEAR-USDT,SHIB-USDT,SOL-USDT,TRX-USDT,XRP-USDT",
        },
        fill_probability_pct=81.89,
        rr_to_tp2=2,
        risk_pct_equity=0.25,
    )

    penalty = stopout_cluster_penalty(plan)
    groups = quality_score_groups(plan)

    assert penalty["stopout_cluster_penalty"] > 0
    assert "strong_opposite_zone_too_close" in penalty["stopout_cluster_misses"]
    clean_plan = EntryPlan(
        **{
            **plan.__dict__,
            "score_groups": {
                **plan.score_groups,
                "nearest_opposite_zone": {"distance_pct": 1.2, "strength": 5.0},
                "portfolio_positions": 1,
                "portfolio_open_orders": 3,
                "portfolio_active_symbols": "AVAX-USDT",
            },
        }
    )

    assert groups["candidate_quality"] == candidate_quality(plan)
    assert plan.final_entry_score >= 0
    assert groups["candidate_quality"] < candidate_quality(clean_plan)


def test_zone_strength_and_proximity_outrank_raw_swing_proximity():
    from trading_bot.scoring.models import EntryPlan
    from trading_bot.scoring.quality import candidate_quality, quality_score_groups, zone_confluence_lesson

    base = dict(
        symbol="DOGE-USDT",
        side="SHORT",
        mode="SAFE_TARGET_MODE",
        current_price=0.10367,
        entry=0.1038145,
        stop_loss=0.10442323,
        take_profits=[0.10320577, 0.10259704, 0.10137958],
        tp_split=[0.6, 0.25, 0.15],
        final_entry_score=83.0,
        fill_probability_pct=81.46,
        rr_to_tp2=2,
        risk_pct_equity=0.25,
    )
    common_groups = {
        "debate_score": 82,
        "best_entry_score": 87.22,
        "risk_distance_score": 93.55,
        "anchor_distance_pct": 0.02,
        "best_entry_pullback_pct": 0.14,
        "execution_readiness": 81.06,
        "stop_pct": 0.5864,
        "range_position_pct": 91.1,
        "trend_alignment_score": 100,
    }
    strong_zone = EntryPlan(
        **base,
        score_groups={
            **common_groups,
            "selected_trade_zone": {"side": "resistance", "strength": 5.0},
            "zone_entry_distance_pct": 0.03,
            "zone_entry_score": 96.0,
        },
    )
    weak_zone = EntryPlan(
        **base,
        score_groups={
            **common_groups,
            "selected_trade_zone": {"side": "resistance", "strength": 2.2},
            "zone_entry_distance_pct": 0.65,
            "zone_entry_score": 38.0,
        },
    )

    strong = quality_score_groups(strong_zone)
    weak = quality_score_groups(weak_zone)

    assert "very_strong_trade_zone" in strong["lesson_zone_confluence_hits"]
    assert "weak_trade_zone" in weak["lesson_zone_confluence_misses"]
    assert candidate_quality(strong_zone) > candidate_quality(weak_zone) + 15
    assert zone_confluence_lesson(weak_zone)["lesson_zone_confluence_net"] < 0


def test_best_entry_candidate_prefers_strong_near_zone_over_raw_swing_anchor():
    from trading_bot.scoring.engine import _best_entry_candidate

    rows = []
    price = 100.0
    for i in range(80):
        price += 0.03
        rows.append({"open": price - 0.08, "high": price + 0.12, "low": price - 0.12, "close": price, "volume": 1000})

    current = rows[-1]["close"]
    strong_zone = {"low": current * 1.001, "high": current * 1.004, "mid": current * 1.0025, "strength": 5.0}
    weak_zone = {"low": current * 1.001, "high": current * 1.004, "mid": current * 1.0025, "strength": 2.0}

    strong_best, _ = _best_entry_candidate(current, "SHORT", 0.45, rows, 90, 90, 90, strong_zone)
    weak_best, _ = _best_entry_candidate(current, "SHORT", 0.45, rows, 90, 90, 90, weak_zone)

    assert strong_best["anchor_distance_pct"] <= 0.25
    assert weak_best["anchor_distance_pct"] <= 0.25
    assert strong_best["zone_entry_score"] > weak_best["zone_entry_score"]
    assert strong_best["entry_score"] > weak_best["entry_score"] + 8


def test_quality_groups_persist_today_zone_first_lesson_fields():
    from trading_bot.scoring.models import EntryPlan
    from trading_bot.scoring.quality import quality_score_groups

    plan = EntryPlan(
        symbol="BTC-USDT",
        side="SHORT",
        mode="SAFE_TARGET_MODE",
        current_price=77000,
        entry=77100,
        stop_loss=77400,
        take_profits=[76800, 76500, 75900],
        tp_split=[0.6, 0.25, 0.15],
        final_entry_score=80,
        score_groups={
            "debate_score": 80,
            "best_entry_score": 86,
            "risk_distance_score": 88,
            "anchor_distance_pct": 0.03,
            "best_entry_pullback_pct": 0.13,
            "execution_readiness": 82,
            "stop_pct": 0.39,
            "trend_alignment_score": 100,
            "selected_trade_zone": {"side": "resistance", "strength": 5.0},
            "zone_entry_distance_pct": 0.02,
            "zone_entry_score": 97.0,
        },
        fill_probability_pct=78,
        rr_to_tp2=2,
        risk_pct_equity=0.25,
    )

    groups = quality_score_groups(plan)

    assert groups["lesson_zone_confluence_net"] > 0
    assert "very_strong_trade_zone" in groups["lesson_zone_confluence_hits"]
    assert "entry_very_near_trade_zone" in groups["lesson_zone_confluence_hits"]
    assert groups["candidate_quality"] > plan.final_entry_score
