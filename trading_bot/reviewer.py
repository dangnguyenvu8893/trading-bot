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
            "Return strict JSON only with keys: action, confidence, thesis_score, zone_strength, selected_zone, recommended_limit, recommended_stop, "
            "recommended_tp, max_risk_multiplier, risk_flags, invalidation, reasoning. "
            "Action must be one of APPROVE, WAIT, ADJUST, REJECT. "
            "Score relative quality and choose whether this candidate is tradable. Do not reject solely because HTF zone or rejection confirmation is missing. Recommend SL/TP and risk flags when useful.\n\n"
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

    def debate(self, plan: EntryPlan) -> dict[str, Any]:
        provider = self.ta_config["llm_provider"]
        client = create_llm_client(provider=provider, model=self.ta_config["deep_think_llm"], base_url=self.ta_config.get("backend_url"))
        llm = client.get_llm()
        prompt = (
            "You are a compact TradingAgents debate panel scoring a crypto perpetual futures entry. "
            "Simulate four roles internally: Bull Researcher, Bear Researcher, Risk Manager, Portfolio Manager. "
            "Return strict JSON only with keys: action, debate_score, entry_quality, risk_quality, zone_strength, selected_zone, "
            "recommended_limit, recommended_stop, recommended_tp, max_risk_multiplier, blockers, reasoning. "
            "Action must be APPROVE, WAIT, ADJUST, or REJECT. Prefer entries aligned with the selected support/resistance zone, strong structure, clean invalidation, and good risk/reward. "
            "Do not reject solely because HTF zone or rejection confirmation is missing. Only reject if TradingAgents debate decides this candidate is worse than keeping capital free. "
            "Multi TP must be realistic; keep or adjust supplied TP ladder.\n\n"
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
                    "blockers": plan.blockers,
                    "reason": plan.reason,
                    "entry_candidates": plan.entry_candidates,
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
            raise ValueError(f"Debate returned non-JSON: {text[:500]}")
        return json.loads(text[start : end + 1])

    def daily_lessons(self, payload: dict[str, Any]) -> dict[str, Any]:
        provider = self.ta_config["llm_provider"]
        client = create_llm_client(provider=provider, model=self.ta_config["deep_think_llm"], base_url=self.ta_config.get("backend_url"))
        llm = client.get_llm()
        prompt = (
            "You are TradingAgents doing a daily journal review for a crypto perpetual bot. "
            "Extract lessons that should improve future TradingAgents debate prompts and ranking. "
            "Return strict JSON only with keys: summary, keep_rules, avoid_patterns, prompt_additions, symbols_to_watch, risk_notes. "
            "Do not invent PnL. Use only supplied journal data.\n\n"
            + json.dumps(payload, ensure_ascii=False)
        )
        message = llm.invoke(prompt)
        content = getattr(message, "content", message)
        if isinstance(content, list):
            content = "\n".join(str(x) for x in content)
        text = str(content).strip()
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1:
            raise ValueError(f"Daily lessons returned non-JSON: {text[:500]}")
        return json.loads(text[start : end + 1])

