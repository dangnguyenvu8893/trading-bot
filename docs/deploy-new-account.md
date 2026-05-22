# Deploy on another machine/account

Use this when pushing the repo to GitHub and cloning it for another BingX/LLM account. Account-specific secrets stay in `.env`; code and templates go to GitHub.

## What must not be committed

- `.env`
- `data/`
- `logs/`
- `state/`
- local virtualenvs and caches

`.gitignore` already excludes `.env` and common runtime files. Check before pushing:

```bash
git status --short
git ls-files .env
```

`git ls-files .env` must print nothing.

## First clone on new machine

```bash
git clone <your-github-repo-url> trading
cd trading
cp .env.example .env
```

Edit `.env` for the new account:

- Set one LLM key, for example `OPENAI_API_KEY` or `DEEPSEEK_API_KEY`.
- Set `BINGX_DEMO_API_KEY` and `BINGX_DEMO_SECRET_KEY` for VST/demo.
- Keep `TRADING_ENV=demo` until real trading is intentionally enabled.
- Keep `BINGX_ENABLE_LIVE_TRADING=false` unless running real orders.

## Run with uv

Install `uv` if needed:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Then verify project:

```bash
uv sync
uv run pytest
uv run python -m trading_bot.cli scan --mode light --limit 5
```

Interactive TradingAgents CLI:

```bash
uv run tradingagents
```

Trading bot CLI examples:

```bash
uv run python -m trading_bot.cli find-best --universe 100 --light-limit 10
uv run python -m trading_bot.cli auto-entry --dry-run --max-entries 2
```

Demo/VST execution requires both API keys and explicit guard:

```bash
TRADING_ENV=demo TRADING_BOT_ENABLE_VST_EXECUTION=true uv run python -m trading_bot.cli auto-entry --no-dry-run --max-entries 2
```

## Run with Docker

```bash
cp .env.example .env
docker compose build
docker compose run --rm tradingagents
```

For local Ollama:

```bash
docker compose --profile ollama run --rm tradingagents-ollama
```

## Cron automation

`scripts/cron/trader_cron.sh` is clone-path safe. It finds the project root from the script path, or you can override it:

```bash
TRADING_PROJECT_ROOT=/path/to/trading scripts/cron/trader_cron.sh monitor
TRADING_PROJECT_ROOT=/path/to/trading scripts/cron/trader_cron.sh scan4h
```

For crontab, use absolute paths:

```cron
*/5 * * * * TRADING_PROJECT_ROOT=/path/to/trading /path/to/trading/scripts/cron/trader_cron.sh monitor >> /path/to/trading/logs/cron.log 2>&1
0 */4 * * * TRADING_PROJECT_ROOT=/path/to/trading /path/to/trading/scripts/cron/trader_cron.sh scan4h >> /path/to/trading/logs/cron.log 2>&1
```

The current `scan4h` real-account leg is dry-run by default. Do not change that until the new account has been checked with small size and live-trading guard is explicitly enabled.

## GitHub push checklist

```bash
git status --short
git add .env.example docs/deploy-new-account.md scripts/cron/trader_cron.sh README.md
git commit -m "Document portable deployment for new accounts"
git remote add origin <your-github-repo-url>
git push -u origin main
```

If repo already has remote, skip `git remote add origin`.
