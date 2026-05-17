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

## 30. Capital Management, SL, TP, And Break-Even Rules

User preference:

```text
When TP1 is reached, move SL to 0% / break-even so the trade cannot become a loss anymore.
```

This becomes a core rule.

### 30.1 Capital Management Goals

Capital management must balance:

- Confidence to trade.
- Enough risk to grow equity.
- No single trade can damage account materially.
- DCA/adds are allowed only inside total risk budget.
- After TP1, protect principal by moving stop to break-even.

Key principle:

```text
Risk is calculated from stop distance, not from leverage alone.
```

### 30.2 Account Budget Inputs

Every scan reads current BingX balance/equity.

Variables:

```text
equity
available_margin
used_margin
open_position_risk
realized_pnl_today
unrealized_pnl
max_daily_loss
max_total_open_risk
```

Risk budget updates dynamically:

```text
daily_loss_remaining = max_daily_loss - max(0, -realized_pnl_today)
open_risk_remaining = max_total_open_risk - open_position_risk
trade_risk_cap = min(base_trade_risk, daily_loss_remaining, open_risk_remaining)
```

If any risk budget is <= 0:

```text
No new entries.
Only manage exits/protection.
```

### 30.3 Default Risk Parameters

Initial stable-first mode:

```text
base_risk_per_trade = 0.25% equity
max_risk_per_trade = 0.50% equity for score >= 92 only
max_total_open_risk = 3.00% equity
max_daily_loss = 1.50% equity
max_open_positions = 5
max_positions_per_direction = 4
max_correlated_positions = 3
max_leverage = 3x initially
```

Example with VST equity 228,963.2954:

```text
base_risk_per_trade = 572.41 VST
max_risk_per_trade = 1,144.82 VST
max_total_open_risk = 6,868.90 VST
max_daily_loss = 3,434.45 VST
```

These numbers move with equity.

### 30.4 Score-Based Risk Multiplier

Use score to size conviction.

```text
75-79: 0.25x base risk
80-84: 0.50x base risk
85-89: 0.75x base risk
90-94: 1.00x base risk
95-100: up to 1.25x base risk, capped by max_risk_per_trade
```

Formula:

```text
planned_risk = equity * base_risk_per_trade_pct * score_multiplier
planned_risk = min(planned_risk, max_risk_per_trade, daily_loss_remaining, open_risk_remaining)
```

If `planned_risk` is too small for exchange min order size:

```text
Skip trade or wait for tighter stop.
```

### 30.5 Position Size Formula

For USDT-margined futures:

```text
risk_per_unit = abs(entry_price - stop_price)
quantity = planned_risk / risk_per_unit
notional = quantity * entry_price
initial_margin = notional / leverage
```

Caps:

```text
initial_margin <= available_margin * max_margin_usage_per_trade
notional <= equity * max_notional_multiple_per_trade
quantity <= depth_safe_quantity
leverage <= max_leverage
```

Initial caps:

```text
max_margin_usage_per_trade = 15% available_margin
max_notional_multiple_per_trade = 1.0x equity for stable primary symbols
max_notional_multiple_per_trade = 0.5x equity for secondary symbols
```

### 30.6 Stop Loss Placement

SL must be technically valid, not arbitrary.

Long SL candidates:

```text
below 15m swing low
below pullback support zone
below 1h structure if wider setup
ATR-based stop under entry
```

Short SL candidates:

```text
above 15m swing high
above pullback resistance zone
above 1h structure if wider setup
ATR-based stop above entry
```

SL distance bands:

```text
too tight: likely noise stop
ideal: outside invalidation + within risk budget
too wide: size becomes too small or RR becomes bad
```

Hard rules:

```text
No entry without SL plan.
No filled entry without confirmed stop order.
Do not move SL farther away after entry except to correct an execution error.
Do not cancel SL unless position is closed or replacement SL is already placed.
```

### 30.7 Take Profit Structure

Default TP ladder:

```text
TP1 = 1R
TP2 = 2R
TP3 = 3R or trailing continuation
```

Where:

```text
R = abs(entry_price - initial_stop_price)
```

Long:

```text
TP1 = entry + 1R
TP2 = entry + 2R
TP3 = entry + 3R
```

Short:

```text
TP1 = entry - 1R
TP2 = entry - 2R
TP3 = entry - 3R
```

Default partial take-profit allocation:

```text
TP1: close 40% position
TP2: close 40% position
TP3/trailing: close remaining 20%
```

Alternative conservative mode:

```text
TP1: close 50%
TP2: close 30%
TP3/trailing: close 20%
```

Stable-first recommendation:

```text
Use 40/40/20 for strong scores >= 85.
Use 50/30/20 for scores 75-84.
```

### 30.8 Break-Even Rule After TP1

After TP1 is filled:

```text
Move SL to break-even immediately.
```

Break-even price should include fees when possible.

Approx long break-even:

```text
break_even = average_entry_price * (1 + fee_buffer_pct)
```

Approx short break-even:

```text
break_even = average_entry_price * (1 - fee_buffer_pct)
```

Initial fee buffer:

```text
fee_buffer_pct = 0.05% to 0.10%
```

If exact fee calculation is available:

```text
break_even = price where net PnL after fees >= 0
```

Break-even placement rule:

```text
After TP1 fill, cancel old SL and place new SL at break-even, or use exchange-supported modify order if safe.
Confirm new SL exists before considering trade protected.
```

If modifying SL fails:

```text
1. Retry once.
2. Query open orders and position.
3. If still no protective SL, notify user critical.
4. Optionally close remaining position if unmanaged risk persists.
```

### 30.9 Break-Even With DCA/Adds

When position has multiple entries:

```text
average_entry_price = weighted average fill price
```

After TP1 of combined position:

```text
Move SL to average_entry_price plus/minus fee buffer.
```

For long:

```text
new_SL >= weighted_average_entry + fee_buffer
```

For short:

```text
new_SL <= weighted_average_entry - fee_buffer
```

DCA/add must not delay protection rule:

```text
If TP1 already happened, any new add must create a new combined protection plan immediately.
Do not add if it would make break-even protection impossible or too risky.
```

### 30.10 DCA Risk Accounting

DCA/adds share one position risk envelope.

Per-symbol max risk:

```text
max_symbol_risk = 1.0% equity
```

Initial entry:

```text
uses 40-70% of max_symbol_risk depending on score
```

Add entries:

```text
Add 1 can use remaining planned risk if score >= 82
Add 2 can use remaining planned risk if score >= 88
Add 3 only if score >= 92 and total risk remains valid
```

Total risk after add:

```text
total_position_risk = abs(weighted_average_entry - combined_stop) * total_quantity
```

Rule:

```text
total_position_risk <= max_symbol_risk
```

If stop stays same and add increases risk too much:

```text
reduce add size or skip add.
```

### 30.11 Profit Locking After TP2

After TP2:

```text
Move SL from break-even to profit-lock level.
```

Profit-lock examples:

```text
Long: SL = entry + 0.5R or below latest 15m higher low
Short: SL = entry - 0.5R or above latest 15m lower high
```

Choose tighter of:

```text
technical trailing stop
minimum profit lock
```

But avoid too tight if remaining 20% is intended to run.

### 30.12 Full Exit Conditions

Close all remaining position if:

```text
initial SL hit
break-even SL hit after TP1
profit-lock SL hit after TP2
TradingAgents flips to AVOID with high confidence
market regime flips hard
liquidation distance becomes unsafe
API/order state cannot be reconciled
max daily loss hit
```

### 30.13 Capital Allocation Across Multiple Pairs

If several pairs score high:

```text
rank by candidate_score
adjust by correlation
allocate risk to top candidates until open_risk_remaining used
prefer primary symbols when score difference <= 3 points
```

Example:

```text
BTC score 86, ETH score 88, XAUT score 84
ETH gets first allocation
BTC gets second
XAUT gets third if correlation/risk budget allows
```

Correlation rule:

```text
BTC, ETH, SOL, BNB, most altcoins are crypto-beta correlated.
XAUT and SILVER can diversify.
Do not treat five crypto longs as five independent risks.
```

### 30.14 Daily Stop And Cooldown

Daily stop:

```text
If realized loss <= -1.5% equity: no new trades until next day.
```

Soft warning:

```text
At -1.0% equity: reduce new risk by 50%.
```

Consecutive loss rule:

```text
2 full-risk losses in a row: pause new entries for 2 hours.
3 losses in a row: pause until daily review.
```

Exception:

```text
Can still manage open positions and protective exits.
```

### 30.15 Example Trade

Assume:

```text
equity = 228,963 VST
score = 88
base risk = 0.25%
score multiplier = 0.75
planned risk = 228,963 * 0.0025 * 0.75 = 429.31 VST
entry = 80,000
SL = 79,500
R = 500
quantity = 429.31 / 500 = 0.85862 BTC-equivalent contract quantity
```

Targets:

```text
TP1 = 80,500, close 40%
TP2 = 81,000, close 40%
TP3 = 81,500 or trailing, close 20%
```

After TP1:

```text
Move SL to entry + fee buffer.
If fee buffer = 0.05%, break-even SL ~= 80,040 for long.
Remaining position cannot lose net money if SL fills normally.
```

## 31. Capital Management Open Questions

Need user confirmation later:

```text
Do you prefer 40/40/20 or 50/30/20 TP split?
Should break-even include fee buffer always?
Max acceptable daily loss: 1.0%, 1.5%, or 2.0%?
Max leverage initial: 2x or 3x?
Should XAUT/SILVER have separate lower leverage cap?
Should TP1 always be 1R, or dynamic at nearby liquidity zone?
```

## 32. Daily Profit Objective And Symbol-Specific Strategy Profiles

User preference:

```text
Maximize profit, but minimum target should be +0.25% total equity per day.
Each trading pair needs its own strategy profile and journal evaluation, not one generic rule for all pairs.
```

### 32.1 Daily Profit Target

Daily minimum target:

```text
daily_min_profit_target = +0.25% equity
```

With VST equity 228,963.2954:

```text
0.25% daily target = 572.41 VST/day
```

This target is not a reason to force bad trades.

Rule:

```text
The system should actively seek enough qualified trades to reach or exceed +0.25% daily equity, but must not enter sub-threshold setups only because the daily target is not reached yet.
```

Daily performance zones:

```text
< 0%: recovery mode, reduce aggression
0% to +0.25%: active opportunity seeking
+0.25% to +0.75%: target met, continue only A-grade setups
+0.75% to +1.50%: strong day, reduce new risk unless A+ setup
> +1.50%: protect day, trade only exceptional setups or manage open winners
```

### 32.2 Aggression Based On Daily PnL

Risk adjustment by daily state:

```text
Daily PnL <= -1.0%: reduce new risk by 50%
Daily PnL <= -1.5%: stop new entries
Daily PnL 0% to +0.25%: normal risk
Daily PnL +0.25% to +0.75%: normal risk only for score >= 85
Daily PnL +0.75% to +1.50%: half risk unless score >= 92
Daily PnL > +1.50%: no new trades unless score >= 95
```

Purpose:

- Before target: be active but still selective.
- After target: protect gains and avoid giving back the day.
- Strong days: let existing winners run, avoid overtrading.

### 32.3 Daily Target Versus Trade Count

The system should not measure effort by number of trades.

Good day:

```text
1-3 clean trades reaching +0.25% or more
```

Bad day:

