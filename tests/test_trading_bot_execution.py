from trading_bot.config import BotConfig
from trading_bot.execution.manager import ExecutionManager
from trading_bot.execution.rebalance import LimitRebalancer
from trading_bot.scoring.models import EntryPlan


def test_execution_manager_dry_run_does_not_require_enabled_execution(tmp_path):
    cfg = BotConfig(journal_dir=tmp_path / "journal", state_dir=tmp_path / "state")
    plan = EntryPlan(
        symbol="BTC-USDT",
        side="LONG",
        mode="SAFE_TARGET_MODE",
        current_price=100,
        entry=99,
        stop_loss=98,
        take_profits=[100, 101, 102],
        tp_split=[0.4, 0.4, 0.2],
        final_entry_score=90,
        score_groups={},
        fill_probability_pct=80,
        rr_to_tp2=2,
        risk_pct_equity=0.25,
    )
    event = ExecutionManager(cfg).place_limit_from_plan(plan, dry_run=True)
    assert event["decision"] == "DRY_RUN"
    assert event["symbol"] == "BTC-USDT"

from trading_bot.monitor import OrderMonitor

def test_monitor_closed_position_reports_tp_from_positive_pnl():
    monitor = object.__new__(OrderMonitor)
    reason = monitor._infer_exit_reason(
        None,
        {"unrealizedProfit": "234.9481"},
        {"orders": {}},
        {},
        "XRP-USDT",
        "SHORT",
    )

    assert reason == "TAKE_PROFIT"


def test_monitor_closed_position_message_includes_pnl_and_prices():
    monitor = object.__new__(OrderMonitor)
    message = monitor._message_vi(
        {
            "type": "POSITION_CLOSED",
            "symbol": "XRP-USDT",
            "side": "SHORT",
            "qty": 80305.0,
            "reason": "TAKE_PROFIT",
            "unrealizedProfit": "234.9481",
            "entry": "1.4198",
            "markPrice": "1.4169",
        }
    )

    assert "Kết quả: **TAKE_PROFIT**" in message
    assert "PnL lúc đóng: 234.9481" in message
    assert "Entry: 1.4198" in message
    assert "Giá cuối thấy: 1.4169" in message


def test_monitor_reduced_position_message_highlights_reason_and_pnl():
    monitor = object.__new__(OrderMonitor)
    message = monitor._message_vi(
        {
            "type": "POSITION_REDUCED",
            "symbol": "CELO-USDT",
            "side": "SHORT",
            "old_qty": 1121416.3,
            "new_qty": 448567.3,
            "reason": "TAKE_PROFIT",
            "unrealizedProfit": "240.0814",
        }
    )

    assert "Lý do: **TAKE_PROFIT**" in message
    assert "PnL: 240.0814" in message
    assert "Qty cũ" not in message
    assert "Qty còn" not in message


