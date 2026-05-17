#!/bin/zsh
set -euo pipefail

ROOT="/Users/vudn/Documents/work/trading"
UV="/opt/homebrew/bin/uv"
TASK="${1:-}"
LOG_DIR="$ROOT/logs"
mkdir -p "$LOG_DIR"
cd "$ROOT"

stamp() {
  date '+%Y-%m-%d %H:%M:%S %z'
}

run() {
  echo "[$(stamp)] START $TASK"
  "$@"
  echo "[$(stamp)] END $TASK"
}

case "$TASK" in
  monitor)
    run "$UV" run python -m trading_bot.cli monitor-orders --notify
    ;;
  monitor5)
    run "$UV" run python -m trading_bot.cli monitor-orders --notify
    ;;
  rebalance1h)
    export TRADING_BOT_ENABLE_VST_EXECUTION=true
    run "$UV" run python -m trading_bot.cli rebalance-limits --no-dry-run --notify --min-improvement 2
    ;;
  daily)
    run "$UV" run python -m trading_bot.cli daily-review --notify
    ;;
  *)
    echo "Usage: $0 {monitor|monitor5|rebalance1h|daily}" >&2
    exit 2
    ;;
esac