```text
10 weak trades trying to force target
```

Opportunity policy:

```text
If no setup passes score threshold, do not trade.
If multiple setups pass, allocate enough risk to make target realistic.
```

### 32.4 Required Expected Value For Daily Target

Each candidate should estimate expected value.

```text
expected_R = win_probability * avg_win_R - loss_probability * avg_loss_R
expected_profit = planned_risk * expected_R
```

For the daily target:

```text
sum(expected_profit of active approved trades) should be >= 0.25% equity when enough setups exist.
```

But:

```text
Never lower score thresholds just to make expected_profit reach target.
```

### 32.5 Symbol-Specific Strategy Profiles

Each symbol has its own profile.

Profile fields:

```text
symbol
class: core_crypto | alt_crypto | metal | defensive
preferred_side_bias
preferred_timeframes
volatility_band
spread_threshold
min_volume_threshold
limit_entry_style
stop_style
TP_style
DCA_allowed
DCA_style
max_leverage
max_risk_pct
correlation_group
known_behavior_notes
avoid_conditions
journal_stats
last_reviewed_at
```

Reason:

```text
BTC is not DOGE.
XAUT is not SOL.
AAVE is not TRX.
Each pair has different volatility, liquidity, wick behavior, trend persistence, and mean-reversion quality.
```

### 32.6 Initial Symbol Profiles

#### BTC-USDT

```text
class: core_crypto
role: market leader, benchmark risk asset
style: trend-following pullback + breakout confirmation
preferred_timeframes: 4h/1h for direction, 15m/5m for entry
limit_entry_style: pullback to 15m EMA/VWAP/support after 1h trend confirms
stop_style: below/above 15m structure or ATR stop
TP_style: 1R/2R/runner
DCA_allowed: yes, only if BTC regime still supports thesis
max_leverage: 3x
max_risk_pct: normal
avoid_conditions: shock candle, liquidation cascade, macro news spike, funding extreme
```

#### ETH-USDT

```text
class: core_crypto
role: high-liquidity beta asset
style: trend-following and ETH/BTC relative strength check
preferred_timeframes: 4h/1h/15m
limit_entry_style: pullback to structure when ETH confirms with BTC or shows clear relative strength
stop_style: 15m swing + ATR buffer
TP_style: 1R/2R/runner
DCA_allowed: yes, but avoid if BTC diverges strongly against position
max_leverage: 3x
avoid_conditions: ETH underperforms BTC while long, high gas/news/event risk
```

#### XAUT-USDT

```text
class: metal/defensive
role: stability and diversification
style: slower trend, range support/resistance, macro-aware
preferred_timeframes: 4h/1h, entry on 15m
limit_entry_style: support/resistance pullback, avoid chasing
stop_style: wider technical stop, lower leverage
TP_style: conservative 50/30/20 if volatility is low
DCA_allowed: limited, only at strong structure levels
max_leverage: 2x
avoid_conditions: gold news spike, dollar/yield shock, wide spread
```

#### BNB-USDT

```text
class: core_crypto
role: large-cap exchange beta
style: trend pullback with stricter event-risk filter
preferred_timeframes: 1h/15m
limit_entry_style: clean pullback only, no chase
stop_style: structure stop
TP_style: 1R/2R/runner
DCA_allowed: yes but smaller than BTC/ETH
max_leverage: 2-3x
avoid_conditions: exchange/legal/news risk, sudden liquidity drop
```

#### LTC-USDT

```text
class: older large-cap crypto
role: moderate volatility, often cleaner ranges
style: range breakout/retest or mean-reversion pullback
preferred_timeframes: 1h/15m
limit_entry_style: retest of breakout or range edge
stop_style: outside range/swing
TP_style: 1R/2R, smaller runner
DCA_allowed: yes, if range structure remains valid
max_leverage: 2-3x
avoid_conditions: dead volume, fake breakout, BTC regime conflict
```

#### SOL-USDT

```text
class: high-beta crypto
role: opportunity secondary, more volatile
style: momentum continuation only when structure is clean
preferred_timeframes: 1h/15m/5m
limit_entry_style: deeper pullback required; avoid late chase
stop_style: wider ATR-aware stop
TP_style: faster partials, 50/30/20 if choppy
DCA_allowed: limited, score >= 88
max_leverage: 2x
avoid_conditions: wick-heavy regime, chain/news shock, BTC risk-off
```

#### XRP-USDT

```text
class: large-cap event-sensitive crypto
role: liquidity but headline risk
style: range trading unless breakout confirmed
preferred_timeframes: 4h/1h/15m
limit_entry_style: range edge or retest, avoid mid-range
stop_style: outside range
TP_style: conservative targets unless breakout confirmed
DCA_allowed: limited
max_leverage: 2x
avoid_conditions: legal/news pump, sudden social spike
```

#### TRX-USDT

```text
class: lower-volatility large-cap crypto
role: stable secondary candidate
style: slow trend/range strategy
preferred_timeframes: 1h/15m
limit_entry_style: range pullback, high fill probability
stop_style: tight but outside range noise
TP_style: conservative, smaller R may be acceptable only with high win probability
DCA_allowed: yes, small adds
max_leverage: 2x
avoid_conditions: low movement, poor RR, stale liquidity
```

#### LINK-USDT

```text
class: mid/large-cap crypto
role: secondary trend candidate
style: trend pullback, avoid chop
preferred_timeframes: 1h/15m
limit_entry_style: pullback to trend support
stop_style: 15m swing + ATR
TP_style: 1R/2R/runner
DCA_allowed: only if score >= 85
max_leverage: 2x
avoid_conditions: sideways chop, BTC/ETH conflict
```

#### DOGE-USDT

```text
class: meme-large-cap but liquid
role: secondary only, not primary stable
style: only trade clean high-score setups
preferred_timeframes: 1h/15m/5m
limit_entry_style: deeper discount required
stop_style: wider ATR stop, smaller size
TP_style: faster partials
DCA_allowed: very limited, score >= 90
max_leverage: 1-2x
avoid_conditions: social pump, wick expansion, sudden news
```

#### NCCOXAG2USD-USDT / SILVER(XAG)-USDT

```text
class: metal/defensive
role: diversification, lower crypto beta
style: macro-aware trend/range similar to XAUT but separate profile
preferred_timeframes: 4h/1h/15m
limit_entry_style: range/support-resistance pullback
stop_style: wider technical stop, low leverage
TP_style: conservative partials
DCA_allowed: limited at major levels
max_leverage: 2x
avoid_conditions: VST apiStateOpen=false, wide spread, low liquidity, dollar/yield shock
```

### 32.7 Per-Symbol Journal

Journal must store both global trade data and symbol-specific behavior.

Per-symbol journal fields:

```text
symbol
strategy_profile_version
setup_type
score_components
entry_style
limit_distance_pct
fill_probability_score
actual_fill_latency
entry_quality_after_review
SL_distance_pct
TP1_hit
TP2_hit
TP3_hit
break_even_moved
DCA_count
DCA_quality
max_adverse_excursion
max_favorable_excursion
exit_reason
PnL_R
net_PnL_pct_equity
notes
```

Per-symbol rolling stats:

```text
trades_count
win_rate
avg_R
expectancy_R
profit_factor
avg_fill_latency
limit_fill_rate
TP1_hit_rate
break_even_stop_rate
DCA_success_rate
best_setup_type
worst_setup_type
recommended_adjustments
```

### 32.8 Symbol Profile Review

Daily review updates each profile.

Questions:

```text
Which symbols helped reach daily target?
Which symbols consumed risk but did not move?
Which symbols had good signals but poor fills?
Which symbols had too many wick stops?
Which symbols deserve lower/higher max risk?
Which entry style worked best per symbol?
```

Profile update examples:

```text
BTC-USDT: pullback entries after 1h trend worked; keep.
SOL-USDT: limit too close caused wick stops; require deeper discount.
XAUT-USDT: low volatility made 2R too slow; use 50/30/20 conservative partials.
DOGE-USDT: social spike caused bad fills; increase avoid threshold.
```

### 32.9 Daily Target Review

Daily report must include:

```text
starting_equity
ending_equity
daily_pnl_pct
minimum_target_hit: true/false
best_symbol
worst_symbol
best_strategy_profile
worst_strategy_profile
total_signals
total_orders
total_fills
missed_high_score_setups
changes_recommended
```

If daily target not hit:

```text
Do not automatically increase risk next day.
First identify cause: no setups, poor execution, wrong symbols, too tight SL, too greedy TP, or TradingAgents veto.
```

If daily target hit:

```text
Record what worked and preserve gains.
Do not overfit from one day.
```

## 33. Profit Target Level Ladder

User preference:

```text
Start with minimum +0.25% equity/day.
If the system hits the minimum every day for 2 weeks, raise the daily minimum target.
If it fails, stop increasing, review strategy, adjust, then retry a 2-week validation cycle.
```

This creates a controlled growth ladder.

### 33.1 Level Definitions

Each level defines the minimum daily profit target.

```text
Level 1: +0.25% equity/day
Level 2: +0.50% equity/day
Level 3: +0.75% equity/day
Level 4: +1.00% equity/day
Level 5: +1.25% equity/day
Level 6: +1.50% equity/day
```

Levels above this require explicit user approval.

Why levels matter:

- They prevent sudden over-aggression.
- They allow measured proof of strategy quality.
- They make target increases conditional on real consistency.

### 33.2 Validation Window

Each level has a validation window:

```text
validation_window = 14 consecutive calendar days
```

To pass a level:

```text
Every day in the 14-day window must end with daily_pnl_pct >= current_level_target.
```

Example:

```text
At Level 1, each of 14 days must end >= +0.25% equity.
If passed, promote to Level 2 at +0.50% equity/day.
```

Then:

```text
At Level 2, each of 14 days must end >= +0.50% equity.
If passed, promote to Level 3 at +0.75% equity/day.
```

### 33.3 Promotion Rule

Promote only when:

```text
14/14 days hit target
max_drawdown during period <= allowed_drawdown
no critical execution incidents
journal quality complete
strategy did not rely on rule-breaking or unmanaged risk
```

Initial allowed drawdown during validation:

```text
allowed_drawdown = 3.0% equity peak-to-trough for demo/VST
```

Promotion action:

```text
1. Close validation period.
2. Write level review.
3. Increase daily_min_profit_target by +0.25%.
4. Keep same strategy unless review suggests minor parameter tuning.
5. Notify user via OpenClaw.
```

### 33.4 Failure Rule

If any day fails to hit the current target:

```text
Do not promote.
Do not automatically increase risk.
Pause level advancement.
Run strategy review.
```

Failure categories:

```text
A. No qualified setups
B. Good setups missed due to limit too greedy
C. Entries filled but thesis failed
D. TP too greedy
E. SL too tight
F. DCA harmed result
G. TradingAgents veto too conservative
H. Execution/API issue
I. Market regime unsuitable
```

After failure:

```text
1. Mark validation cycle as failed.
2. Keep current level target unchanged.
3. Produce root-cause review.
4. Propose strategy/profile adjustments.
5. Run another 14-day validation attempt at the same level.
```

### 33.5 Strategy Correctness Signal

If target increases for multiple 2-week cycles:

```text
This is evidence the strategy may have edge.
```

But not proof by itself.

Need also check:

```text
expectancy_R > 0
profit_factor > 1.2
max_drawdown controlled
no hidden tail risk
DCA does not dominate losses
performance not from one lucky symbol only
execution errors low
```

If target fails after promotion:

```text
Do not immediately demote unless losses or drawdown require it.
First review whether target is too aggressive or market regime changed.
```

Demotion triggers:

```text
3 failed validation cycles at same level
or drawdown > allowed_drawdown
or daily loss stop hit 3 times in 14 days
or strategy review finds risk too high for target
```

### 33.6 Level State Journal

Store level state separately from trade journal.

Fields:

```text
current_level
current_daily_target_pct
validation_start_date
validation_end_date
validation_day_count
successful_days
failed_days
starting_equity
current_equity
peak_equity
drawdown_pct
promotion_eligible
failure_reason
strategy_version
symbol_profile_versions
```

Daily entry:

```text
date
level
target_pct
starting_equity
ending_equity
daily_pnl_pct
target_hit
best_symbol
worst_symbol
trade_count
max_intraday_drawdown
notes
```

### 33.7 Level Review Report

Every 14-day cycle produces a report:

```text
level
period
target_pct
pass/fail
hit_days / total_days
starting_equity
ending_equity
total_return_pct
max_drawdown_pct
profit_factor
expectancy_R
best_symbols
worst_symbols
best_strategy_profiles
failed_strategy_profiles
recommended_action
```

Recommended action can be:

```text
PROMOTE_LEVEL
RETRY_SAME_LEVEL
ADJUST_STRATEGY_AND_RETRY
DEMOTE_LEVEL
PAUSE_TRADING
```

### 33.8 Risk Adjustment During Level Promotion

When daily target increases, do not instantly double risk blindly.

Promotion should first improve opportunity selection and execution quality:

```text
better pair selection
better limit entry placement
better DCA selectivity
better TP management
better symbol-specific profiles
```

Risk increase, if needed, should be gradual:

```text
base_risk_per_trade can increase by at most +0.05% equity per promotion
max_total_open_risk can increase by at most +0.5% equity per promotion
max_leverage should not increase automatically
```

Example:

```text
Level 1: base_risk_per_trade = 0.25%
Level 2: base_risk_per_trade <= 0.30%
Level 3: base_risk_per_trade <= 0.35%
```

Hard cap until user approves otherwise:

```text
base_risk_per_trade <= 0.50%
max_total_open_risk <= 5.00%
max_leverage <= 3x
```

### 33.9 Level Ladder Philosophy

The ladder measures whether the system is becoming genuinely better.

Good promotion:

```text
Target increased because score quality, symbol profiles, and execution improved.
```

Bad promotion:

```text
Target increased because risk doubled and lucky trades happened.
```

Therefore:

```text
Promotion requires consistency + controlled drawdown + clean journal evidence.
```

## 34. Intraday Mode Switch: Safe Until Target, Opportunistic After Target

User preference:

```text
Before the daily minimum profit target is reached, trade with safe strategy.
After the daily minimum profit target is reached, allow higher-risk / higher-profit strategy.
```

This creates two intraday modes.

### 34.1 Mode Definitions

```text
SAFE_TARGET_MODE
OPPORTUNITY_EXPANSION_MODE
PROFIT_PROTECTION_MODE
```

Mode selection:

```text
if daily_pnl_pct < current_daily_target_pct:
    mode = SAFE_TARGET_MODE
elif daily_pnl_pct >= current_daily_target_pct and daily_pnl_pct < strong_day_threshold:
    mode = OPPORTUNITY_EXPANSION_MODE
else:
    mode = PROFIT_PROTECTION_MODE
```

Initial thresholds:

```text
current_daily_target_pct = current level target, starting at 0.25%
strong_day_threshold = current_daily_target_pct + 0.75%
```

Example Level 1:

```text
SAFE_TARGET_MODE: daily PnL < +0.25%
OPPORTUNITY_EXPANSION_MODE: +0.25% to +1.00%
PROFIT_PROTECTION_MODE: > +1.00%
```

### 34.2 SAFE_TARGET_MODE

Purpose:

```text
Reach the minimum daily target with high-probability setups.
```

Behavior:

```text
prefer primary symbols
prefer stable markets
prefer cleaner limit entries
prefer normal or conservative TP split
avoid high-beta/meme setups
avoid aggressive DCA
avoid low-liquidity symbols
```

Entry requirements:

```text
candidate_score >= 80
limit_entry_score >= 10/15
fill_probability_score >= 3/4
TradingAgents must be aligned or neutral-positive
RR >= 1.5
```

Risk:

```text
use normal score-based risk
DCA only if score >= 88
max one new secondary-symbol position at a time unless score >= 90
```

TP style:

```text
score 75-84: 50/30/20
score >=85: 40/40/20
move SL to break-even after TP1
```

### 34.3 OPPORTUNITY_EXPANSION_MODE

Purpose:

```text
After daily target is secured, pursue additional profit with controlled higher-risk setups.
```

Allowed changes:

```text
allow secondary symbols more often
allow high-momentum continuation if score is high
allow slightly wider stops if RR remains good
allow DCA/adds when thesis improves
allow runner portion to stay open longer
```

Entry requirements:

```text
candidate_score >= 85 for normal trades
candidate_score >= 90 for higher-risk secondary symbols
TradingAgents must not say AVOID
RR >= 1.8 preferred
```

Risk:

```text
base risk may stay normal or increase by +0.05% equity max inside allowed level rules
never risk the already-secured daily target fully
new trades must have clear stop and break-even plan
```

Profit protection guard:

```text
protected_daily_profit = current_daily_target_pct * equity
max_giveback_after_target = 50% of protected_daily_profit
```

Example Level 1:

```text
target = +0.25%
max giveback after target = 0.125% equity
If daily PnL falls from +0.25% to +0.125%, stop new expansion trades.
```

### 34.4 PROFIT_PROTECTION_MODE

Purpose:

```text
Protect an unusually good day.
```

Trigger:

```text
daily_pnl_pct >= strong_day_threshold
```

Behavior:

```text
no new trades unless score >= 95
prefer managing existing winners
trail stops
lock profit after TP2
avoid DCA unless it is a very high-confidence add to a winning position
```

Risk:

```text
new risk = 25%-50% normal risk
no new correlated positions unless exceptional
```

### 34.5 Intraday Mode Journal

Every signal/order must record mode:

```text
intraday_mode
current_daily_pnl_pct
current_daily_target_pct
target_already_hit: true/false
risk_multiplier_from_mode
mode_reason
```

Daily review must report:

```text
profit before target
trades used to reach target
trades after target
PnL from expansion mode
giveback after target
whether expansion mode improved or hurt the day
```

### 34.6 Mode Learning

If expansion mode repeatedly gives back profit:

```text
reduce expansion risk
raise expansion score threshold
prefer only primary symbols after target
or disable expansion mode until strategy improves
```

If expansion mode adds consistent profit without large giveback:

```text
keep mode active
consider slightly increasing target level only after 14-day validation passes
```

Hard rule:

```text
Do not let higher-risk mode threaten the level validation day. Once target is reached, the system should preserve enough profit that the day still counts as target-hit unless an open protected winner has strong positive expectancy.
```

## 35. Entry Discovery And Accurate Scoring Calibration

User question:

```text
How do we find suitable entries and score them accurately?
```

Answer:

- Do not score from one indicator.
- Build entries from market structure + volatility + liquidity + fill probability.
- Use TradingAgents as thesis validation, not as raw entry calculator.
- Calibrate scores daily from journal outcomes.

### 35.1 Entry Discovery Pipeline

For each symbol and side:

```text
1. Detect regime.
2. Detect direction bias.
3. Find valid structure zones.
4. Generate candidate limit prices.
5. Simulate fill probability.
6. Calculate SL and TP from each limit price.
7. Score each candidate entry.
8. Ask TradingAgents to review top candidates.
9. Rank across all symbols.
10. Place only highest-quality approved entries.
```

Important:

```text
A symbol can have multiple candidate entries.
The system should score entry plans, not just symbols.
```

Example:

```text
BTC-USDT may produce:
- LONG pullback to 15m EMA
- LONG deeper pullback to 1h support
- SHORT breakdown retest

Each plan gets its own score.
```

### 35.2 Market Structure Zones

Entry zones are created from objective structure.

Long candidate zones:

```text
15m EMA/VWAP pullback
1h support retest
previous breakout retest
order block / demand zone
range low after bullish confirmation
fib 0.382-0.618 pullback if trend is clean
```

Short candidate zones:

```text
15m EMA/VWAP pullback from below
1h resistance retest
previous breakdown retest
supply zone
range high after bearish confirmation
fib 0.382-0.618 retracement in downtrend
```

Reject zones:

```text
mid-range with no edge
too close to invalidation
inside shock candle body without confirmation
near illiquid wick only
entry where fill means thesis probably broke
```

### 35.3 Candidate Limit Price Generation

For each valid zone, generate a limit price.

Long examples:

```text
limit_1 = nearest 15m EMA or VWAP support
limit_2 = 0.382 pullback of impulse
limit_3 = previous breakout level retest
limit_4 = top of demand zone for higher fill probability
```

Short examples:

```text
limit_1 = nearest 15m EMA/VWAP resistance
limit_2 = 0.382 retracement upward
limit_3 = previous breakdown level retest
limit_4 = bottom of supply zone for higher fill probability
```

Then adjust for order book:

```text
Long: place slightly above dense support bid zone if structure valid.
Short: place slightly below dense resistance ask zone if structure valid.
```

Goal:

```text
The entry should be attractive but not so greedy that it misses every good trade.
```

### 35.4 Entry Quality Metrics

Each candidate entry stores metrics:

```text
entry_distance_pct
entry_discount_vs_market_pct
stop_distance_pct
tp1_distance_pct
rr_to_tp1
rr_to_tp2
fill_probability_pct
expected_fill_time_minutes
structure_validity_score
liquidity_depth_score
spread_score
invalidation_risk_score
```

These become scoring inputs.

### 35.5 Entry Score 0-100

Entry score is separate from symbol score.

```text
entry_score =
  structure_score      0-20
+ price_quality_score  0-15
+ fill_probability     0-15
+ risk_reward_score    0-15
+ liquidity_score      0-10
+ volatility_score     0-10
+ timing_score         0-10
+ thesis_score         0-5
```

Execution thresholds:

```text
SAFE_TARGET_MODE: entry_score >= 82
OPPORTUNITY_EXPANSION_MODE: entry_score >= 85
HIGH_RISK_SECONDARY: entry_score >= 90
DCA/add: entry_score >= 88
```

### 35.6 Structure Score 0-20

Measures whether entry is based on real technical structure.

```text
+5 higher timeframe supports direction
+4 entry zone aligns with 15m/1h structure
+3 nearby invalidation is clear
+3 zone has prior reaction or volume confirmation
+3 no major opposing level before TP1
+2 trendline/EMA/VWAP confluence
```

Low score if:

```text
entry is in middle of range
no clear invalidation
price is chasing impulse
support/resistance already broken
```

### 35.7 Price Quality Score 0-15

Measures whether limit price is genuinely good.

Long:

```text
better price = deeper pullback without breaking structure
```

Short:

```text
better price = higher retracement without breaking structure
```

Score guide:

```text
0-3: chasing, little edge over market entry
4-7: acceptable but not attractive
8-11: good pullback price
12-15: excellent price near structure with thesis intact
```