def test_rebalancer_dry_run_reports_replace_for_stale(tmp_path):
    cfg = BotConfig(journal_dir=tmp_path / "journal", state_dir=tmp_path / "state")
    reb = object.__new__(LimitRebalancer)
    reb.config = cfg
    reb.journal = type("Journal", (), {"append": lambda self, key, value: None})()
    reb.notifier = None
    reb.orders = None
    reb.executor = None
    reb.account = type(
        "Account",
        (),
        {
            "positions": lambda self: [{"symbol": "NEAR-USDT"}, {"symbol": "UNI-USDT"}],
            "open_orders": lambda self: [
                {"type": "LIMIT", "symbol": "SOL-USDT", "positionSide": "SHORT", "price": "88", "orderId": "1"},
                {"type": "LIMIT", "symbol": "XAUT-USDT", "positionSide": "SHORT", "price": "4562", "orderId": "2"},
            ],
        },
    )()
    scores = {"SOL-USDT": 40.0, "XAUT-USDT": 50.0}
    distances = {"SOL-USDT": 2.0, "XAUT-USDT": 0.7}

    reb._order_score = lambda order: scores[order["symbol"]]

    def adjusted(order, base):
        order["distance_to_fill_pct"] = distances[order["symbol"]]
        score = 0.0 if order["symbol"] == "SOL-USDT" else 36.8
        order["pending_adjusted_score"] = score
        return score

    reb._pending_adjusted_score = adjusted
    candidate = EntryPlan(
        symbol="DOGE-USDT",
        side="SHORT",
        mode="SAFE_TARGET_MODE",
        current_price=0.106,
        entry=0.107,
        stop_loss=0.108,
        take_profits=[0.105, 0.103, 0.101],
        tp_split=[0.5, 0.3, 0.2],
        final_entry_score=90,
        score_groups={"best_entry_score": 92, "candidate_quality": 94},
        fill_probability_pct=75,
        rr_to_tp2=4,
        risk_pct_equity=0.25,
    )
    reb._eligible_new_candidates = lambda active_symbols, replace_symbols=None: [candidate]

    result = reb.run(dry_run=True, notify=False)

    assert result["decision"] == "DRY_RUN_REPLACE_LIMITS"
    assert result["slots"] == 4
    assert result["planned_replacements"][0]["cancel"]["symbol"] == "SOL-USDT"
    assert result["planned_replacements"][0]["cancel"]["stale"] is True
    assert result["planned_replacements"][0]["new_plan"]["symbol"] == "DOGE-USDT"


def test_auto_entry_can_fill_with_watch_when_points_pass(tmp_path):
    from trading_bot.execution.auto_entry import AutoEntryRunner

    cfg = BotConfig(journal_dir=tmp_path / "journal", state_dir=tmp_path / "state", target_active_slots=3)
    runner = object.__new__(AutoEntryRunner)
    runner.config = cfg
    runner.journal = type("Journal", (), {"append": lambda self, key, value: None})()
    runner.notifier = None
    runner.account = type(
        "Account",
        (),
        {
            "balance": lambda self: {"equity": 1000, "usedMargin": 0},
            "positions": lambda self: [],
            "open_orders": lambda self: [],
        },
    )()
    events = []

    class Executor:
        def place_limit_from_plan(self, plan, dry_run=True):
            events.append(plan)
            return {"decision": "DRY_RUN", "symbol": plan.symbol}

    runner.executor = Executor()

    watch = EntryPlan(
        symbol="LTC-USDT",
        side="SHORT",
        mode="SAFE_TARGET_MODE",
        current_price=54,
        entry=55,
        stop_loss=56,
        take_profits=[53, 52, 51],
        tp_split=[0.5, 0.3, 0.2],
        final_entry_score=75,
        score_groups={"debate_score": 88, "best_entry_score": 94, "risk_distance_score": 93, "anchor_distance_pct": 0.05, "stop_pct": 0.55, "execution_readiness": 85},
        fill_probability_pct=65,
        rr_to_tp2=4,
        risk_pct_equity=0.25,
    )
    place = EntryPlan(
        symbol="ETH-USDT",
        side="SHORT",
        mode="SAFE_TARGET_MODE",
        current_price=2100,
        entry=2140,
        stop_loss=2150,
        take_profits=[2120, 2100, 2080],
        tp_split=[0.5, 0.3, 0.2],
        final_entry_score=80,
        score_groups={"debate_score": 88, "best_entry_score": 94, "risk_distance_score": 93, "anchor_distance_pct": 0.05, "stop_pct": 0.55, "execution_readiness": 85},
        fill_probability_pct=58,
        rr_to_tp2=4,
        risk_pct_equity=0.25,
    )

    import trading_bot.execution.auto_entry as auto_entry_module

    original_scanner = auto_entry_module.Scanner
    auto_entry_module.Scanner = lambda config: type("Scanner", (), {"scan_light_debate": lambda self, **kwargs: {"debate_top10": [place, watch]}})()
    try:
        result = runner.run(dry_run=True, notify=False, max_entries=3)
    finally:
        auto_entry_module.Scanner = original_scanner

    assert result["decision"] == "PLACE_LIMITS"
    assert [event.symbol for event in events] == ["ETH-USDT", "LTC-USDT"]
    

