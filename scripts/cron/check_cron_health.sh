#!/bin/zsh
set -euo pipefail

SCRIPT_DIR="${0:A:h}"
ROOT="${TRADING_PROJECT_ROOT:-${SCRIPT_DIR:h:h}}"
PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export PATH
export TRADING_PROJECT_ROOT="$ROOT"
STATE_DIR="$HOME/.local/state/trading-cron"
NOW=$(date +%s)
FAILED=0

check_task() {
  local task="$1"
  local max_age="$2"
  local status_file="$STATE_DIR/$task.last_success"
  if [ ! -f "$status_file" ]; then
    echo "CRON_STALE task=$task reason=no_success_file path=$status_file"
    FAILED=1
    return
  fi
  local epoch
  epoch=$(awk -F= '$1 == "epoch" {print $2}' "$status_file" | tail -1)
  if [ -z "$epoch" ]; then
    echo "CRON_STALE task=$task reason=missing_epoch path=$status_file"
    FAILED=1
    return
  fi
  local age=$((NOW - epoch))
  if [ "$age" -gt "$max_age" ]; then
    echo "CRON_STALE task=$task age_seconds=$age max_age_seconds=$max_age path=$status_file"
    FAILED=1
  else
    echo "CRON_OK task=$task age_seconds=$age max_age_seconds=$max_age"
  fi
}

check_task monitor5 600
check_task hourly-full 7200

exit "$FAILED"
