from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import time

from trading_bot.bingx.account import BingXAccount
from trading_bot.bingx.orders import BingXOrders
from trading_bot.config import BotConfig
from trading_bot.execution.manager import ExecutionManager
from trading_bot.journal.store import Journal
from trading_bot.notify.openclaw import Notifier
from trading_bot.scanner import Scanner
from trading_bot.scoring.quality import candidate_quality, quality_score_groups


def _num(value, default=0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


class LimitRebalancer:
    def __init__(self, config: BotConfig | None = None):
        self.config = config or BotConfig()
        self.account = BingXAccount()
        self.orders = BingXOrders(config=self.config)
        self.executor = ExecutionManager(self.config)
        self.journal = Journal(self.config)
        self.notifier = Notifier(self.config)

    def _active_symbols(self, open_orders: list[dict]) -> set[str]:
        symbols = {str(o.get("symbol", "")).upper() for o in open_orders}
        symbols.update(str(p.get("symbol", "")).upper() for p in self.account.positions())
        return symbols


    def _candidate_quality(self, plan) -> float:
        return candidate_quality(plan, self.config)

    def _latest_order_plan_score(self, order: dict) -> float:
        symbol = str(order.get("symbol", "")).upper()
        client_id = str(order.get("clientOrderId") or order.get("clientOrderID") or "")
        path = self.config.journal_dir / "execution_events.jsonl"
        if not path.exists():
            return 0.0
        latest = 0.0
        for line in path.read_text(encoding="utf-8").splitlines():
            if symbol not in line and (not client_id or client_id not in line):
                continue
            try:
                event = json.loads(line)
            except Exception:
                continue
            plan = event.get("plan") or {}
            if str(plan.get("symbol", "")).upper() != symbol:
                continue
            event_client_id = str(event.get("clientOrderId") or event.get("clientOrderID") or "")
            if client_id and event_client_id and event_client_id != client_id:
                continue
            score_groups = plan.get("score_groups") or {}
            latest = max(
                _num(score_groups.get("candidate_quality")),
                _num(score_groups.get("debate_score")),
                _num(plan.get("final_entry_score")),
            )
        return latest


    def _pending_adjusted_score(self, order: dict, base_score: float) -> float:
        symbol = str(order.get("symbol", "")).upper()
        side = str(order.get("positionSide", "")).upper()
        entry = _num(order.get("price"))
        try:
            from trading_bot.bingx.market import BingXMarket
            ticker = BingXMarket().ticker(symbol)
            current = _num(ticker.get("lastPrice") or ticker.get("price"))
        except Exception:
            current = 0.0
        if entry <= 0 or current <= 0:
            return base_score
        if side == "LONG":
            distance = max(0.0, (current - entry) / current * 100.0)
        else:
            distance = max(0.0, (entry - current) / current * 100.0)
        penalty = 0.0
        if distance > 0.25:
            penalty += (distance - 0.25) * 12.0
        if distance > 0.50:
            penalty += (distance - 0.50) * 24.0
        if distance > 0.80:
            penalty += (distance - 0.80) * 35.0
        adjusted = max(0.0, round(base_score - penalty, 2))
        order["distance_to_fill_pct"] = round(distance, 4)
        order["pending_adjusted_score"] = adjusted
        return adjusted

    def _order_score(self, order: dict) -> float:
        return self._latest_order_plan_score(order)

    def _eligible_new_candidates(self, active_symbols: set[str], replace_symbols: set[str] | None = None) -> list:
        replace_symbols = replace_symbols or set()
        pipeline = Scanner(self.config).scan_light_debate(notify=False, universe_limit=self.config.scan_universe_limit, light_limit=self.config.tradingagents_review_top)
        plans = pipeline["debate_top10"]
        eligible = []
        for plan in plans:
            # Compare candidates against active slots. Allow replacing same symbol only when selected for replacement.
            if plan.symbol in active_symbols and plan.symbol not in replace_symbols:
                continue
            quality = self._candidate_quality(plan)
            if quality < self.config.rebalance_min_candidate_score:
                continue
            plan.score_groups.update(quality_score_groups(plan, self.config))
            eligible.append(plan)
        eligible.sort(key=lambda p: _num(p.score_groups.get("candidate_quality"), p.final_entry_score), reverse=True)
        return eligible

    def _is_stale_limit(self, scored_order: dict) -> bool:
        order = scored_order["order"]
        order_time = _num(order.get("time") or order.get("updateTime"))
        age_minutes = ((time.time() * 1000) - order_time) / 60000 if order_time > 0 else 999.0
        order["age_minutes"] = round(age_minutes, 2)
        return (
            age_minutes >= self.config.stale_limit_min_age_minutes
            and _num(scored_order.get("score")) < self.config.stale_limit_cancel_score
            and _num(order.get("distance_to_fill_pct")) > self.config.stale_limit_distance_pct
        )

    def _weakest_summary(self, scored_order: dict) -> dict:
        order = scored_order["order"]
        return {
            "symbol": order.get("symbol"),
            "orderId": order.get("orderId"),
            "score": scored_order["score"],
            "base_score": scored_order.get("base_score"),
            "distance_to_fill_pct": order.get("distance_to_fill_pct"),
            "age_minutes": order.get("age_minutes"),
            "stale": self._is_stale_limit(scored_order),
        }

    def run(self, *, dry_run: bool = True, notify: bool = False) -> dict:
        positions = self.account.positions()
        open_orders = [o for o in self.account.open_orders() if str(o.get("type", "")).upper() == "LIMIT"]
        total_slots = len(open_orders) + len(positions)
        if not open_orders:
            result = {"decision": "SKIP", "reason": "no_open_limit_orders", "open_orders": len(open_orders), "positions": len(positions), "slots": total_slots}
            self.journal.append("limit_rebalance", result)
            return result

        scored_orders = []
        for o in open_orders:
            base_score = self._order_score(o)
            adjusted_score = self._pending_adjusted_score(o, base_score)
            scored_orders.append({"order": o, "score": adjusted_score, "base_score": base_score})
        scored_orders.sort(key=lambda x: x["score"])
        stale_orders = [o for o in scored_orders if self._is_stale_limit(o)]
        active_symbols = self._active_symbols(open_orders)
        replace_queue = stale_orders or scored_orders
        replace_symbols = {str(item["order"].get("symbol", "")).upper() for item in replace_queue}
        candidates = self._eligible_new_candidates(active_symbols, replace_symbols=replace_symbols)
        max_replacements = min(self.config.rebalance_max_replacements, len(replace_queue), len(candidates))
        pairs = []
        used_candidate_symbols = set()
        used_cancel_symbols = set()
        for cancel_item in replace_queue:
            cancel_symbol = str(cancel_item["order"].get("symbol", "")).upper()
            if cancel_symbol in used_cancel_symbols:
                continue
            candidate = None
            for plan in candidates:
                if plan.symbol in used_candidate_symbols:
                    continue
                # Prefer refreshing same symbol. Cross-symbol replacement must not pick
                # a symbol that already has an active position/order, because BingX may
                # reject the new order after the old order has already been cancelled.
                if plan.symbol == cancel_symbol:
                    candidate = plan
                    break
                if plan.symbol in active_symbols:
                    continue
                if candidate is None:
                    candidate = plan
            if not candidate:
                continue
            candidate_score = _num(candidate.score_groups.get("candidate_quality"), candidate.final_entry_score)
            if candidate_score < _num(cancel_item.get("score")) + self.config.rebalance_min_score_improvement:
                continue
            if candidate.score_groups.get("candidate_quality") != candidate_score:
                candidate.score_groups.update(quality_score_groups(candidate))
            pairs.append((cancel_item, candidate))
            used_cancel_symbols.add(cancel_symbol)
            used_candidate_symbols.add(candidate.symbol)
            if len(pairs) >= max_replacements:
                break

        if not pairs:
            result = {
                "decision": "NO_QUALIFIED_CANDIDATE",
                "slots": total_slots,
                "open_orders": len(open_orders),
                "positions": len(positions),
                "scanned_candidates": self.config.tradingagents_review_top,
                "stale_orders": [self._weakest_summary(o) for o in stale_orders],
                "weakest": self._weakest_summary(scored_orders[0]),
            }
            self.journal.append("limit_rebalance", result)
            return result

        result = {
            "decision": "REPLACE_LIMITS",
            "dry_run": dry_run,
            "slots": total_slots,
            "open_orders": len(open_orders),
            "positions": len(positions),
            "scanned_candidates": self.config.tradingagents_review_top,
            "planned_replacements": [
                {"cancel": self._weakest_summary(cancel_item), "new_plan": asdict(plan)}
                for cancel_item, plan in pairs
            ],
            "events": [],
            "reason": "tradingagents_top_candidates",
        }
        if dry_run:
            result["decision"] = "DRY_RUN_REPLACE_LIMITS"
            self.journal.append("limit_rebalance", result)
            return result

        for cancel_item, plan in pairs:
            order = cancel_item["order"]
            event = {"cancel": self._weakest_summary(cancel_item), "new_plan": asdict(plan)}
            try:
                event["cancel_response"] = self.orders.cancel_order(symbol=str(order.get("symbol")), order_id=str(order.get("orderId")))
                event["place_event"] = self.executor.place_limit_from_plan(plan, dry_run=False)
                event["decision"] = "REPLACED_LIMIT" if event["place_event"].get("decision") == "PLACE_LIMIT" else "REPLACE_ATTEMPTED"
            except Exception as exc:
                event["decision"] = "REPLACE_ERROR"
                event["error"] = str(exc)
            result["events"].append(event)

        result["decision"] = "REPLACED_LIMITS" if any(e.get("decision") == "REPLACED_LIMIT" for e in result["events"]) else "REPLACE_ATTEMPTED"
        self.journal.append("limit_rebalance", result)
        if notify:
            lines = ["[trading] Hourly rebalance: TradingAgents replaced limits"]
            for event in result["events"]:
                plan = event.get("new_plan", {})
                cancel = event.get("cancel", {})
                lines.append(f"{event.get('decision')}: hủy {cancel.get('symbol')} -> đặt {plan.get('symbol')} {plan.get('side')} entry={plan.get('entry')}")
            self.notifier.send("\n".join(lines))
        return result
