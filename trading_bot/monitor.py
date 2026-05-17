from __future__ import annotations

import json
from pathlib import Path

from trading_bot.bingx.account import BingXAccount
from trading_bot.bingx.client import BingXClient
from trading_bot.bingx.market import BingXMarket
from trading_bot.config import BotConfig
from trading_bot.journal.store import Journal, utc_now
from trading_bot.notify.openclaw import Notifier
from trading_bot.scoring.engine import _klines_to_rows, atr_pct, depth_notional, ema, spread_pct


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
            return {"positions": {}, "orders": {}, "health": {}}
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
            return f"[trading] Vị thế {symbol} {event.get('side')} đã giảm\nLý do: {reason}\nQty cũ: {event.get('old_qty')}\nQty còn: {event.get('new_qty')}"
        if kind == "POSITION_CLOSED":
            reason = event.get("reason") or "chưa rõ"
            return f"[trading] Vị thế {symbol} đã đóng\nLý do: {reason}\nSide: {event.get('side')}\nQty trước đó: {event.get('qty')}"
        if kind == "ORDER_STATUS_CHANGE":
            return f"[trading] Lệnh {symbol} đổi trạng thái\nType: {event.get('order_type')}\n{event.get('old_status')} -> {event.get('new_status')}\nOrderId: {event.get('orderId')}"
        if kind == "HEALTH_BAND_CHANGE":
            health = event.get("health", {})
            flags = health.get("flags") or []
            flag_text = ", ".join(flags[:3]) if flags else "không có"
            return f"[trading] Sức khỏe lệnh {symbol} đổi mức\n{event.get('old_band')} -> {event.get('new_band')}\nĐiểm: {health.get('score')}\nPnL: {health.get('unrealizedProfit')}\nCờ rủi ro: {flag_text}"
        if kind == "HEALTH_ERROR":
            return f"[trading] Lỗi kiểm tra sức khỏe {symbol}\n{event.get('error')}"
        if kind == "MULTI_TP_REPLACED":
            return f"[trading] Đã đổi TP nhiều nấc {symbol} {event.get('side')}\nTP1: {event.get('tp1')} | TP2: {event.get('tp2')} | TP3: {event.get('tp3')}\nTP2/TP3 đã kéo xa hơn để tăng lợi nhuận."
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
                return "TAKE_PROFIT_OR_PROFIT_CLOSE"
            if pnl < 0:
                return "STOP_LOSS_OR_LOSS_CLOSE"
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
        current_tp = _num(tps[0].get("stopPrice"))
        sl_price = _num(sls[0].get("stopPrice"))
        risk = abs(sl_price - entry)
        if risk <= 0:
            return None
        close_side = "SELL" if side == "LONG" else "BUY"
        if side == "LONG":
            new_tps = [entry + risk, entry + 3 * risk, entry + 5 * risk]
            if current_tp > new_tps[-1] * 0.999:
                return None
        else:
            new_tps = [entry - risk, entry - 3 * risk, entry - 5 * risk]
            if current_tp < new_tps[-1] * 1.001:
                return None

        cancelled = []
        for order in tps:
            response = self.client.signed("DELETE", "/openApi/swap/v2/trade/order", {"symbol": symbol, "orderId": order.get("orderId")})
            cancelled.append({"orderId": order.get("orderId"), "stopPrice": order.get("stopPrice"), "response": response})
        split_qtys = [qty * 0.5, qty * 0.3]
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

    def _health(self, position: dict, orders: list[dict]) -> dict:
        symbol = str(position.get("symbol"))
        side = str(position.get("positionSide", "")).upper()
        entry = _num(position.get("avgPrice"))
        mark = _num(position.get("markPrice"))
        ticker = self.market.ticker(symbol)
        depth = self.market.depth(symbol, limit=20)
        rows_15m = _klines_to_rows(self.market.klines(symbol, interval="15m", limit=120))
        rows_5m = _klines_to_rows(self.market.klines(symbol, interval="5m", limit=120))
        closes_15m = [row["close"] for row in rows_15m]
        closes_5m = [row["close"] for row in rows_5m]
        fast_15m = ema(closes_15m[-30:], 10)
        slow_15m = ema(closes_15m[-60:], 30)
        fast_5m = ema(closes_5m[-30:], 10)
        slow_5m = ema(closes_5m[-60:], 30)
        is_long = side == "LONG"
        trend_15m_ok = fast_15m >= slow_15m if is_long else fast_15m <= slow_15m
        trend_5m_ok = fast_5m >= slow_5m if is_long else fast_5m <= slow_5m
        favorable = mark >= entry if is_long else mark <= entry
        price_fit = 100 if favorable else max(20, 70 - abs(mark - entry) / entry * 100 * 80) if entry else 0
        trend_alignment = (50 if trend_15m_ok else 15) + (50 if trend_5m_ok else 15)
        spread = spread_pct(ticker, mark)
        spread_score = max(0, min(100, 100 - spread * 900))
        depth_value = depth_notional(depth, side)
        depth_score = 100 if depth_value > 500_000 else 70 if depth_value > 100_000 else 40 if depth_value > 25_000 else 10
        orderbook_support = 0.6 * depth_score + 0.4 * spread_score
        atr = atr_pct(rows_15m, 14)
        volatility = max(0, min(100, 100 - abs(atr - 0.8) * 45))
        related = [order for order in orders if order.get("symbol") == symbol and str(order.get("positionSide", "")).upper() == side]
        has_sl = any(order.get("type") == "STOP_MARKET" for order in related)
        has_tp = any(order.get("type") == "TAKE_PROFIT_MARKET" for order in related)
        protection = 100 if has_sl and has_tp else 40 if has_sl else 0
        health = 0.22 * price_fit + 0.23 * trend_alignment + 0.15 * orderbook_support + 0.12 * volatility + 0.18 * protection + 0.10 * 80
        flags = []
        if not trend_15m_ok:
            flags.append("15m_trend_against_position")
        if not trend_5m_ok:
            flags.append("5m_trend_against_position")
        if not has_sl:
            flags.append("missing_sl")
        if not has_tp:
            flags.append("missing_tp")
        return {
            "score": round(health, 2),
            "band": self._band(health),
            "flags": flags,
            "mark": mark,
            "entry": entry,
            "unrealizedProfit": _num(position.get("unrealizedProfit")),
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
                events.append({"type": "POSITION_REDUCED", "symbol": position.get("symbol"), "side": position.get("positionSide"), "old_qty": old.get("qty"), "new_qty": qty, "reason": reason})
                if "TAKE_PROFIT" in reason:
                    try:
                        moved = self._move_sl_to_break_even(position, orders)
                        if moved:
                            events.append({"type": "SL_MOVED_TO_BREAK_EVEN", **moved})
                    except Exception as exc:
                        events.append({"type": "MOVE_SL_BE_ERROR", "symbol": position.get("symbol"), "error": str(exc)})

            try:
                health = self._health(position, orders)
                old_band = state.get("health", {}).get(key, {}).get("band")
                if old_band and old_band != health["band"]:
                    events.append({"type": "HEALTH_BAND_CHANGE", "symbol": position.get("symbol"), "side": position.get("positionSide"), "old_band": old_band, "new_band": health["band"], "health": health})
                state.setdefault("health", {})[key] = health
            except Exception as exc:
                events.append({"type": "HEALTH_ERROR", "symbol": position.get("symbol"), "error": str(exc)})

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
            if notify and event["type"] in {"POSITION_OPEN", "POSITION_REDUCED", "POSITION_CLOSED", "ORDER_STATUS_CHANGE", "HEALTH_BAND_CHANGE", "HEALTH_ERROR", "SL_MOVED_TO_BREAK_EVEN", "MOVE_SL_BE_ERROR"}:
                self.notifier.send(self._message_vi(event))
        return {"events": events, "positions": len(positions), "open_orders": len(orders)}
