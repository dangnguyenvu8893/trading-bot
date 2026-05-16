from __future__ import annotations

from dataclasses import asdict

from trading_bot.config import BotConfig
from trading_bot.journal.store import Journal
from trading_bot.notify.openclaw import Notifier
from trading_bot.scanner import Scanner


class DailyReview:
    def __init__(self, config: BotConfig | None = None):
        self.config = config or BotConfig()
        self.journal = Journal(self.config)
        self.notifier = Notifier(self.config)

    def run(self, notify: bool = False) -> dict:
        # Placeholder until execution journal exists; still useful for scanner health.
        result = {
            "review_type": "daily",
            "status": "planning_phase_review",
            "message": "Daily review placeholder: execution PnL not available until Phase 2 orders are enabled.",
        }
        self.journal.append("daily_reviews", result)
        if notify:
            self.notifier.send("[trading] Daily review recorded. Execution PnL unavailable until Phase 2 orders are enabled.")
        return result
