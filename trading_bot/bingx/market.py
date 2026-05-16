from __future__ import annotations

from trading_bot.bingx.client import BingXClient


class BingXMarket:
    def __init__(self, client: BingXClient | None = None):
        self.client = client or BingXClient()

    def contracts(self) -> list[dict]:
        return list(self.client.public_get("/openApi/swap/v2/quote/contracts") or [])

    def klines(self, symbol: str, interval: str = "15m", limit: int = 120) -> list[dict]:
        return list(self.client.public_get("/openApi/swap/v2/quote/klines", {"symbol": symbol, "interval": interval, "limit": limit}) or [])

    def ticker(self, symbol: str) -> dict:
        data = self.client.public_get("/openApi/swap/v2/quote/ticker", {"symbol": symbol})
        if isinstance(data, list):
            return data[0] if data else {}
        return data or {}

    def depth(self, symbol: str, limit: int = 20) -> dict:
        return dict(self.client.public_get("/openApi/swap/v2/quote/depth", {"symbol": symbol, "limit": limit}) or {})
