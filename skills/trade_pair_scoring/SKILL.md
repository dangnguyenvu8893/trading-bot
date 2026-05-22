# Trade Pair Scoring Skill

Purpose: score BingX crypto/metal perpetual pairs, rank trade candidates, find high-quality entries, and use TradingAgents LLM as a strategy reviewer before any order is placed.

Scope: this skill belongs to `/Users/vudn/Documents/work/trading`. Keep scoring rules, trading notes, and code in this workspace.

## Code Source Of Truth

Use this code for current scanner/scoring:

```text
trading_bot/scoring/engine.py
trading_bot/scoring/models.py
trading_bot/scanner.py
trading_bot/reviewer.py
```

Run scanner with:

```bash
cd /Users/vudn/Documents/work/trading
uv run python -m trading_bot.cli scan --mode light --limit 20
uv run python -m trading_bot.cli scan --mode deep --limit 10
```

LLM backend is local 9router through OpenAI-compatible endpoint:

```text
TRADINGAGENTS_LLM_PROVIDER=ollama
TRADINGAGENTS_LLM_BACKEND_URL=http://127.0.0.1:20128/v1
TRADINGAGENTS_DEEP_THINK_LLM=gpt-5.5
TRADINGAGENTS_QUICK_THINK_LLM=gpt-5.5
```

Do not manually invent final scores in chat. Pull market data, run scanner/scoring code, then use TradingAgents review for zone quality and final entry approval.

## Strategy Profile

User profile changed on 2026-05-18.

Old profile:

```text
daily target = +0.25% equity
entry style = 15m swing trap / pullback entry
TP ladder = far RR targets
```

New profile:

```text
daily target = +5% equity
entry style = strong support/resistance zone trading with LLM review
priority = high profit potential + low chance of touching SL
```

Important: +5% daily target is a goal, not permission to force bad trades. Do not lower entry quality to reach target. Increase selectivity first, then use position sizing only when the setup quality is exceptional and risk rules pass.

## Required TradingAgents Role

TradingAgents LLM must review every trade-affecting decision. This is a hard user rule from 2026-05-19: always use TradingAgents to evaluate.

Applies to:

```text
- new entries
- deep scans
- auto-entry
- rebalance / cancel-replace
- refill after SL or TP
- direction flips
- manual trade recommendations
- post-loss reviews before allowing next trade
```

No TradingAgents evaluation => no execution, no refill, no replacement, no final trade recommendation. Read-only raw scans may list candidates, but must label them unapproved until TradingAgents reviews them.

TradingAgents LLM must review top candidates in `deep` / execution mode.

TradingAgents must answer these questions for each candidate:

```text
1. What are nearest 1h/4h resistance zones and support zones?
2. Which zone is strong enough to trade? strength 1-5.
3. Is proposed entry inside a strong zone or only near a weak 15m swing?
4. Is there stronger resistance/support beyond the planned SL that makes SL likely to be swept?
5. What rejection trigger is required before entry?
6. Where must SL be placed relative to the zone boundary?
7. Are TP targets realistic before nearest opposite zone/liquidity?
8. APPROVE / WAIT / ADJUST / REJECT.
```

Strict output from LLM reviewer should include:

```text
action
confidence
zone_strength
selected_zone
recommended_limit
recommended_stop
recommended_tp
max_risk_multiplier
risk_flags
invalidation
reasoning
```

Hard rule:

```text
No LLM approval => no automatic execution in deep/execution mode.
```

Exception: read-only scan may still list non-approved candidates with TradingAgents blockers.

## Zone-First Entry Rule

Primary anchor is 1h/4h structure. 15m is execution texture only.

```text
SHORT:
  trade only into strong resistance / supply zone
  prefer downtrend or bearish HTF context
  wait for rejection before entry
  SL must be above resistance zone high + buffer

LONG:
  trade only into strong support / demand zone
  prefer uptrend or bullish HTF context
  wait for rejection before entry
  SL must be below support zone low - buffer
```

Do not place blind limit orders only because price is near a 15m swing high/low. A 15m swing is not enough for the new profile.

## Zone Strength

Trade only zones with strength >= 4.

Score zone strength from:

```text
+ repeated 1h/4h swing highs/lows
+ high-volume rejection or displacement from zone
+ support/resistance flip
+ round-number confluence
+ zone caused large move away
+ same zone visible on both 1h and 4h
+ orderbook/liquidity confirms wall near zone
```

Meaning:

```text
strength 5 = main trade zone, normal risk allowed if rejection confirms
strength 4 = tradable, but scalp/fast TP1 preferred
strength 3 = watch only
strength 1-2 = ignore for entry
```

