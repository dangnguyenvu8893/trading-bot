# Position Health Monitor Skill

Purpose: monitor filled BingX positions so the bot can detect thesis invalidation before stop loss, protect profit after TP, and notify the user on every meaningful order-state change.

Scope: this skill belongs to `/Users/vudn/Documents/work/trading`. Keep all strategy notes, journals, and implementation in this workspace.

## Core Loop

Run every 5 minutes via `monitor5`. Do not wait for any scanner.

```text
1. Query BingX positions.
2. Query open orders.
3. Pull market data for each filled symbol: ticker, depth, 5m klines, 15m klines.
4. Verify protection: SL exists and TP exists for every position.
5. Compute position_health_score.
6. Detect TP1/TP events and position quantity changes.
7. Move SL to break-even after first profit milestone.
8. If health weakens, optionally ask TradingAgents for risk review.
9. Decide HOLD / WATCH / REDUCE / EXIT.
10. Journal all decisions and notify OpenClaw for meaningful changes.
```

## Health Score

Use rule score first. TradingAgents may advise, but execution layer owns decisions.

```text
position_health_score =
  0.22 * price_fit
+ 0.23 * trend_alignment
+ 0.15 * orderbook_support
+ 0.12 * volatility_fit
+ 0.18 * protection_score
+ 0.10 * time_decay
```

Component guidance:

```text
price_fit:
  100 when mark is favorable vs entry.
  Penalize when price moves against position before SL.

trend_alignment:
  50 points for 15m EMA10/EMA30 aligned with position.
  50 points for 5m EMA10/EMA30 aligned with position.

orderbook_support:
  Combine spread_score and depth_score.

volatility_fit:
  Prefer controlled ATR, avoid too quiet or too volatile.

protection_score:
  100 if both SL and TP exist.
  40 if only SL exists.
  0 if SL missing.

time_decay:
  Start around 80; reduce if position stays stale without progress.
```

## Decision Bands

```text
health >= 75:
  HOLD

60 <= health < 75:
  WATCH
  No DCA/add.
  Monitor closely.

45 <= health < 60:
  REDUCE
  Close 30%-50% or tighten SL, depending on TradingAgents review and PnL.

health < 45:
  EXIT
  Close full position unless TradingAgents gives very high-confidence hold and no hard blocker exists.
```

Hard blockers override health:

```text
missing SL -> place SL immediately or close position
missing TP -> place TP or notify warning
unreconciled order state -> stop new entries and reconcile
spread spike / liquidity vanish -> reduce or exit
violent reversal against thesis -> reduce or exit
```

## TradingAgents Review

Call TradingAgents when health enters WATCH/REDUCE/EXIT, or when market state changes sharply.

TradingAgents input should include:

```json
{
  "symbol": "ETH-USDT",
  "side": "SHORT",
  "entry": 2179.69,
  "current_price": 2181.2,
  "stop_loss": 2184.3,
  "take_profit": 2160.13,
  "unrealized_pnl": -68.7,
  "position_age_minutes": 18,
  "original_thesis": "SHORT bias from EMA10/EMA30; market entry override near threshold.",
  "original_score": 81.07,
  "market_data": {
    "trend_5m": "aligned|against",
    "trend_15m": "aligned|against",
    "atr_15m_pct": 0.22,
    "spread_pct": 0.001,
    "orderbook_depth": 716440.39
  },
  "protection": {
    "sl_exists": true,
    "tp_exists": true,
    "sl_price": 2184.3,
    "tp_price": 2160.13
  }
}
```

Expected strict JSON output:

```json
{
  "action": "HOLD|WATCH|REDUCE|EXIT",
  "health_score": 0,
  "confidence": 0,
  "thesis_valid": true,
  "what_changed": [],
  "risk_flags": [],
  "recommended_reduce_pct": 0,
  "recommended_new_sl": null,
  "reasoning": ""
}
```

Combine scores:

```text
final_position_health = 0.70 * rule_health_score + 0.30 * tradingagents_health_score
```

Do not wait for TradingAgents when protection is missing or order state is unsafe.

## Break-Even After TP

After first profit milestone / TP1:

```text
1. Detect TP1 fill or position quantity reduction.
2. Query remaining position quantity.
3. Cancel old SL if cumulative close quantity would exceed remaining position.
4. Place new reduce-only STOP_MARKET at entry/break-even for remaining quantity.
5. Reconcile new SL.
6. Notify OpenClaw.
```

ETH example:

```text
ETH-USDT SHORT
Entry avg: 2179.69
Original qty: 45.470
TP1 qty: 22.735
Remaining qty after TP1: 22.735

New break-even SL:
side=BUY
positionSide=SHORT
type=STOP_MARKET
quantity=22.735
stopPrice=2179.69
workingType=MARK_PRICE
positionId=2055707025825861634
```

Optional fee-aware version:

```text
For SHORT, move SL slightly below entry to cover fees.
For LONG, move SL slightly above entry to cover fees.
```

Use exact entry if user asks for SL at 0% / break-even.

Implementation rule:

```text
When monitor detects POSITION_REDUCED with reason containing TAKE_PROFIT, it must automatically move SL to break-even for the remaining quantity.
Do not only report it.
If SL is already at entry, skip.
If move fails, notify immediately.
```

## Current Health Snapshot Example

Captured 2026-05-17:

```text
SOL-USDT LONG
Entry: 86.62
Mark: 86.688
PnL: +61.65 VST
Health: 94.67
Action: HOLD

ETH-USDT SHORT
Entry: 2179.69
Mark: 2178.08
PnL: +73.20 VST
Health: 86.78
Action: HOLD
Flag: 5m trend against position

NEAR-USDT SHORT
Entry: 1.5000
Mark: 1.5013
PnL: -43.71 VST
Health: 69.27
Action: WATCH
Flags: 15m and 5m trend against position
```

## Notifications

Notify OpenClaw when:

```text
position opens/fills
SL/TP missing or fixed
TP hit
SL moved to break-even
health changes band: HOLD -> WATCH -> REDUCE -> EXIT
position reduced or closed early
order reconciliation fails
```

Notification style:

```text
Vietnamese only.
Short and sufficient.
No long JSON dumps in user-facing messages.
Include symbol, action/change, key qty/price/health/PnL only.
When a position is reduced or closed, always state reason as TAKE_PROFIT, STOP_LOSS, profit close, loss close, or UNKNOWN if it cannot be inferred.
```

Use direct command when available:

```bash
openclaw message send --channel discord --target channel:1504852470831120404 --message '[trading] ...'
```

Also append journal events to `data/journal/execution_events.jsonl` through `Journal(BotConfig()).append(...)`.

## Cron

Current cron policy:

```cron
*/5 * * * * trader_cron.sh monitor5
12 * * * * trader_cron.sh rebalance1h
10 0 * * * trader_cron.sh daily
```

`monitor5` owns filled-position safety: fill detection, single TP to multi TP, TP1 to break-even SL, health changes, and notifications.

`rebalance1h` owns candidate scanning and pending-limit replacement. It scans candidates itself, compares against current pending limits, cancels at most one weakest pending order, and places one better limit only if the improvement threshold passes.

No 5m light scan, no 15m scan, no standalone deep1h cron. Journal should not store raw scan noise; keep trade lifecycle events and meaningful rebalance actions.

Future improvement: replace or supplement 5m REST polling with BingX user/order WebSocket.

## Daily Target And Adventure Mode

Apply this rule to all running positions and new entries.

```text
daily_target = 0.25% start-of-day equity
adventure_trigger = 0.32% start-of-day equity
adventure_floor = 0.25% start-of-day equity
```

State machine:

```text
DAILY_BUILD:
  daily_pnl < 0.25%
  Trade safely to reach target.

DAILY_BUFFER:
  0.25% <= daily_pnl < 0.32%
  Keep safe strategy. Build buffer before adventure.

ADVENTURE:
  daily_pnl >= 0.32%
  May use higher leverage, but only risk surplus above 0.25% floor.

LOCKDOWN:
  daily_pnl <= 0.25% after adventure
  Stop adventure. Cancel pending adventure entries. Return to DAILY_BUFFER/BUILD rules.
```

Adventure budget:

```text
floor_equity = start_equity * 1.0025
trigger_equity = start_equity * 1.0032
fee_buffer = max(0.03% equity, expected fees for open orders)
adventure_budget = max(0, equity_now - floor_equity - fee_buffer)
```

Adventure entry allowed only if:

```text
equity_now >= trigger_equity
adventure_budget > 0
all positions have SL/TP
no unreconciled orders
no position health < 60
candidate score >= 85
entry_score >= 92
```

Adventure SL rule:

```text
planned_loss + open_adventure_risk <= adventure_budget
```

Leverage may be higher in ADVENTURE, but risk cannot touch daily floor:

```text
BTC/ETH: 6x-12x
SOL/BNB/XRP/LINK: 5x-10x
DOGE/NEAR/liquid alts: 3x-6x
No adventure for wide spread or weak depth.
```

If equity falls back to floor:

```text
disable ADVENTURE
cancel pending adventure entries
do not add risk
keep/manage protected positions
rebuild safely to 0.30%-0.35% before re-enabling adventure
```


## Multi TP After Fill

When a pending limit fills and BingX creates one attached full-position TP, monitor must replace that single TP with a 50/30/20 ladder.

Default higher-profit ladder:

```text
TP1 = 1R, qty 50%
TP2 = 3R, qty 30%
TP3 = 5R, qty 20%
```

Keep existing SL. After TP1 or any partial take-profit, move remaining SL to entry/break-even.

Do this immediately on `POSITION_OPEN`; do not wait for manual user correction.
