# BingX Swap V2 Integration Notes

Source studied: https://bingx-api.github.io/docs/#/en-us/swapV2/changelog and Swap V2 API docs bundle.
Last reviewed: 2026-05-16.

## Purpose

Use BingX Swap V2 as an execution adapter around TradingAgents. TradingAgents should remain analysis-only. Exchange code owns credentials, position mode, sizing, orders, stops, take profit, reconciliation, and notifications.

## Environment Model

Keep exchange config separate from TradingAgents LLM config.

Suggested variables:

```bash
TRADING_ENV=demo|real
BINGX_DEMO_API_KEY=
BINGX_DEMO_SECRET_KEY=
BINGX_DEMO_BASE_URL=https://open-api-vst.bingx.com
BINGX_REAL_API_KEY=
BINGX_REAL_SECRET_KEY=
BINGX_REAL_BASE_URL=https://open-api.bingx.com
BINGX_RECV_WINDOW=5000
BINGX_ENABLE_DEMO_TRADING=true
BINGX_ENABLE_LIVE_TRADING=false
```

Rules:

- Demo/VST is default for execution.
- Live execution requires `TRADING_ENV=real`, `BINGX_ENABLE_LIVE_TRADING=true`, and explicit user approval for that run.
- Never log full API keys, secret keys, signatures, or signed URLs.
- API keys must not have withdrawal permission.

## REST Auth

Signed private requests use:

- query parameters including `timestamp` in milliseconds
- optional `recvWindow`
- HMAC-SHA256 signature over the query string using secret key
- header `X-BX-APIKEY: <api key>`

Implementation requirements:

- Sort/encode params deterministically before signing.
- Append `signature` after signing.
- Use server time if local clock drift becomes a problem.
- Treat HTTP 504 as unknown order state; reconcile by querying order/position before retrying.

## Core Endpoints For Trading

Common base paths:

```text
GET  /openApi/swap/v2/user/balance
GET  /openApi/swap/v2/user/positions
POST /openApi/swap/v2/trade/leverage
GET  /openApi/swap/v2/trade/leverage
POST /openApi/swap/v2/trade/marginType
GET  /openApi/swap/v2/trade/marginType
POST /openApi/swap/v2/trade/order
GET  /openApi/swap/v2/trade/order
DELETE /openApi/swap/v2/trade/order
GET  /openApi/swap/v2/trade/openOrders
DELETE /openApi/swap/v2/trade/allOpenOrders
POST /openApi/swap/v2/trade/closeAllPositions
POST /openApi/swap/v2/trade/cancelAllAfter
```

Changelog note: `cancelAllAfter` exists for countdown cancel-all with `type=ACTIVATE|CLOSE`, `timeOut=10..120`, rate limit 1/s. Useful as kill-switch before risky automated execution.

## Order Semantics

Main order endpoint:

```text
POST /openApi/swap/v2/trade/order
```

Order type requirements:

- `LIMIT`: requires `quantity`, `price`
- `MARKET`: requires `quantity`
- `STOP`, `TAKE_PROFIT`, `TRIGGER_LIMIT`: require `quantity`, `stopPrice`, `price`
- `STOP_MARKET`, `TAKE_PROFIT_MARKET`, `TRIGGER_MARKET`: require `quantity`, `stopPrice`
- `TRAILING_STOP_MARKET` / trailing TP-SL: require `price` or `priceRate`

Open/close mapping in hedge mode:

```text
open LONG:   side=BUY  positionSide=LONG
close LONG:  side=SELL positionSide=LONG
open SHORT:  side=SELL positionSide=SHORT
close SHORT: side=BUY  positionSide=SHORT
```

Position mode rules:

- One-way mode requires `positionSide=BOTH`.
- Hedge mode uses `positionSide=LONG|SHORT`.
- Bot should query/set position mode at startup and fail closed if unexpected.

Client order ids:

- `clientOrderId` length 1-40.
- BingX lowercases it.
- Different orders must not reuse same `clientOrderId`.
- Business code should use deterministic ids with strategy/run prefix and local idempotency store.

## Stop Loss / Take Profit

The order endpoint can set TP/SL after position exists by placing conditional orders, or at open using `takeProfit` / `stopLoss` JSON string fields.

Safer bot default:

1. Place entry.
2. Query order fill / position.
3. Place stop loss with exact position quantity.
4. Place take profit order(s).
5. Reconcile open orders and positions.

Conditional trigger rules from docs:

- STOP/STOP_MARKET stop loss cumulative quantity cannot exceed open position quantity.
- TAKE_PROFIT/TAKE_PROFIT_MARKET cumulative quantity cannot exceed open position quantity.
- Use `workingType=MARK_PRICE` unless strategy explicitly needs contract/index price.

## Market Data / WebSocket

Market WebSocket topics use:

```json
{"id":"...","reqType":"sub","dataType":"BTC-USDT@kline_1min"}
```

Also useful:

```text
BTC-USDT@markPrice
BTC-USDT@bookTicker
BTC-USDT@depth
```

Messages may be gzip-compressed. Reply `pong` to `ping`. Connection limits noted in docs: max 200 topics per websocket, max 60 websockets per IP.

## Error Handling

Important common errors:

- `100001`: signature verification failed
- `100004`: permission denied
- `100410`: rate limitation
- `100419`: IP whitelist mismatch
- `100421`: null timestamp or timestamp mismatch
- `101204`: insufficient margin
- `101414`: max leverage exceeded
- `101415`: symbol suspended from opening new position
- `80016`: order does not exist
- HTTP `429`: rate limit
- HTTP `418`: IP auto-ban after repeated 429
- HTTP `504`: unknown request status; reconcile before retry

Bot behavior:

- Retry only idempotent reads automatically.
- For order writes, reconcile by `clientOrderId`, `orderId`, and positions before retry.
- On 429, back off globally.
- On 418, stop all trading and notify user.
- On permission/signature/timestamp errors, stop execution and notify user.

## TradingAgents Integration

TradingAgents env vars (`TRADINGAGENTS_*`, LLM keys) should not mix with BingX keys.

Recommended flow:

```text
market adapter -> signal/risk engine -> TradingAgents optional analysis -> execution plan -> BingX adapter -> journal -> OpenClaw notify
```

TradingAgents output is advisory. Execution adapter must enforce:

- max risk per trade
- max leverage
- max open positions
- daily loss limit
- no live trading without explicit approval
- stop loss required before or immediately after entry
- reconciliation after every order action

## Notification Rule

For meaningful execution actions, send OpenClaw message directly:

```bash
openclaw message send --channel discord --target channel:1504852470831120404 --message '[trading] ...'
```

Also append compact JSONL event to `.openclaw/outbox/events.jsonl` if future Secretary automation reads it.
