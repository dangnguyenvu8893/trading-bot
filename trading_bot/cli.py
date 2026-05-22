from __future__ import annotations

from dataclasses import asdict
import json

import typer

from trading_bot.config import BotConfig
from trading_bot.execution.auto_entry import AutoEntryRunner
from trading_bot.execution.manager import ExecutionManager
from trading_bot.execution.rebalance import LimitRebalancer
from trading_bot.monitor import OrderMonitor
from trading_bot.review import DailyReview
from trading_bot.scanner import Scanner

app = typer.Typer(help="24/7 BingX trader orchestration CLI")


@app.command()
def scan(mode: str = "light", notify: bool = False, limit: int = 10):
    """Run read-only scanner and print ranked candidates."""
    results = Scanner().scan(mode=mode, notify=notify)
    rows = [asdict(p) for p in results[:limit]]
    print(json.dumps(rows, ensure_ascii=False, indent=2))

@app.command()
def find_best(notify: bool = False, universe: int = 100, light_limit: int = 10):
    """Run light -> TradingAgents debate and print best entries."""
    result = Scanner().scan_light_debate(notify=notify, universe_limit=universe, light_limit=light_limit)
    payload = {
        "best": asdict(result["best"]) if result.get("best") else None,
        "debate_top10": [asdict(p) for p in result["debate_top10"]],
        "light_top10": [asdict(p) for p in result["light_top10"]],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))



@app.command()
def auto_entry(dry_run: bool = True, notify: bool = False, max_entries: int = 2):
    """Scan top 20 symbols and place swing-based limit entries when risk rules pass."""
    print(json.dumps(AutoEntryRunner().run(dry_run=dry_run, notify=notify, max_entries=max_entries), ensure_ascii=False, indent=2))

@app.command()
def execute_top(dry_run: bool = True):
    """Execute top scanner plan. Defaults to dry-run; real VST needs env guard."""
    config = BotConfig()
    pipeline = Scanner(config).scan_light_debate(notify=False, universe_limit=config.scan_universe_limit, light_limit=config.tradingagents_review_top)
    actionable = [p for p in pipeline["debate_top10"] if not p.blockers]
    if not actionable:
        print(json.dumps({"decision": "NO_ACTIONABLE_PLAN", "best": asdict(pipeline["best"]) if pipeline.get("best") else None}, ensure_ascii=False, indent=2))
        raise typer.Exit(0)
    event = ExecutionManager(config).place_limit_from_plan(actionable[0], dry_run=dry_run)
    print(json.dumps(event, ensure_ascii=False, indent=2))



@app.command()
def rebalance_limits(dry_run: bool = True, notify: bool = False):
    """Hourly: replace pending limit with TradingAgents top candidate."""
    print(json.dumps(LimitRebalancer().run(dry_run=dry_run, notify=notify), ensure_ascii=False, indent=2))

@app.command()
def daily_review(notify: bool = False):
    """Run daily review placeholder/report."""
    print(json.dumps(DailyReview().run(notify=notify), ensure_ascii=False, indent=2))

@app.command()
def monitor_orders(notify: bool = False):
    """Monitor filled positions/open orders and notify only on state changes."""
    print(json.dumps(OrderMonitor().run(notify=notify), ensure_ascii=False, indent=2))
if __name__ == "__main__":
    app()
