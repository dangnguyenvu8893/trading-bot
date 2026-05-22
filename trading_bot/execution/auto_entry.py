from __future__ import annotations

from dataclasses import asdict
import json

from trading_bot.bingx.account import BingXAccount
from trading_bot.config import BotConfig
from trading_bot.execution.manager import ExecutionManager
from trading_bot.journal.store import Journal
from trading_bot.market_groups import market_group_label
from trading_bot.notify.openclaw import Notifier
from trading_bot.scanner import Scanner
from trading_bot.scoring.quality import candidate_quality, quality_score_groups


def _num(value, default=0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default

def _truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}

def _is_entry_limit_order(order: dict) -> bool:
    if _truthy(order.get("reduceOnly")):
        return False
    order_type = str(order.get("type") or "").upper()
    return order_type == "LIMIT"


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
        entry_orders = [order for order in open_orders if _is_entry_limit_order(order)]
        available_margin = _num(balance.get("availableMargin") or balance.get("available") or balance.get("availableBalance"))
        if available_margin <= 0 and equity > 0:
            available_margin = max(0.0, equity - used_margin)
        target_margin = equity * self.config.target_margin_per_entry_pct
        margin_capacity = int(available_margin // target_margin) if target_margin > 0 else 0
        used_slots = len(positions) + len(entry_orders)
        slot_capacity = max(0, self.config.target_active_slots - used_slots)
        open_capacity = min(margin_capacity, slot_capacity)
        active_margin_pct = used_margin / equity if equity else 0.0
        return {
            "equity": equity,
            "used_margin": used_margin,
            "available_margin": available_margin,
            "target_margin_per_entry": target_margin,
            "margin_capacity": margin_capacity,
            "slot_capacity": slot_capacity,
            "used_slots": used_slots,
            "open_capacity": open_capacity,
            "active_margin_pct": active_margin_pct,
            "positions": len(positions),
            "entry_orders": len(entry_orders),
            "open_orders": len(open_orders),
            "close_orders_ignored": len(open_orders) - len(entry_orders),
        }


    def _candidate_quality(self, plan) -> float:
        return candidate_quality(plan, self.config)

    def _eligible(self, plan) -> tuple[bool, list[str]]:
        reasons = []
        if plan.side == "NONE" or plan.entry <= 0 or plan.stop_loss <= 0:
            reasons.append("invalid_plan")
        return not reasons, reasons

    def _partial_tp_symbols(self, positions: list[dict]) -> set[str]:
        current_qty = {}
        for position in positions:
            symbol = str(position.get("symbol", "")).upper()
            qty = abs(_num(position.get("positionAmt") or position.get("positionQty") or position.get("quantity") or position.get("availableAmt")))
            if symbol and qty > 0:
                current_qty[symbol] = max(current_qty.get(symbol, 0.0), qty)
        if not current_qty:
            return set()
        path = self.config.journal_dir / "execution_events.jsonl"
        if not path.exists():
            return set()
        initial_qty = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                event = json.loads(line)
            except Exception:
                continue
            symbol = str(event.get("symbol", "")).upper()
            qty = abs(_num(event.get("quantity") or (event.get("sizing") or {}).get("quantity")))
            if symbol and qty > 0:
                initial_qty[symbol] = max(initial_qty.get(symbol, 0.0), qty)
        return {symbol for symbol, qty in current_qty.items() if initial_qty.get(symbol, 0.0) > 0 and qty < initial_qty[symbol] * 0.98}

    def run(self, *, dry_run: bool = True, notify: bool = False, max_entries: int | None = None) -> dict:
        margin = self._margin_state()
        if margin["open_capacity"] <= 0:
            result = {"decision": "SKIP", "reason": "insufficient_available_margin", "margin": margin}
            self.journal.append("auto_entry", result)
            return result

        open_orders = self.account.open_orders()
        entry_orders = [order for order in open_orders if _is_entry_limit_order(order)]
        positions = self.account.positions()
        partial_tp_symbols = self._partial_tp_symbols(positions)
        active_symbols = {str(o.get("symbol", "")).upper() for o in entry_orders}
        active_symbols.update(str(p.get("symbol", "")).upper() for p in positions if str(p.get("symbol", "")).upper() not in partial_tp_symbols)
        if max_entries is None:
            max_entries = margin["open_capacity"]
        else:
            max_entries = min(max_entries, margin["open_capacity"])
        pipeline = Scanner(self.config).scan_light_debate(notify=False, universe_limit=self.config.scan_universe_limit, light_limit=self.config.tradingagents_review_top)
        plans = pipeline["debate_top10"]
        selected = []
        rejected = []
        selected_symbols = set()

        def select(plan, quality: float) -> None:
            selected_symbols.add(plan.symbol)
            if plan.score_groups.get("candidate_quality") != quality:
                plan.score_groups.update(quality_score_groups(plan, self.config))
            plan.score_groups.setdefault("portfolio_equity", margin.get("equity", 0.0))
            selected.append(plan)

        eligible = []
        for plan in plans:
            ok, reasons = self._eligible(plan)
            if plan.symbol in active_symbols:
                ok = False
                reasons = [*reasons, "symbol_already_active"]
            if plan.symbol in selected_symbols:
                ok = False
                reasons = [*reasons, "symbol_already_selected"]
            quality = self._candidate_quality(plan)
            row = {"symbol": plan.symbol, "group": market_group_label(plan.symbol), "side": plan.side, "score": plan.final_entry_score, "candidate_quality": quality, "entry": plan.entry, "sl": plan.stop_loss, "best_entry_score": plan.score_groups.get("best_entry_score"), "fill_probability_pct": plan.fill_probability_pct, "anchor_distance_pct": plan.score_groups.get("anchor_distance_pct"), "reasons": reasons}
            if not ok:
                rejected.append(row)
                continue
            if quality < self.config.auto_entry_min_candidate_score:
                rejected.append({**row, "reasons": [*reasons, "candidate_score_too_low"]})
                continue
            eligible.append((quality, plan))

        eligible.sort(key=lambda item: item[0], reverse=True)
        for quality, plan in eligible[:max_entries]:
            select(plan, quality)

        events = []
        for plan in selected:
            try:
                events.append(self.executor.place_limit_from_plan(plan, dry_run=dry_run))
            except Exception as exc:
                events.append({"decision": "PLACE_ERROR", "symbol": plan.symbol, "side": plan.side, "error": str(exc), "plan": asdict(plan)})
        result = {
            "decision": "PLACE_LIMITS" if events else "NO_SAFE_ENTRY",
            "dry_run": dry_run,
            "margin": margin,
            "selected": [asdict(p) for p in selected],
            "selected_groups": [market_group_label(p.symbol) for p in selected],
            "events": events,
            "active_symbols": sorted(active_symbols),
            "partial_tp_symbols": sorted(partial_tp_symbols),
            "top_rejected": rejected[:8],
        }
        self.journal.append("auto_entry", result)
        if notify and events:
            lines = ["[trading] AUTO ENTRY: đã đặt limit chờ vùng swing"]
            for event in events:
                if event.get("decision") == "PLACE_ERROR":
                    lines.append(f"ERROR {event.get('symbol')} {event.get('side')}: {event.get('error')}")
                    continue
                lines.append(f"{event['symbol']} {event['side']} entry={event['price']} SL={event['stopLoss']} TP={event['takeProfit']} lev={int(event['sizing']['leverage'])}x score={event['plan']['final_entry_score']}")
            self.notifier.send("\n".join(lines))
        return result
