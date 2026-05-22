from __future__ import annotations

import requests

from trading_bot.bingx.client import BingXClient, BingXError


class BingXMarket:
    def __init__(self, client: BingXClient | None = None):
        self.client = client or BingXClient()

    def _public_get(self, path: str, params: dict | None = None):
        try:
            return self.client.public_get(path, params)
        except BingXError:
            if self.client.config.trading_env != "demo":
                raise
            response = requests.get("https://open-api.bingx.com" + path, params=params or {}, timeout=20)
            response.raise_for_status()
            body = response.json()
            if body.get("code") == 0:
                return body.get("data")
            raise

    def contracts(self) -> list[dict]:
        return list(self._public_get("/openApi/swap/v2/quote/contracts") or [])

    def klines(self, symbol: str, interval: str = "15m", limit: int = 120) -> list[dict]:
        return list(self._public_get("/openApi/swap/v2/quote/klines", {"symbol": symbol, "interval": interval, "limit": limit}) or [])

    def ticker(self, symbol: str) -> dict:
        data = self._public_get("/openApi/swap/v2/quote/ticker", {"symbol": symbol})
        if isinstance(data, list):
            return data[0] if data else {}
        return data or {}

    def depth(self, symbol: str, limit: int = 20) -> dict:
        return dict(self._public_get("/openApi/swap/v2/quote/depth", {"symbol": symbol, "limit": limit}) or {})

    def funding_rate(self, symbol: str) -> dict:
        return dict(self._public_get("/openApi/swap/v2/quote/premiumIndex", {"symbol": symbol}) or {})

    def open_interest(self, symbol: str) -> dict:
        return dict(self._public_get("/openApi/swap/v2/quote/openInterest", {"symbol": symbol}) or {})

    def long_short_ratio(self, symbol: str, period: str = "1h") -> dict:
        data = self._public_get("/openApi/swap/v2/quote/longShortRatio", {"symbol": symbol, "period": period}) or {}
        if isinstance(data, list):
            return dict(data[-1]) if data else {}
        return dict(data)

    def market_meta(self, symbol: str) -> dict:
        meta = {}
        try:
            funding = self.funding_rate(symbol)
            meta["funding_rate"] = funding.get("lastFundingRate") or funding.get("fundingRate")
        except Exception:
            pass
        try:
            oi = self.open_interest(symbol)
            meta["open_interest"] = oi.get("openInterest") or oi.get("sumOpenInterest") or oi.get("amount")
        except Exception:
            pass
        try:
            ratio = self.long_short_ratio(symbol)
            meta["long_short_ratio"] = ratio.get("longShortRatio") or ratio.get("longShortAccountRatio")
        except Exception:
            pass
        return meta