def test_auto_entry_scores_tradingagents_watch_instead_of_gating(tmp_path):
    from trading_bot.execution.auto_entry import AutoEntryRunner

    cfg = BotConfig(journal_dir=tmp_path / "journal", state_dir=tmp_path / "state", target_active_slots=3)
    runner = object.__new__(AutoEntryRunner)
    runner.config = cfg
    runner.journal = type("Journal", (), {"append": lambda self, key, value: None})()
    runner.notifier = None
    runner.account = type(
        "Account",
        (),
        {
            "balance": lambda self: {"equity": 1000, "usedMargin": 0},
            "positions": lambda self: [],
            "open_orders": lambda self: [],
        },
    )()
    events = []

    class Executor:
        def place_limit_from_plan(self, plan, dry_run=True):
            events.append(plan)
            return {"decision": "DRY_RUN", "symbol": plan.symbol}

    runner.executor = Executor()
    watch = EntryPlan(
        symbol="LTC-USDT",
        side="SHORT",
        mode="SAFE_TARGET_MODE",
        current_price=54,
        entry=55,
        stop_loss=56,
        take_profits=[54, 53, 51],
        tp_split=[0.6, 0.25, 0.15],
        final_entry_score=75,
        score_groups={"debate_score": 88, "best_entry_score": 94, "risk_distance_score": 93, "anchor_distance_pct": 0.05, "stop_pct": 0.55, "execution_readiness": 85},
        fill_probability_pct=65,
        rr_to_tp2=2,
        risk_pct_equity=0.25,
        reason="TradingAgents WAIT: no rejection confirmation",
    )

    import trading_bot.execution.auto_entry as auto_entry_module

    original_scanner = auto_entry_module.Scanner
    auto_entry_module.Scanner = lambda config: type("Scanner", (), {"scan_light_debate": lambda self, **kwargs: {"debate_top10": [watch]}})()
    try:
        result = runner.run(dry_run=True, notify=False, max_entries=3)
    finally:
        auto_entry_module.Scanner = original_scanner

    assert result["decision"] == "PLACE_LIMITS"
    assert events[0].symbol == "LTC-USDT"
    

def test_rebalancer_replaces_with_high_score_watch_candidate(tmp_path):
    cfg = BotConfig(journal_dir=tmp_path / "journal", state_dir=tmp_path / "state")
    reb = object.__new__(LimitRebalancer)
    reb.config = cfg
    reb.journal = type("Journal", (), {"append": lambda self, key, value: None})()
    reb.notifier = None
    reb.orders = None
    reb.executor = None
    reb.account = type(
        "Account",
        (),
        {
            "positions": lambda self: [],
            "open_orders": lambda self: [
                {"type": "LIMIT", "symbol": "SOL-USDT", "positionSide": "SHORT", "price": "88", "orderId": "1", "time": "1"},
            ],
        },
    )()
    reb._order_score = lambda order: 0.0

    def adjusted(order, base):
        order["distance_to_fill_pct"] = 2.0
        order["pending_adjusted_score"] = 0.0
        return 0.0

    reb._pending_adjusted_score = adjusted
    watch = EntryPlan(
        symbol="DOGE-USDT",
        side="SHORT",
        mode="SAFE_TARGET_MODE",
        current_price=0.106,
        entry=0.107,
        stop_loss=0.108,
        take_profits=[0.106, 0.105, 0.103],
        tp_split=[0.6, 0.25, 0.15],
        final_entry_score=82,
        score_groups={"debate_score": 88, "best_entry_score": 94, "risk_distance_score": 93, "anchor_distance_pct": 0.05, "stop_pct": 0.55, "execution_readiness": 85},
        fill_probability_pct=75,
        rr_to_tp2=2,
        risk_pct_equity=0.25,
        reason="TradingAgents WAIT: only 15m zone, no rejection",
    )

    import trading_bot.execution.rebalance as rebalance_module

    original_scanner = rebalance_module.Scanner
    rebalance_module.Scanner = lambda config: type("Scanner", (), {"scan_light_debate": lambda self, **kwargs: {"debate_top10": [watch]}})()
    try:
        result = reb.run(dry_run=True, notify=False)
    finally:
        rebalance_module.Scanner = original_scanner

    assert result["decision"] == "DRY_RUN_REPLACE_LIMITS"
    assert result["planned_replacements"][0]["new_plan"]["symbol"] == "DOGE-USDT"


