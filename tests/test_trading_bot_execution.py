from trading_bot.config import BotConfig
from trading_bot.execution.manager import ExecutionManager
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
        action="PLACE_LIMIT",
    )
    event = ExecutionManager(cfg).place_limit_from_plan(plan, dry_run=True)
    assert event["decision"] == "DRY_RUN"
    assert event["symbol"] == "BTC-USDT"
