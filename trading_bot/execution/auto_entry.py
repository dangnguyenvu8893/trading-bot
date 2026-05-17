from __future__ import annotations

from dataclasses import asdict

from trading_bot.bingx.account import BingXAccount
from trading_bot.config import BotConfig
from trading_bot.execution.manager import ExecutionManager
from trading_bot.journal.store import Journal
from trading_bot.notify.openclaw import Notifier
from trading_bot.scanner import Scanner


def _num(value, default=0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


class AutoEntryRunner:
    def __init__(self, config: BotConfig | None = None):
        self.config = config or BotConfig()
        self.account = BingXAccount()
        self.journal = Journal(self.config)
        self.notifier = Notifier(self.config)
        self.executor = ExecutionManager(self.config)

    def _margin_state(self) -> dict:
        balance = self.account.balance()
        equity = _num(balance.get("equity") or balance.get("balance") or balance.get("availableMargin"))
        used_margin = _num(balance.get("usedMargin"))
        positions = self.account.positions()
        open_orders = self.account.open_orders()
        active_margin_pct = used_margin / equity if equity else 0.0
        return {
            "equity": equity,
            "used_margin": used_margin,
            "active_margin_pct": active_margin_pct,
            "positions": len(positions),
            "open_orders": len(open_orders),
        }

    def _eligible(self, plan) -> tuple[bool, list[str]]:
        reasons = []
        best_entry_score = _num(plan.score_groups.get("best_entry_score"))
        anchor_distance = _num(plan.score_groups.get("anchor_distance_pct"), 99)
        swing_trap_ready = (
            best_entry_score >= self.config.min_best_entry_score
            and anchor_distance <= 0.20
            and _num(plan.fill_probability_pct) >= 55
        )
        if plan.final_entry_score < self.config.min_entry_score and not swing_trap_ready:
            reasons.append("final_score_low")
        if best_entry_score < self.config.min_best_entry_score:
            reasons.append("best_entry_score_low")
        if plan.blockers:
            reasons.extend(plan.blockers)
        if anchor_distance > 0.75:
            reasons.append("not_close_enough_to_swing")
        return not reasons, reasons

    def run(self, *, dry_run: bool = True, notify: bool = False, max_entries: int = 2) -> dict:
        margin = self._margin_state()
        if margin["active_margin_pct"] >= self.config.max_active_margin_pct:
            result = {"decision": "SKIP", "reason": "active_margin_cap_reached", "margin": margin}
            self.journal.append("auto_entry", result)
            return result

        active_symbols = {str(o.get("symbol", "")).upper() for o in self.account.open_orders()}
        active_symbols.update(str(p.get("symbol", "")).upper() for p in self.account.positions())
        plans = Scanner(self.config).scan(mode="execution_select", notify=False)[:20]
        selected = []
        rejected = []
        for plan in plans:
            ok, reasons = self._eligible(plan)
            if plan.symbol in active_symbols:
                ok = False
                reasons = [*reasons, "symbol_already_active"]
            row = {"symbol": plan.symbol, "side": plan.side, "score": plan.final_entry_score, "entry": plan.entry, "sl": plan.stop_loss, "best_entry_score": plan.score_groups.get("best_entry_score"), "anchor_distance_pct": plan.score_groups.get("anchor_distance_pct"), "reasons": reasons}
            if ok and len(selected) < max_entries:
                selected.append(plan)
            else:
                rejected.append(row)

        events = [self.executor.place_limit_from_plan(plan, dry_run=dry_run) for plan in selected]
        result = {
            "decision": "PLACE_LIMITS" if events else "NO_SAFE_ENTRY",
            "dry_run": dry_run,
            "margin": margin,
            "selected": [asdict(p) for p in selected],
            "events": events,
            "active_symbols": sorted(active_symbols),
            "top_rejected": rejected[:8],
        }
        self.journal.append("auto_entry", result)
        if notify and events:
            lines = ["[trading] AUTO ENTRY: đã đặt limit chờ vùng swing"]
            for event in events:
                lines.append(f"{event['symbol']} {event['side']} entry={event['price']} SL={event['stopLoss']} TP={event['takeProfit']} lev={int(event['sizing']['leverage'])}x score={event['plan']['final_entry_score']}")
            self.notifier.send("\n".join(lines))
        return result
