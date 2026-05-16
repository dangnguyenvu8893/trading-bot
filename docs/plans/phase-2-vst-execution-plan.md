# Phase 2 Plan: BingX VST Execution

Status: planning only.
Last updated: 2026-05-16.

## 1. Phase 2 Goal

Phase 2 turns the read-only scanner into a controlled VST/demo execution system.

Goal:

```text
Place BingX VST limit orders only when scanner score, TradingAgents review, and risk checks pass.
Protect every filled position with SL/TP.
Move SL to break-even after TP1.
Journal everything.
Notify user on every order-state change.
```

No live trading in Phase 2.

## 2. Required Inputs From Phase 1

Phase 2 can start only after Phase 1 can produce:

```text
ranked candidate entry plans
final_entry_score
entry price
SL
TP ladder
risk amount
quantity estimate
hard blockers
TradingAgents review
symbol profile
journal-ready signal record
```

Minimum quality gate:

```text
Phase 1 must run read-only for several days and produce sane ranked entries before Phase 2 is enabled.
```

## 3. Phase 2 Scope

Included:

```text
BingX VST order placement
limit entry orders
cancel/replace stale limit orders
fill detection
SL placement
TP1/TP2/TP3 placement
break-even SL after TP1
position reconciliation
order-state notifications
execution journal
small-size smoke tests
```

Excluded:

```text
live trading
market orders by default
high-risk expansion automation
unbounded DCA
automatic level promotion
```

## 4. Execution Safety Rules

Hard rules:

```text
VST/demo only
limit entry first
no order without SL plan
no filled position without protective SL
no live order without explicit user approval
no DCA unless combined risk is valid
no retry write blindly after unknown result
always reconcile after write
```

If state is uncertain:

```text
stop new entries
reconcile account/orders/positions
notify user
```

## 5. Components To Build

Suggested modules:

```text
trading_bot/config.py
trading_bot/bingx/client.py
trading_bot/bingx/contracts.py
trading_bot/bingx/orders.py
trading_bot/bingx/positions.py
trading_bot/execution/planner.py
trading_bot/execution/risk.py
trading_bot/execution/manager.py
trading_bot/journal/store.py
trading_bot/notify/openclaw.py
trading_bot/cli.py
```

Keep TradingAgents core separate.

## 6. State Files

Suggested local state:

```text
data/execution/vst/orders.jsonl
data/execution/vst/positions.jsonl
data/execution/vst/events.jsonl
data/execution/vst/current_state.json
data/journal/signals.jsonl
data/journal/trades.jsonl
data/journal/daily_reviews.jsonl
```

Never store secrets in state.

## 7. Order Lifecycle

### 7.1 Candidate Accepted

Input from scanner:

```json
{
  "decision": "PLACE_LIMIT",
  "symbol": "BTC-USDT",
  "side": "LONG",
  "entry": 80000,
  "stop_loss": 79500,
  "take_profits": [80500, 81000, 81500],
  "tp_split": [0.4, 0.4, 0.2],
  "quantity": 0.85,
  "risk_amount": 429.31,
  "final_entry_score": 88.4
}
```

Validate again before order placement.

### 7.2 Place Limit Entry

Steps:

```text
1. Round price and quantity to contract precision.
2. Validate min quantity/min notional.
3. Generate clientOrderId.
4. Place LIMIT entry.
5. Save order state.
6. Notify user.
7. Reconcile order by clientOrderId/orderId.
```

### 7.3 Monitor Pending Limit

Cancel/replace if:

```text
candidate score drops below threshold
entry zone invalidates
spread/order book becomes unsafe
TradingAgents changes to WAIT/REJECT on hourly review
better entry replaces old plan
TTL expires
```

### 7.4 Entry Fill

On fill:

```text
1. Confirm fill price and quantity.
2. Confirm position exists.
3. Place SL immediately.
4. Place TP orders.
5. Reconcile open trigger orders.
6. Notify user.
7. Journal fill.
```

### 7.5 TP1 Fill

On TP1:

```text
1. Confirm partial close.
2. Calculate remaining quantity.
3. Calculate break-even price with fee buffer.
4. Move SL to break-even.
5. Verify new SL exists.
6. Notify user.
7. Journal TP1 and break-even move.
```