Stronger-zone guard:

```text
SHORT at strength 4 is invalid if a strength 5 resistance lies above and planned SL is below that strength 5 zone.
LONG at strength 4 is invalid if a strength 5 support lies below and planned SL is above that strength 5 zone.
```

This guard prevents the exact failure mode where price fills entry, sweeps SL, then reverses from the real strong zone.

## Rejection Confirmation

No blind limit in execution mode. Require rejection unless user explicitly asks for passive trap mode.

SHORT valid triggers:

```text
1. Price wicks into resistance zone and 15m closes below zone_low.
2. Bearish engulfing 15m inside zone.
3. Sweep above zone_high then close back below zone_mid.
4. Break of micro low after rejection candle.
```

LONG valid triggers:

```text
1. Price wicks into support zone and 15m closes above zone_high.
2. Bullish engulfing 15m inside zone.
3. Sweep below zone_low then close back above zone_mid.
4. Break of micro high after rejection candle.
```

If no rejection exists, action must be WAIT even when zone is strong.

## SL Rule

SL must be structural invalidation, not position-sizing convenience.

```text
SHORT SL = zone_high + max(0.15 * ATR_1h, 0.25 * zone_height, tick_buffer)
LONG SL  = zone_low  - max(0.15 * ATR_1h, 0.25 * zone_height, tick_buffer)
```

Never tighten SL to increase size. Resize quantity/leverage around structural SL.

Reject if:

```text
SL is inside the zone
SL is below stronger resistance for SHORT
SL is above stronger support for LONG
stop_distance_pct is too tight for current ATR/noise
stop_distance_pct is too wide to achieve valid R/R before opposite zone
```

## TP Rule

TP must be realistic before opposite liquidity/structure, not only mechanical far targets.

Default for new profile:

```text
TP1 = nearest realistic structure/liquidity target around 1R
TP2 = next structure target around 2R
TP3 = runner to next HTF level or trail around 4R
split = 60% / 25% / 15%
```

Rules:

```text
strength 4 zone: TP1 <= 1.0R, move SL to break-even after TP1
strength 5 zone with clear rejection: TP1 may be 1.2R, but default remains 1R
if nearest opposite zone is before 1R, skip trade
if fees/slippage erase expected edge, skip trade
```

Current code uses early-profit TP ladder 1R/2R/4R with 60/25/15 split.

## Daily Target 5% Profile

Daily target:

```text
daily_profit_target_pct = +5.0% equity
```

Mode definitions:

```text
DAILY_BUILD:
  daily_pnl < +5.0%
  seek only A-grade zone trades

DAILY_PROTECT:
  +5.0% <= daily_pnl < +6.0%
  protect day, only exceptional setups

DAILY_EXPANSION:
  daily_pnl >= +6.0%
  trade only surplus-risk setups; never give back below +5.0% floor
```

Risk note:

```text
5% daily profit requires stronger selectivity and better R capture, not random leverage increase.
```

Suggested risk gating for VST/demo only:

```text
A+ setup: zone_strength 5 + rejection + LLM confidence >= 80 + clean R/R => up to base risk
A setup: zone_strength 4/5 + rejection + confidence >= 70 => reduced risk
B setup: ranked only
```

Live trading still requires explicit fresh approval. These rules are for VST/demo unless user states otherwise.

## 2026-05-20 Regression Rule: Zone Beats Raw Swing

Today many shorts were lifted because entries were close to 15m swing highs even when the real resistance zone context was weak or not the best reversal area. Future scoring must preserve this rule:

```text
Do not reward raw 15m swing proximity as a primary edge.
Reward entry quality by selected 1h/4h support/resistance zone strength and entry proximity to that zone.
Strong + near zone > weak + near swing.
Weak zone + close swing = small bonus at most, never a top-rank reason by itself.
```

Regression tests that protect this lesson:

```text
tests/test_trading_bot_scoring.py::test_best_entry_candidate_prefers_strong_near_zone_over_raw_swing_anchor
tests/test_trading_bot_scoring.py::test_zone_strength_and_proximity_outrank_raw_swing_proximity
tests/test_trading_bot_scoring.py::test_quality_groups_persist_today_zone_first_lesson_fields
```

## Entry Candidate Score

New final score should be zone-first:

```text
final_entry_score =
  0.25 * htf_zone_quality
+ 0.20 * rejection_confirmation
+ 0.15 * sl_safety
+ 0.15 * realistic_profit_path
+ 0.10 * trend_context
+ 0.08 * liquidity_cost
+ 0.07 * TradingAgents_confidence
```

Definitions:

