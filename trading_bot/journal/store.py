from __future__ import annotations

from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from trading_bot.config import BotConfig


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Journal:
    def __init__(self, config: BotConfig | None = None):
        self.config = config or BotConfig()
        self.config.journal_dir.mkdir(parents=True, exist_ok=True)

    def append(self, name: str, event: dict[str, Any] | Any) -> None:
        if is_dataclass(event):
            payload = asdict(event)
        else:
            payload = dict(event)
        payload.setdefault("ts", utc_now())
        path = self.config.journal_dir / f"{name}.jsonl"
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")
