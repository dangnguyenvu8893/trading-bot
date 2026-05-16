"""Read-only BingX Swap market data for crypto derivatives analysis."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os
from typing import Any

import pandas as pd
import requests
from stockstats import StockDataFrame

from .api_cache import cached
from .rate_limiter import TokenBucket

BINGX_BUCKET = TokenBucket(rate=30, per=60, name="bingx_swap")

_INTERVAL = os.getenv("BINGX_KLINE_INTERVAL", "1h")
_BASE_URL = os.getenv("BINGX_MARKET_BASE_URL") or os.getenv("BINGX_DEMO_BASE_URL") or "https://open-api-vst.bingx.com"


def _is_swap_symbol(symbol: str) -> bool:
    return "-" in symbol and symbol.upper().endswith(("-USDT", "-USDC", "-USD"))


def _parse_date(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc)


@cached("bingx_swap")
def _request_klines(symbol: str, interval: str, limit: int = 200) -> list[dict[str, Any]]:
    BINGX_BUCKET.acquire()
    url = _BASE_URL.rstrip("/") + "/openApi/swap/v2/quote/klines"
    response = requests.get(
        url,
        params={"symbol": symbol.upper(), "interval": interval, "limit": limit},
        timeout=20,
    )
    response.raise_for_status()
    body = response.json()
    if body.get("code") != 0:
        raise RuntimeError(f"BingX klines error: code={body.get('code')} msg={body.get('msg')}")
    return body.get("data") or []


def _klines_frame(symbol: str, start_date: str | None = None, end_date: str | None = None, limit: int = 200) -> pd.DataFrame:
    rows = _request_klines(symbol, _INTERVAL, limit=limit)
    if not rows:
        raise RuntimeError(f"No BingX kline data returned for {symbol}")

    frame = pd.DataFrame(rows)
    frame["date"] = pd.to_datetime(frame["time"], unit="ms", utc=True)
    for column in ["open", "high", "low", "close", "volume"]:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame[["date", "open", "high", "low", "close", "volume"]].dropna()
    frame = frame.sort_values("date")

    if start_date:
        frame = frame[frame["date"] >= _parse_date(start_date)]
    if end_date:
        # Include whole end date for intraday futures candles.
        frame = frame[frame["date"] < _parse_date(end_date) + timedelta(days=1)]

    if frame.empty:
        raise RuntimeError(f"No BingX kline rows for {symbol} in requested date range")
    return frame


def get_swap_data(symbol: str, start_date: str, end_date: str) -> str:
    """Return BingX Swap OHLCV data as CSV text for TradingAgents tools."""
    if not _is_swap_symbol(symbol):
        raise ValueError(f"{symbol} does not look like a BingX swap symbol such as BTC-USDT")
    frame = _klines_frame(symbol, start_date, end_date, limit=500)
    header = (
        f"BingX Swap OHLCV for {symbol.upper()} ({_INTERVAL}, {_BASE_URL}). "
        "This is crypto perpetual futures market data, not equity fundamentals.\n"
    )
    return header + frame.to_csv(index=False)


def get_swap_indicator(symbol: str, indicator: str, curr_date: str, look_back_days: int = 30) -> str:
    """Return one technical indicator report for BingX Swap OHLCV data."""
    if not _is_swap_symbol(symbol):
        raise ValueError(f"{symbol} does not look like a BingX swap symbol such as BTC-USDT")
    end = _parse_date(curr_date)
    start = end - timedelta(days=max(look_back_days, 1))
    frame = _klines_frame(symbol, start.strftime("%Y-%m-%d"), curr_date, limit=500)
    stock = StockDataFrame.retype(frame.copy())
    key = indicator.strip().lower()
    try:
        values = stock[key]
    except Exception as exc:
        raise ValueError(f"Unsupported BingX indicator '{indicator}': {exc}") from exc
    out = pd.DataFrame({"date": frame["date"], key: values})
    out = out.dropna().tail(80)
    return f"BingX Swap indicator {key} for {symbol.upper()} ({_INTERVAL})\n" + out.to_csv(index=False)