### 7.6 TP2 Fill

On TP2:

```text
1. Confirm partial close.
2. Move SL to profit-lock level.
3. Keep runner if regime valid.
4. Notify user.
5. Journal TP2.
```

### 7.7 Final Exit

On TP3, trailing stop, SL, or manual close:

```text
1. Confirm position closed.
2. Cancel orphan orders.
3. Calculate realized PnL and R multiple.
4. Journal final result.
5. Notify user.
```

## 8. Reconciliation Rules

After every write action:

```text
query order by orderId/clientOrderId
query open orders
query positions
query fills
compare with local state
```

Unknown write result:

```text
Do not send same order again immediately.
First query by clientOrderId.
Then query positions/fills.
Only retry if safely proven absent.
```

HTTP 504 / network timeout:

```text
status unknown
reconcile before retry
notify warning if unresolved
```

## 9. DCA In Phase 2

Phase 2 should support DCA in limited mode only.

Allowed:

```text
one planned add per symbol
score >= 88
combined risk <= max_symbol_risk
new average entry and SL valid
```

Disabled initially:

```text
multi-level DCA automation
opportunity expansion DCA
DCA after TP1 unless explicitly tested
```

Reason:

```text
First prove basic lifecycle works before complex add logic.
```

## 10. Notifications

Notify on:

```text
LIMIT PLACED
LIMIT CANCELED
LIMIT REPLACED
ENTRY FILLED
SL PLACED
TP PLACED
TP1 HIT
SL MOVED TO BREAK-EVEN
TP2 HIT
SL MOVED TO PROFIT LOCK
TP3 HIT
POSITION CLOSED
DCA PLACED
DCA FILLED
RECONCILIATION WARNING
CRITICAL UNPROTECTED POSITION
```

Message must include:

```text
symbol
side
price
quantity
SL
TP ladder
risk
score
mode
reason
next action
```

## 11. Test Plan

### 11.1 Unit Tests

```text
signature generation
param sorting
precision rounding
risk sizing
SL/TP calculation
break-even calculation
clientOrderId generation
state transitions
hard blocker checks
```

### 11.2 Integration Tests With Mock BingX

```text
place limit success
partial fill
full fill
SL placement fail
TP1 hit then SL move
HTTP 504 unknown order state
orphan order cleanup
```

### 11.3 VST Smoke Tests

Use tiny size.

```text
read account
read contracts
place tiny far-away limit
cancel limit
place tiny near-market limit only when safe
confirm fill
place SL/TP
close position
cancel orphans
```

## 12. Phase 2 Success Criteria

Phase 2 is successful when:

```text
100% filled entries get SL/TP verified
TP1 always triggers break-even SL move
no unprotected positions remain unresolved
all order changes notify user
all trades journal complete records
reconciliation handles unknown state safely
VST smoke tests pass repeatedly
```

Minimum before Phase 3:

```text
at least 20 VST trades with complete lifecycle journal
no critical unprotected-position incident
break-even after TP1 works every time
```

## 13. Phase 2 Rollout Steps

```text
Step 1: Build BingX VST read/write client with no strategy.
Step 2: Build precision/contracts/risk validation.
Step 3: Build order state machine.
Step 4: Build notify + journal integration.
Step 5: Run cancel-only smoke test.
Step 6: Run tiny VST lifecycle test.
Step 7: Connect scanner-approved candidate to execution planner.
Step 8: Enable one-symbol tiny-size pilot.
Step 9: Enable primary symbols.
Step 10: Review 20 complete trades before Phase 3.
```

## 14. Phase 2 Default Limits

```text
VST only
primary symbols first
max one new entry per 15m scan
max two open positions initially
max one DCA/add per position
risk per trade starts at 25% of normal planned risk for smoke period
no market entries
```

After smoke period succeeds:

```text
increase toward normal planned risk
allow secondary symbols selectively
allow more open positions if journal quality is good
```

## 15. Open Questions Before Implementation

```text
Should Phase 2 begin with BTC-USDT only or all primary symbols?
How many successful smoke trades before normal VST size?
Should first VST lifecycle use artificial tiny trade or wait for real high-score setup?
Should DCA be disabled until after first 20 trades?
What max VST risk per trade during smoke period?
```
