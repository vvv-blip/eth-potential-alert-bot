# ETH Potential Alert Bot

A Telegram bot that scans Ethereum tokens and sends alerts when a token shows strong early momentum with acceptable risk characteristics.

The logic is inspired by call-channel style summaries, but this bot is intentionally more selective:

- rewards real short-term volume acceleration
- prefers liquidity over pure hype
- checks buy/sell balance and transaction depth
- boosts tokens with socials and active DEX Screener boosts
- penalizes low liquidity, extreme overvaluation, and weak participation

This is a market scanner, not investment advice.

## What it uses

- Telegram Bot API for bot commands and notifications
- DEX Screener API for token discovery and market data

## Features

- scans new and boosted Ethereum tokens
- scores each token from `0-100`
- sends alerts only when thresholds are met
- deduplicates alerts so the same token is not spammed repeatedly
- exposes `GET /healthz` for hosting health checks and UptimeRobot
- supports `/start`, `/help`, `/status`, and `/scan`
- stores subscribers and alert history in `data/state.json`

## Quick start

1. Create a Telegram bot with `@BotFather`
2. Copy `.env.example` to `.env`
3. Fill in your Telegram bot token
4. Run:

```bash
python3 main.py
```

5. Open your bot in Telegram and send `/start`

## Configuration

Everything is configured through environment variables in `.env`.

Key values:

- `TELEGRAM_BOT_TOKEN`: required
- `SCAN_INTERVAL_SECONDS`: how often the market scan runs
- `ALERT_SCORE_THRESHOLD`: minimum score for an alert
- `MIN_LIQUIDITY_USD`: reject low-liquidity pairs
- `MIN_5M_VOLUME_USD`: reject tokens with no real immediate activity
- `MAX_MARKET_CAP_USD`: optional cap to avoid already-too-large coins
- `MAX_PAIR_AGE_HOURS`: keeps focus on early-stage runners
- `PORT`: web port for platforms like Render
- `STATE_PATH`: file path for subscriber and dedup state

## Commands

- `/start`: subscribe this chat to alerts
- `/help`: show help
- `/status`: show bot status and thresholds
- `/scan`: trigger an immediate scan

## Project layout

- `main.py`: entry point
- `src/eth_alert_bot/bot.py`: main loop and command handling
- `src/eth_alert_bot/dexscreener.py`: API client
- `src/eth_alert_bot/scoring.py`: scoring and alert decision logic
- `src/eth_alert_bot/storage.py`: local state storage
- `tests/test_scoring.py`: scoring tests

## Notes on the strategy

The scoring logic is designed to catch tokens with:

- unusual 5m activity compared with 1h and 24h baselines
- enough liquidity to trade without being completely fragile
- buy pressure that is strong but not absurdly one-sided
- enough transactions to avoid a single-wallet fake pump
- usable public footprint like website/socials

If you later want more aggressive rug filtering, the next step would be adding external enrichers such as honeypot checks, contract verification, holder concentration, or LP-lock data.

## Render deployment notes

This bot can run as a Render web service because it exposes a tiny health endpoint.

- Start command: `python3 main.py`
- Health check path: `/healthz`
- Recommended persistent state path on Render: `/var/data/state.json`

If you attach a persistent disk in Render, set:

```text
STATE_PATH=/var/data/state.json
```

Without persistent storage, subscribers and dedup history reset on redeploy.

## Sources

- Telegram Bot API: https://core.telegram.org/bots/api
- DEX Screener API reference: https://docs.dexscreener.com/api/reference
