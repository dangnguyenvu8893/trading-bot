from __future__ import annotations

from dataclasses import asdict, replace

from trading_bot.bingx.market import BingXMarket
from trading_bot.config import BotConfig
from trading_bot.journal.store import Journal
from trading_bot.notify.openclaw import Notifier
from trading_bot.reviewer import TradingAgentsReviewer
from trading_bot.scoring.engine import score_symbol


class Scanner:
    def __init__(self, config: BotConfig | None = None):
        self.config = config or BotConfig()
        self.market = BingXMarket()
        self.journal = Journal(self.config)
        self.notifier = Notifier(self.config)
        self.reviewer = TradingAgentsReviewer(self.config)

    def _review_top(self, results: list, top_n: int = 5) -> list:
        if not self.reviewer.is_available():
            return results
        reviewed = []
        for index, plan in enumerate(results):
            if index >= top_n:
                reviewed.append(plan)
                continue
            try:
                review = self.reviewer.review(plan)
                action = str(review.get("action", plan.action)).upper()
                confidence = float(review.get("confidence", 50))
                thesis_component = max(0.0, min(100.0, float(review.get("thesis_score", confidence))))
                adjustment = min(5.0, max(-10.0, (confidence - 50.0) / 10.0))
                new_score = max(0.0, min(100.0, plan.final_entry_score + adjustment))
                blockers = list(plan.blockers)
                risk_flags = review.get("risk_flags") or []
                if action == "REJECT":
                    blockers.append("tradingagents_reject")
                reviewed.append(
                    replace(
                        plan,
                        final_entry_score=round(new_score, 2),
                        action="PLACE_LIMIT" if action == "APPROVE" and not blockers and new_score >= self.config.min_entry_score else ("REJECT" if action == "REJECT" else plan.action),
                        reason=str(review.get("reasoning") or plan.reason),
                        blockers=blockers,
                        score_groups={**plan.score_groups, "tradingagents_review": thesis_component, "tradingagents_confidence": confidence, "tradingagents_risk_flags": len(risk_flags)},
                    )
                )
                self.journal.append("tradingagents_reviews", {"symbol": plan.symbol, "review": review, "pre_score": plan.final_entry_score, "post_score": new_score})
            except Exception as exc:
                self.journal.append("tradingagents_reviews", {"symbol": plan.symbol, "error": str(exc), "pre_score": plan.final_entry_score})
                reviewed.append(plan)
        reviewed.sort(key=lambda p: p.final_entry_score, reverse=True)
        return reviewed

    def scan(self, mode: str = "light", notify: bool = False) -> list:
        symbols = self.config.symbols if mode != "primary_only" else self.config.primary_symbols
        results = []
        for symbol in symbols:
            try:
                ticker = self.market.ticker(symbol)
                depth = self.market.depth(symbol, limit=20)
                klines = self.market.klines(symbol, interval="15m", limit=120)
                plan = score_symbol(symbol, ticker, depth, klines, self.config)
            except Exception as exc:
                plan = None
                self.journal.append("scanner_errors", {"symbol": symbol, "error": str(exc), "mode": mode})
            if plan:
                results.append(plan)
                self.journal.append("signals", {**asdict(plan), "scan_mode": mode})
        results.sort(key=lambda p: p.final_entry_score, reverse=True)
        if mode in {"deep", "execution_select"}:
            results = self._review_top(results, top_n=5)
        if notify:
            actionable = [p for p in results[:5] if p.action == "PLACE_LIMIT"]
            if actionable:
                lines = [f"[trading] High-score candidates ({mode})"]
                for p in actionable:
                    lines.append(f"{p.symbol} {p.side} score={p.final_entry_score} entry={p.entry} SL={p.stop_loss} TP={p.take_profits[:3]} fill={p.fill_probability_pct}%")
                self.notifier.send("\n".join(lines))
        return results
