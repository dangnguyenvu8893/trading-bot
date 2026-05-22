from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal, ROUND_DOWN
from uuid import uuid4

from trading_bot.bingx.account import BingXAccount
from trading_bot.bingx.client import BingXError
from trading_bot.bingx.orders import BingXOrders
from trading_bot.config import BotConfig
from trading_bot.journal.store import Journal
from trading_bot.notify.openclaw import Notifier
from trading_bot.scoring.models import EntryPlan


def _fmt(value: float, precision: int = 4) -> str:
    q = Decimal(str(value)).quantize(Decimal("1." + "0" * precision), rounding=ROUND_DOWN)
    return format(q, "f")

def _price_precision(value: float) -> int:
    if value >= 100:
        return 2
    if value >= 1:
        return 4
    if value >= 0.01:
        return 6
    return 10


class ExecutionManager:
    def __init__(self, config: BotConfig | None = None):
        self.config = config or BotConfig()
        self.orders = BingXOrders(config=self.config)
        self.account = BingXAccount()
        self.journal = Journal(self.config)
        self.notifier = Notifier(self.config)

    def _equity(self, plan: EntryPlan | None = None) -> float:
        if plan is not None:
            try:
                value = float(plan.score_groups.get("portfolio_equity", 0))
            except Exception:
                value = 0.0
            if value > 0:
                return value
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
        equity = self._equity(plan)
        stop_distance_pct = abs(plan.entry - plan.stop_loss) / plan.entry if plan.entry else 0.0
        target_margin = equity * self.config.target_margin_per_entry_pct
        leverage = max(1, int(self.config.max_leverage))
        notional = target_margin * leverage
        risk_budget = notional * stop_distance_pct
        risk_pct_equity = risk_budget / equity if equity else 0.0
        max_risk_budget = equity * self.config.max_risk_pct
        if max_risk_budget > 0 and risk_budget > max_risk_budget and stop_distance_pct > 0:
            notional = max_risk_budget / stop_distance_pct
            target_margin = notional / leverage
            risk_budget = max_risk_budget
            risk_pct_equity = self.config.max_risk_pct
        quantity = notional / plan.entry if plan.entry else 0.0
        return {
            "equity": equity,
            "risk_budget": risk_budget,
            "risk_pct_equity": risk_pct_equity * 100,
            "stop_distance_pct": stop_distance_pct * 100,
            "notional": notional,
            "margin_used": target_margin,
            "target_margin": equity * self.config.target_margin_per_entry_pct,
            "leverage": leverage,
            "quantity": quantity,
            "sizing_mode": "margin_first",
        }

    def place_limit_from_plan(self, plan: EntryPlan, dry_run: bool = True) -> dict:
        if plan.side == "NONE" or plan.entry <= 0 or plan.stop_loss <= 0:
            result = {"decision": "SKIP", "reason": "plan is invalid", "symbol": plan.symbol}
            self.journal.append("execution_events", result)
            return result

        side = "BUY" if plan.side == "LONG" else "SELL"
        client_order_id = f"tb-{uuid4().hex[:24]}"
        sizing = self._risk_sizing(plan)
        quantity = _fmt(sizing["quantity"], 4)
        price = _fmt(plan.entry, _price_precision(plan.entry))
        stop_loss = _fmt(plan.stop_loss, _price_precision(plan.stop_loss))
        take_profit = _fmt(plan.take_profits[-1], _price_precision(plan.take_profits[-1]))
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
        try:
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
        except BingXError as exc:
            if "101209" not in str(exc) and "maximum position value" not in str(exc):
                raise
            capped_notional = 4900.0
            sizing = {**sizing, "notional": capped_notional, "margin_used": capped_notional / max(1, sizing["leverage"]), "quantity": capped_notional / plan.entry if plan.entry else 0.0, "exchange_notional_cap_retry": True}
            quantity = _fmt(sizing["quantity"], 4)
            event["quantity"] = quantity
            event["sizing"] = sizing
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
