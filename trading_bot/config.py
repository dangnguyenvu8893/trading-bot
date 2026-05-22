from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(".env"))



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
    journal_dir: Path = Path(os.getenv("TRADING_BOT_JOURNAL_DIR", "data/journal"))
    state_dir: Path = Path(os.getenv("TRADING_BOT_STATE_DIR", "data/execution/vst"))
    openclaw_target: str = os.getenv("OPENCLAW_NOTIFY_TARGET", "channel:1504852470831120404")
    base_risk_pct: float = float(os.getenv("TRADING_BOT_BASE_RISK_PCT", "0.0025"))
    max_risk_pct: float = float(os.getenv("TRADING_BOT_MAX_RISK_PCT", "0.005"))
    daily_profit_target_pct: float = float(os.getenv("TRADING_BOT_DAILY_PROFIT_TARGET_PCT", "0.05"))
    min_entry_score: float = float(os.getenv("TRADING_BOT_MIN_ENTRY_SCORE", "82"))
    max_active_margin_pct: float = float(os.getenv("TRADING_BOT_MAX_ACTIVE_MARGIN_PCT", "1.00"))
    target_margin_per_entry_pct: float = float(os.getenv("TRADING_BOT_TARGET_MARGIN_PER_ENTRY_PCT", "0.033"))
    target_active_slots: int = int(os.getenv("TRADING_BOT_TARGET_ACTIVE_SLOTS", "30"))
    scan_universe_limit: int = int(os.getenv("TRADING_BOT_SCAN_UNIVERSE_LIMIT", "300"))
    tradingagents_review_top: int = int(os.getenv("TRADING_BOT_TRADINGAGENTS_REVIEW_TOP", "100"))
    tradingagents_workers: int = int(os.getenv("TRADING_BOT_TRADINGAGENTS_WORKERS", "4"))
    rebalance_max_replacements: int = int(os.getenv("TRADING_BOT_REBALANCE_MAX_REPLACEMENTS", "100"))
    use_bingx_contract_universe: bool = _bool("TRADING_BOT_USE_BINGX_CONTRACT_UNIVERSE", True)
    min_best_entry_score: float = float(os.getenv("TRADING_BOT_MIN_BEST_ENTRY_SCORE", "90"))
    max_leverage: int = int(os.getenv("TRADING_BOT_MAX_LEVERAGE", "5"))
    stale_limit_cancel_score: float = float(os.getenv("TRADING_BOT_STALE_LIMIT_CANCEL_SCORE", "15"))
    stale_limit_distance_pct: float = float(os.getenv("TRADING_BOT_STALE_LIMIT_DISTANCE_PCT", "1.5"))
    stale_limit_min_age_minutes: float = float(os.getenv("TRADING_BOT_STALE_LIMIT_MIN_AGE_MINUTES", "50"))
    rebalance_min_score_improvement: float = float(os.getenv("TRADING_BOT_REBALANCE_MIN_SCORE_IMPROVEMENT", "2"))
    rebalance_min_candidate_score: float = float(os.getenv("TRADING_BOT_REBALANCE_MIN_CANDIDATE_SCORE", "85"))
    auto_entry_min_candidate_score: float = float(os.getenv("TRADING_BOT_AUTO_ENTRY_MIN_CANDIDATE_SCORE", "85"))
    hard_entry_min_best_score: float = float(os.getenv("TRADING_BOT_HARD_ENTRY_MIN_BEST_SCORE", "80"))
    hard_entry_min_rr: float = float(os.getenv("TRADING_BOT_HARD_ENTRY_MIN_RR", "2"))
    hard_entry_min_stop_pct: float = float(os.getenv("TRADING_BOT_HARD_ENTRY_MIN_STOP_PCT", "0.20"))
    hard_entry_max_stop_pct: float = float(os.getenv("TRADING_BOT_HARD_ENTRY_MAX_STOP_PCT", "1.20"))
    hard_entry_max_anchor_distance_pct: float = float(os.getenv("TRADING_BOT_HARD_ENTRY_MAX_ANCHOR_DISTANCE_PCT", "0.20"))
    bingx_min_request_interval_sec: float = float(os.getenv("TRADING_BOT_BINGX_MIN_REQUEST_INTERVAL_SEC", "0.35"))
    bingx_max_retries: int = int(os.getenv("TRADING_BOT_BINGX_MAX_RETRIES", "2"))
    bingx_rate_limit_sleep_sec: float = float(os.getenv("TRADING_BOT_BINGX_RATE_LIMIT_SLEEP_SEC", "60"))

    @property
    def base_url(self) -> str:
        if self.trading_env == "real":
            return self.bingx_real_base_url
        return "https://open-api-vst.bingx.com"

    @property
    def api_key(self) -> str:
        if self.trading_env == "real":
            return os.getenv("BINGX_REAL_API_KEY", os.getenv("BINGX_API_KEY", os.getenv("BINGX_DEMO_API_KEY", "")))
        return os.getenv("BINGX_DEMO_API_KEY", os.getenv("BINGX_API_KEY", ""))

    @property
    def secret_key(self) -> str:
        if self.trading_env == "real":
            return os.getenv("BINGX_REAL_SECRET_KEY", os.getenv("BINGX_SECRET_KEY", os.getenv("BINGX_DEMO_SECRET_KEY", "")))
        return os.getenv("BINGX_DEMO_SECRET_KEY", os.getenv("BINGX_SECRET_KEY", ""))
