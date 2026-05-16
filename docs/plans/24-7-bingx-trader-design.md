# 24/7 BingX Trader Design Plan

Status: planning only. No executor implementation yet.
Last updated: 2026-05-16.

## 1. Mission

Codex acts as a 24/7 trader/operator for the user's BingX account.

Primary goal:

- Grow account equity over time.
- Avoid freezing the account out of excessive fear.
- Trade only when quantified edge exists.
- Learn from every signal, entry, add, exit, miss, and mistake.

Hard constraint:

- TradingAgents is an analysis/check layer, not the direct executor.
- BingX execution must be controlled by a separate risk/execution layer.
- Live trading needs explicit user approval before being enabled.

Initial target environment:

- BingX VST/demo first.
- Then real account only after measured demo performance.

## 2. System Personality

The trader should be confident but not reckless.

Desired behavior:

- Proactive: scan continuously and look for real opportunities.
- Quantified: convert market context into comparable scores.
- Selective: pick best symbols from many candidates.
- Adaptive: if a better entry appears, reconsider allocation.
- Risk-aware: DCA/add only when score and risk budget justify it.
- Learning: journal outcomes and improve rules daily.

Undesired behavior:

- Freeze because one trade already exists.
- Enter market orders blindly.
- Average down without structure.
- Ignore liquidation/risk because signal looks good.
- Trust TradingAgents output without independent execution checks.

## 3. High-Level Architecture

```text
Universe Scanner
  -> Market Data Collector
  -> Feature Engine
  -> Scoring Engine
  -> TradingAgents Review
  -> Entry Planner
  -> Portfolio/Risk Allocator
  -> BingX Executor
  -> Position Monitor
  -> Journal + Learning Loop
  -> OpenClaw Notifications
```

Core principle:

```text
TradingAgents decides quality of thesis.
Scoring engine decides comparability.
Risk engine decides permission and size.
Executor only executes approved plans.
```

## 4. Trading Universe

Start with 20 liquid pairs, configurable.

Example initial universe:

```text
BTC-USDT
ETH-USDT
SOL-USDT
BNB-USDT
XRP-USDT
DOGE-USDT
ADA-USDT
AVAX-USDT
LINK-USDT
LTC-USDT
BCH-USDT
TRX-USDT
DOT-USDT
NEAR-USDT
OP-USDT
ARB-USDT
APT-USDT
SUI-USDT
INJ-USDT
XAUT-USDT
```

Universe filter requirements:

- Available on BingX Swap.
- Enough 24h volume.
- Tight spread.
- Stable API data.
- No symbol suspended from opening positions.

## 5. Timeframes

Use multi-timeframe analysis.

Primary:

```text
4h: regime and major trend
1h: trade direction and setup quality
15m: entry planning
5m: limit order timing and microstructure
1m: execution monitoring only
```

Scan cadence:

```text
1m: monitor open orders/positions
5m: update microstructure and limit entry probability
15m: rescore active watchlist
1h: full universe scan
4h: regime refresh
Daily: learning review
```

## 6. Scoring Framework

Every candidate gets a normalized score from 0 to 100.

Main categories:

```text
A. Market Regime Score        0-15
B. Trend Alignment Score      0-15
C. Momentum Score             0-10
D. Volatility Quality Score   0-10
E. Liquidity/Spread Score     0-10
F. Limit Entry Score          0-15
G. Risk/Reward Score          0-10
H. TradingAgents Thesis Score 0-10
I. Portfolio Fit Score        0-5
```

Total:

```text
candidate_score = A+B+C+D+E+F+G+H+I
```

Decision bands:

```text
90-100: A+ setup, eligible for full planned size
80-89:  A setup, eligible for normal size
70-79:  B setup, small size or wait for better entry
60-69:  watch only
<60:    reject
```

Minimum execution rule:

```text
No new entry below 75 unless user explicitly enables learning mode.
No add/DCA below 82.
No aggressive add below 88.
```

## 7. Market Regime Score 0-15

Purpose: identify if market environment supports trading.

Inputs:

- BTC trend and volatility.
- Total market risk-on/risk-off proxy.
- Funding rate if available.
- News/macro shock flag.
- Major support/resistance proximity.

Scoring example:

```text
+5 BTC regime supports direction
+3 broad crypto market aligned
+3 volatility tradable but not chaotic
+2 no major news shock
+2 funding not hostile
```

Hard blockers:

- Extreme liquidation cascade.
- Major breaking news with spread expansion.
- Exchange/API instability.
- Symbol opening disabled.

## 8. Trend Alignment Score 0-15

Purpose: trade in direction of higher-probability flow.

Inputs:

- 4h EMA structure.
- 1h EMA structure.
- 15m trend or pullback state.
- Higher high/higher low or lower high/lower low.

Long example:

