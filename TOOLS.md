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
