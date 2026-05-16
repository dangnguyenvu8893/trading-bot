from __future__ import annotations

from trading_bot.bingx.client import BingXClient


class BingXAccount:
    def __init__(self, client: BingXClient | None = None):
        self.client = client or BingXClient()

    def balance(self) -> dict:
        data = self.client.signed("GET", "/openApi/swap/v2/user/balance")
        return data.get("balance", data) if isinstance(data, dict) else {}

    def positions(self, symbol: str | None = None) -> list[dict]:
        params = {"symbol": symbol} if symbol else {}
        data = self.client.signed("GET", "/openApi/swap/v2/user/positions", params)
        return list(data or [])

    def open_orders(self, symbol: str | None = None) -> list[dict]:
        params = {"symbol": symbol} if symbol else {}
        data = self.client.signed("GET", "/openApi/swap/v2/trade/openOrders", params)
        return list(data.get("orders", data) if isinstance(data, dict) else data or [])