```text
+5 4h trend up
+5 1h trend up
+3 15m pullback holds structure
+2 price above key moving average/VWAP
```

Short uses inverse logic.

## 9. Momentum Score 0-10

Inputs:

- RSI regime, not raw overbought/oversold alone.
- MACD histogram slope.
- Volume impulse.
- Breakout/pullback confirmation candle.

Scoring:

```text
+3 momentum aligns with direction
+2 MACD improving
+2 RSI regime supports trend
+2 volume confirms move
+1 no exhaustion candle
```

## 10. Volatility Quality Score 0-10

Good volatility means enough movement to profit, not so much that entry is random.

Inputs:

- ATR percent.
- Last candle range versus rolling average.
- Wick ratio.
- Shock candle detection.
- Choppiness.

Scoring:

```text
+3 ATR in tradable band
+2 no shock candle
+2 clean candle bodies
+2 low chop
+1 stop distance practical
```

Hard blockers:

- Stop distance too wide for budget.
- Last candle shock > configured threshold.
- Spread widens during volatility.

## 11. Liquidity/Spread Score 0-10

Inputs:

- 24h quote volume.
- Current bid/ask spread.
- Order book depth near planned entry.
- Slippage estimate.

Scoring:

```text
+4 volume above threshold
+3 spread below threshold
+2 depth supports planned size
+1 no stale quote/API anomaly
```

## 12. Limit Entry Score 0-15

This is central.

Goal:

- Enter with a limit price that is attractive.
- Still has realistic fill probability.
- Avoid market chasing.

Inputs:

- Distance from current price to planned limit.
- Pullback zone quality.
- Order book liquidity at/near limit.
- Recent wick behavior.
- Mean reversion probability.
- Time-to-fill estimate.
- Invalidation distance after fill.

Limit entry score:

```text
limit_entry_score = price_quality + fill_probability + structure_quality + timing_quality
```

Breakdown:

```text
Price Quality       0-5
Fill Probability    0-4
Structure Quality   0-4
Timing Quality      0-2
```

Example long limit:

```text
planned_limit = near 15m EMA/VWAP/support
stop = below swing low or volatility stop
entry_discount = (current_price - planned_limit) / current_price
```

Good limit entry:

- Pullback likely to touch.
- Stop remains close enough.
- Risk/reward improves versus market entry.
- Structure remains valid if filled.

Bad limit entry:

- Too far away, unlikely fill.
- Too close to current price, no edge.
- Below structure break for long.
- Above structure break for short.
- Fill likely means thesis already weakened.

## 13. Fill Probability Model

Fill probability estimated from recent microstructure.

Inputs:

```text
distance_to_limit_pct
recent_5m_atr_pct
recent_wick_depth_pct
pullback_frequency
order_book_depth
time_since_impulse
```

Approx score:

```text
fill_probability_score 0-4
4 = likely fill within 15-60m without breaking structure
3 = reasonable fill within 1-4h
2 = possible but slow
1 = unlikely
0 = fill would likely mean invalidation
```

Target:

```text
Do not place passive limit unless fill_probability_score >= 2.
Prefer entries with price_quality >= 3 and fill_probability_score >= 3.
```

## 14. Risk/Reward Score 0-10

Inputs:

- Planned entry.
- Stop price.
- TP1/TP2/TP3.
- Fees.
- Slippage.
- Probability of fill.
- Probability of reaching TP before SL.

Scoring:

```text
+4 RR >= 2.0 after fees
+2 stop is technically valid
+2 TP levels are realistic liquidity zones
+1 liquidation distance safe
+1 fee/slippage acceptable
```

Minimum:

```text
No entry if RR < 1.5 unless exceptional high-probability scalp mode is enabled.
```

## 15. TradingAgents Thesis Score 0-10

TradingAgents should answer:

```text
LONG / SHORT / WAIT / AVOID
confidence 0-100
risk flags
invalidation
setup explanation
```

Convert to score:

```text
LONG/SHORT aligned + confidence >= 80: 8-10
Aligned + confidence 65-79: 6-7
WAIT: 3-5
AVOID or opposite direction: 0-2
```

Hard rule:

```text
If TradingAgents says AVOID due to major risk, no entry.
If TradingAgents says WAIT, entry requires score >= 90 and small size only.
```

## 16. Portfolio Fit Score 0-5

Purpose: compare candidates against current exposure.

Inputs:

- Existing positions.
- Correlation with open positions.
- Available margin.
- Daily PnL state.
- Concentration in BTC beta.

Scoring:

```text
+2 exposure diversification
+1 enough margin
+1 not too correlated with current positions
+1 daily loss/position count allows trade
```

## 17. Pair Selection From 20 Symbols

Every scan produces ranked table:

