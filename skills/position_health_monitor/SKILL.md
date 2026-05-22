# Position Health Monitor Skill

Purpose: monitor filled BingX positions so the bot can detect fills/reductions/closes, protect profit after TP, manage TP ladders, and notify the user on every meaningful order-state change. Position health scoring is disabled.

Scope: this skill belongs to `/Users/vudn/Documents/work/trading`. Keep all strategy notes, journals, and implementation in this workspace.

## Core Loop

Run every 5 minutes via `monitor5`. Do not wait for any scanner.

```text
1. Query BingX positions.
2. Query open orders.
3. Detect new fills, reductions, closes, and order status changes.
4. Replace one full-position TP with configured multi-TP ladder when needed.
5. Move SL to break-even after first profit milestone.
6. Journal lifecycle decisions and notify OpenClaw for meaningful changes.
```

Position health scoring and TradingAgents health review are disabled. Monitor does not decide HOLD / WATCH / REDUCE / EXIT from market health.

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
7 */4 * * * trader_cron.sh scan4h
10 0 * * * trader_cron.sh daily
```

`monitor5` owns filled-position lifecycle safety: fill detection, single TP to multi TP, TP1 to break-even SL, and notifications. It no longer computes position health.

`scan4h` owns full candidate scanning and group-diversified auto-entry. Do not run 1h/2h scan or rebalance jobs. Hourly aliases are disabled in `trader_cron.sh` to prevent accidental churn.

No 5m light scan, no 15m scan, no 1h/2h scan. Journal should not store raw scan noise; keep trade lifecycle events and meaningful 4h scan actions.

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

When a pending limit fills and BingX creates one attached full-position TP, monitor must replace that single TP with a 60/25/15 ladder.

Default higher-profit ladder:

```text
TP1 = 1R, qty 60%
TP2 = 2R, qty 25%
TP3 = 4R, qty 15%
```

Keep existing SL. After TP1 or any partial take-profit, move remaining SL to entry/break-even.

Do this immediately on `POSITION_OPEN`; do not wait for manual user correction.

## Current Cron Policy

```cron
*/5 * * * * trader_cron.sh monitor5
7 */4 * * * trader_cron.sh scan4h
10 0 * * * trader_cron.sh daily
```

1h/2h scan and rebalance jobs are disabled; use 4h full scan only.
