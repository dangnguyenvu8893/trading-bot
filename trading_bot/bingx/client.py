from __future__ import annotations

import hashlib
import hmac
import re
import threading
import time
from typing import Any
from urllib.parse import urlencode

import requests

from trading_bot.config import BotConfig


class BingXError(RuntimeError):
    pass

_RATE_LOCK = threading.Lock()
_LAST_REQUEST_AT = 0.0

def _retry_after_seconds(message: str) -> float | None:
    match = re.search(r"\[([0-9]{13})\]", message)
    if not match:
        return None
    retry_at = int(match.group(1)) / 1000
    return max(0.0, retry_at - time.time())


class BingXClient:
    def __init__(self, config: BotConfig | None = None):
        self.config = config or BotConfig()
        self.session = requests.Session()

    def _throttle(self) -> None:
        global _LAST_REQUEST_AT
        interval = max(0.0, self.config.bingx_min_request_interval_sec)
        if interval <= 0:
            return
        with _RATE_LOCK:
            now = time.monotonic()
            wait = interval - (now - _LAST_REQUEST_AT)
            if wait > 0:
                time.sleep(wait)
                now = time.monotonic()
            _LAST_REQUEST_AT = now

    def _sleep_for_rate_limit(self, message: str, attempt: int) -> bool:
        if "109429" not in message and "Too many requests" not in message:
            return False
        wait = _retry_after_seconds(message)
        if wait is None:
            wait = self.config.bingx_rate_limit_sleep_sec
        wait = min(max(wait, 1.0), self.config.bingx_rate_limit_sleep_sec)
        if attempt >= self.config.bingx_max_retries:
            return False
        time.sleep(wait)
        return True

    def _sign(self, params: dict[str, Any]) -> str:
        query = urlencode([(k, v) for k, v in params.items() if v is not None], safe='{}":,')
        return hmac.new(self.config.secret_key.encode(), query.encode(), hashlib.sha256).hexdigest()

    def public_get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        for attempt in range(self.config.bingx_max_retries + 1):
            self._throttle()
            response = self.session.get(self.config.base_url.rstrip("/") + path, params=params or {}, timeout=20)
            response.raise_for_status()
            body = response.json()
            if body.get("code") == 0:
                return body.get("data")
            message = f"BingX public error code={body.get('code')} msg={body.get('msg')}"
            if self._sleep_for_rate_limit(message, attempt):
                continue
            raise BingXError(message)
        raise BingXError("BingX public request retries exhausted")

    def signed(self, method: str, path: str, params: dict[str, Any] | None = None) -> Any:
        if not self.config.api_key or not self.config.secret_key:
            raise BingXError("Missing BingX API credentials")
        url = self.config.base_url.rstrip("/") + path
        headers = {"X-BX-APIKEY": self.config.api_key}
        for attempt in range(self.config.bingx_max_retries + 1):
            payload = dict(params or {})
            payload.setdefault("timestamp", int(time.time() * 1000))
            payload.setdefault("recvWindow", self.config.recv_window)
            payload["signature"] = self._sign(payload)
            self._throttle()
            response = self.session.request(method.upper(), url, params=payload, headers=headers, timeout=20)
            response.raise_for_status()
            body = response.json()
            if body.get("code") == 0:
                return body.get("data")
            message = f"BingX signed error code={body.get('code')} msg={body.get('msg')}"
            if self._sleep_for_rate_limit(message, attempt):
                continue
            raise BingXError(message)
        raise BingXError("BingX signed request retries exhausted")