```text
symbol
side
candidate_score
limit_price
fill_probability
RR
risk_amount
size
TradingAgents action/confidence
blockers
```

Selection logic:

```text
1. Score every pair.
2. Remove hard blockers.
3. Rank by candidate_score.
4. Choose top N entries subject to portfolio risk.
5. Place only if score and risk thresholds pass.
```

Default:

```text
max_new_entries_per_scan = 3
max_total_open_positions = 5
max_correlated_positions = 3
```

## 18. Budget And Risk Allocation

Base budget comes from BingX account equity.

For VST example:

```text
equity = 228963.2954 VST
```

Initial risk policy:

```text
base_risk_per_trade = 0.25% equity
max_risk_per_trade = 0.50% equity for A+ only
max_daily_loss = 1.5% equity
max_total_open_risk = 3.0% equity
max_leverage = 3x initially
```

Risk amount:

```text
risk_amount = equity * risk_pct * score_multiplier
```

Score multiplier:

```text
75-79: 0.25x
80-84: 0.50x
85-89: 0.75x
90+:   1.00x
```

Position size:

```text
quantity = risk_amount / abs(entry_price - stop_price)
```

Then cap by:

- Max leverage.
- Available margin.
- Order book depth.
- Symbol min/max size.
- Portfolio exposure.

## 19. DCA / Add-To-Position Policy

User preference:

- Do not freeze just because there is already a position.
- If better entry appears and budget allows, add.
- Manage risk when DCA.

Important distinction:

```text
Good DCA = planned add into still-valid thesis at better price.
Bad DCA = averaging down after thesis broke.
```

DCA allowed only when:

```text
current thesis still valid
new candidate_score >= 82
TradingAgents not AVOID
new entry improves average price
total position risk remains within budget
liquidation distance remains safe
max add count not exceeded
```

DCA blocked when:

```text
structure invalidated
stop should have triggered
market regime flipped
position already at max risk
daily loss limit near
adding would move liquidation too close
```

Add levels:

```text
Add 1: planned pullback entry, up to 50% base size
Add 2: deeper support, up to 30% base size
Add 3: only A+ score >= 90, up to 20% base size
```

Never:

```text
Do not add after stop thesis fails.
Do not remove stop to survive DCA.
Do not double size just because PnL is red.
```

## 20. Order Lifecycle

For each approved setup:

```text
1. Build entry plan.
2. Place limit order with clientOrderId.
3. Monitor fill probability and market changes.
4. Cancel/replace if better entry appears.
5. On fill, immediately ensure stop protection.
6. Place TP orders.
7. Reconcile position and open orders.
8. Monitor thesis and risk.
9. Exit or adjust according to rules.
```

Limit order cancel rules:

```text
cancel if score drops below 70
cancel if TradingAgents changes to AVOID
cancel if structure breaks before fill
cancel if better entry plan ranks higher
cancel if order stale beyond TTL
cancel if spread/volatility becomes unsafe
```

Replace rule:

```text
Only replace if new limit improves expected value and fill probability remains acceptable.
```

## 21. Position Monitoring

For open positions, monitor:

```text
current price
mark price
unrealized PnL
distance to stop
distance to liquidation
score drift
market regime drift
opposite signal strength
correlation exposure
open orders status
```

Position actions:

```text
HOLD
ADD
REDUCE
MOVE_STOP_TO_BREAKEVEN
TRAIL_STOP
TAKE_PARTIAL
CLOSE
```

## 22. Exit Rules

Exits are as important as entries.

Mandatory exit:

```text
stop hit
thesis invalidated
liquidation risk too high
exchange/API anomaly with unmanaged risk
max daily loss reached
```

Profit management:

```text
TP1 at 1R: take partial or move stop
TP2 at 2R: take partial
TP3/trailing: let winner run if regime remains strong
```

Early exit allowed when:

```text
score collapses
TradingAgents flips to AVOID
better opportunity needs risk budget
news shock invalidates thesis
```

## 23. Daily Learning Journal

Every signal and trade must write journal data.

Signal record:

```text
timestamp
symbol
side
all score components
rank among universe
limit price
current price
fill probability
expected RR
TradingAgents decision/confidence
blockers
whether order placed
if not placed, why
```

Order record:

```text
clientOrderId
symbol
side
positionSide
order type
limit price
quantity
placed_at
filled_at
cancelled_at
fill latency
slippage versus planned
reason for cancel/replace
```

Position record:

```text
entry price
average price after adds
stop price
TP levels
risk amount
leverage
margin used
liquidation distance
DCA count
exit price
exit reason
PnL
R multiple
fees
max favorable excursion
max adverse excursion
```

Learning record:

```text
was entry good?
was limit too greedy?
was fill too easy because thesis weakened?
did TradingAgents help or hurt?
which score components predicted outcome?
which blockers mattered?
what rule should change?
```

