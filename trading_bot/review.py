from __future__ import annotations

import json
from pathlib import Path

from trading_bot.config import BotConfig
from trading_bot.journal.store import Journal
from trading_bot.notify.openclaw import Notifier
from trading_bot.reviewer import TradingAgentsReviewer

class DailyReview:
    def __init__(self, config: BotConfig | None = None):
        self.config = config or BotConfig()
        self.journal = Journal(self.config)
        self.notifier = Notifier(self.config)
        self.reviewer = TradingAgentsReviewer(self.config)

    def _tail_jsonl(self, name: str, limit: int = 80) -> list[dict]:
        path = self.config.journal_dir / f"{name}.jsonl"
        if not path.exists():
            return []
        rows = []
        for line in path.read_text(encoding="utf-8").splitlines()[-limit:]:
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
        return rows

    def _fallback_lessons(self, payload: dict, error: str) -> dict:
        execution_events = payload.get("execution_events") or []
        monitor_events = payload.get("monitor_events") or []
        rebalances = payload.get("limit_rebalance") or []
        debates = payload.get("tradingagents_debates") or []
        failed_rebalances = [r for r in rebalances if str(r.get("decision", "")).startswith("NO_")]
        return {
            "summary": "Daily LLM lesson review failed; rule-based fallback captured latest bot state.",
            "keep_rules": [
                "Keep using TradingAgents debate before trade-affecting entry and rebalance decisions.",
                "Keep comparing candidate_quality against pending adjusted score before replacing limits.",
            ],
            "avoid_patterns": [
                "Do not mark daily review fully healthy when the lesson LLM returns empty or non-JSON output.",
            ],
            "prompt_additions": [
                "If no clear lesson exists, return valid JSON with empty arrays instead of blank text.",
            ],
            "symbols_to_watch": sorted({str(d.get("symbol")) for d in debates[-20:] if d.get("symbol")}),
            "risk_notes": [
                f"execution_events={len(execution_events)} monitor_events={len(monitor_events)} rebalances={len(rebalances)} failed_rebalances={len(failed_rebalances)}",
                f"daily_lessons_error={error}",
            ],
            "fallback": True,
        }

    def run(self, notify: bool = False) -> dict:
        payload = {
            "execution_events": self._tail_jsonl("execution_events", 80),
            "monitor_events": self._tail_jsonl("monitor_events", 80),
            "limit_rebalance": self._tail_jsonl("limit_rebalance", 40),
            "candidate_light_debate": self._tail_jsonl("candidate_light_debate", 20),
            "tradingagents_debates": self._tail_jsonl("tradingagents_debates", 80),
        }
        status = "completed"
        try:
            lessons = self.reviewer.daily_lessons(payload)
        except Exception as exc:
            status = "degraded"
            lessons = self._fallback_lessons(payload, str(exc))
        result = {"review_type": "daily", "status": status, "lessons": lessons}
        self.journal.append("daily_reviews", result)
        lessons_path = self.config.journal_dir / "tradingagents_daily_lessons.json"
        lessons_path.write_text(json.dumps(lessons, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
        if notify:
            summary = lessons.get("summary") if isinstance(lessons, dict) else str(lessons)
            self.notifier.send(f"[trading] Daily TradingAgents review\n{summary}")
        return result