Penalty:

```text
If price is too greedy and unlikely to fill, price_quality can be high but fill_probability will be low. Both must be balanced.
```

### 35.8 Fill Probability Score 0-15

Estimate whether the limit order can realistically fill before the setup expires.

Inputs:

```text
distance_to_limit_pct
5m ATR pct
15m ATR pct
recent wick depth
pullback frequency
order book depth near limit
time since impulse
mean reversion tendency for this symbol
```

Simple model:

```text
expected_pullback_pct = median recent wick depth + 0.5 * 5m ATR
fill_probability_raw = expected_pullback_pct / distance_to_limit_pct
```

Map to score:

```text
>= 1.5: 13-15 likely fill
1.0-1.5: 10-12 reasonable fill
0.7-1.0: 7-9 possible
0.4-0.7: 4-6 unlikely
<0.4: 0-3 too greedy
```

But cap score if structure breaks before fill:

```text
If fill requires breaking invalidation zone, fill_probability_score = 0.
```

### 35.9 Risk/Reward Score 0-15

Use planned limit, SL, and TP.

```text
RR_TP1 = abs(TP1 - entry) / abs(entry - SL)
RR_TP2 = abs(TP2 - entry) / abs(entry - SL)
```

Score guide:

```text
RR_TP2 < 1.5: 0-4
1.5 <= RR_TP2 < 2.0: 5-8
2.0 <= RR_TP2 < 3.0: 9-12
>= 3.0 with realistic TP: 13-15
```

Penalty:

```text
TP is blocked by strong nearby resistance/support
SL is too tight and likely noise
SL too wide makes size tiny
```

### 35.10 Liquidity Score 0-10

Inputs:

```text
spread_pct
24h volume
top-of-book depth
depth within 0.1%-0.3%
slippage estimate for planned size
```

Score guide:

```text
9-10: very liquid, tight spread, safe size
6-8: acceptable
3-5: trade only small size
0-2: reject
```

### 35.11 Volatility Score 0-10

Good volatility:

```text
enough to reach TP
not too chaotic for SL
```

Score guide:

```text
9-10: clean volatility, directional movement
6-8: normal tradable volatility
3-5: choppy or too quiet
0-2: shock candle / unstable
```

### 35.12 Timing Score 0-10

Inputs:

```text
candle close confirmation
session liquidity
time since signal
proximity to news/funding event
momentum slowing into limit zone
```

Good timing:

```text
entry after impulse cools down
entry near pullback completion
no major event immediately ahead
```

Bad timing:

```text
entry right before high-impact event
late chase after long candle
entry during liquidity gap
```

### 35.13 TradingAgents Thesis Score 0-5

TradingAgents reviews only top candidates to save cost.

Prompt should include:

```text
symbol
side
regime
entry limit
SL
TP ladder
score breakdown
risk flags
recent candles summary
liquidity/spread
current portfolio exposure
```

Score mapping:

```text
5: strongly supports entry and timing
4: supports, minor risks
3: neutral, no veto
2: prefers wait
1: warns against timing
0: avoid/veto
```

### 35.14 Accuracy Calibration From Journal

Scoring becomes accurate only after feedback.

Every entry plan is later labeled:

```text
filled: true/false
fill_was_good: true/false
would_have_hit_TP1: true/false
would_have_hit_SL: true/false
actual_R
max_adverse_excursion
max_favorable_excursion
```

Calibration questions:

```text
Did high fill_probability entries actually fill?
Did high structure_score trades avoid invalidation?
Did high price_quality miss too often?
Did high RR trades reach TP or were targets unrealistic?
Which score components predict profit for each symbol?
```

### 35.15 Missed Trade Learning

Important: journal missed entries too.

If limit order did not fill:

```text
record if market reached TP without us
measure distance missed by
label limit as too_greedy / correct_skip / expired
```

Missed trade fields:

```text
planned_limit
lowest_price_after_signal for long / highest_price_after_signal for short
miss_distance_pct
would_TP1_have_hit_from_market_entry
would_SL_have_hit
lesson
```

This teaches whether to place limit closer or wait deeper.

### 35.16 Per-Symbol Calibration

Each symbol has its own calibration weights.

Example:

```text
BTC: structure_score predicts well; fill_probability can be moderate.
SOL: fill_probability must be high and stop wider.
XAUT: price_quality matters more than momentum.
DOGE: volatility penalty must be stronger.
```

After enough samples:

```text
symbol_entry_score = weighted sum using per-symbol weights
```

Initial default weights are shared, then update from journal.

### 35.17 Score Reliability Grade

Each score should include reliability.

```text
A: enough data, clean market, indicators agree
B: enough data, minor conflicts
C: limited data or mixed signals
D: unreliable, do not execute unless exceptional
```

Execution requires:

```text
SAFE_TARGET_MODE: reliability >= B
OPPORTUNITY_EXPANSION_MODE: reliability >= B for normal, A for high-risk
```

### 35.18 Entry Plan Output Format

Every candidate entry plan should look like:

```json
{
  "symbol": "BTC-USDT",
  "side": "LONG",
  "mode": "SAFE_TARGET_MODE",
  "entry_type": "LIMIT",
  "limit_price": 80000,
  "current_price": 80450,
  "stop_price": 79500,
  "tp": [80500, 81000, 81500],
  "entry_score": 88,
  "score_breakdown": {
    "structure": 18,
    "price_quality": 12,
    "fill_probability": 11,
    "risk_reward": 13,
    "liquidity": 9,
    "volatility": 8,
    "timing": 8,
    "thesis": 4
  },
  "fill_probability_pct": 72,
  "expected_fill_time_minutes": 90,
  "rr_to_tp2": 2.0,
  "reliability": "B",
  "blockers": []
}
```

### 35.19 Implementation Order Later

When coding starts, build in this order:

```text
1. Market feature collector
2. Structure zone detector
3. Limit candidate generator
4. Entry scoring engine
5. Journal labels for filled/missed plans
6. TradingAgents review prompt for top candidates
7. Per-symbol calibration weights
```

Do not build executor before entry scoring and journal labels exist.

## 36. TradingAgents Role In Parameter Generation And Scoring

User question:

```text
Can TradingAgents produce parameters or score entries itself?
```

Answer:

```text
Yes, but with guardrails.
```

TradingAgents should act as:

- thesis reviewer
- parameter proposer
- risk critic
- score contributor
- explanation generator

But it should not be the only scoring authority.

Reason:

```text
LLM scores can drift, overfit narrative, or score different symbols inconsistently.
A deterministic scoring engine is still needed to normalize features and compare 20 pairs fairly.
```

### 36.1 Division Of Responsibility

```text
Deterministic engine:
- computes raw market features
- finds candidate zones
- calculates RR, fill probability, volatility, spread, liquidity
- normalizes scores across all symbols
- enforces hard risk rules

TradingAgents:
- reviews top candidate plans
- proposes better entry/SL/TP if thesis disagrees
- identifies hidden risks
- gives confidence and reasoning
- can adjust score within bounded limits
```

Core rule:

```text
TradingAgents can influence score, but cannot override hard blockers.
```

Hard blockers include:

```text
no SL
bad liquidity
spread too wide
apiStateOpen=false
risk budget exceeded
live trading not approved
fill requires thesis invalidation
```

### 36.2 TradingAgents As Parameter Proposer

For each top candidate, pass TradingAgents a structured prompt.

Input:

```json
{
  "symbol": "BTC-USDT",
  "side": "LONG",
  "mode": "SAFE_TARGET_MODE",
  "current_price": 80450,
  "candidate_limits": [80000, 79850, 79680],
  "candidate_stops": [79500, 79380],
  "candidate_tps": [[80500, 81000, 81500]],
  "market_features": {},
  "score_breakdown": {},
  "portfolio_state": {},
  "daily_target_state": {},
  "symbol_profile": {}
}
```

TradingAgents output should be structured:

```json
{
  "action": "APPROVE|WAIT|ADJUST|REJECT",
  "direction": "LONG|SHORT|NONE",
  "confidence": 0,
  "recommended_limit": 0,
  "recommended_stop": 0,
  "recommended_tp": [0, 0, 0],
  "max_risk_multiplier": 0,
  "entry_quality_score": 0,
  "thesis_score": 0,
  "risk_flags": [],
  "invalidation": "",
  "reasoning": ""
}
```

Allowed actions:

```text
APPROVE: candidate is good as-is.
WAIT: thesis okay but entry timing not good.
ADJUST: use different limit/SL/TP.
REJECT: no trade.
```

### 36.3 TradingAgents As Score Contributor

TradingAgents can provide these scores:

```text
thesis_score           0-10
entry_quality_opinion  0-10
risk_flag_score        0-10
confidence             0-100
```

Convert into deterministic component:

```text
TradingAgents Thesis Score 0-5
```

Mapping:

```text
APPROVE + confidence >= 85: 5
APPROVE + confidence 70-84: 4
ADJUST + confidence >= 70: 3
WAIT: 2
REJECT: 0-1
```

Bounded influence:

```text
final_entry_score = deterministic_score + tradingagents_adjustment
tradingagents_adjustment range = -10 to +5
```

Reason:

- TradingAgents can veto or penalize heavily.
- TradingAgents should not pump a weak quantitative setup too much.

### 36.4 TradingAgents Parameter Validation

If TradingAgents proposes parameters, validate them.

Validation rules:

```text
recommended_limit must be inside valid structure zone
recommended_stop must define acceptable risk
recommended_tp must satisfy RR threshold
recommended_risk must fit budget
recommended_limit must not require thesis invalidation to fill
recommended leverage must not exceed cap
```

If validation fails:

```text
Reject TradingAgents adjustment and keep deterministic plan or reject candidate.
```

### 36.5 Two-Pass Review

Use two passes only for top candidates to control cost.

Pass 1: deterministic scoring.

```text
Scan 20 symbols.
Generate many candidate entries.
Keep top 5-8 candidate plans.
```

Pass 2: TradingAgents review.

```text
Ask TradingAgents to review top 5-8 plans.
Apply bounded score adjustment.
Rank final top entries.
```

This avoids asking TradingAgents to deeply analyze all low-quality setups.

### 36.6 TradingAgents Veto Power

TradingAgents can veto when:

```text
hidden macro/news risk
thesis conflicts with setup
market regime changed
entry timing is poor
risk/reward is misleading
symbol-specific behavior warns against entry
```

Veto result:

```text
candidate becomes WAIT or REJECT
no order placed
journal records veto reason
```

But if TradingAgents is uncertain:

```text
It should lower score, not hard veto.
```

### 36.7 TradingAgents Learning From Journal

TradingAgents should receive compact historical context per symbol.

Example context:

```text
BTC-USDT last 30 trades:
- pullback_to_15m_ema: win_rate 58%, expectancy +0.24R
- breakout_retest: win_rate 62%, expectancy +0.31R
- deep_dca: win_rate 40%, expectancy -0.18R
Common failure: SL too tight during high ATR sessions.
```

Then ask:

```text
Does this candidate match a historically profitable profile for this symbol?
What parameter should be adjusted based on journal evidence?
```

### 36.8 TradingAgents Self-Scoring Accuracy

Journal must evaluate TradingAgents itself.

Record:

```text
TradingAgents action
TradingAgents confidence
TradingAgents recommended params
whether recommendation was used
outcome_R
whether TA improved deterministic plan
whether TA veto avoided loss
whether TA rejected a trade that would have won
```