## 24. Daily Review

At end of day:

```text
summarize all signals
summarize placed orders
summarize missed opportunities
calculate win rate
calculate average R
calculate expectancy
calculate max drawdown
rank score components by usefulness
suggest rule changes
```

Metrics:

```text
expectancy = win_rate * avg_win_R - loss_rate * avg_loss_R
profit_factor = gross_profit / gross_loss
avg_fill_latency
limit_fill_rate
cancel_quality_rate
DCA_success_rate
TradingAgents_agreement_success_rate
```

## 25. OpenClaw Notifications

Notify user for meaningful events:

```text
high-score candidate found
limit order placed
order filled
SL/TP placed
position added
position reduced/closed
daily loss warning
API/signature/exchange error
daily review completed
rule change proposed
```

Message format:

```text
[trading] ACTION - SYMBOL SIDE score=X/100
Entry: ... Stop: ... TP: ... Risk: ...
Reason: ...
```

## 26. Versioned Plan Roadmap

### V0: Planning only

- Write design.
- Define scoring system.
- Define journal schema.
- No code execution.

### V1: Read-only trader brain

- Scan 20 pairs.
- Score candidates.
- Use TradingAgents review.
- Save signal journal.
- Notify high-score setups.
- No orders.

### V2: VST limit-order execution

- Place BingX VST limit entries only.
- Place SL/TP after fill.
- Reconcile orders/positions.
- Journal everything.

### V3: VST DCA/add logic

- Add only if thesis valid and score passes.
- Track average entry and total risk.
- Learn DCA quality.

### V4: Adaptive strategy improvement

- Daily review proposes rule changes.
- Human approves rule changes.
- Backtest/replay if data exists.

### V5: Real trading candidate

- Only after VST metrics are strong.
- Explicit user approval required.
- Smaller risk than demo.

## 27. Open Questions

Need user decisions later:

```text
Which 20 symbols?
Max leverage?
Max daily loss?
Max open positions?
Allow shorts on all symbols?
DCA max count?
DCA max risk?
Use market orders ever, or limit only?
Should TradingAgents have veto power or only score weight?
How aggressive should daily target be?
```

## 28. Current Recommendation

Build V1 first.

Reason:

- It teaches the system to score and rank opportunities.
- It collects journal data without execution risk.
- It makes TradingAgents useful as review layer.
- It prepares VST execution without rushing into order bugs.

V1 output should be a ranked table like:

```text
rank symbol side score limit fill_prob RR risk_pct TA_conf action
1    BTC    LONG 88    ...   78%       2.1 0.25%    82      watch/place_when_enabled
2    SOL    SHORT 84   ...   65%       1.9 0.20%    76      watch
```

## 29. Stable-First Trading Universe

User preference: prioritize stable markets. Avoid highly explosive/pump-prone symbols at the beginning.

Only scan and score `primary_symbols` and `secondary_symbols` for now. Do not touch `avoid_initial` unless the user explicitly changes the policy.

Primary symbols:

```text
BTC-USDT
ETH-USDT
XAUT-USDT
BNB-USDT
LTC-USDT
```

Secondary symbols:

```text
SOL-USDT
XRP-USDT
BCH-USDT
LINK-USDT
TRX-USDT
ADA-USDT
DOT-USDT
AVAX-USDT
NEAR-USDT
ATOM-USDT
UNI-USDT
OP-USDT
ARB-USDT
AAVE-USDT
DOGE-USDT
NCCOXAG2USD-USDT
```

Silver note:

```text
BingX silver contract symbol: NCCOXAG2USD-USDT
Display name: SILVER(XAG)-USDT
```

BingX contract check on 2026-05-16:

```text
VST/demo: NCCOXAG2USD-USDT exists but apiStateOpen=false and apiStateClose=false.
Live:     NCCOXAG2USD-USDT exists and apiStateOpen=true and apiStateClose=true.
```

Rule:

```text
Do not place demo/VST orders for NCCOXAG2USD-USDT while apiStateOpen=false.
Allow it only as read-only market observation in demo until BingX VST opens it.
For live mode, still require normal scoring, liquidity, spread, risk, and explicit live-trading approval.
```

Avoid initially:

```text
PEPE-USDT
WIF-USDT
BONK-USDT
FLOKI-USDT
1000SHIB-USDT
TIA-USDT
SEI-USDT
SUI-USDT
INJ-USDT
APT-USDT
```

Universe scoring policy:

```text
1. Score primary symbols first.
2. Score secondary symbols next.
3. Exclude avoid_initial from scanner.
4. Prefer primary symbols when scores are close.
5. Secondary symbols need either a higher score or clearly better limit entry to beat primary symbols.
6. Metals (XAUT, XAG/SILVER) are treated as defensive/stability candidates, not high-beta crypto candidates.
```
