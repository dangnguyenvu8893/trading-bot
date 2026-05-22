# Leverage Risk Sizing Skill

Purpose: choose leverage, margin allocation, and quantity from the planned entry and swing-based stop loss. Leverage is never random. It is derived from risk, SL distance, equity, and margin policy.

Scope: this skill belongs to `/Users/vudn/Documents/work/trading`. Use it for BingX VST/demo trading decisions before placing any order.

## Source Of Truth

Use these files:

```text
trading_bot/execution/manager.py
trading_bot/execution/auto_entry.py
trading_bot/scoring/engine.py
trading_bot/config.py
```

Run dry-run sizing with:

```bash
cd /Users/vudn/Documents/work/trading
uv run python -m trading_bot.cli auto-entry --max-entries 2
```

## Core Rule

Set market-structure risk first, then derive size and leverage.

```text
1. Choose entry near swing.
2. Place SL outside swing + buffer.
3. Calculate stop_distance_pct.
4. Calculate max_loss from equity risk budget.
5. Calculate position_notional from max_loss / stop_distance_pct.
6. Calculate leverage from position_notional / target_margin.
7. Clamp leverage by symbol cap and market quality.
8. Set leverage on BingX before placing order.
```

Never choose leverage by intuition. Never tighten SL just to allow higher size.

## Formula

```text
stop_distance_pct = abs(entry - stop_loss) / entry
max_loss = equity * risk_pct
position_notional = max_loss / stop_distance_pct
target_margin = equity * target_margin_per_entry_pct
raw_leverage = position_notional / target_margin
leverage = clamp(round(raw_leverage), 1, max_leverage)
margin_used = position_notional / leverage
quantity = position_notional / entry
```

If `margin_used` is above the per-entry margin cap, reduce `position_notional` and `quantity`. Do not move SL inward.

## Interpretation

Terms:

```text
equity = total account value
margin_used = collateral allocated to the order
leverage = multiplier applied to margin
position_notional = full position size after leverage
quantity = coin/contract amount
risk_pct = maximum planned loss as percent of equity
stop_distance_pct = distance from entry to SL
```

Example:

```text
equity = 228,047 VST
risk_pct = 0.25%
max_loss = 570.12 VST
entry = 2169.6105
SL = 2160.9971
stop_distance_pct = 0.397%
position_notional ~= 143,607 VST before margin cap
target_margin_per_entry = 1% equity = 2,280 VST
raw_leverage ~= 63.0x
max_leverage = 5x
final leverage = 5x
final margin cap reduces notional to about 11,402 VST
```

## Entry Near Swing And Higher Leverage

If entry is closer to a valid swing anchor, stop distance can become smaller while the SL remains structurally valid. That can justify higher leverage because max loss is still capped by SL risk.

Allowed:

```text
entry close to swing
SL outside swing + buffer
stop_distance_pct tight but not invalid
higher leverage from formula
max_loss unchanged
```

Not allowed:

```text
higher leverage because bot wants more profit
SL moved closer without structure reason
entry chased at market
stop_distance_pct below hard safety threshold
margin cap exceeded
```

## Safety Gates

Before allowing leverage to rise, all must pass:

```text
best_entry_score >= 90
anchor_distance_pct <= 0.20
zone_entry_score strong enough for selected support/resistance zone
no blockers
SL outside swing + buffer
stop_distance_pct >= 0.20%
stop_distance_pct <= 3.20%
spread not wide
depth enough
active margin within user-approved VST demo override cap, currently up to 100% equity
```

If any safety gate fails, reduce leverage, reduce quantity, or skip.

## Default Caps

Config defaults:

```text
TRADING_BOT_BASE_RISK_PCT = 0.0025
TRADING_BOT_TARGET_MARGIN_PER_ENTRY_PCT = 0.01
TRADING_BOT_MAX_ACTIVE_MARGIN_PCT = 1.00
TRADING_BOT_MAX_LEVERAGE = 5
```

Recommended symbol caps:

```text
BTC/ETH: 3x-6x
SOL/BNB/XRP/LINK: 2x-5x
medium alts: 1x-3x
XAUT/SILVER: 1x-3x
```

The current code uses global `max_leverage`. Future improvement: enforce per-symbol caps.

## Daily Mode Compatibility

Before daily target is reached, use safe risk and formula sizing only.

After daily target plus buffer is reached, adventure mode may allow higher caps only on surplus profit above the protected daily floor. The SL planned loss must not touch the protected daily target.

```text
DAILY_BUILD: conservative risk, normal leverage caps
DAILY_BUFFER: conservative risk, build to 0.30%-0.35%
ADVENTURE: surplus-only risk, higher cap possible, daily 0.25% floor protected
```

## Execution Order

BingX order flow must be:

```text
1. Reconcile account, positions, and open orders.
2. Compute entry, SL, TP, sizing, leverage.
3. Set leverage first.
4. Place LIMIT order with attached SL/TP.
5. Notify OpenClaw/Secretary in Vietnamese.
6. Journal sizing inputs and outputs.
```

Reason: BingX can keep old leverage. Always set leverage before entry order.


## BingX Attached TP/SL Payload Lesson

When placing a LIMIT order with attached `stopLoss` and `takeProfit`, JSON fields must preserve raw JSON characters for signing and use numeric prices:

```text
stopPrice: number, not string
price: number, not string
```

Wrong:

```json
{"stopPrice":"2161.7223","price":"2161.7223"}
```

Right:

```json
{"stopPrice":2161.7223,"price":2161.7223}
```

String values caused BingX error `109400 Mismatch type float64`.