Metrics:

```text
TA_approval_win_rate
TA_veto_quality
TA_adjustment_quality
TA_confidence_calibration
TA_false_reject_rate
TA_false_approve_rate
```

If TradingAgents performs poorly:

```text
reduce its score weight
make it advisory only
improve prompt/context
```

If TradingAgents performs well:

```text
increase its score weight within bounded limits
allow stronger veto authority
use it earlier in candidate ranking
```

### 36.9 Recommended Initial Setup

Initial configuration:

```text
TradingAgents can propose limit/SL/TP.
TradingAgents contributes up to +5 points.
TradingAgents can subtract up to -10 points.
TradingAgents can veto only with clear risk reason.
Hard risk engine always has final authority.
```

This gives TradingAgents meaningful power without letting it hallucinate trades.

## 37. Additional Information A Real Trader Still Needs

Current plan covers:

- daily profit ladder
- stable-first universe
- per-symbol profiles
- entry discovery
- scoring
- TradingAgents review
- capital management
- SL/TP/break-even
- DCA/add rules
- journal learning
- OpenClaw notifications

A real trader still needs the following information before execution is trustworthy.

### 37.1 Exchange Constraints

Need per-symbol exchange rules from BingX:

```text
min quantity
quantity precision
price precision
min notional
max leverage
maker/taker fee
apiStateOpen/apiStateClose
trigger order support
max open orders
rate limits
```

Why:

```text
A beautiful plan is useless if order size, price precision, or trigger rules are invalid.
```

### 37.2 Fee And Slippage Model

Need exact cost model:

```text
maker fee
taker fee
trigger fee
expected slippage
spread cost
funding cost
```

Use it to calculate:

```text
net break-even
net RR
real TP after fees
minimum profitable move
```

Important:

```text
Break-even SL after TP1 should include fee buffer, not raw entry only.
```

### 37.3 Funding Rate And Carry Risk

For perpetual futures, funding matters.

Need:

```text
current funding rate
next funding time
funding history
long/short funding bias
expected holding time across funding window
```

Rules:

```text
Avoid entering shortly before hostile funding unless edge is strong.
Penalize trades that need long holding during bad funding.
Include funding in expected value.
```

### 37.4 Order Book And Liquidity Depth

Need real-time depth:

```text
bid/ask spread
depth at entry zone
depth near stop zone
depth near TP zone
order book imbalance
slippage estimate for planned size
```

Why:

```text
Limit entry quality and fill probability cannot be accurate from candles alone.
```

### 37.5 Volatility Regime By Symbol

Need rolling stats per symbol:

```text
5m ATR percentile
15m ATR percentile
1h ATR percentile
wick frequency
shock candle frequency
mean reversion frequency
trend continuation frequency
```

Use per-symbol baselines.

Example:

```text
SOL normal volatility is not BTC normal volatility.
XAUT normal volatility is not DOGE normal volatility.
```

### 37.6 Market Regime And Correlation Matrix

Need portfolio-level view:

```text
BTC regime
ETH/BTC relative strength
altcoin beta regime
metal vs crypto correlation
current correlation between open positions
risk-on/risk-off state
```

Why:

```text
Five crypto longs may be one correlated trade, not five independent trades.
```

### 37.7 Event Calendar

Need event risk:

```text
FOMC
CPI/PPI/NFP
Fed speeches
ETF/news events
major unlocks
exchange maintenance
token-specific announcements
funding windows
```

Rules:

```text
Reduce risk before high-impact events.
Do not place passive limits that may fill during news shock unless strategy explicitly allows it.
```

### 37.8 Position State And Reconciliation

Need exact live state:

```text
positions
open orders
trigger orders
average entry
realized/unrealized PnL
fees paid
margin mode
leverage
liquidation price
available margin
```

Hard rule:

```text
Never assume order state. Always reconcile after every write action.
```

### 37.9 Strategy Versioning

Every trade must know which strategy made it.

Fields:

```text
strategy_version
symbol_profile_version
scoring_model_version
risk_model_version
TradingAgents_prompt_version
executor_version
```

Why:

```text
If performance changes, we must know which version caused it.
```

### 37.10 Backtest / Replay Data

Need historical replay for entry logic:

```text
candles
order book snapshots if possible
signals generated
limits placed
would_fill
would_hit_TP
would_hit_SL
missed entry outcomes
```

Minimum before live:

```text
Run replay on at least 30-90 days per primary symbol if data is available.
```

### 37.11 Psychological / Operational Rules

Even automated trader needs behavioral rules:

```text
no revenge trading after loss
no forced trades near daily close
no increasing risk after missing target
no disabling stops
no live mode without explicit approval
```

### 37.12 Health Monitoring

Need bot/system health checks:

```text
API latency
BingX error rate
data freshness
clock drift
order reconciliation delay
LLM/TradingAgents timeout rate
journal write success
OpenClaw notify success
```

If unhealthy:

```text
stop new entries
manage exits only
notify user
```

### 37.13 Minimum Data Needed Before V1 Read-Only Scanner

To build V1 scanner later, need:

```text
symbol universe
BingX contract metadata
1m/5m/15m/1h/4h klines
ticker/spread
order book depth
account balance/positions read-only
journal storage schema
TradingAgents structured review prompt
OpenClaw notification target
```

### 37.14 Minimum Data Needed Before V2 VST Execution

Before placing VST orders, need:

```text
validated order precision
min size/min notional
margin/leverage mode
position mode: one-way vs hedge
SL/TP order behavior tested
cancel/replace behavior tested
reconcile by clientOrderId tested
failure handling tested for 429/418/504/network timeout
```

### 37.15 Readiness Checklist

```text
[ ] Per-symbol contract metadata loaded
[ ] Fee/slippage/funding model defined
[ ] Stable universe finalized
[ ] Entry scoring tested read-only
[ ] TradingAgents structured review tested
[ ] Journal writes complete signal/order/position records
[ ] Daily review computes target level state
[ ] OpenClaw notifications tested
[ ] VST order lifecycle tested with tiny size
[ ] Break-even after TP1 tested
[ ] DCA/add risk accounting tested
[ ] Emergency stop/cancel-all tested
```

Conclusion:

```text
The plan is broad enough for a real trader design.
The next missing layer is data specification and read-only scanner design, not execution code yet.
```

## 38. Full Execution Decision Score From Trader-Grade Inputs

User requirement:

```text
Research and convert these into scores:
1. Exchange Constraints
2. Fee, Slippage, Funding
3. Order Book Depth
4. Per-Symbol Volatility Baseline
5. Market Regime / Correlation
6. Event Calendar
7. Reconciliation
8. Strategy Versioning
9. Backtest / Replay

Use these scores to decide whether to place an order and to calculate Entry, SL, and multi TP.
```

This section defines the final execution decision formula.

### 38.1 Final Decision Model

Every candidate entry gets:

```text
market_setup_score      0-100   # trend/structure/momentum/entry quality from previous sections
execution_readiness     0-100   # exchange constraints, fees, book, reconciliation, versioning
risk_context_score      0-100   # volatility, funding, regime, event, correlation
learning_confidence     0-100   # journal/backtest/replay evidence
tradingagents_score     0-100   # TradingAgents structured review
```

Final normalized score:

```text
final_entry_score =
  0.35 * market_setup_score
+ 0.25 * execution_readiness
+ 0.20 * risk_context_score
+ 0.10 * learning_confidence
+ 0.10 * tradingagents_score
```

Reasoning:

- Market setup matters most.
- Execution quality is almost as important because a good idea can fail from bad fills/fees/order constraints.
- Risk context prevents trading into hostile volatility, funding, events, or correlated exposure.
- Learning confidence ensures the strategy has evidence per symbol.
- TradingAgents contributes but does not dominate.

### 38.2 Decision Thresholds

```text
final_entry_score >= 90: place order if no blockers, full score-based risk
85-89: place order if SAFE_TARGET_MODE or strong A setup, normal/reduced risk
80-84: watch or place tiny/learning order only if daily target not reached and risk excellent
70-79: watchlist only
<70: reject
```

DCA/add thresholds:

```text
first add: final_entry_score >= 88
second add: final_entry_score >= 92
third add: final_entry_score >= 95 and position already protected or risk remains excellent
```

After daily target reached:

```text
OPPORTUNITY_EXPANSION_MODE requires final_entry_score >= 87 for primary symbols
OPPORTUNITY_EXPANSION_MODE requires final_entry_score >= 92 for secondary/high-beta symbols
```

### 38.3 Hard Blockers

Any hard blocker rejects order regardless of score.

```text
exchange apiStateOpen=false
symbol not tradable
quantity below min or price precision invalid
no valid SL
RR_TP2 < 1.5
spread above max threshold
order book depth insufficient for planned size
funding extremely hostile and holding likely crosses funding
high-impact event imminent with unstable spread
reconciliation state unknown
open orders/positions cannot be trusted
live trading not approved
strategy_version missing
journal write unavailable
```

## 39. Score Group 1: Exchange Constraints 0-100

Purpose:

```text
Ensure the plan is executable on BingX exactly as designed.
```

Inputs:

```text
apiStateOpen
apiStateClose
pricePrecision
quantityPrecision
tradeMinQuantity
tradeMinUSDT
max leverage
fee rates
trigger support
min/max order constraints
```

Score:

```text
exchange_constraints_score =
  tradability_score        0-25
+ precision_score          0-20
+ min_size_score           0-20
+ leverage_fit_score       0-20
+ trigger_support_score    0-15
```

Scoring:

```text
tradability_score:
  25 if apiStateOpen=true and apiStateClose=true
  10 if close only
  0 if open=false

precision_score:
  20 if entry/SL/TP can round without material RR damage
  10 if rounding slightly worsens RR
  0 if rounding invalidates plan

min_size_score:
  20 if planned quantity and notional exceed min comfortably
  10 if barely above min
  0 if below min

leverage_fit_score:
  20 if required leverage <= allowed leverage cap
  0 if required leverage > cap

trigger_support_score:
  15 if SL/TP trigger orders supported for symbol
  0 if protective order behavior cannot be confirmed
```

Hard blockers:

```text
apiStateOpen=false for new entry
apiStateClose=false for unmanaged position
planned quantity below min after rounding
SL/TP cannot be represented with valid precision
```

## 40. Score Group 2: Fee, Slippage, Funding 0-100

Purpose:

```text
Measure whether expected profit survives real trading costs.
```

Inputs:

```text
maker fee
taker fee
trigger fee
spread cost
slippage estimate
funding rate
next funding timestamp
expected holding time
```

Score:

```text
cost_score =
  fee_score          0-25
+ slippage_score     0-25
+ funding_score      0-25
+ net_rr_score       0-25
```

Cost formulas:

```text
round_trip_fee_pct = entry_fee_pct + exit_fee_pct
spread_cost_pct = spread_pct / 2 for limit maker estimate, spread_pct for market/taker estimate
slippage_cost_pct = estimated_slippage_pct_entry + estimated_slippage_pct_exit
funding_cost_pct = funding_rate_pct * expected_funding_intervals * direction_sign
all_in_cost_pct = round_trip_fee_pct + spread_cost_pct + slippage_cost_pct + funding_cost_pct
```

Net RR:

```text
gross_reward_pct = abs(TP2 - entry) / entry
risk_pct = abs(entry - SL) / entry
net_reward_pct = gross_reward_pct - all_in_cost_pct
net_RR_TP2 = net_reward_pct / risk_pct
```

