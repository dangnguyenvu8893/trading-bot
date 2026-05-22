# Codex 4H Trading Automation

Run command:

```bash
/Users/vudn/Documents/work/trading/scripts/codex_automation_4h.sh
```

Policy:

- Demo: 30 slots, 3.3% equity per slot, place limit orders, SL/TP required.
- Real: 10 slots, 10% equity per slot, TradingAgents required, SL/TP required.
- Real currently runs dry-run until real-safe executor supports contract precision/min-size for unattended orders.
- Do not market chase.
- Do not exceed active slot caps.
- Keep group-diversified candidate selection.

When Codex automation is active and verified, unload local launchd scan4h:

```bash
launchctl unload ~/Library/LaunchAgents/com.vudn.trading.scan4h.plist
```