def test_rebalancer_does_not_replace_with_already_active_different_symbol(tmp_path):
    cfg = BotConfig(journal_dir=tmp_path / "journal", state_dir=tmp_path / "state")
    reb = object.__new__(LimitRebalancer)
    reb.config = cfg
    reb.journal = type("Journal", (), {"append": lambda self, key, value: None})()
    reb.notifier = None
    reb.orders = None
    reb.executor = None
    reb.account = type(
        "Account",
        (),
        {
            "positions": lambda self: [{"symbol": "ETH-USDT"}],
            "open_orders": lambda self: [
                {"type": "LIMIT", "symbol": "DOGE-USDT", "positionSide": "SHORT", "price": "0.105", "orderId": "1", "time": "1"},
                {"type": "LIMIT", "symbol": "ETH-USDT", "positionSide": "SHORT", "price": "2144", "orderId": "2", "time": "1"},
            ],
        },
    )()
    reb._order_score = lambda order: 0.0

    def adjusted(order, base):
        order["distance_to_fill_pct"] = 1.0
        order["pending_adjusted_score"] = 0.0
        return 0.0

    reb._pending_adjusted_score = adjusted
    eth = EntryPlan(
        symbol="ETH-USDT",
        side="SHORT",
        mode="SAFE_TARGET_MODE",
        current_price=2130,
        entry=2144,
        stop_loss=2154,
        take_profits=[2134, 2124, 2104],
        tp_split=[0.6, 0.25, 0.15],
        final_entry_score=90,
        score_groups={"debate_score": 90, "best_entry_score": 91},
        fill_probability_pct=70,
        rr_to_tp2=2,
        risk_pct_equity=0.25,
    )
    bnb = EntryPlan(
        symbol="BNB-USDT",
        side="SHORT",
        mode="SAFE_TARGET_MODE",
        current_price=641,
        entry=646,
        stop_loss=649,
        take_profits=[643, 640, 635],
        tp_split=[0.6, 0.25, 0.15],
        final_entry_score=80,
        score_groups={"debate_score": 80, "best_entry_score": 84},
        fill_probability_pct=60,
        rr_to_tp2=2,
        risk_pct_equity=0.25,
    )
    reb._eligible_new_candidates = lambda active_symbols, replace_symbols=None: [eth, bnb]

    result = reb.run(dry_run=True, notify=False)

    replacements = {item["cancel"]["symbol"]: item["new_plan"]["symbol"] for item in result["planned_replacements"]}
    assert replacements["DOGE-USDT"] == "BNB-USDT"
    assert replacements["ETH-USDT"] == "ETH-USDT"


def test_rebalancer_never_replaces_with_reject_candidate(tmp_path):
    cfg = BotConfig(journal_dir=tmp_path / "journal", state_dir=tmp_path / "state")
    reb = object.__new__(LimitRebalancer)
    reb.config = cfg
    reb.journal = type("Journal", (), {"append": lambda self, key, value: None})()
    reb.notifier = None
    reb.orders = None
    reb.executor = None
    reb.account = type(
        "Account",
        (),
        {
            "positions": lambda self: [],
            "open_orders": lambda self: [
                {"type": "LIMIT", "symbol": "SOL-USDT", "positionSide": "SHORT", "price": "88", "orderId": "1", "time": "1"},
            ],
        },
    )()
    reb._order_score = lambda order: 0.0

    def adjusted(order, base):
        order["distance_to_fill_pct"] = 2.0
        order["pending_adjusted_score"] = 0.0
        return 0.0

    reb._pending_adjusted_score = adjusted
    reject = EntryPlan(
        symbol="DOGE-USDT",
        side="SHORT",
        mode="SAFE_TARGET_MODE",
        current_price=0.106,
        entry=0.107,
        stop_loss=0.108,
        take_profits=[0.106, 0.105, 0.103],
        tp_split=[0.6, 0.25, 0.15],
        final_entry_score=90,
        score_groups={"debate_score": 90, "best_entry_score": 95},
        fill_probability_pct=80,
        rr_to_tp2=2,
        risk_pct_equity=0.25,
    )

    import trading_bot.execution.rebalance as rebalance_module

    original_scanner = rebalance_module.Scanner
    rebalance_module.Scanner = lambda config: type("Scanner", (), {"scan_light_debate": lambda self, **kwargs: {"debate_top10": [reject]}})()
    try:
        result = reb.run(dry_run=True, notify=False)
    finally:
        rebalance_module.Scanner = original_scanner

    assert result["decision"] == "NO_QUALIFIED_CANDIDATE"


