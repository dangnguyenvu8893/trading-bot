from __future__ import annotations

import json
from pathlib import Path

from trading_bot.bingx.account import BingXAccount
from trading_bot.bingx.client import BingXClient
from trading_bot.bingx.market import BingXMarket
from trading_bot.config import BotConfig
from trading_bot.journal.store import Journal, utc_now
from trading_bot.notify.openclaw import Notifier


def _num(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


class OrderMonitor:
    def __init__(self, config: BotConfig | None = None):
        self.config = config or BotConfig()
        self.account = BingXAccount()
        self.client = BingXClient(self.config)
        self.market = BingXMarket()
        self.journal = Journal(self.config)
        self.notifier = Notifier(self.config)
        self.state_path = self.config.state_dir / "monitor_state.json"
        self.state_path.parent.mkdir(parents=True, exist_ok=True)

    def _load_state(self) -> dict:
        if not self.state_path.exists():
            return {"positions": {}, "orders": {}}
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def _save_state(self, state: dict) -> None:
        self.state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")

    def _position_key(self, position: dict) -> str:
        return f"{position.get('symbol')}:{position.get('positionSide')}:{position.get('positionId')}"

    def _order_key(self, order: dict) -> str:
        return f"{order.get('symbol')}:{order.get('orderId')}"

    def _band(self, score: float) -> str:
        if score >= 75:
            return "HOLD"
        if score >= 60:
            return "WATCH"
        if score >= 45:
            return "REDUCE"
        return "EXIT"

    def _message_vi(self, event: dict) -> str:
        kind = event.get("type")
        symbol = event.get("symbol", "SYSTEM")
        if kind == "POSITION_OPEN":
            return f"[trading] Đã khớp lệnh {symbol} {event.get('side')}\nQty: {event.get('qty')}\nEntry: {event.get('entry')}"
        if kind == "POSITION_REDUCED":
            reason = event.get("reason") or "chưa rõ"
            lines = [
                f"[trading] Vị thế {symbol} {event.get('side')} đã giảm",
                f"Lý do: **{reason}**",
            ]
            if event.get("unrealizedProfit") is not None:
                lines.append(f"PnL: {event.get('unrealizedProfit')}")
            return "\n".join(lines)
        if kind == "POSITION_CLOSED":
            reason = event.get("reason") or "chưa rõ"
            lines = [
                f"[trading] Vị thế {symbol} đã đóng",
                f"Kết quả: **{reason}**",
                f"Side: {event.get('side')}",
            ]
            if event.get("unrealizedProfit") is not None:
                lines.append(f"PnL lúc đóng: {event.get('unrealizedProfit')}")
            if event.get("entry") is not None:
                lines.append(f"Entry: {event.get('entry')}")
            if event.get("markPrice") is not None:
                lines.append(f"Giá cuối thấy: {event.get('markPrice')}")
            return "\n".join(lines)
        if kind == "ORDER_STATUS_CHANGE":
            return f"[trading] Lệnh {symbol} đổi trạng thái\nType: {event.get('order_type')}\n{event.get('old_status')} -> {event.get('new_status')}\nOrderId: {event.get('orderId')}"
        if kind == "MULTI_TP_REPLACED":
            return f"[trading] Đã đổi TP nhiều nấc {symbol} {event.get('side')}\nTP1: {event.get('tp1')} | TP2: {event.get('tp2')} | TP3: {event.get('tp3')}\nTP1 gần hơn để khóa lời sớm và giảm rủi ro quay về SL."
        if kind == "SL_MOVED_TO_BREAK_EVEN":
            return f"[trading] Đã dời SL về hòa vốn {symbol} {event.get('side')}\nQty: {event.get('quantity')}\nSL mới: {event.get('entry')}"
        if kind == "MOVE_SL_BE_ERROR":
            return f"[trading] Lỗi dời SL về hòa vốn {symbol}\n{event.get('error')}"
        if kind == "MULTI_TP_REPLACE_ERROR":
            return f"[trading] Lỗi đổi TP nhiều nấc {symbol}\n{event.get('error')}"
        return f"[trading] Cập nhật {symbol}\n{json.dumps(event, ensure_ascii=False)}"

    def _infer_exit_reason(self, position: dict | None, old_position: dict | None, state: dict, current_orders: dict, symbol: str, side: str | None) -> str:
        old_orders = state.get("orders", {})
        disappeared = []
        for key, order in old_orders.items():
            if key in current_orders:
                continue
            if order.get("symbol") != symbol:
                continue
            if side and str(order.get("positionSide", "")).upper() != str(side).upper():
                continue
            disappeared.append(order)
        tp_missing = [order for order in disappeared if order.get("type") == "TAKE_PROFIT_MARKET"]
        sl_missing = [order for order in disappeared if order.get("type") == "STOP_MARKET"]
        if tp_missing and not sl_missing:
            return "TAKE_PROFIT"
        if sl_missing and not tp_missing:
            return "STOP_LOSS"

        pnl = None
        if position is not None:
            pnl = _num(position.get("unrealizedProfit"))
        elif old_position is not None:
            pnl = _num(old_position.get("unrealizedProfit"))
        if pnl is not None:
            if pnl > 0:
                return "TAKE_PROFIT"
            if pnl < 0:
                return "STOP_LOSS"
        return "UNKNOWN"

    def _move_sl_to_break_even(self, position: dict, orders: list[dict]) -> dict | None:
        symbol = str(position.get("symbol"))
        side = str(position.get("positionSide", "")).upper()
        entry = str(position.get("avgPrice"))
        qty = abs(_num(position.get("availableAmt") or position.get("positionAmt")))
        if qty <= 0:
            return None
        related_sls = [order for order in orders if order.get("symbol") == symbol and order.get("type") == "STOP_MARKET" and str(order.get("positionSide", "")).upper() == side]
        if any(abs(_num(order.get("stopPrice")) - _num(entry)) <= max(_num(entry) * 0.00001, 0.0000001) for order in related_sls):
            return None
        close_side = "SELL" if side == "LONG" else "BUY"
        cancelled = []
        for order in related_sls:
            response = self.client.signed("DELETE", "/openApi/swap/v2/trade/order", {"symbol": symbol, "orderId": order.get("orderId")})
            cancelled.append({"orderId": order.get("orderId"), "stopPrice": order.get("stopPrice"), "response": response})
        precision = 3 if symbol in {"BTC-USDT", "ETH-USDT"} else 2 if symbol == "SOL-USDT" else 0
        quantity = f"{qty:.{precision}f}" if precision else str(int(qty))
        response = self.client.signed(
            "POST",
            "/openApi/swap/v2/trade/order",
            {
                "symbol": symbol,
                "side": close_side,
                "positionSide": side,
                "positionId": position.get("positionId"),
                "type": "STOP_MARKET",
                "quantity": quantity,
                "stopPrice": entry,
                "workingType": "MARK_PRICE",
                "clientOrderId": f"be-{symbol.lower().replace('-', '')}-{str(position.get('positionId'))[-8:]}",
            },
        )
        return {"symbol": symbol, "side": side, "quantity": quantity, "entry": entry, "cancelled": cancelled, "response": response}


    def _quantity_precision(self, symbol: str) -> int:
        if symbol in {"BTC-USDT", "ETH-USDT"}:
            return 3
        if symbol in {"SOL-USDT", "AVAX-USDT"}:
            return 2
        return 0

    def _format_quantity(self, symbol: str, qty: float) -> str:
        precision = self._quantity_precision(symbol)
        return f"{qty:.{precision}f}" if precision else str(int(qty))


    def _latest_plan(self, symbol: str, side: str) -> dict:
        path = self.config.journal_dir / "execution_events.jsonl"
        if not path.exists():
            return {}
        latest = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            if symbol not in line:
                continue
            try:
                event = json.loads(line)
            except Exception:
                continue
            plan = event.get("plan") or {}
            if str(plan.get("symbol", "")).upper() == symbol.upper() and str(plan.get("side", "")).upper() == side.upper():
                latest = plan
        return latest

    def _replace_single_tp_with_ladder(self, position: dict, orders: list[dict]) -> dict | None:
        symbol = str(position.get("symbol"))
        side = str(position.get("positionSide", "")).upper()
        entry = _num(position.get("avgPrice"))
        qty = abs(_num(position.get("availableAmt") or position.get("positionAmt")))
        if not symbol or not side or entry <= 0 or qty <= 0:
            return None
        related = [order for order in orders if order.get("symbol") == symbol and str(order.get("positionSide", "")).upper() == side]
        tps = [order for order in related if order.get("type") == "TAKE_PROFIT_MARKET"]
        sls = [order for order in related if order.get("type") == "STOP_MARKET"]
        if len(tps) != 1 or not sls:
            return None
        sl_price = _num(sls[0].get("stopPrice"))
        plan = self._latest_plan(symbol, side)
        new_tps = [_num(x) for x in (plan.get("take_profits") or []) if _num(x) > 0]
        if len(new_tps) < 3:
            return None
        close_side = "SELL" if side == "LONG" else "BUY"

        cancelled = []
        for order in tps:
            response = self.client.signed("DELETE", "/openApi/swap/v2/trade/order", {"symbol": symbol, "orderId": order.get("orderId")})
            cancelled.append({"orderId": order.get("orderId"), "stopPrice": order.get("stopPrice"), "response": response})
        split_qtys = [qty * 0.6, qty * 0.25]
        split_qtys.append(qty - sum(split_qtys))
        created = []
        for index, (tp_price, tp_qty) in enumerate(zip(new_tps, split_qtys), 1):
            quantity = self._format_quantity(symbol, tp_qty)
            response = self.client.signed(
                "POST",
                "/openApi/swap/v2/trade/order",
                {
                    "symbol": symbol,
                    "side": close_side,
                    "positionSide": side,
                    "positionId": position.get("positionId"),
                    "type": "TAKE_PROFIT_MARKET",
                    "quantity": quantity,
                    "stopPrice": f"{tp_price:.8f}",
                    "workingType": "MARK_PRICE",
                    "clientOrderId": f"mtp{index}-{symbol.lower().replace('-', '')}-{str(position.get('positionId'))[-8:]}",
                },
            )
            created.append({"tp": index, "stopPrice": f"{tp_price:.8f}", "quantity": quantity, "response": response})
        return {
            "symbol": symbol,
            "side": side,
            "entry": entry,
            "sl": sl_price,
            "cancelled": cancelled,
            "created": created,
            "tp1": created[0]["stopPrice"],
            "tp2": created[1]["stopPrice"],
            "tp3": created[2]["stopPrice"],
        }

    def run(self, notify: bool = False) -> dict:
        state = self._load_state()
        positions = self.account.positions()
        orders = self.account.open_orders()
        events = []

        current_orders = {}
        for order in orders:
            key = self._order_key(order)
            current_orders[key] = {"status": str(order.get("status")), "symbol": order.get("symbol"), "type": order.get("type"), "side": order.get("side"), "positionSide": order.get("positionSide")}

        current_positions = {}
        for position in positions:
            key = self._position_key(position)
            qty = abs(_num(position.get("positionAmt")))
            current_positions[key] = {
                "qty": qty,
                "symbol": position.get("symbol"),
                "side": position.get("positionSide"),
                "entry": position.get("avgPrice"),
                "markPrice": position.get("markPrice"),
                "unrealizedProfit": position.get("unrealizedProfit"),
            }
            old = state.get("positions", {}).get(key)
            if not old:
                events.append({"type": "POSITION_OPEN", "symbol": position.get("symbol"), "side": position.get("positionSide"), "qty": qty, "entry": position.get("avgPrice")})
                try:
                    replaced = self._replace_single_tp_with_ladder(position, orders)
                    if replaced:
                        events.append({"type": "MULTI_TP_REPLACED", **replaced})
                        orders = self.account.open_orders()
                except Exception as exc:
                    events.append({"type": "MULTI_TP_REPLACE_ERROR", "symbol": position.get("symbol"), "error": str(exc)})
            elif qty < _num(old.get("qty")):
                reason = self._infer_exit_reason(position, old, state, current_orders, str(position.get("symbol")), str(position.get("positionSide")))
                events.append({"type": "POSITION_REDUCED", "symbol": position.get("symbol"), "side": position.get("positionSide"), "old_qty": old.get("qty"), "new_qty": qty, "reason": reason, "unrealizedProfit": position.get("unrealizedProfit")})
                if "TAKE_PROFIT" in reason:
                    try:
                        moved = self._move_sl_to_break_even(position, orders)
                        if moved:
                            events.append({"type": "SL_MOVED_TO_BREAK_EVEN", **moved})
                    except Exception as exc:
                        events.append({"type": "MOVE_SL_BE_ERROR", "symbol": position.get("symbol"), "error": str(exc)})

            try:
                replaced = self._replace_single_tp_with_ladder(position, orders)
                if replaced:
                    events.append({"type": "MULTI_TP_REPLACED", **replaced})
                    orders = self.account.open_orders()
            except Exception as exc:
                events.append({"type": "MULTI_TP_REPLACE_ERROR", "symbol": position.get("symbol"), "error": str(exc)})


        for key, old in state.get("positions", {}).items():
            if key not in current_positions:
                symbol = str(old.get("symbol"))
                side = str(old.get("side"))
                reason = self._infer_exit_reason(None, old, state, current_orders, symbol, side)
                events.append({"type": "POSITION_CLOSED", **old, "reason": reason})
        state["positions"] = current_positions

        for order in orders:
            key = self._order_key(order)
            status = str(order.get("status"))
            current_orders[key] = {"status": status, "symbol": order.get("symbol"), "type": order.get("type"), "side": order.get("side"), "positionSide": order.get("positionSide")}
            old = state.get("orders", {}).get(key)
            if old and old.get("status") != status:
                events.append({"type": "ORDER_STATUS_CHANGE", "symbol": order.get("symbol"), "orderId": order.get("orderId"), "order_type": order.get("type"), "old_status": old.get("status"), "new_status": status})
        state["orders"] = current_orders
        state["last_run"] = utc_now()
        self._save_state(state)

        for event in events:
            self.journal.append("monitor_events", event)
            if notify and event["type"] in {"POSITION_OPEN", "POSITION_REDUCED", "POSITION_CLOSED", "ORDER_STATUS_CHANGE", "SL_MOVED_TO_BREAK_EVEN", "MOVE_SL_BE_ERROR"}:
                self.notifier.send(self._message_vi(event))
        return {"events": events, "positions": len(positions), "open_orders": len(orders)}
