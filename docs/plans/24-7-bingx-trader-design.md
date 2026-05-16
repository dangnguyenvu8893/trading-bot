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
