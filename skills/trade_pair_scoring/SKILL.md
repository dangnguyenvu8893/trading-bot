# Trade Pair Scoring Skill

Purpose: score BingX crypto/metal pairs, rank trade candidates, find the best limit entry, set swing-based SL/TP, and compute risk/leverage inputs before any order is placed.

Scope: this skill belongs to `/Users/vudn/Documents/work/trading`. Keep all scoring rules, trading notes, and code in this workspace.

## Code Source Of Truth

Use this code for scoring:

```text
trading_bot/scoring/engine.py
trading_bot/scoring/models.py
trading_bot/scanner.py
```

Run scanner with:

```bash
cd /Users/vudn/Documents/work/trading
uv run python -m trading_bot.cli scan --mode light --limit 20
uv run python -m trading_bot.cli scan --mode deep --limit 10
```

Do not manually invent scores in chat. Pull market data and use scanner/scoring code.

## Current Score Fields

Each `EntryPlan` may include:

```text
symbol
side
current_price
entry
stop_loss
take_profits
tp_split
final_entry_score
best_entry_score
fill_probability_pct
rr_to_tp2
risk_pct_equity
blockers
action
reason
entry_candidates
```

Important score groups:

```text
market_setup
execution_readiness
risk_context
spread
atr_15m_pct
depth_notional
best_entry_pullback_pct
stop_pct
stop_basis
swing_anchor
anchor_distance_pct
risk_distance_score
```

## Swing-Based Entry Rule

Entry must be based on old highs/lows, not just shallow ATR pullbacks.

```text
LONG:
  find recent swing low
  place limit entry near swing low, slightly above if needed for fill probability
  place SL below swing low + buffer

SHORT:
  find recent swing high
  place limit entry near swing high, slightly below if needed for fill probability
  place SL above swing high + buffer
```

Default swing structure:

```text
timeframe = 15m
swing_lookback = last 48 candles
buffer = clamp(ATR_15m * 0.35, 0.06%, 0.45%)
```

Fallback stop only when swing structure is invalid:

```text
fallback_stop_pct = clamp(ATR_15m * 1.6, 0.35%, 2.2%)
```

## Entry Candidate Scoring

Current entry score formula in code:

```text
entry_score =
  0.30 * price_quality_near_swing
+ 0.16 * fill_probability
+ 0.18 * risk_reward
+ 0.15 * orderbook_support
+ 0.13 * risk_distance_score
+ 0.08 * volatility_fit
```

Meaning:

```text
price_quality_near_swing:
  Entry close to swing high/low anchor.

fill_probability:
  Chance the limit order can fill. Important but not dominant.

risk_reward:
  RR to TP2.

orderbook_support:
  Spread and depth around planned side.

risk_distance_score:
  SL distance is not too tight and not too wide.

volatility_fit:
  ATR is tradable, not dead and not chaotic.
```

Important: do not choose easiest-fill entry if it is far from old high/low. Entry near swing has priority.


## Swing Trap Exception

Do not be timid when the market is not beautiful right now but a passive limit trap near swing is beautiful. A limit order can wait for price to come to the planned high-quality zone.

SAFE mode may place a limit even when `final_entry_score < 82` if all swing-trap conditions pass:

```text
best_entry_score >= 90
anchor_distance_pct <= 0.20
fill_probability_pct >= 55
no blockers
SL outside swing + buffer
risk/leverage within capital policy
```

Meaning:

```text
final_entry_score = overall market quality now
best_entry_score = quality of planned limit trap
```

If `best_entry_score` is high and entry is close to swing, prefer placing a patient limit trap instead of freezing. The bot should not chase market, but should not be afraid to set a good pending order.

For SHORT, pushing entry closer to old swing high can improve reward/risk, but reject if fill probability drops below threshold or SL/risk becomes invalid.

For LONG, pushing entry closer to old swing low can improve reward/risk, but reject if fill probability drops below threshold or SL/risk becomes invalid.

## Stop And Risk

After entry and swing stop are chosen:

```text
stop_distance_pct = abs(entry - stop_loss) / entry
max_loss = equity * risk_pct
position_notional = max_loss / stop_distance_pct
margin_used = position_notional / leverage
leverage = position_notional / target_margin
```