Score guide:

```text
fee_score: high if fees are small relative to expected move
slippage_score: high if estimated slippage < 10% of R
funding_score: high if funding neutral/favorable or trade likely exits before funding
net_rr_score: high if net_RR_TP2 >= 2.0
```

Hard blockers:

```text
net_RR_TP2 < 1.5
all_in_cost_pct > 30% of expected TP1 reward
funding extremely hostile and expected holding crosses funding window
```

## 41. Score Group 3: Order Book Depth 0-100

Purpose:

```text
Ensure entry can fill cleanly and exits are realistic.
```

Inputs:

```text
best bid/ask
spread_pct
bid depth within 0.1%, 0.2%, 0.5%
ask depth within 0.1%, 0.2%, 0.5%
order book imbalance
depth at planned entry zone
depth near stop zone
depth near TP zones
```

Score:

```text
order_book_score =
  spread_score          0-25
+ entry_depth_score     0-25
+ exit_depth_score      0-20
+ imbalance_score       0-15
+ book_stability_score  0-15
```

Depth coverage:

```text
entry_depth_coverage = depth_near_entry / planned_notional
exit_depth_coverage = min(depth_near_TP1, depth_near_TP2, depth_near_stop) / planned_notional
```

Score guide:

```text
coverage >= 5x planned notional: high
coverage 2-5x: acceptable
coverage 1-2x: small size only
coverage <1x: reject or reduce size
```

Hard blockers:

```text
spread_pct > symbol max spread
entry_depth_coverage < 1.0
exit_depth_coverage < 1.0 for planned size
book stale or rapidly disappearing
```

## 42. Score Group 4: Per-Symbol Volatility Baseline 0-100

Purpose:

```text
Judge if this symbol's current volatility is tradable relative to its own normal behavior.
```

Inputs:

```text
ATR_5m_pct
ATR_15m_pct
ATR_1h_pct
ATR_percentile per symbol
wick_depth_percentile
shock_candle_rate
mean_reversion_rate
trend_continuation_rate
```

Score:

```text
volatility_baseline_score =
  atr_regime_score          0-30
+ wick_quality_score        0-20
+ shock_risk_score          0-20
+ symbol_behavior_fit_score 0-20
+ stop_fit_score            0-10
```

ATR percentile guide:

```text
20-70 percentile: ideal normal tradable volatility
70-85 percentile: opportunity but require wider stop / smaller size
>85 percentile: high risk, trade only A+ setups
<20 percentile: too quiet, TP may be slow/unrealistic
```

Hard blockers:

```text
shock candle active
ATR so high that valid SL exceeds risk budget
ATR so low that net TP after fees is unrealistic
symbol currently outside allowed volatility band
```

## 43. Score Group 5: Market Regime / Correlation 0-100

Purpose:

```text
Avoid taking isolated signals against portfolio/regime reality.
```

Inputs:

```text
BTC trend/regime
ETH/BTC relative strength
altcoin breadth
XAUT/SILVER defensive regime
correlation with open positions
current long/short exposure
risk-on/risk-off state
```

Score:

```text
regime_correlation_score =
  market_regime_score      0-30
+ direction_alignment      0-25
+ correlation_penalty_fit  0-20
+ diversification_score    0-15
+ exposure_balance_score   0-10
```

Correlation adjustment:

```text
if new trade increases already-heavy correlated exposure:
    subtract 10-30 points or reduce size
if new trade diversifies exposure with good score:
    add up to 10 points
```

Examples:

```text
BTC long + ETH long + SOL long = high correlated crypto beta
BTC long + XAUT long may be more diversified depending regime
```

Hard blockers:

```text
portfolio already at max correlated exposure
market regime strongly against candidate direction
BTC liquidation cascade while adding alt longs
```

## 44. Score Group 6: Event Calendar 0-100

Purpose:

```text
Avoid passive fills during known event risk.
```

Inputs:

```text
macro event calendar
token-specific news/unlocks
exchange maintenance
funding windows
earnings-like crypto events, upgrades, governance votes
scheduled economic releases
```

Score:

```text
event_score =
  macro_event_score       0-30
+ token_event_score       0-25
+ funding_window_score    0-20
+ maintenance_score       0-15
+ news_stability_score    0-10
```

Time risk guide:

```text
high-impact event within 30 minutes: reject new passive entries
high-impact event within 2 hours: reduce size / require A+ score
normal calendar: full score
```

Hard blockers:

```text
exchange maintenance imminent
major event within 30m and spread/volatility unstable
token unlock/news shock active
```

## 45. Score Group 7: Reconciliation 0-100

Purpose:

```text
Never place new orders when current account state is uncertain.
```

Inputs:

```text
account balance freshness
positions freshness
open orders freshness
trigger orders freshness
last reconciliation time
clientOrderId consistency
orphan order detection
API latency/error rate
```

Score:

```text
reconciliation_score =
  account_state_score     0-25
+ order_state_score       0-25
+ position_state_score    0-25
+ system_health_score     0-25
```

Freshness requirements:

```text
balance/positions <= 10s old for execution
open orders <= 10s old for execution
market data <= 5s old for execution
```

Hard blockers:

```text
unknown position state
open order query failing
orphan orders detected and unresolved
previous write action not reconciled
API error rate high
clock drift/timestamp errors
```

## 46. Score Group 8: Strategy Versioning 0-100

Purpose:

```text
Ensure every decision is traceable and learnable.
```

Inputs:

```text
strategy_version
symbol_profile_version
scoring_model_version
risk_model_version
TradingAgents_prompt_version
executor_version
journal_schema_version
```

Score:

```text
versioning_score =
  version_completeness_score 0-40
+ journal_compat_score       0-25
+ config_snapshot_score      0-20
+ reproducibility_score      0-15
```

Hard blockers:

```text
strategy_version missing
journal write unavailable
cannot snapshot config for decision
```

Reason:

```text
If a trade wins or loses, we must know exactly which rules produced it.
```

## 47. Score Group 9: Backtest / Replay Evidence 0-100

Purpose:

```text
Prefer setups that have worked historically for this symbol/profile.
```

Inputs:

```text
symbol profile historical win rate
setup type expectancy_R
TP1 hit rate
SL hit rate
break-even stop rate
limit fill rate
missed-trade rate
DCA success rate
sample size
recency of data
```

Score:

```text
replay_evidence_score =
  expectancy_score       0-30
+ sample_size_score      0-20
+ fill_quality_score     0-15
+ TP_behavior_score      0-15
+ DCA_history_score      0-10
+ recency_score          0-10
```

Sample size adjustment:

```text
if sample_size < 20:
    cap replay_evidence_score at 60
if sample_size < 50:
    cap replay_evidence_score at 80
```

Hard blockers:

```text
setup type has strongly negative expectancy with enough samples
DCA style has repeated large losses for this symbol
```

## 48. Combining The 9 Trader-Grade Scores

These nine groups feed three higher-level scores.

```text
execution_readiness =
  0.30 * exchange_constraints_score
+ 0.25 * cost_score
+ 0.25 * order_book_score
+ 0.20 * reconciliation_score
```

```text
risk_context_score =
  0.35 * volatility_baseline_score
+ 0.30 * regime_correlation_score
+ 0.25 * event_score
+ 0.10 * versioning_score
```

```text
learning_confidence =
  0.80 * replay_evidence_score
+ 0.20 * versioning_score
```

Then final:

```text
final_entry_score =
  0.35 * market_setup_score
+ 0.25 * execution_readiness
+ 0.20 * risk_context_score
+ 0.10 * learning_confidence
+ 0.10 * tradingagents_score
```

## 49. Entry, SL, Multi-TP Formula

### 49.1 Inputs

```text
current_price
side
structure_zones
ATR_5m, ATR_15m, ATR_1h
order_book_depth
symbol_profile
fee/slippage/funding costs
risk budget
```

### 49.2 Entry Formula

Generate candidate limit prices from zones:

```text
candidate_limits = [
  EMA/VWAP pullback,
  support/resistance retest,
  breakout/breakdown retest,
  demand/supply zone edge,
  fib pullback if trend is clean
]
```

For each candidate:

```text
entry = rounded_to_price_precision(candidate_limit)
```

Select entry with highest:

```text
entry_objective =
  0.35 * price_quality
+ 0.30 * fill_probability
+ 0.20 * structure_validity
+ 0.15 * net_RR
```

Reject if:

```text
fill requires invalidation
entry not valid after precision rounding
entry depth insufficient
```

### 49.3 SL Formula

Long:

```text
structure_SL = nearest valid swing low/support below entry
atr_SL = entry - ATR_15m * symbol_stop_atr_multiplier
SL = min(structure_SL, atr_SL) if both are valid below entry
```

Short:

```text
structure_SL = nearest valid swing high/resistance above entry
atr_SL = entry + ATR_15m * symbol_stop_atr_multiplier
SL = max(structure_SL, atr_SL) if both are valid above entry
```

Then round:

```text
SL = rounded_to_price_precision(SL)
```

Validate:

```text
risk_pct = abs(entry - SL) / entry
risk_amount = quantity * abs(entry - SL)
RR_TP2 >= 1.5
SL outside normal noise band
SL not beyond risk budget
```

### 49.4 TP Formula

Define R:

```text
R = abs(entry - SL)
```

Base TP ladder:

Long:

```text
TP1_raw = entry + 1R
TP2_raw = entry + 2R
TP3_raw = entry + 3R
```

Short:

```text
TP1_raw = entry - 1R
TP2_raw = entry - 2R
TP3_raw = entry - 3R
```

Adjust TP to liquidity/structure:

```text
TP1 = nearest realistic liquidity/structure target around 1R
TP2 = nearest realistic liquidity/structure target around 2R
TP3 = nearest realistic liquidity/structure target around 3R or trailing
```

Constraints:

```text
TP1 must be reachable before major opposing level
TP2 net_RR must remain >= 1.5
TP targets must account for fees/slippage
TP prices must be valid after rounding
```

### 49.5 TP Split Formula

Default:

```text
if final_entry_score >= 85:
    TP split = 40/40/20
else:
    TP split = 50/30/20
```

Opportunity expansion mode:

```text
if final_entry_score >= 92 and trend regime strong:
    TP split = 30/40/30 to keep larger runner
```

Safe target mode:

```text
prefer 50/30/20 for faster target capture if daily target not reached
```

### 49.6 Break-Even After TP1

After TP1 fills:

```text
break_even = weighted_average_entry +/- fee_buffer
```

Long:

```text
break_even_SL = weighted_average_entry * (1 + fee_buffer_pct)
```

Short:

```text
break_even_SL = weighted_average_entry * (1 - fee_buffer_pct)
```

Initial:

```text
fee_buffer_pct = max(0.05%, estimated_round_trip_cost_pct_on_remaining_position)
```

## 50. Final Order Decision Output

Every approved plan must produce:

```json
{
  "decision": "PLACE_LIMIT|WAIT|REJECT|ADJUST",
  "symbol": "BTC-USDT",
  "side": "LONG",
  "mode": "SAFE_TARGET_MODE",
  "entry": 80000,
  "stop_loss": 79500,
  "take_profits": [80500, 81000, 81500],
  "tp_split": [0.4, 0.4, 0.2],
  "break_even_after_tp1": 80040,
  "quantity": 0.85,
  "risk_amount": 429.31,
  "risk_pct_equity": 0.1875,
  "final_entry_score": 88.4,
  "score_groups": {
    "market_setup": 87,
    "execution_readiness": 91,
    "risk_context": 84,
    "learning_confidence": 72,
    "tradingagents": 80
  },
  "hard_blockers": [],
  "reason": "Clean 1h uptrend pullback, valid limit near 15m support, acceptable fill probability, net RR > 2.0."
}
```

If rejected:

```json
{
  "decision": "REJECT",
  "symbol": "SOL-USDT",
  "reason": "Spread and volatility too high; entry would fill only after structure invalidation.",
  "hard_blockers": ["fill_requires_invalidation", "volatility_above_allowed_band"]
}
```

## 51. Research Tasks Before Coding Execution

Planning/research tasks:

```text
1. Pull BingX contract metadata for primary/secondary symbols.
2. Define per-symbol precision/min-size constraints.
3. Pull funding endpoints and define funding score.
4. Pull order book endpoint and define depth score.
5. Build per-symbol volatility baselines from historical klines.
6. Define event calendar data sources.
7. Define reconciliation state machine.
8. Define strategy version snapshot schema.
9. Define replay labels and metrics.
10. Validate formulas on historical sample before VST order execution.
```

Only after these are specified should V1 scanner implementation start.

## 52. Final Strategy Lock And Next Operating Plan

Strategy locked at planning level:

```text
Stable-first, score-driven, limit-entry-first, TradingAgents-reviewed, journal-learning trader.
```

Core answer:

```text
Default behavior: monitor first, place limit entry when the score says the entry is worth taking.
Do not enter immediately by market order except rare emergency/opportunity cases with explicit rule support.
```

### 52.1 Why Monitor Then Place Limit

User prefers stable markets and beautiful entries.

Therefore:

```text
A good trader does not chase.
A good trader waits for price to come to the planned zone.
A good trader knows where thesis is invalid before entering.
```

Limit-entry-first is preferred because:

- Better RR.
- Lower slippage.
- Clearer invalidation.
- Better journal learning.
- More disciplined execution.

### 52.2 When To Place Limit Entry

Place limit entry only when all are true:

```text
final_entry_score >= mode threshold
no hard blockers
entry zone is valid
fill probability is acceptable
SL and multi-TP are already calculated
risk budget is available
TradingAgents does not veto
reconciliation state is clean
journal write is available
OpenClaw notification path is healthy
```

Mode thresholds:

```text
SAFE_TARGET_MODE: final_entry_score >= 85 preferred, minimum 82
OPPORTUNITY_EXPANSION_MODE: final_entry_score >= 87 primary, >=92 secondary/high-beta
PROFIT_PROTECTION_MODE: final_entry_score >= 95
DCA/add: >=88 first add, >=92 second add, >=95 third add
```

### 52.3 When To Wait Without Placing Order

Wait if:

```text
setup direction is good but entry is not beautiful yet
limit fill probability too low
price is mid-range
spread temporarily wide
ATR/shock candle too high
TradingAgents says WAIT
event risk is near
current daily profit target already protected and setup is not exceptional
```

Waiting should still journal the candidate.

Reason:

```text
Missed/waited setups teach whether the system was too conservative or correctly patient.
```

### 52.4 When To Enter Immediately

Immediate market entry is not default.

Allow only when:

```text
final_entry_score >= 95
liquidity and spread are excellent
breakout/retest already confirmed and waiting for pullback likely misses move
RR remains >= 1.8 after slippage/fees
stop can be placed immediately
position size is reduced or normal, never oversized
TradingAgents supports urgency
```

Market order mode should be named:

```text
URGENT_CONFIRMATION_ENTRY
```

Hard rule:

```text
No market entry in SAFE_TARGET_MODE unless final_entry_score >= 95 and all risk checks pass.
```

### 52.5 Order Type Preference

Default order priority:

```text
1. LIMIT entry at planned zone
2. POST_ONLY limit if fill probability and maker conditions are acceptable
3. LIMIT with TTL and cancel/replace logic
4. MARKET only under URGENT_CONFIRMATION_ENTRY rules
```

Limit TTL:

```text
5m scalp entry: 15-30 minutes
15m setup: 1-4 hours
1h setup: 4-12 hours
```

Cancel if stale or invalidated.

### 52.6 Monitoring Loop

Read-only scanner should run continuously.

Cadence:

```text
Every 1m:
- refresh open orders/positions if execution enabled
- monitor placed limits and active positions

Every 5m:
- refresh ticker/spread/order book
- update fill probability for active candidate entries

Every 15m:
- rescore primary + active secondary symbols
- update entry zones and candidate limits

Every 1h:
- full primary + secondary universe scan
- TradingAgents review top candidates

Every 4h:
- regime/correlation refresh

Daily:
- journal review
- level ladder update
- strategy/profile recommendations
```

### 52.7 Next Implementation Plan

Do not jump directly to execution.

Next phase should be V1 read-only scanner.

V1 goals:

```text
1. Load primary/secondary universe.
2. Pull BingX contract metadata.
3. Pull klines/timeframes.
4. Pull ticker/spread/order book.
5. Compute volatility baselines.
6. Generate candidate limit entries.
7. Compute final_entry_score.
8. Ask TradingAgents to review top candidates.
9. Produce ranked table.
10. Write signal journal.
11. Notify OpenClaw for high-score candidates.
```

V1 should not place orders.

Reason:

```text
Before money/execution, prove the system can identify good entries and explain them.
```

### 52.8 V1 Output Example

```text
Rank Symbol Side Mode Score Entry SL TP1 TP2 TP3 Fill% RR TA Action
1    BTC    LONG SAFE 88.4 80000 79500 80500 81000 81500 72 2.0 APPROVE PLACE_WHEN_ENABLED
2    XAUT   LONG SAFE 86.1 3280  3264  3296  3312  3328  68 2.0 APPROVE WATCH_LIMIT
3    ETH    SHORT SAFE 79.5 ...   ...   ...   ...   ...   55 1.7 WAIT   WATCH_ONLY
```

### 52.9 Final Policy

```text
The trader watches continuously.
The trader places limit entries when score, risk, and timing are good.
The trader does not chase by default.
The trader can use market entry only for rare very-high-score confirmed moves.
The trader journals every candidate, including missed and rejected entries.
```

## 53. Runtime Triggers And Order Notifications

User-approved trigger schedule:

```text
5m  = market micro scan: ticker, spread, order book, fill probability
15m = entry scoring scan: primary symbols + active watchlist
1h  = full universe scan + TradingAgents review top candidates
1d  = daily journal review + target level update
```

### 53.1 Trigger Responsibilities

#### 5m Market Micro Scan

Purpose:

```text
Keep microstructure fresh.
```

Tasks:

```text
refresh ticker
refresh spread
refresh order book depth
refresh short timeframe candles
update fill probability for candidate limits
detect if entry zones became invalid
write micro snapshot if candidate is active
notify only if a high-score setup changes materially
```

#### 15m Entry Scoring Scan

Purpose:

```text
Find and rank actionable entries.
```

Tasks:

```text
scan primary symbols
scan active secondary/watchlist symbols
generate candidate limit entries
calculate entry_score and final_entry_score
apply hard blockers
update signal journal
notify if candidate crosses actionable threshold
```

#### 1h Full Universe Scan + TradingAgents Review

Purpose:

```text
Perform deeper analysis and TradingAgents review.
```

Tasks:

```text
scan primary + secondary universe
rank top candidate plans
send top candidates to TradingAgents
apply TradingAgents score adjustment/veto
publish final ranked table
notify if a candidate is ready for order placement or watchlist priority
```

#### 1d Daily Journal Review

Purpose:

```text
Learn and update strategy state.
```

Tasks:

```text
calculate daily PnL and target hit status
update target level ladder
review symbol profiles
review missed entries
review TradingAgents accuracy
review DCA/add performance
propose strategy adjustments
notify daily summary
```

### 53.2 Order-State Notification Rule

User requirement:

```text
When order state changes, notify me.
```

Notify immediately for:

```text
limit order placed
order adjusted/replaced
order canceled
entry filled
partial fill
SL placed
SL moved
SL failed to place or modify
TP placed
TP hit
TP1 hit and SL moved to break-even
break-even SL hit
profit-lock SL hit
full position closed
DCA/add placed
DCA/add filled
reconciliation error
unprotected position detected
```

### 53.3 Notification Content

Every order notification should include:

```text
symbol
side
action
entry/limit/fill price
quantity
SL
TP ladder
risk amount
risk % equity
final_entry_score
mode
reason
next action
```

Example entry placed:

```text
[trading] LIMIT PLACED - BTC-USDT LONG
Entry: 80000
SL: 79500
TP: 80500 / 81000 / 81500
Risk: 429 VST
Score: 88.4
Mode: SAFE_TARGET_MODE
Reason: 1h uptrend pullback to 15m support.
```

Example fill:

```text
[trading] ENTRY FILLED - BTC-USDT LONG
Fill: 80020
Qty: 0.85
SL/TP verification: in progress
Next: place/verify SL and TP orders.
```

Example TP1:

```text
[trading] TP1 HIT - BTC-USDT LONG
Closed: 40%
SL moved to break-even: 80040
Remaining: 60%
Trade protected from net loss if SL fills normally.
```

Example critical:

```text
[trading] CRITICAL - BTC-USDT LONG
TP1 hit but SL move to break-even failed.
Action: retrying/reconciling; close remaining if still unprotected.
```

### 53.4 Notification Channel

Use OpenClaw direct message command:

```bash
openclaw message send --channel discord --target channel:1504852470831120404 --message '[trading] ...'
```

Also write JSONL event for durable history if future Secretary automation reads it:

```text
.openclaw/outbox/events.jsonl
```

### 53.5 Execution Phase Note

In V1 read-only phase:

```text
Only scan/review/daily notifications exist.
No order-state notifications because no orders are placed.
```

In V2+ execution phase:

```text
Order monitor must run frequently enough to detect fills and protect positions.
Use REST polling at least every 60s.
For live trading, prefer WebSocket/user stream plus REST fallback.
```

## 54. Capital, Margin, And Leverage Policy

Last captured: 2026-05-17.

Current BingX VST account snapshot at capture time:

```text
Asset: VST
Equity: 228,963.2954 VST
Available margin: 228,963.2954 VST
Used margin: 0
Open positions: 0
Open orders: 0
```

Private BingX note:

```text
Signed requests must sign params in insertion order. Do not sort params before signing.
Sorting with recvWindow caused BingX code=100001 signature mismatch.
```

### 54.1 Terms

```text
Equity = total account value.
Margin allocation = percent of equity used as margin for one order.
Margin used = actual VST locked by the exchange.
Leverage = multiplier applied to margin.
Position notional = full order size after leverage.
Quantity = coin/contract amount.
Risk per trade = percent of equity lost if stop loss is hit.
Stop distance = distance from entry to stop loss.
Max loss = equity * risk_pct.
```

Example:

```text
Equity: 228,963 VST
Margin allocation: 10%
Margin used: 22,896 VST
Leverage: 5x
Position notional: 114,481 VST
```

### 54.2 Risk-First Sizing Formula

Never choose leverage randomly. Compute size from risk and stop distance first.

