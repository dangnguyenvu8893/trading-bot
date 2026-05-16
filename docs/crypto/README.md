# Crypto / BingX Readiness

This folder tracks the crypto-derivatives layer added around TradingAgents.

- `bingx_swap_v2_integration.md`: local BingX Swap V2 execution/API notes. Keep this as the source of truth for future BingX adapters.
- `crypto_support_from_hasnocool.md`: upstream fork notes from `hasnocool/TradingAgents`, kept for reference and checklist context.

Current scope:

- TradingAgents remains an analysis engine.
- BingX integration is read-only market data only.
- No executor or live trading code is enabled here.

Useful env switches:

```bash
TRADINGAGENTS_CORE_DATA_VENDOR=bingx_swap
TRADINGAGENTS_INDICATOR_VENDOR=bingx_swap
TRADINGAGENTS_CRYPTO_DATA_VENDOR=coingecko
TRADINGAGENTS_MACRO_DATA_VENDOR=fred
BINGX_MARKET_BASE_URL=https://open-api-vst.bingx.com
```