Rule:

```text
Set SL at market-structure invalidation first.
Then resize quantity/leverage/budget to keep max loss acceptable.
Do not tighten SL just to increase size.
```

Blockers:

```text
wide_spread
too_quiet
too_volatile
rr_too_low
stop_too_tight
stop_too_wide
```

## Execution Thresholds

SAFE mode normal entry:

```text
final_entry_score >= 82
best_entry_score >= 90
no blockers
entry near swing anchor
SL outside swing + buffer
risk/leverage within capital policy
```

SAFE mode swing-trap entry exception:

```text
best_entry_score >= 90
anchor_distance_pct <= 0.20
fill_probability_pct >= 55
no blockers
```

This exception is allowed because the order is passive limit waiting near swing, not market chasing.

Do not treat `50% active margin` as a target. It is only a cap.

## Daily Target Compatibility

Respect daily target mode:

```text
DAILY_BUILD:
  daily_pnl < 0.25%
  use safe entries only

DAILY_BUFFER:
  0.25% <= daily_pnl < 0.32%
  keep safe strategy to build buffer

ADVENTURE:
  daily_pnl >= 0.32%
  higher leverage allowed only from surplus above 0.25% floor
```

Adventure entries still need swing-based SL and risk sizing.

## Current Implementation Status

Implemented in `trading_bot/scoring/engine.py`:

```text
_swing_levels
_stop_from_swing
_entry_candidate with swing_anchor and anchor_distance_pct
_best_entry_candidate anchored to swing high/low
risk_distance_score
stop_basis / stop_pct output
entry_candidates include swing/SL/risk fields
```

Test:

```bash
uv run pytest tests/test_trading_bot_scoring.py
```

Latest known test status when created: passed.


## Hourly Pending Limit Rebalance

When 5 pending limit slots are filled, hourly scan should not add more exposure blindly. It should compare open pending limits against new candidates.

Rule:

```text
1. Scan top 20 symbols.
2. Score new swing-trap limit candidates.
3. Score current pending limit orders from journal/order metadata.
4. Find weakest pending order by best_entry_score, then final_entry_score, then fill/risk quality.
5. If a new candidate is meaningfully better than the weakest pending order, cancel only the weakest order.
6. Set leverage first, then place the new limit with attached SL/TP.
7. Notify OpenClaw/Secretary in short Vietnamese.
```

Replacement threshold:

```text
new_best_entry_score >= weakest_best_entry_score + 2
new has no blockers
new anchor_distance_pct <= 0.20
new fill_probability_pct >= 55
active margin remains <= 50% cap
```

Do not cancel multiple orders in one hourly run unless user explicitly asks. Prefer one clean replacement per hour.

Current weaker slot to watch first: AVAX-USDT SHORT, because it was placed with relaxed `best_entry_score >= 87` rule to fill 5 slots.


## Range Location Side Bias

Side selection must consider where current price sits inside the recent swing range.

```text
range_position_pct = (current - swing_low) / (swing_high - swing_low) * 100
near_low_score = 100 - range_position_pct
near_high_score = range_position_pct
```

Rule:

```text
near swing low / lower range => LONG score higher
near swing high / upper range => SHORT score higher
mid-range => require stronger confluence; avoid assuming trend alone is enough
```

`score_groups` should include:

```text
range_position_pct
near_low_score
near_high_score
side_score_long
side_score_short
location_score
```

This prevents a far, low-fill LONG from staying attractive only because EMA trend is up. If price is already near the range high, a SHORT swing-trap candidate should usually outrank a deep LONG that may not fill.

## Pending Fill Efficiency

Pending orders are not equal to fresh candidates. A pending order that is beautiful but too far from current price ties up a slot.

Rebalance should reduce the score of pending limits by distance to fill:

```text
LONG distance_to_fill_pct = (current - entry) / current * 100
SHORT distance_to_fill_pct = (entry - current) / current * 100
```

Penalty:

```text
if distance_to_fill_pct > 0.50: subtract progressively
if distance_to_fill_pct > 0.80: subtract more aggressively
```

Meaning: if ETH LONG is far below current price, it can be replaced by a better near-swing candidate, especially if current price is closer to a swing high where SHORT has better location score.