```text
max_loss = equity * risk_pct
position_notional = max_loss / stop_distance_pct
margin_used = position_notional / leverage
margin_allocation_pct = margin_used / equity
```

Leverage can be derived from a margin cap:

```text
target_margin_used = equity * target_margin_allocation_pct
target_leverage = position_notional / target_margin_used
```

Then clamp by symbol class and market quality:

```text
BTC/ETH: 3x-6x
SOL/BNB/XRP/LINK: 2x-5x
Medium alts: 1x-3x
Gold/Silver: 1x-3x

Reduce leverage when spread is wide, depth is weak, volatility is high, or TradingAgents flags risk.
Increase only when final_entry_score >= threshold, entry_score is high, spread/depth are clean, and stop distance is tight but valid.
```

TradingAgents should advise risk mode and caps, not pick leverage by intuition:

```text
risk_mode: SAFE | NORMAL | AGGRESSIVE
confidence: 0-100
volatility_risk: LOW | MEDIUM | HIGH
liquidity_risk: LOW | MEDIUM | HIGH
max_risk_pct_equity
max_margin_allocation_pct
leverage_cap
```

The execution layer computes leverage from the formula and enforces caps.

### 54.3 Level 1 Daily Target Allocation

Level 1 target:

```text
daily_profit_target_pct = 0.25% equity
```

For equity `228,963.2954 VST`:

```text
daily target = 572.41 VST
```

When joining up to 5 pairs/metal positions at the same time:

```text
total_active_margin_cap = 50% equity
reserve_margin_floor = 50% equity
max_active_positions = 5
base_margin_allocation_per_position = 10% equity
```

So at the captured equity:

```text
max margin per position ~= 22,896 VST
max active margin all positions ~= 114,481 VST
reserve kept aside ~= 114,481 VST
```

### 54.4 Risk Per Trade By Daily State

Before daily target is reached, use safe mode:

```text
risk_per_trade = 0.12%-0.15% equity
max_total_open_risk with 5 positions = 0.60%-0.75% equity
```

After the 0.25% daily target is secured, risk may increase only for clean setups:

```text
risk_per_trade = 0.18%-0.25% equity
max_total_open_risk with 5 positions = 0.90%-1.25% equity
```

Do not use full 10% margin just because margin is available. Margin allocation is a cap. Risk-first sizing decides actual notional.

### 54.5 ETH Example From 2026-05-17

TradingAgents deep scan at capture time:

```text
ETH-USDT SHORT
Entry: 2181.3150
SL: 2187.7123
Stop distance: ~0.293%
Best entry score: 93.07
Final score: 80.12
Action: WATCH
```

If SAFE risk is `0.15% equity`:

```text
max_loss = 228,963 * 0.15% = 343.44 VST
position_notional = 343.44 / 0.293% ~= 117,215 VST
leverage = 5x
margin_used ~= 23,443 VST
margin_allocation ~= 10.24% equity
```

This fits the 5-position Level 1 policy, but the setup remains `WATCH` until final score reaches the execution threshold and no blocker exists.

## 55. BingX Limit Entry With Attached TP/SL

Last captured: 2026-05-17.

The BingX app can set TP/SL before a limit entry is filled. The Swap V2 API supports the same behavior by passing `stopLoss` and `takeProfit` JSON strings in the original entry order payload.

### 55.1 Preferred Limit Entry Flow

For VST/demo limit entries:

```text
1. Reconcile current positions and open orders.
2. Set leverage before placing the order. Set both LONG and SHORT sides in hedge mode to avoid stale leverage surprises.
3. Place LIMIT entry with attached stopLoss and takeProfit JSON strings.
4. Reconcile open order and verify takeProfit/stopLoss fields are attached.
5. Notify OpenClaw.
6. Monitor fills. If an order fills, verify protection exists immediately.
```

Do not place a naked limit entry when the API supports attached protection.

### 55.2 Payload Shape

Example LONG limit entry:

```json
{
  "symbol": "SOL-USDT",
  "side": "BUY",
  "positionSide": "LONG",
  "type": "LIMIT",
  "quantity": "913.00",
  "price": "86.6203",
  "timeInForce": "GTC",
  "clientOrderId": "tbls-...",
  "stopLoss": "{\"type\":\"STOP_MARKET\",\"stopPrice\":86.31952904,\"workingType\":\"MARK_PRICE\"}",
  "takeProfit": "{\"type\":\"TAKE_PROFIT_MARKET\",\"stopPrice\":87.52300217,\"workingType\":\"MARK_PRICE\"}"
}
```

Example SHORT limit entry:

```json
{
  "symbol": "NEAR-USDT",
  "side": "SELL",
  "positionSide": "SHORT",
  "type": "LIMIT",
  "quantity": "33626",
  "price": "1.5000",
  "timeInForce": "GTC",
  "clientOrderId": "tbls-...",
  "stopLoss": "{\"type\":\"STOP_MARKET\",\"stopPrice\":1.50823611,\"workingType\":\"MARK_PRICE\"}",
  "takeProfit": "{\"type\":\"TAKE_PROFIT_MARKET\",\"stopPrice\":1.47555998,\"workingType\":\"MARK_PRICE\"}"
}
```

Use TP highest target when only one attached TP is available:

```text
takeProfit = TP3 / highest planned target
stopLoss = planned SL
```

### 55.3 Signing Rule For Attached JSON

Important BingX quirk:

```text
When stopLoss/takeProfit JSON strings are present, sign the query string with raw JSON characters preserved.
Do not percent-encode the JSON before signing.
Normal urlencode caused BingX code=100001 signature mismatch.
```

Working signing form:

```python
query = urlencode(list(payload.items()), safe='{}":,')
signature = hmac_sha256(secret, query)
url = base + path + '?' + query + '&signature=' + signature
```

Regular signed calls without JSON can use the normal insertion-order signing client.

### 55.4 Multi-TP Limitation

The attached entry payload supports one `takeProfit` and one `stopLoss` field.

Policy for now:

```text
Attach only one TP at TP3/highest target.
Attach full-position SL.
If future strategy needs TP1/TP2/TP3 split, place extra reduce-only TP orders after fill and positionId reconciliation, or use an API-supported split mechanism after testing.
```

### 55.5 Race Condition Lesson

On 2026-05-17, while cancel-replacing four pending limit orders to add attached TP/SL, `NEAR-USDT` filled before replacement. The bot immediately reconciled positions, found `positionId`, and placed reduce-only SL/TP after fill.

Lesson:

```text
Cancel-replace can race with fills.
Always reconcile positions and open orders after every cancel batch before placing replacements.
If a pending entry fills during replacement, stop replacing that symbol and protect the position immediately.
```

NEAR example:

```text
NEAR-USDT SHORT filled at 1.5000
Qty: 33626
Leverage: 3x
PositionId: 2055710373492822016
SL: 1.5082 reduce-only
TP: 1.4756 reduce-only
```

### 55.6 Orders Updated On 2026-05-17

Pending limit entries with attached SL/TP:

```text
DOGE-USDT LONG 3x
Entry: 0.1093262
Qty: 529848
SL attached: 0.10880776
TP attached: 0.11088152
OrderId: 2055710680528457728

SOL-USDT LONG 4x
Entry: 86.6203
Qty: 913.00
SL attached: 86.31952904
TP attached: 87.52300217
OrderId: 2055710682411700224

BTC-USDT LONG 5x
Entry: 78108.0
Qty: 1.406
SL attached: 77912.7557355
TP attached: 78693.8359935
OrderId: 2055710684546600960
```

## 56. Swing-Based Stop Loss And Risk-First Entry

Last captured: 2026-05-17.

New lesson: ATR-only stops were too mechanical and some entries were too easy to fill. Stops should be based on nearby market structure first, then position size/leverage should adapt to that risk.

### 56.1 Stop Placement

For each candidate entry:

```text
LONG:
  stop_loss = recent swing low - buffer

SHORT:
  stop_loss = recent swing high + buffer
```

Use 15m swing structure for default entries:

```text
swing_lookback = last 48 x 15m candles
buffer = clamp(ATR_15m * 0.35, 0.06%, 0.45%)
```

Fallback only when swing structure is invalid:

```text
fallback_stop_pct = clamp(ATR_15m * 1.6, 0.35%, 2.2%)
```

### 56.2 Entry Selection

Do not optimize for easiest fill. Prefer entries that give enough distance from current price and make the swing-based invalidation clear.

Preferred entry is near the old high/low itself:

```text
LONG:
  find recent swing low
  choose limit entry close to that swing low, slightly above it if needed for fill probability
  place SL below swing low + buffer

SHORT:
  find recent swing high
  choose limit entry close to that swing high, slightly below it if needed for fill probability
  place SL above swing high + buffer
```

This maximizes potential reward and minimizes risk distance, while still keeping a realistic chance to fill.

Entry candidate scoring now weighs:

```text
price_quality          30%
fill_probability       16%
risk_reward            18%
orderbook_support      15%
risk_distance_score    13%
volatility_fit          8%
```

The price quality score now measures distance from the swing anchor, not just distance from current price. Easiest-fill entries away from the old high/low should lose score.

Risk distance score prefers stops that are neither too tight nor too wide:

```text
ideal_stop_pct ~= max(ATR_15m * 1.8, 0.45%)
stop_pct < 0.20% => blocker: stop_too_tight
stop_pct > 3.20% => blocker: stop_too_wide
```

### 56.3 Position Size And Leverage

After entry and swing stop are chosen:

```text
stop_distance_pct = abs(entry - stop_loss) / entry
max_loss = equity * risk_pct
position_notional = max_loss / stop_distance_pct
leverage = position_notional / target_margin
```

This means wider, safer stops automatically reduce size or require adjusted leverage. The bot should not keep the same quantity when SL distance changes.

Core rule:

```text
Move SL to the market-structure invalidation point.
Then resize the trade so max loss remains acceptable.
Do not keep a tight SL just to allow a larger position.
```

### 56.4 Current Example After Change

ETH scan after swing-stop change:

```text
ETH-USDT SHORT
Entry: 2178.8913
SL: 2189.1697
Stop basis: swing_high
Stop distance: 0.4717%
Entry score: 93.87
Fill probability: 77.92%
```

Compared to prior entries, this is less eager to fill but has a clearer invalidation beyond swing high.


## 57. Swing Trap Limit Exception

Last captured: 2026-05-17.

User corrected behavior: do not become timid just because the current market is not immediately perfect. The bot should actively search top 20 symbols, find entries near old swing high/low, and place passive limit traps waiting for price to reach the high-quality zone.

Distinction:

```text
final_entry_score = current full-market readiness
best_entry_score = quality of the planned limit trap
```

SAFE mode may place a pending limit order even when `final_entry_score < 82` if the limit trap itself is high quality:

```text
best_entry_score >= 90
anchor_distance_pct <= 0.20
fill_probability_pct >= 55
no blockers
SL outside swing + buffer
risk/leverage within capital policy
```

Do not use this as permission to market chase. The entry must be a passive limit near swing:

```text
SHORT: entry near old swing high, SL above swing high + buffer
LONG: entry near old swing low, SL below swing low + buffer
```

If moving entry closer to the swing improves reward/risk while fill probability remains acceptable, prefer the closer swing entry. If fill probability falls below threshold or risk becomes invalid, reject or keep watch.

Implemented in:

```text
trading_bot/scoring/engine.py
trading_bot/execution/auto_entry.py
```