```text
htf_zone_quality:
  strength of 1h/4h zone, repeated touches, volume displacement, flip, round-number confluence

rejection_confirmation:
  wick rejection, engulfing, sweep reclaim/fail, micro-structure break

sl_safety:
  SL beyond zone boundary and not likely to be swept before real reversal zone

realistic_profit_path:
  TP1 reachable before opposite zone; path to TP2/TP3 not blocked by immediate structure

trend_context:
  EMA/trend helps direction but cannot override bad location

liquidity_cost:
  spread, depth, slippage, funding/fee burden

TradingAgents_confidence:
  LLM critique after seeing OHLCV/zones/current candidate
```

Execution threshold:

```text
Executable candidate requires:
  final_entry_score >= 88
  zone_strength >= 4
  rejection_confirmed = true
  LLM action in APPROVE or ADJUST with usable recommended_limit/SL
  no hard blockers

Non-executable candidate remains ranked only, with blockers explaining why.
```

## Current Known Strategy Bugs To Fix In Code

TradingAgents review on 2026-05-18 found:

```text
1. Code uses 15m swing anchor while new strategy needs 1h/4h zones.
2. Bot can place entry below true strong resistance; SL gets swept before reversal.
3. TP1 above 1R is too far for strength-4 entries and weak confirmation.
4. Old docs/code disagreed about TP ladder; current default is 1R/2R/4R.
5. Trend filter is only bias, not entry trigger.
```

Examples from review:

```text
ETH-USDT:
  strength 4 resistance = 2148-2158
  strength 5 resistance = 2176-2197
  bot entry 2152-2160 with SL 2168.4 is too early for swing short because SL is below strength-5 resistance

BTC-USDT:
  strength 4 resistance = 77450-77780
  strength 5 resistance = 78200-78570
  bot entry 77643-77883 is scalp-only after rejection, not strong-zone swing

XAUT-USDT:
  resistance = 4574-4588 and 4598-4615
  long near resistance is wrong unless support reclaim is confirmed and TP1 comes before resistance
```

## Required Implementation Plan

Update code in this order:

```text
1. Add zone detector from 1h/4h pivots and displacement candles.
2. Add zone_strength and selected_zone to EntryPlan/score_groups.
3. Add rejection detector from 15m candles.
4. Change scoring formula to zone-first weights.
5. Change TradingAgentsReviewer prompt to require zone critique and recommended entry/SL/TP.
6. Make execution mode require LLM approval and rejection confirmation.
7. Use structure-aware early-profit TP1 around 1R; default split 60/25/15.
8. Add stronger-zone guard so SL is not placed before true HTF zone.
9. Add daily target config = 5% and update skill docs mentioning old 0.25%.
10. Add tests for ETH/BTC/XAUT examples above.
```

## Safety Constraints

Do not chase target.

```text
No trade is better than low-quality trade.
Do not increase leverage just because daily target is far away.
Do not trade mid-range unless LLM identifies a clean continuation structure.
Do not let old pending limits remain if zone thesis is invalidated.
```

## Tests

After implementation, run:

```bash
uv run pytest tests/test_trading_bot_scoring.py tests/test_trading_bot_execution.py
```

## TradingAgents Audit Of Old Criteria

TradingAgents audited the old criteria on 2026-05-18. Treat this section as the cleanup list. Do not reintroduce removed rules unless the user explicitly asks for an old swing-trap mode.

### Removed Rules

Remove these old rules from entry/execution decisions:

```text
1. 15m swing as main anchor.
   Reason: 15m swings are often swept before price reverses from real 1h/4h zones.
   Replacement: 1h/4h support/resistance zones are anchor; 15m is trigger only.

2. Blind passive swing-trap limit.
   Reason: blind limits often fill during breakout/sweep, before rejection confirms.
   Replacement: execution requires rejection confirmation and TradingAgents approval.

3. Trend hard filter.
   Reason: EMA trend is context, not trigger. Strong 4h resistance/support can matter more.
   Replacement: trend is small score component; zone + rejection + SL safety dominate.

4. Entry score based on near-swing + fill probability.
   Reason: easy fill often means bad entry in path to liquidity sweep.
   Replacement: zone-first score formula.

5. Mechanical far TP ladder without early profit lock.
   Reason: TP path may be blocked by opposite zone before 2R.
   Replacement: structure-aware TP, TP1 near 1R by default; prioritize early realized profit.

6. Daily 0.25% target / 0.32% adventure mode.
   Reason: user profile now targets +5% equity/day.
   Replacement: DAILY_BUILD < +5%, DAILY_PROTECT +5% to +6%, DAILY_EXPANSION >= +6%.

7. Spam 10 pending traps.
   Reason: many blind pending orders tie slots and fill during sweeps.
   Replacement: fewer A-grade zone theses; each pending needs active zone thesis.

8. Low fill probability accepted because RR/swing looks good.
   Reason: RR/swing is meaningless if entry is not at strong HTF zone or SL sits before stronger zone.
   Replacement: low fill acceptable only at strength 4-5 HTF zone with clear trigger plan.

9. Range side bias from 15m range.
   Reason: too shallow for futures side selection.
   Replacement: side comes from selected 1h/4h zone + rejection + stronger-zone guard.
```

