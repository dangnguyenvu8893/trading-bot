from __future__ import annotations

from dataclasses import asdict

from trading_bot.bingx.account import BingXAccount
from trading_bot.bingx.orders import BingXOrders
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
        best = _num(plan.score_groups.get("best_entry_score"))
        risk = _num(plan.score_groups.get("risk_distance_score"))
        fill = _num(plan.fill_probability_pct)
        anchor = _num(plan.score_groups.get("anchor_distance_pct"), 99)
        anchor_score = max(0.0, min(100.0, 100.0 - anchor * 250.0))
        execution = _num(plan.score_groups.get("execution_readiness"))
        return round(0.46 * best + 0.20 * risk + 0.16 * fill + 0.10 * anchor_score + 0.08 * execution, 2)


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
        symbol = str(order.get("symbol", "")).upper()
        order_side = str(order.get("positionSide", "")).upper()
        try:
            from trading_bot.bingx.market import BingXMarket
            from trading_bot.scoring.engine import score_symbol
            market = BingXMarket()
            plan = score_symbol(symbol, market.ticker(symbol), market.depth(symbol, limit=20), market.klines(symbol, interval="15m", limit=120), self.config)
            best = _num(plan.score_groups.get("best_entry_score"))
            if plan.side != order_side:
                # Current range/trend now favors the opposite side; old pending score is stale.
                best -= 16.0
            location = _num(plan.score_groups.get("location_score"))
            range_position = _num(plan.score_groups.get("range_position_pct"), 50.0)
            if location < 55:
                best -= (55 - location) * 0.55
            if order_side == "LONG" and range_position > 50:
                best -= (range_position - 50) * 0.90
            if order_side == "LONG" and range_position > 65:
                best -= (range_position - 65) * 1.25
            if order_side == "SHORT" and range_position < 50:
                best -= (50 - range_position) * 0.90
            if order_side == "SHORT" and range_position < 35:
                best -= (35 - range_position) * 1.25
            return max(0.0, round(best, 2))
        except Exception:
            # Fallback to journal only if live scoring fails.
            path = self.config.journal_dir / "execution_events.jsonl"
            best = 0.0
            if path.exists():
                for line in path.read_text().splitlines():
                    if symbol not in line:
                        continue
                    try:
                        import json
                        event = json.loads(line)
                    except Exception:
                        continue
                    plan = event.get("plan") or {}
                    if plan.get("symbol") == symbol:
                        best = max(best, _num((plan.get("score_groups") or {}).get("best_entry_score")))
            return best

    def _eligible_new_candidates(self, active_symbols: set[str]) -> list:
        plans = Scanner(self.config).scan(mode="execution_select", notify=False)[:20]
        out = []
        for plan in plans:
            if plan.symbol in active_symbols:
                continue
            best = _num(plan.score_groups.get("best_entry_score"))
            anchor = _num(plan.score_groups.get("anchor_distance_pct"), 99)
            fill = _num(plan.fill_probability_pct)
            execution = _num(plan.score_groups.get("execution_readiness"))
            risk = _num(plan.score_groups.get("risk_distance_score"))
            if best >= self.config.min_best_entry_score and anchor <= 0.20 and fill >= 55 and execution >= 75 and risk >= 90 and not plan.blockers:
                plan.score_groups["candidate_quality"] = self._candidate_quality(plan)
                out.append(plan)
        out.sort(key=lambda p: _num(p.score_groups.get("candidate_quality")), reverse=True)
        return out

    def run(self, *, dry_run: bool = True, notify: bool = False, min_improvement: float = 2.0) -> dict:
        positions = self.account.positions()
        open_orders = [o for o in self.account.open_orders() if str(o.get("type", "")).upper() == "LIMIT"]
        total_slots = len(open_orders) + len(positions)
        if total_slots < 5 or not open_orders:
            result = {"decision": "SKIP", "reason": "less_than_5_active_slots", "open_orders": len(open_orders), "positions": len(positions)}
            self.journal.append("limit_rebalance", result)
            return result

        scored_orders = []
        for o in open_orders:
            base_score = self._order_score(o)
            adjusted_score = self._pending_adjusted_score(o, base_score)
            scored_orders.append({"order": o, "score": adjusted_score, "base_score": base_score})
        scored_orders.sort(key=lambda x: x["score"])
        weakest = scored_orders[0]
        active_symbols = self._active_symbols(open_orders)
        candidates = self._eligible_new_candidates(active_symbols)
        if not candidates:
            result = {"decision": "NO_BETTER_ENTRY", "weakest": {"symbol": weakest["order"].get("symbol"), "score": weakest["score"], "base_score": weakest.get("base_score"), "distance_to_fill_pct": weakest["order"].get("distance_to_fill_pct")}}
            self.journal.append("limit_rebalance", result)
            if notify:
                self.notifier.send(f"[trading] Hourly rebalance: giữ nguyên 5 lệnh. Yếu nhất: {weakest['order'].get('symbol')} score={weakest['score']}. Chưa có entry mới tốt hơn.")
            return result

        best_new = candidates[0]
        new_score = _num(best_new.score_groups.get("best_entry_score"))
        new_quality = _num(best_new.score_groups.get("candidate_quality"))
        weakest_quality = weakest["score"]
        if new_score < weakest["score"] + min_improvement:
            result = {
                "decision": "KEEP_CURRENT",
                "weakest": {"symbol": weakest["order"].get("symbol"), "score": weakest["score"], "base_score": weakest.get("base_score"), "distance_to_fill_pct": weakest["order"].get("distance_to_fill_pct")},
                "best_new": {"symbol": best_new.symbol, "score": new_score, "quality": new_quality},
            }
            self.journal.append("limit_rebalance", result)
            if notify:
                self.notifier.send(f"[trading] Hourly rebalance: giữ nguyên 5 lệnh. Yếu nhất: {weakest['order'].get('symbol')} score={weakest['score']}. Tốt nhất mới: {best_new.symbol} score={new_score}, chưa đủ +{min_improvement}.")
            return result

        result = {
            "decision": "DRY_REPLACE" if dry_run else "REPLACE_LIMIT",
            "cancel": {"symbol": weakest["order"].get("symbol"), "orderId": weakest["order"].get("orderId"), "score": weakest["score"], "base_score": weakest.get("base_score"), "distance_to_fill_pct": weakest["order"].get("distance_to_fill_pct")},
            "new_plan": asdict(best_new),
        }
        if dry_run:
            self.journal.append("limit_rebalance", result)
            if notify:
                self.notifier.send(f"[trading] Hourly rebalance dry-run: có thể đổi {weakest['order'].get('symbol')} score={weakest['score']} -> {best_new.symbol} score={new_score}.")
            return result

        cancel_response = self.orders.cancel_order(symbol=str(weakest["order"].get("symbol")), order_id=str(weakest["order"].get("orderId")))
        place_event = self.executor.place_limit_from_plan(best_new, dry_run=False)
        result["cancel_response"] = cancel_response
        result["place_event"] = place_event
        self.journal.append("limit_rebalance", result)
        if notify:
            self.notifier.send(
                "[trading] ĐÃ ĐỔI LIMIT YẾU\n"
                f"Hủy: {weakest['order'].get('symbol')} score={weakest['score']}\n"
                f"Đặt: {best_new.symbol} {best_new.side} entry={best_new.entry} score={new_score} quality={new_quality}"
            )
        return result
