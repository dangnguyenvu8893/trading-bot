from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(".env"))


def _csv(name: str, default: str) -> list[str]:
    raw = os.getenv(name, default)
    return [x.strip().upper() for x in raw.split(",") if x.strip()]


def _bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class BotConfig:
    trading_env: str = os.getenv("TRADING_ENV", "demo").lower()
    bingx_demo_base_url: str = os.getenv("BINGX_DEMO_BASE_URL", "https://open-api-vst.bingx.com")
    bingx_real_base_url: str = os.getenv("BINGX_REAL_BASE_URL", "https://open-api.bingx.com")
    recv_window: int = int(os.getenv("BINGX_RECV_WINDOW", os.getenv("BINGX_DEMO_RECV_WINDOW", "5000")))
    enable_vst_execution: bool = _bool("TRADING_BOT_ENABLE_VST_EXECUTION", False)
    enable_live_trading: bool = _bool("BINGX_ENABLE_LIVE_TRADING", False)
    primary_symbols: list[str] = field(default_factory=lambda: _csv("TRADING_BOT_PRIMARY_SYMBOLS", "BTC-USDT,ETH-USDT,XAUT-USDT"))
    secondary_symbols: list[str] = field(default_factory=lambda: _csv("TRADING_BOT_SECONDARY_SYMBOLS", "SOL-USDT,BNB-USDT,XRP-USDT,DOGE-USDT,ADA-USDT,LINK-USDT,AVAX-USDT,DOT-USDT,LTC-USDT,BCH-USDT,TRX-USDT,NEAR-USDT,ATOM-USDT,UNI-USDT,FIL-USDT,AAVE-USDT,APT-USDT"))
    avoid_symbols: list[str] = field(default_factory=lambda: _csv("TRADING_BOT_AVOID_SYMBOLS", "PEPE-USDT,WIF-USDT,BONK-USDT,FLOKI-USDT,1000SHIB-USDT,TIA-USDT,SEI-USDT,SUI-USDT,INJ-USDT,APT-USDT"))
    journal_dir: Path = Path(os.getenv("TRADING_BOT_JOURNAL_DIR", "data/journal"))
    state_dir: Path = Path(os.getenv("TRADING_BOT_STATE_DIR", "data/execution/vst"))
    openclaw_target: str = os.getenv("OPENCLAW_NOTIFY_TARGET", "channel:1504852470831120404")
    base_risk_pct: float = float(os.getenv("TRADING_BOT_BASE_RISK_PCT", "0.0025"))
    max_risk_pct: float = float(os.getenv("TRADING_BOT_MAX_RISK_PCT", "0.005"))
    min_entry_score: float = float(os.getenv("TRADING_BOT_MIN_ENTRY_SCORE", "82"))
    max_active_margin_pct: float = float(os.getenv("TRADING_BOT_MAX_ACTIVE_MARGIN_PCT", "0.50"))
    target_margin_per_entry_pct: float = float(os.getenv("TRADING_BOT_TARGET_MARGIN_PER_ENTRY_PCT", "0.10"))
    min_best_entry_score: float = float(os.getenv("TRADING_BOT_MIN_BEST_ENTRY_SCORE", "90"))
    max_leverage: int = int(os.getenv("TRADING_BOT_MAX_LEVERAGE", "5"))

    @property
    def base_url(self) -> str:
        if self.trading_env == "real":
            return self.bingx_real_base_url
        return "https://open-api-vst.bingx.com"

    @property
    def symbols(self) -> list[str]:
        seen = []
        for symbol in self.primary_symbols + self.secondary_symbols:
            if symbol not in self.avoid_symbols and symbol not in seen:
                seen.append(symbol)
        return seen

    @property
    def api_key(self) -> str:
        if self.trading_env == "real":
            return os.getenv("BINGX_REAL_API_KEY", os.getenv("BINGX_API_KEY", ""))
        return os.getenv("BINGX_DEMO_API_KEY", os.getenv("BINGX_API_KEY", ""))

    @property
    def secret_key(self) -> str:
        if self.trading_env == "real":
            return os.getenv("BINGX_REAL_SECRET_KEY", os.getenv("BINGX_SECRET_KEY", ""))
        return os.getenv("BINGX_DEMO_SECRET_KEY", os.getenv("BINGX_SECRET_KEY", ""))