### Modified Rules

Keep the useful intent, but use new form:

```text
Swing entry -> Zone-first entry.
Swing trap exception -> Zone trap remains blocked unless user enables passive trap.
SAFE threshold 82 -> execution threshold 88 with LLM approval.
ATR_15m SL -> zone boundary + ATR_1h/zone-height buffer.
RR-to-TP2 -> realistic profit path before opposite zone.
Pending distance penalty -> pending thesis rescore with LLM status and zone validity.
Hourly rebalance -> replace weakest slot by zone-first + LLM-approved comparison.
```

### Rules Still Worth Keeping

Keep these deterministic rules:

```text
1. Code pulls real market data; chat does not invent prices/scores.
2. SL is structural invalidation first; sizing adapts to SL.
3. Risk/leverage/margin must stay within capital policy.
4. No trade is better than a bad trade.
5. Pending orders and filled positions both consume slots.
6. Pending orders must be rescored and cancelled/replaced if thesis invalidates.
7. Spread, depth, slippage, volatility, fees remain hard blockers.
8. Rebalance replaces at most one weak slot unless user asks otherwise.
```

## TradingAgents Ownership Model

Use TradingAgents as the senior discretionary reviewer. Use deterministic code as calculator and guardrail.

TradingAgents owns:

```text
HTF zone critique:
  identify selected 1h/4h support/resistance zone and zone_strength 1-5

Stronger-zone guard:
  detect stronger zone beyond entry that makes planned SL likely to be swept

Rejection requirement:
  specify exact trigger: wick fail, engulfing, sweep reclaim/fail, micro break

Entry/SL/TP adjustment:
  recommend limit/trigger price, structural stop, and realistic TP ladder

Approval gate:
  return APPROVE / WAIT / ADJUST / REJECT, confidence, max_risk_multiplier, risk_flags

TP realism:
  reject TP plan if opposite zone/liquidity blocks path before TP1/TP2

Daily target discipline:
  reject low-quality setups even when daily target is far away
```

Deterministic code owns:

```text
Market data pull:
  OHLCV, orderbook, spread, depth, fees/funding when available

Zone pre-detection:
  candidate 1h/4h zones from pivots, repeated touches, displacement, flips

Rejection detector:
  objective 15m wick/close, engulfing, sweep reclaim/fail, micro break

SL math:
  zone boundary + ATR_1h/zone-height buffer

Sizing math:
  stop_distance_pct, max_loss, notional, margin, leverage

Hard blockers:
  spread, depth, volatility, stop too tight/wide, fee/slippage edge fail

Execution gate:
  enforce score >= 88, zone_strength >= 4, rejection confirmed, LLM APPROVE/ADJUST, no blockers

Tests:
  preserve ETH/BTC/XAUT failure examples so old mistakes do not return
```

## NEAR-USDT Lesson - 2026-05-19

NEAR-USDT SHORT was force-entered around `1.5313` from a 15m swing zone. Price pushed to `1.55+` and the position went negative before any TP. TradingAgents reviewed the case and marked it `SAI_ENTRY_GIỮ_SL_KHÔNG_GỒNG_THÊM`.

Lesson:

```text
15m swing is not an entry zone by itself.
15m swing only becomes usable when it overlaps a strong 1h/4h support/resistance zone.
Do not force-enter a 15m swing when TradingAgents says HTF resistance is weak or absent.
Do not clear TradingAgents WAIT/REJECT blockers just to fill 10 slots.
```

New hard gate:

```text
Execution requires TradingAgents action APPROVE or ADJUST.
WAIT/REJECT candidates remain blocked, even if user wants 10 slots.
```

NEAR immediate management rule from TradingAgents:

```text
Keep SL around 1.5635.
Do not DCA short.
If 15m closes above 1.5551 or holds above 1.5538 for 2 candles, reduce/close before SL.
If price rejects 1.5538-1.5603 and closes 15m below 1.5360, holding to TP1 is acceptable.
If price returns to entry 1.5313 with weak downside, close break-even or reduce heavily.
```
