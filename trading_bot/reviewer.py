from __future__ import annotations

import json
from typing import Any

from tradingagents.default_config import DEFAULT_CONFIG
from tradingagents.llm_clients import create_llm_client

from trading_bot.config import BotConfig
from trading_bot.scoring.models import EntryPlan


class TradingAgentsReviewer:
    def __init__(self, config: BotConfig | None = None):
        self.bot_config = config or BotConfig()
        self.ta_config = DEFAULT_CONFIG.copy()
        self.ta_config["llm_provider"] = self.ta_config.get("llm_provider", "openai")
        self.ta_config["deep_think_llm"] = self.ta_config.get("deep_think_llm", "gpt-5.4")
        self.ta_config["quick_think_llm"] = self.ta_config.get("quick_think_llm", "gpt-5.4-mini")

    def is_available(self) -> bool:
        try:
            provider = self.ta_config["llm_provider"]
            create_llm_client(provider=provider, model=self.ta_config["quick_think_llm"], base_url=self.ta_config.get("backend_url"))
            return True
        except Exception:
            return False

    def review(self, plan: EntryPlan) -> dict[str, Any]:
        provider = self.ta_config["llm_provider"]
        client = create_llm_client(provider=provider, model=self.ta_config["quick_think_llm"], base_url=self.ta_config.get("backend_url"))
        llm = client.get_llm()
        prompt = (
            "You are reviewing a crypto perpetual futures setup for BingX. "
            "Return strict JSON only with keys: action, confidence, thesis_score, recommended_limit, recommended_stop, "
            "recommended_tp, max_risk_multiplier, risk_flags, invalidation, reasoning. "
            "Action must be one of APPROVE, WAIT, ADJUST, REJECT. "
            "Be conservative about hidden risk but do not reject clean setups without reason.\n\n"
            + json.dumps(
                {
                    "symbol": plan.symbol,
                    "side": plan.side,
                    "mode": plan.mode,
                    "current_price": plan.current_price,
                    "entry": plan.entry,
                    "stop_loss": plan.stop_loss,
                    "take_profits": plan.take_profits,
                    "tp_split": plan.tp_split,
                    "final_entry_score": plan.final_entry_score,
                    "score_groups": plan.score_groups,
                    "fill_probability_pct": plan.fill_probability_pct,
                    "rr_to_tp2": plan.rr_to_tp2,
                    "reason": plan.reason,
                },
                ensure_ascii=False,
            )
        )
        message = llm.invoke(prompt)
        content = getattr(message, "content", message)
        if isinstance(content, list):
            content = "\n".join(str(x) for x in content)
        text = str(content).strip()
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1:
            raise ValueError(f"Reviewer returned non-JSON: {text[:500]}")
        return json.loads(text[start : end + 1])
