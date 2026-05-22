# TOOLS.md - Local Notes

Skills define _how_ tools work. This file is for _your_ specifics — the stuff that's unique to your setup.

## What Goes Here

Things like:

- Camera names and locations
- SSH hosts and aliases
- Preferred voices for TTS
- Speaker/room names
- Device nicknames
- Anything environment-specific

## Examples

```markdown
### Cameras

- living-room → Main area, 180° wide angle
- front-door → Entrance, motion-triggered

### SSH

- home-server → 192.168.1.100, user: admin

### TTS

- Preferred voice: "Nova" (warm, slightly British)
- Default speaker: Kitchen HomePod
```

## Why Separate?

Skills are shared. Your setup is yours. Keeping them apart means you can update skills without losing your notes, and share skills without leaking your infrastructure.

---

Add whatever helps you do your job. This is your cheat sheet.

## Related

- [Agent workspace](/concepts/agent-workspace)

## OpenClaw / Secretary Notifications

Use `.openclaw/outbox/events.jsonl` as the local handoff to OpenClaw/Secretary.

When Codex takes a meaningful action in this trading workspace, write a JSONL event so Secretary can notify the user. Meaningful actions include: deleting or trashing files, installing dependencies, changing bot/trading logic, starting or stopping watcher/execution processes, detecting trade signals, opening/closing simulated or live positions, and hitting errors that need user attention.

Do not notify for tiny read-only checks unless the result is important. Do not include secrets, full API keys, private tokens, or unnecessary personal data in events.

Event shape:

```json
{"project":"trading","ts":"2026-05-16T00:00:00.000Z","type":"codex_action","severity":"info","symbol":"SYSTEM","title":"Short action title","summary":"What changed and why it matters.","action":"Secretary: notify user.","evidence":{},"dedupe_key":"codex_action:unique-key"}
```

Severity guidance:

- `info`: dependency installs, docs/config updates, completed maintenance.
- `warning`: bot behavior changes, failed verification, watcher/executor anomalies.
- `critical`: live-trading risk, unexpected real order/position, destructive failure, credential exposure risk.

Preferred helper behavior for future bot code: append one compact JSON object per line to `.openclaw/outbox/events.jsonl`, creating parent directory when needed.

## Project Skills

Trading project skills live inside this workspace under `skills/`. Do not store trading skills outside `/Users/vudn/Documents/work/trading`.

Current skills:

- `skills/position_health_monitor/SKILL.md` - monitor filled BingX positions, detect TP/SL lifecycle events, move SL to break-even, manage TP ladder, and notify OpenClaw. Position health scoring is disabled.
- `skills/trade_pair_scoring/SKILL.md` - score trade pairs, rank candidates, find swing-based limit entries, set structure SL, and compute risk/leverage inputs.

- `skills/leverage_risk_sizing/SKILL.md` — leverage from swing SL risk, margin allocation, position notional, and BingX set-leverage order flow.

## Trading Launchd Scheduler

When OpenClaw asks about scheduler/cron status, report this clearly:

- Cron is no longer the active scheduler for trading bot. The managed crontab block was removed; `crontab -l` should be empty.
- Active scheduler is macOS `launchd` user LaunchAgents in `~/Library/LaunchAgents/`:
  - `com.vudn.trading.monitor5`: runs every 300 seconds, calls `~/.local/bin/trading_cron_runner.sh monitor5`, writes `logs/monitor_5m.launchd.log` and `logs/monitor_5m.launchd.err.log`.
  - `com.vudn.trading.rebalance1h`: runs every 3600 seconds, calls `~/.local/bin/trading_cron_runner.sh rebalance1h`, writes `logs/rebalance_limits_1h.launchd.log` and `logs/rebalance_limits_1h.launchd.err.log`.
  - `com.vudn.trading.daily`: runs at 00:10, calls `~/.local/bin/trading_cron_runner.sh daily`, writes `logs/daily_review.launchd.log` and `logs/daily_review.launchd.err.log`.
  - `com.vudn.trading.cron-health`: runs every 600 seconds, calls `~/.local/bin/trading_cron_health.sh`, writes `logs/cron_health.launchd.log` and `logs/cron_health.launchd.err.log`.
- Runner has lock, one retry after 20 seconds, fixed PATH, and status markers in `~/.local/state/trading-cron/*.last_success` / `*.last_failure`.
- Health check command: `~/.local/bin/trading_cron_health.sh`.
- Status commands:
  - `launchctl print gui/$(id -u)/com.vudn.trading.monitor5`
  - `launchctl print gui/$(id -u)/com.vudn.trading.rebalance1h`
  - `launchctl print gui/$(id -u)/com.vudn.trading.daily`
  - `launchctl print gui/$(id -u)/com.vudn.trading.cron-health`
- Known caveat: stale errors in `*.launchd.err.log` from before Full Disk Access/wrapper migration can remain. Judge current health by latest run exit code and `~/.local/state/trading-cron` markers.
- Do not manually kickstart `rebalance1h` casually because it runs with real execution enabled and can cancel/place live VST/demo limit orders.
