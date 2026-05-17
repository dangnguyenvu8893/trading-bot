from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class EntryPlan:
    symbol: str
    side: str
    mode: str
    current_price: float
    entry: float
    stop_loss: float
    take_profits: list[float]
    tp_split: list[float]
    final_entry_score: float
    score_groups: dict[str, float]
    fill_probability_pct: float
    rr_to_tp2: float
    risk_pct_equity: float
    blockers: list[str] = field(default_factory=list)
    action: str = "WAIT"
    reason: str = ""
    entry_candidates: list[dict[str, float | str]] = field(default_factory=list)