def test_auto_entry_selects_high_score_watch_candidate_by_points(tmp_path):
    from trading_bot.execution.auto_entry import AutoEntryRunner

    cfg = BotConfig(journal_dir=tmp_path / "journal", state_dir=tmp_path / "state", target_active_slots=2)
    runner = object.__new__(AutoEntryRunner)
    runner.config = cfg
    runner.journal = type("Journal", (), {"append": lambda self, key, value: None})()
    runner.notifier = None
    runner.account = type(
        "Account",
        (),
        {
            "balance": lambda self: {"equity": 1000, "usedMargin": 0},
            "positions": lambda self: [],
            "open_orders": lambda self: [],
        },
    )()
    events = []

    class Executor:
        def place_limit_from_plan(self, plan, dry_run=True):
            events.append(plan)
            return {"decision": "DRY_RUN", "symbol": plan.symbol}

    runner.executor = Executor()
    watch = EntryPlan(
        symbol="BTC-USDT",
        side="SHORT",
        mode="SAFE_TARGET_MODE",
        current_price=77000,
        entry=77335,
        stop_loss=77606,
        take_profits=[77064, 76794, 76252],
        tp_split=[0.6, 0.25, 0.15],
        final_entry_score=82,
        score_groups={"debate_score": 88, "best_entry_score": 94, "risk_distance_score": 93, "anchor_distance_pct": 0.05, "stop_pct": 0.55, "execution_readiness": 85},
        fill_probability_pct=75,
        rr_to_tp2=2,
        risk_pct_equity=0.25,
    )

    import trading_bot.execution.auto_entry as auto_entry_module

    original_scanner = auto_entry_module.Scanner
    auto_entry_module.Scanner = lambda config: type("Scanner", (), {"scan_light_debate": lambda self, **kwargs: {"debate_top10": [watch]}})()
    try:
        result = runner.run(dry_run=True, notify=False, max_entries=2)
    finally:
        auto_entry_module.Scanner = original_scanner

    assert result["decision"] == "PLACE_LIMITS"
    assert events[0].symbol == "BTC-USDT"
        

def test_auto_entry_respects_total_position_and_order_slot_cap(tmp_path):
    from trading_bot.execution.auto_entry import AutoEntryRunner

    cfg = BotConfig(journal_dir=tmp_path / "journal", state_dir=tmp_path / "state", target_active_slots=1)
    runner = object.__new__(AutoEntryRunner)
    runner.config = cfg
    runner.journal = type("Journal", (), {"append": lambda self, key, value: None})()
    runner.notifier = None
    runner.account = type(
        "Account",
        (),
        {
            "balance": lambda self: {"equity": 1000, "usedMargin": 100, "availableMargin": 200},
            "positions": lambda self: [{"symbol": "ETH-USDT", "positionAmt": "1"}],
            "open_orders": lambda self: [],
        },
    )()
    events = []

    class Executor:
        def place_limit_from_plan(self, plan, dry_run=True):
            events.append(plan)
            return {"decision": "DRY_RUN", "symbol": plan.symbol}

    runner.executor = Executor()
    plan = EntryPlan(
        symbol="BTC-USDT",
        side="SHORT",
        mode="SAFE_TARGET_MODE",
        current_price=77000,
        entry=77335,
        stop_loss=77606,
        take_profits=[77064, 76794, 76252],
        tp_split=[0.6, 0.25, 0.15],
        final_entry_score=82,
        score_groups={"debate_score": 88, "best_entry_score": 94, "risk_distance_score": 93, "anchor_distance_pct": 0.05, "stop_pct": 0.55, "execution_readiness": 85},
        fill_probability_pct=75,
        rr_to_tp2=2,
        risk_pct_equity=0.25,
    )

    import trading_bot.execution.auto_entry as auto_entry_module

    original_scanner = auto_entry_module.Scanner
    auto_entry_module.Scanner = lambda config: type("Scanner", (), {"scan_light_debate": lambda self, **kwargs: {"debate_top10": [plan]}})()
    try:
        result = runner.run(dry_run=True, notify=False)
    finally:
        auto_entry_module.Scanner = original_scanner

    assert result["decision"] == "SKIP"
    assert result["reason"] == "insufficient_available_margin"
    assert result["margin"]["used_slots"] == 1
    assert result["margin"]["slot_capacity"] == 0
    assert result["margin"]["open_capacity"] == 0
    assert events == []


