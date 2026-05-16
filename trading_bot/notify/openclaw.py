from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from trading_bot.config import BotConfig
from trading_bot.journal.store import utc_now


class Notifier:
    def __init__(self, config: BotConfig | None = None):
        self.config = config or BotConfig()

    def send(self, message: str) -> None:
        subprocess.run(
            ["openclaw", "message", "send", "--channel", "discord", "--target", self.config.openclaw_target, "--message", message],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def event(self, *, event_type: str, severity: str, title: str, summary: str, evidence: dict[str, Any] | None = None) -> None:
        outbox = Path(".openclaw/outbox/events.jsonl")
        outbox.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "project": "trading",
            "ts": utc_now(),
            "type": event_type,
            "severity": severity,
            "symbol": evidence.get("symbol", "SYSTEM") if evidence else "SYSTEM",
            "title": title,
            "summary": summary,
            "action": "Secretary: notify user.",
            "evidence": evidence or {},
            "dedupe_key": f"{event_type}:{utc_now()}",
        }
        with outbox.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")
