from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, replace
from typing import Callable, Iterable

from trading_bot.bingx.account import BingXAccount
from trading_bot.bingx.client import BingXClient
from trading_bot.bingx.market import BingXMarket
from trading_bot.config import BotConfig
from trading_bot.journal.store import Journal
from trading_bot.market_groups import GROUP_ORDER, market_group
from trading_bot.notify.openclaw import Notifier
from trading_bot.reviewer import TradingAgentsReviewer
from trading_bot.scoring.engine import score_symbol


def _float_or(value, fallback: float) -> float:
    try:
        if value is None or value == "":
            return fallback
        return float(value)
    except Exception:
        return fallback

def _tp_or(value, fallback: list[float]) -> list[float]:
    if isinstance(value, list):
        out = []
        for item in value[:3]:
            try:
                out.append(float(item))
            except Exception:
                pass
        if out:
            while len(out) < 3:
                out.append(out[-1])
            return out
    return fallback


class Scanner:
    def _contract_symbols(self) -> list[str]:
        if not self.config.use_bingx_contract_universe:
            return []
        try:
            contracts = self.market.contracts()
        except Exception as exc:
            self.journal.append("scanner_errors", {"symbol": "CONTRACTS", "error": str(exc), "mode": "contracts"})
            return []
        grouped: dict[str, list[str]] = {}
        seen = set()
        for item in contracts:
            symbol = str(item.get("symbol") or item.get("contract") or "").upper()
            if not symbol or symbol in seen:
                continue
            if not symbol.endswith("-USDT"):
                continue
            if str(item.get("apiStateOpen", "")).lower() != "true" or str(item.get("apiStateClose", "")).lower() != "true":
                continue
            if int(item.get("status") or 0) != 1:
                continue
            seen.add(symbol)
            grouped.setdefault(market_group(symbol), []).append(symbol)

        symbols = []
        while len(symbols) < self.config.scan_universe_limit and grouped:
            progressed = False
            ordered_groups = [group for group in GROUP_ORDER if group in grouped] + sorted(group for group in grouped if group not in GROUP_ORDER)
            for group in ordered_groups:
                if len(symbols) >= self.config.scan_universe_limit:
                    break
                items = grouped.get(group) or []
                if not items:
                    grouped.pop(group, None)
                    continue
                symbols.append(items.pop(0))
                progressed = True
                if not items:
                    grouped.pop(group, None)
            if not progressed:
                break
        return symbols

    def __init__(self, config: BotConfig | None = None):
        self.config = config or BotConfig()
        self.market = BingXMarket()
        self.journal = Journal(self.config)
        self.notifier = Notifier(self.config)
        self.reviewer = TradingAgentsReviewer(self.config)
        self.portfolio_context = self._portfolio_context()

    def _parallel_map_top(self, plans: list, top_n: int, fn: Callable[[int, object], object]) -> list:
        if top_n <= 0 or not plans:
            return list(plans)
        head = list(plans[:top_n])
        tail = list(plans[top_n:])
        workers = max(1, min(self.config.tradingagents_workers, len(head)))
        if workers == 1:
            return [fn(index, plan) for index, plan in enumerate(head)] + tail
        reviewed = [None] * len(head)
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {executor.submit(fn, index, plan): index for index, plan in enumerate(head)}
            for future in as_completed(futures):
                index = futures[future]
                reviewed[index] = future.result()
        return reviewed + tail

    def _portfolio_context(self) -> dict:
        try:
            account = BingXAccount()
            balance = account.balance()
            positions = account.positions()
            open_orders = account.open_orders()
            return {
                "portfolio_equity": _float_or(balance.get("equity") or balance.get("balance"), 0.0),
                "portfolio_used_margin": _float_or(balance.get("usedMargin"), 0.0),
                "portfolio_available_margin": _float_or(balance.get("availableMargin") or balance.get("available") or balance.get("availableBalance"), 0.0),
                "portfolio_positions": len(positions),
                "portfolio_open_orders": len(open_orders),
                "portfolio_active_symbols": ",".join(sorted({str(x.get("symbol", "")).upper() for x in positions + open_orders if str(x.get("symbol", "")).upper()})),
            }
        except Exception:
            return {}

    def _review_top(self, results: list, top_n: int = 5, *, require_approval: bool = False) -> list:
        if not self.reviewer.is_available():
            return results
        def review_one(index, plan):
            try:
                review = TradingAgentsReviewer(self.config).review(plan)
                review_action = str(review.get("action", "APPROVE")).upper()
                confidence = float(review.get("confidence", 50))
                thesis_component = max(0.0, min(100.0, float(review.get("thesis_score", confidence))))
                adjustment = min(5.0, max(-10.0, (confidence - 50.0) / 10.0))
                new_score = max(0.0, min(100.0, plan.final_entry_score + adjustment))
                blockers = []
                risk_flags = review.get("risk_flags") or []
                if review_action == "REJECT":
                    blockers.append("tradingagents_reject")
                reviewed_plan = replace(
                    plan,
                    final_entry_score=round(new_score, 2),
                    entry=round(_float_or(review.get("recommended_limit"), plan.entry), 8) if review_action == "ADJUST" else plan.entry,
                    stop_loss=round(_float_or(review.get("recommended_stop"), plan.stop_loss), 8) if review_action == "ADJUST" else plan.stop_loss,
                    take_profits=[round(x, 8) for x in _tp_or(review.get("recommended_tp"), plan.take_profits)] if review_action == "ADJUST" else plan.take_profits,
                    reason=str(review.get("reasoning") or plan.reason),
                    blockers=blockers,
                    score_groups={**plan.score_groups, "tradingagents_review": thesis_component, "tradingagents_confidence": confidence, "tradingagents_risk_flags": len(risk_flags), "zone_strength": review.get("zone_strength", 0) or 0, "selected_zone": review.get("selected_zone", ""), "tradingagents_action": review_action},
                )
                self.journal.append("tradingagents_reviews", {"symbol": plan.symbol, "review": review, "pre_score": plan.final_entry_score, "post_score": new_score})
                return reviewed_plan
            except Exception as exc:
                self.journal.append("tradingagents_reviews", {"symbol": plan.symbol, "error": str(exc), "pre_score": plan.final_entry_score})
                return plan

        reviewed = self._parallel_map_top(results, top_n, review_one)
        reviewed.sort(key=lambda p: p.final_entry_score, reverse=True)
        return reviewed


    def _scan_one_symbol(self, symbol: str, mode: str):
        try:
            market = BingXMarket(BingXClient(self.config))
            ticker = market.ticker(symbol)
            depth = market.depth(symbol, limit=20)
            klines = market.klines(symbol, interval="15m", limit=120)
            klines_1h = market.klines(symbol, interval="1h", limit=120)
            klines_4h = market.klines(symbol, interval="4h", limit=120)
            market_meta = market.market_meta(symbol)
            plan = score_symbol(symbol, ticker, depth, klines, self.config, klines_1h=klines_1h, klines_4h=klines_4h, market_meta=market_meta)
            if self.portfolio_context:
                plan = replace(plan, score_groups={**plan.score_groups, **self.portfolio_context})
            return plan
        except Exception as exc:
            self.journal.append("scanner_errors", {"symbol": symbol, "error": str(exc), "mode": mode})
            return None

    def _scan_symbols(self, symbols: Iterable[str], mode: str) -> list:
        symbol_list = list(symbols)
        if not symbol_list:
            return []
        workers = max(1, min(self.config.tradingagents_workers, len(symbol_list)))
        results = []
        if workers == 1:
            results = [plan for symbol in symbol_list if (plan := self._scan_one_symbol(symbol, mode))]
        else:
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = [executor.submit(self._scan_one_symbol, symbol, mode) for symbol in symbol_list]
                for future in as_completed(futures):
                    plan = future.result()
                    if plan:
                        results.append(plan)
        results.sort(key=lambda p: p.final_entry_score, reverse=True)
        return results


    def _diverse_top(self, plans: list, limit: int) -> list:
        grouped: dict[str, list] = {}
        for plan in plans:
            grouped.setdefault(market_group(plan.symbol), []).append(plan)
        out = []
        while len(out) < limit and grouped:
            progressed = False
            ordered_groups = [group for group in GROUP_ORDER if group in grouped] + sorted(group for group in grouped if group not in GROUP_ORDER)
            for group in ordered_groups:
                if len(out) >= limit:
                    break
                items = grouped.get(group) or []
                if not items:
                    grouped.pop(group, None)
                    continue
                out.append(items.pop(0))
                progressed = True
                if not items:
                    grouped.pop(group, None)
            if not progressed:
                break
        return out

    def _debate_top(self, results: list, top_n: int = 10) -> list:
        if not self.reviewer.is_available():
            return results
        def debate_one(index, plan):
            try:
                review = TradingAgentsReviewer(self.config).debate(plan)
                debate_score = max(0.0, min(100.0, float(review.get("debate_score", review.get("confidence", 50)))))
                quality = max(0.0, min(100.0, float(review.get("entry_quality", debate_score))))
                risk = max(0.0, min(100.0, float(review.get("risk_quality", debate_score))))
                zone = max(0.0, min(100.0, float(review.get("zone_strength", plan.score_groups.get("zone_entry_score", quality)))))
                review_action = str(review.get("action", "APPROVE")).upper()
                blockers = []
                if review_action == "REJECT":
                    blockers.append("debate_reject")

                selected_index = None
                try:
                    selected_index = int(review.get("selected_entry_index"))
                except Exception:
                    selected_index = None
                selected_candidate = plan.entry_candidates[selected_index] if selected_index is not None and 0 <= selected_index < len(plan.entry_candidates) else None
                base_entry = _float_or((selected_candidate or {}).get("entry"), plan.entry)
                base_stop = _float_or((selected_candidate or {}).get("stop_loss"), plan.stop_loss)
                recommended_entry = _float_or(review.get("recommended_limit"), base_entry)
                recommended_stop = _float_or(review.get("recommended_stop"), base_stop)
                candidate_anchor = base_entry if base_entry > 0 else plan.entry
                adjustment_distance_pct = abs(recommended_entry - candidate_anchor) / candidate_anchor * 100 if candidate_anchor else 99.0
                use_recommendation = review_action in {"APPROVE", "ADJUST", "WAIT"} and adjustment_distance_pct <= 0.35
                if review_action == "ADJUST" and not use_recommendation:
                    blockers.append("tradingagents_adjustment_far_from_candidate")
                final_entry = recommended_entry if use_recommendation else base_entry
                final_stop = recommended_stop if use_recommendation else base_stop
                final_tps = _tp_or(review.get("recommended_tp"), plan.take_profits) if use_recommendation else plan.take_profits
                final_rr = abs(final_tps[1] - final_entry) / abs(final_entry - final_stop) if len(final_tps) > 1 and final_entry != final_stop else plan.rr_to_tp2
                new_score = round(0.40 * debate_score + 0.30 * quality + 0.20 * zone + 0.10 * risk, 2)
                debated_plan = replace(
                    plan,
                    final_entry_score=new_score,
                    entry=round(final_entry, 8),
                    stop_loss=round(final_stop, 8),
                    take_profits=[round(x, 8) for x in final_tps],
                    rr_to_tp2=round(final_rr, 2),
                    blockers=blockers,
                    reason=str(review.get("reasoning") or plan.reason),
                    score_groups={**plan.score_groups, "pre_tradingagents_score": plan.final_entry_score, "debate_score": debate_score, "debate_entry_quality": quality, "debate_zone_strength": zone, "debate_risk_quality": risk, "tradingagents_action": review_action, "tradingagents_selected_entry_index": selected_index if selected_index is not None else -1, "tradingagents_adjustment_distance_pct": round(adjustment_distance_pct, 4), "tradingagents_entry_scores": review.get("entry_scores", []), "tradingagents_selected_zone": review.get("selected_zone", "")},
                )
                self.journal.append("tradingagents_debates", {"symbol": plan.symbol, "review": review, "pre_score": plan.final_entry_score, "post_score": new_score})
                return debated_plan
            except Exception as exc:
                self.journal.append("tradingagents_debates", {"symbol": plan.symbol, "error": str(exc), "pre_score": plan.final_entry_score})
                return plan

        debated = self._parallel_map_top(results, top_n, debate_one)
        debated.sort(key=lambda p: p.final_entry_score, reverse=True)
        return debated


    def scan_light_debate(self, *, notify: bool = False, universe_limit: int | None = None, light_limit: int = 10) -> dict:
        symbols = self._contract_symbols()
        if universe_limit:
            symbols = symbols[:universe_limit]
        scanned = self._scan_symbols(symbols, "light")
        light = self._diverse_top(scanned, light_limit)
        debated = self._debate_top(light, top_n=len(light))[:light_limit]
        actionable = [p for p in debated if not p.blockers]
        result = {
            "light_top10": light,
            "debate_top10": debated,
            "best": actionable[0] if actionable else (debated[0] if debated else None),
        }
        self.journal.append("candidate_light_debate", {k: ([asdict(x) for x in v] if isinstance(v, list) else (asdict(v) if v else None)) for k, v in result.items()})
        if notify and result["best"]:
            p = result["best"]
            self.notifier.send(f"[trading] Best light/debate entry: {p.symbol} {p.side} score={p.final_entry_score} entry={p.entry} SL={p.stop_loss} TP={p.take_profits[:3]} blockers={p.blockers}")
        return result

    def scan_pipeline(self, *, notify: bool = False, universe_limit: int | None = None, light_limit: int = 20, deep_limit: int = 10) -> dict:
        symbols = self._contract_symbols()
        if universe_limit:
            symbols = symbols[:universe_limit]
        scanned = self._scan_symbols(symbols, "light")
        light = self._diverse_top(scanned, light_limit)
        deep = self._review_top(light, top_n=min(len(light), deep_limit), require_approval=False)[:deep_limit]
        execution = self._review_top(deep, top_n=len(deep), require_approval=True)[:deep_limit]
        debated = self._debate_top(execution, top_n=len(execution))[:deep_limit]
        actionable = [p for p in debated if not p.blockers]
        result = {
            "light_top20": light,
            "deep_top10": deep,
            "execution_top10": execution,
            "debate_top10": debated,
            "best": actionable[0] if actionable else (debated[0] if debated else None),
        }
        self.journal.append("candidate_pipeline", {k: ([asdict(x) for x in v] if isinstance(v, list) else (asdict(v) if v else None)) for k, v in result.items()})
        if notify and result["best"]:
            p = result["best"]
            self.notifier.send(f"[trading] Best debated entry: {p.symbol} {p.side} score={p.final_entry_score} entry={p.entry} SL={p.stop_loss} TP={p.take_profits[:3]} blockers={p.blockers}")
        return result

    def scan(self, mode: str = "light", notify: bool = False) -> list:
        symbols = self._contract_symbols()
        results = self._scan_symbols(symbols, mode)
        if mode in {"deep", "execution_select"}:
            results = self._review_top(results, top_n=min(10, len(results)), require_approval=mode == "execution_select")
        if notify:
            actionable = [p for p in results[:5] if not p.blockers]
            if actionable:
                lines = [f"[trading] High-score candidates ({mode})"]
                for p in actionable:
                    lines.append(f"{p.symbol} {p.side} score={p.final_entry_score} entry={p.entry} SL={p.stop_loss} TP={p.take_profits[:3]} fill={p.fill_probability_pct}%")
                self.notifier.send("\n".join(lines))
        return results