def test_auto_entry_allows_same_symbol_after_partial_tp(tmp_path):
    from trading_bot.execution.auto_entry import AutoEntryRunner

    cfg = BotConfig(journal_dir=tmp_path / "journal", state_dir=tmp_path / "state")
    cfg.journal_dir.mkdir(parents=True)
    (cfg.journal_dir / "execution_events.jsonl").write_text('{"symbol":"BTC-USDT","quantity":"10"}\n')
    runner = object.__new__(AutoEntryRunner)
    runner.config = cfg
    runner.journal = type("Journal", (), {"append": lambda self, key, value: None})()
    runner.notifier = None
    runner.account = type(
        "Account",
        (),
        {
            "balance": lambda self: {"equity": 1000, "usedMargin": 100, "availableMargin": 200},
            "positions": lambda self: [{"symbol": "BTC-USDT", "positionAmt": "4"}],
            "open_orders": lambda self: [],
        },
    )()
    events = []

    class Executor:
        def place_limit_from_plan(self, plan, dry_run=True):
            events.append(plan)
            return {"decision": "DRY_RUN", "symbol": plan.symbol}

    runner.executor = Executor()
    plan = EntryPlan(
        symbol="BTC-USDT",
        side="SHORT",
        mode="SAFE_TARGET_MODE",
        current_price=77000,
        entry=77335,
        stop_loss=77606,
        take_profits=[77064, 76794, 76252],
        tp_split=[0.6, 0.25, 0.15],
        final_entry_score=82,
        score_groups={"debate_score": 88, "best_entry_score": 94, "risk_distance_score": 93, "anchor_distance_pct": 0.05, "stop_pct": 0.55, "execution_readiness": 85},
        fill_probability_pct=75,
        rr_to_tp2=2,
        risk_pct_equity=0.25,
    )

    import trading_bot.execution.auto_entry as auto_entry_module

    original_scanner = auto_entry_module.Scanner
    auto_entry_module.Scanner = lambda config: type("Scanner", (), {"scan_light_debate": lambda self, **kwargs: {"debate_top10": [plan]}})()
    try:
        result = runner.run(dry_run=True, notify=False)
    finally:
        auto_entry_module.Scanner = original_scanner

    assert result["decision"] == "PLACE_LIMITS"
    assert result["partial_tp_symbols"] == ["BTC-USDT"]
    assert events[0].symbol == "BTC-USDT"


