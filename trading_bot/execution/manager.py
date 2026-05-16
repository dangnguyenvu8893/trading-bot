from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal, ROUND_DOWN
from uuid import uuid4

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
        self.journal = Journal(self.config)
        self.notifier = Notifier(self.config)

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
        # Phase 2 smoke default uses placeholder tiny quantity until contract sizing module lands.
        quantity = "0.001" if plan.symbol in {"BTC-USDT", "ETH-USDT"} else "1"
        price = _fmt(plan.entry, 4)
        event = {
            "decision": "DRY_RUN" if dry_run else "PLACE_LIMIT",
            "symbol": plan.symbol,
            "side": plan.side,
            "positionSide": plan.side,
            "orderSide": side,
            "quantity": quantity,
            "price": price,
            "clientOrderId": client_order_id,
            "plan": asdict(plan),
        }
        if dry_run:
            self.journal.append("execution_events", event)
            return event

        response = self.orders.place_limit(
            symbol=plan.symbol,
            side=side,
            position_side=plan.side,
            quantity=quantity,
            price=price,
            client_order_id=client_order_id,
        )
        event["response"] = response
        self.journal.append("execution_events", event)
        self.notifier.send(
            f"[trading] LIMIT PLACED - {plan.symbol} {plan.side}\n"
            f"Entry: {price}\nSL: {plan.stop_loss}\nTP: {plan.take_profits}\n"
            f"Score: {plan.final_entry_score}\nMode: {plan.mode}"
        )
        return event
