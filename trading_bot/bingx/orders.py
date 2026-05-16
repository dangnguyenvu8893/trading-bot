from __future__ import annotations

from trading_bot.bingx.client import BingXClient, BingXError
from trading_bot.config import BotConfig


class BingXOrders:
    def __init__(self, client: BingXClient | None = None, config: BotConfig | None = None):
        self.config = config or BotConfig()
        self.client = client or BingXClient(self.config)

    def _ensure_vst_allowed(self):
        if self.config.trading_env == "real":
            if not self.config.enable_live_trading:
                raise BingXError("Live trading disabled")
            raise BingXError("Live trading requires explicit implementation approval")
        if not self.config.enable_vst_execution:
            raise BingXError("VST execution disabled; set TRADING_BOT_ENABLE_VST_EXECUTION=true")

    def place_limit(self, *, symbol: str, side: str, position_side: str, quantity: str, price: str, client_order_id: str) -> dict:
        self._ensure_vst_allowed()
        return dict(self.client.signed("POST", "/openApi/swap/v2/trade/order", {
            "symbol": symbol,
            "side": side,
            "positionSide": position_side,
            "type": "LIMIT",
            "quantity": quantity,
            "price": price,
            "timeInForce": "GTC",
            "clientOrderId": client_order_id,
        }) or {})

    def cancel_order(self, *, symbol: str, order_id: str | None = None, client_order_id: str | None = None) -> dict:
        self._ensure_vst_allowed()
        params = {"symbol": symbol}
        if order_id:
            params["orderId"] = order_id
        if client_order_id:
            params["clientOrderId"] = client_order_id
        return dict(self.client.signed("DELETE", "/openApi/swap/v2/trade/order", params) or {})