def test_auto_entry_scores_hard_entry_misses_instead_of_blocking(tmp_path):
    from trading_bot.execution.auto_entry import AutoEntryRunner

    cfg = BotConfig(journal_dir=tmp_path / "journal", state_dir=tmp_path / "state", auto_entry_min_candidate_score=1)
    runner = object.__new__(AutoEntryRunner)
    runner.config = cfg
    runner.journal = type("Journal", (), {"append": lambda self, key, value: None})()
    runner.notifier = None
    runner.account = type(
        "Account",
        (),
        {
            "balance": lambda self: {"equity": 1000, "usedMargin": 0},
            "positions": lambda self: [],
            "open_orders": lambda self: [],
        },
    )()
    events = []

    class Executor:
        def place_limit_from_plan(self, plan, dry_run=True):
            events.append(plan)
            return {"decision": "DRY_RUN", "symbol": plan.symbol}

    runner.executor = Executor()
    plan = EntryPlan(
        symbol="DOGE-USDT",
        side="SHORT",
        mode="SAFE_TARGET_MODE",
        current_price=0.10,
        entry=0.13,
        stop_loss=0.15,
        take_profits=[0.12, 0.11, 0.09],
        tp_split=[0.6, 0.25, 0.15],
        final_entry_score=75,
        score_groups={"debate_score": 90, "best_entry_score": 70, "risk_distance_score": 80, "anchor_distance_pct": 0.50, "stop_pct": 1.50, "execution_readiness": 85},
        fill_probability_pct=10,
        rr_to_tp2=1.5,
        risk_pct_equity=0.25,
    )

    import trading_bot.execution.auto_entry as auto_entry_module

    original_scanner = auto_entry_module.Scanner
    auto_entry_module.Scanner = lambda config: type("Scanner", (), {"scan_light_debate": lambda self, **kwargs: {"debate_top10": [plan]}})()
    try:
        result = runner.run(dry_run=True, notify=False, max_entries=1)
    finally:
        auto_entry_module.Scanner = original_scanner

    assert result["decision"] == "PLACE_LIMITS"
    assert events[0].symbol == "DOGE-USDT"
    assert "best_entry_score_too_low" in events[0].score_groups["hard_entry_misses"]
    assert "rr_too_low" in events[0].score_groups["hard_entry_misses"]
    assert "entry_far_from_anchor" in events[0].score_groups["hard_entry_misses"]


def test_scanner_uses_tradingagents_selected_entry_candidate(tmp_path):
    from trading_bot.scanner import Scanner

    cfg = BotConfig(journal_dir=tmp_path / "journal", state_dir=tmp_path / "state")
    scanner = object.__new__(Scanner)
    scanner.config = cfg
    scanner.journal = type("Journal", (), {"append": lambda self, key, value: None})()
    scanner.reviewer = type("Reviewer", (), {"is_available": lambda self: True})()

    plan = EntryPlan(
        symbol="BTC-USDT",
        side="LONG",
        mode="SAFE_TARGET_MODE",
        current_price=100,
        entry=99,
        stop_loss=97,
        take_profits=[101, 103, 107],
        tp_split=[0.6, 0.25, 0.15],
        final_entry_score=75,
        score_groups={"zone_entry_score": 80},
        fill_probability_pct=50,
        rr_to_tp2=2,
        risk_pct_equity=0.25,
        entry_candidates=[
            {"entry": 99, "stop_loss": 97, "score": 80},
            {"entry": 98, "stop_loss": 96.5, "score": 95},
        ],
    )

    import trading_bot.scanner as scanner_module

    original_reviewer = scanner_module.TradingAgentsReviewer

    class FakeTradingAgentsReviewer:
        def __init__(self, config):
            pass

        def debate(self, plan):
            return {
                "action": "APPROVE",
                "debate_score": 90,
                "entry_quality": 96,
                "risk_quality": 88,
                "zone_strength": 92,
                "selected_entry_index": 1,
                "entry_scores": [80, 96],
                "recommended_limit": 98.02,
                "recommended_stop": 96.5,
                "recommended_tp": [99.54, 101.06, 104.1],
                "reasoning": "selected stronger support retest",
            }

    scanner_module.TradingAgentsReviewer = FakeTradingAgentsReviewer
    try:
        result = scanner._debate_top([plan], top_n=1)[0]
    finally:
        scanner_module.TradingAgentsReviewer = original_reviewer

    assert result.entry == 98.02
    assert result.stop_loss == 96.5
    assert result.take_profits == [99.54, 101.06, 104.1]
    assert result.score_groups["tradingagents_selected_entry_index"] == 1
    assert result.score_groups["tradingagents_entry_scores"] == [80, 96]
    assert result.rr_to_tp2 == 2.0
