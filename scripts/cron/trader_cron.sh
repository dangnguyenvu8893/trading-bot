#!/bin/zsh
set -euo pipefail

SCRIPT_DIR="${0:A:h}"
ROOT="${TRADING_PROJECT_ROOT:-${SCRIPT_DIR:h:h}}"
UV="${UV:-$(command -v uv)}"
TASK="${1:-}"
LOG_DIR="$ROOT/logs"
STATE_DIR="$HOME/.local/state/trading-cron"
LOCK_DIR="$STATE_DIR/locks"
PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export PATH
export TRADING_PROJECT_ROOT="$ROOT"
export UV
mkdir -p "$LOG_DIR" "$LOCK_DIR"
cd "$ROOT"

stamp() {
  date '+%Y-%m-%d %H:%M:%S %z'
}

mark_status() {
  local mark="$1"
  local exit_code="${2:-0}"
  local status_file="$STATE_DIR/$TASK.last_$mark"
  {
    echo "ts=$(stamp)"
    echo "epoch=$(date +%s)"
    echo "task=$TASK"
    echo "exit_code=$exit_code"
  } > "$status_file"
}

run_once() {
  local attempt="$1"
  shift
  echo "[$(stamp)] START $TASK attempt=$attempt"
  "$@"
  echo "[$(stamp)] END $TASK attempt=$attempt"
}

run() {
  local lock_dir="$LOCK_DIR/$TASK.lock"
  if ! mkdir "$lock_dir" 2>/dev/null; then
    echo "[$(stamp)] SKIP $TASK reason=already_running"
    exit 0
  fi
  trap "rmdir \"$lock_dir\" 2>/dev/null || true" EXIT

  local rc=0
  run_once 1 "$@" || rc=$?
  if [ "$rc" -ne 0 ]; then
    echo "[$(stamp)] RETRY $TASK after_exit=$rc"
    sleep 20
    rc=0
    run_once 2 "$@" || rc=$?
  fi

  if [ "$rc" -eq 0 ]; then
    mark_status success 0
  else
    mark_status failure "$rc"
    echo "[$(stamp)] FAIL $TASK exit=$rc"
  fi
  return "$rc"
}

case "$TASK" in
  monitor|monitor5)
    run zsh -lc '
      set -euo pipefail
      cd "$TRADING_PROJECT_ROOT"
      echo "[$(/bin/date +%Y-%m-%d\ %H:%M:%S\ %z)] MONITOR demo"
      TRADING_ENV=demo TRADING_BOT_STATE_DIR=data/execution/vst/demo "$UV" run python -m trading_bot.cli monitor-orders --notify
      echo "[$(/bin/date +%Y-%m-%d\ %H:%M:%S\ %z)] MONITOR real"
      TRADING_ENV=real TRADING_BOT_STATE_DIR=data/execution/vst/real "$UV" run python -m trading_bot.cli monitor-orders --notify
    '
    ;;
  scan4h|full-scan4h)
    run zsh -lc '
      set -euo pipefail
      cd "$TRADING_PROJECT_ROOT"
      echo "[$(/bin/date +%Y-%m-%d\ %H:%M:%S\ %z)] SCAN4H demo 30 slots"
      TRADING_ENV=demo TRADING_BOT_STATE_DIR=data/execution/vst/demo TRADING_BOT_ENABLE_VST_EXECUTION=true TRADING_BOT_TARGET_ACTIVE_SLOTS=30 TRADING_BOT_TARGET_MARGIN_PER_ENTRY_PCT=0.033 TRADING_BOT_SCAN_UNIVERSE_LIMIT=300 TRADING_BOT_TRADINGAGENTS_REVIEW_TOP=40 TRADING_BOT_USE_BINGX_CONTRACT_UNIVERSE=true "$UV" run python -m trading_bot.cli auto-entry --no-dry-run --notify --max-entries 30
      echo "[$(/bin/date +%Y-%m-%d\ %H:%M:%S\ %z)] SCAN4H real 10 slots"
      TRADING_ENV=real TRADING_BOT_STATE_DIR=data/execution/vst/real TRADING_BOT_TARGET_ACTIVE_SLOTS=10 TRADING_BOT_TARGET_MARGIN_PER_ENTRY_PCT=0.10 TRADING_BOT_SCAN_UNIVERSE_LIMIT=100 TRADING_BOT_TRADINGAGENTS_REVIEW_TOP=20 TRADING_BOT_USE_BINGX_CONTRACT_UNIVERSE=true TRADING_BOT_MAX_LEVERAGE=5 "$UV" run python -m trading_bot.cli auto-entry --dry-run --notify --max-entries 10
    '
    ;;
  rebalance1h|hourly|hourly-full)
    echo "[$(stamp)] DISABLED $TASK reason=policy_scan4h_only"
    mark_status success 0
    ;;
  daily)
    run "$UV" run python -m trading_bot.cli daily-review --notify
    ;;
  *)
    echo "Usage: $0 {monitor|monitor5|scan4h|full-scan4h|daily}" >&2
    exit 2
    ;;
esac
