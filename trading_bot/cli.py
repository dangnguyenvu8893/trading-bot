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
def auto_entry(dry_run: bool = True, notify: bool = False, max_entries: int = 2):
    """Scan top 20 symbols and place swing-based limit entries when risk rules pass."""
    print(json.dumps(AutoEntryRunner().run(dry_run=dry_run, notify=notify, max_entries=max_entries), ensure_ascii=False, indent=2))

@app.command()
def execute_top(dry_run: bool = True):
    """Execute top scanner plan. Defaults to dry-run; real VST needs env guard."""
    config = BotConfig()
    results = Scanner(config).scan(mode="execution_select", notify=False)
    actionable = [p for p in results if p.action == "PLACE_LIMIT"]
    if not actionable:
        print(json.dumps({"decision": "NO_ACTIONABLE_PLAN"}, indent=2))
        raise typer.Exit(0)
    event = ExecutionManager(config).place_limit_from_plan(actionable[0], dry_run=dry_run)
    print(json.dumps(event, ensure_ascii=False, indent=2))



@app.command()
def rebalance_limits(dry_run: bool = True, notify: bool = False, min_improvement: float = 2.0):
    """Hourly: replace weakest pending limit only if a better swing entry exists."""
    print(json.dumps(LimitRebalancer().run(dry_run=dry_run, notify=notify, min_improvement=min_improvement), ensure_ascii=False, indent=2))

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
