#!/bin/zsh
set -euo pipefail
ROOT="/Users/vudn/Documents/work/trading"
UV="/opt/homebrew/bin/uv"
cd "$ROOT"

echo "[$(/bin/date '+%Y-%m-%d %H:%M:%S %z')] CODEX 4H demo 30 slots"
TRADING_ENV=demo \
TRADING_BOT_STATE_DIR=data/execution/vst/demo \
TRADING_BOT_ENABLE_VST_EXECUTION=true \
TRADING_BOT_TARGET_ACTIVE_SLOTS=30 \
TRADING_BOT_TARGET_MARGIN_PER_ENTRY_PCT=0.033 \
TRADING_BOT_SCAN_UNIVERSE_LIMIT=300 \
TRADING_BOT_TRADINGAGENTS_REVIEW_TOP=40 \
TRADING_BOT_USE_BINGX_CONTRACT_UNIVERSE=true \
"$UV" run python -m trading_bot.cli auto-entry --no-dry-run --notify --max-entries 30

echo "[$(/bin/date '+%Y-%m-%d %H:%M:%S %z')] CODEX 4H real 10 slots dry-run"
TRADING_ENV=real \
TRADING_BOT_STATE_DIR=data/execution/vst/real \
TRADING_BOT_TARGET_ACTIVE_SLOTS=10 \
TRADING_BOT_TARGET_MARGIN_PER_ENTRY_PCT=0.10 \
TRADING_BOT_SCAN_UNIVERSE_LIMIT=100 \
TRADING_BOT_TRADINGAGENTS_REVIEW_TOP=20 \
TRADING_BOT_USE_BINGX_CONTRACT_UNIVERSE=true \
TRADING_BOT_MAX_LEVERAGE=5 \
"$UV" run python -m trading_bot.cli auto-entry --dry-run --notify --max-entries 10
