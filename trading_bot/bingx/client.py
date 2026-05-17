from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any
from urllib.parse import urlencode

import requests

from trading_bot.config import BotConfig


class BingXError(RuntimeError):
    pass


class BingXClient:
    def __init__(self, config: BotConfig | None = None):
        self.config = config or BotConfig()
        self.session = requests.Session()

    def _sign(self, params: dict[str, Any]) -> str:
        query = urlencode([(k, v) for k, v in params.items() if v is not None], safe='{}":,')
        return hmac.new(self.config.secret_key.encode(), query.encode(), hashlib.sha256).hexdigest()

    def public_get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        response = self.session.get(self.config.base_url.rstrip("/") + path, params=params or {}, timeout=20)
        response.raise_for_status()
        body = response.json()
        if body.get("code") != 0:
            raise BingXError(f"BingX public error code={body.get('code')} msg={body.get('msg')}")
        return body.get("data")

    def signed(self, method: str, path: str, params: dict[str, Any] | None = None) -> Any:
        if not self.config.api_key or not self.config.secret_key:
            raise BingXError("Missing BingX API credentials")
        payload = dict(params or {})
        payload.setdefault("timestamp", int(time.time() * 1000))
        payload.setdefault("recvWindow", self.config.recv_window)
        signature = self._sign(payload)
        payload["signature"] = signature
        url = self.config.base_url.rstrip("/") + path
        headers = {"X-BX-APIKEY": self.config.api_key}
        response = self.session.request(method.upper(), url, params=payload, headers=headers, timeout=20)
        response.raise_for_status()
        body = response.json()
        if body.get("code") != 0:
            raise BingXError(f"BingX signed error code={body.get('code')} msg={body.get('msg')}")
        return body.get("data")
