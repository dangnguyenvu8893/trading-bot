from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal, ROUND_DOWN
from uuid import uuid4

from trading_bot.bingx.account import BingXAccount
from trading_bot.bingx.orders import BingXOrders
from trading_bot.config import BotConfig
from trading_bot.journal.store import Journal
from trading_bot.notify.openclaw import Notifier
from trading_bot.scoring.models import EntryPlan


def _fmt(value: float, precision: int = 4) -> str:
    q = Decimal(str(value)).quantize(Decimal("1." + "0" * precision), rounding=ROUND_DOWN)
    return format(q, "f")


class ExecutionManager:
    def __init__(self, config: BotConfig | None = None):
        self.config = config or BotConfig()
        self.orders = BingXOrders(config=self.config)
        self.account = BingXAccount()
        self.journal = Journal(self.config)
        self.notifier = Notifier(self.config)

    def _equity(self) -> float:
        balance = self.account.balance()
        for key in ("equity", "balance", "availableMargin"):
            try:
                value = float(balance.get(key, 0))
            except Exception:
                value = 0.0
            if value > 0:
                return value
        return 0.0

    def _risk_sizing(self, plan: EntryPlan) -> dict:
        equity = self._equity()
        stop_distance_pct = abs(plan.entry - plan.stop_loss) / plan.entry if plan.entry else 0.0
        risk_budget = equity * self.config.base_risk_pct
        notional_by_risk = risk_budget / stop_distance_pct if stop_distance_pct > 0 else 0.0
        target_margin = equity * self.config.target_margin_per_entry_pct
        leverage = 1
        if target_margin > 0:
            leverage = max(1, min(self.config.max_leverage, int(round(notional_by_risk / target_margin))))
        margin_used = notional_by_risk / leverage if leverage else 0.0
        max_margin = equity * self.config.target_margin_per_entry_pct
        if margin_used > max_margin and max_margin > 0:
            notional_by_risk = max_margin * leverage
            margin_used = max_margin
        quantity = notional_by_risk / plan.entry if plan.entry else 0.0
        return {
            "equity": equity,
            "risk_budget": risk_budget,
            "stop_distance_pct": stop_distance_pct * 100,
            "notional": notional_by_risk,
            "margin_used": margin_used,
            "leverage": leverage,
            "quantity": quantity,
        }

    def place_limit_from_plan(self, plan: EntryPlan, dry_run: bool = True) -> dict:
        if plan.action != "PLACE_LIMIT":
            result = {"decision": "SKIP", "reason": "plan action is not PLACE_LIMIT", "symbol": plan.symbol}
            self.journal.append("execution_events", result)
            return result
        if plan.blockers:
            result = {"decision": "SKIP", "reason": "hard blockers", "blockers": plan.blockers, "symbol": plan.symbol}
            self.journal.append("execution_events", result)
            return result

        side = "BUY" if plan.side == "LONG" else "SELL"
        client_order_id = f"tb-{uuid4().hex[:24]}"
        sizing = self._risk_sizing(plan)
        quantity = _fmt(sizing["quantity"], 4)
        price = _fmt(plan.entry, 4)
        stop_loss = _fmt(plan.stop_loss, 4)
        take_profit = _fmt(plan.take_profits[-1], 4)
        event = {
            "decision": "DRY_RUN" if dry_run else "PLACE_LIMIT",
            "symbol": plan.symbol,
            "side": plan.side,
            "positionSide": plan.side,
            "orderSide": side,
            "quantity": quantity,
            "price": price,
            "stopLoss": stop_loss,
            "takeProfit": take_profit,
            "sizing": sizing,
            "clientOrderId": client_order_id,
            "plan": asdict(plan),
        }
        if dry_run:
            self.journal.append("execution_events", event)
            return event

        leverage_response = self.orders.set_leverage(symbol=plan.symbol, side=plan.side, leverage=int(sizing["leverage"]))
        response = self.orders.place_limit(
            symbol=plan.symbol,
            side=side,
            position_side=plan.side,
            quantity=quantity,
            price=price,
            client_order_id=client_order_id,
            stop_loss=stop_loss,
            take_profit=take_profit,
        )
        event["leverage_response"] = leverage_response
        event["response"] = response
        self.journal.append("execution_events", event)
        self.notifier.send(
            f"[trading] ĐÃ ĐẶT LIMIT - {plan.symbol} {plan.side}\n"
            f"Entry: {price} | SL: {stop_loss} | TP: {take_profit}\n"
            f"Score: {plan.final_entry_score} | Lev: {int(sizing['leverage'])}x\n"
            f"Margin: {_fmt(sizing['margin_used'], 2)} VST | Notional: {_fmt(sizing['notional'], 2)} VST"
        )
        return event
