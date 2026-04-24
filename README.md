# ETH Potential Alert Bot

A Telegram bot that scans Ethereum tokens and sends alerts when a token shows strong early momentum, continuation strength, or old-token revival characteristics with acceptable risk structure.

The logic is inspired by call-channel style summaries, but this bot is intentionally more selective and more aware of different trade archetypes:

- rewards real short-term volume acceleration
- detects older dormant tokens that suddenly wake up again
- separates fresh launches from continuation runners and revivals
- prefers liquidity over pure hype
- checks buy/sell balance and transaction depth
- boosts tokens with socials, boosts, profiles, and community takeovers
- penalizes low liquidity, extreme overvaluation, and weak participation

This is a market scanner, not investment advice.

## What it uses

- Telegram Bot API for bot commands and notifications
- DEX Screener API for token discovery and market data

## Features

- scans profiled, boosted, and community-takeover Ethereum tokens
- scores each token from `0-100`
- classifies signals as `Fresh Runner`, `Continuation`, or `Revival`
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
- `MAX_MARKET_CAP_USD`: optional hard cap, `0` disables it
- `MAX_PAIR_AGE_HOURS`: optional hard cap, `0` disables it
- `REVIVAL_MIN_AGE_DAYS`: minimum age before a token can qualify as a revival
- `FRESH_SIGNAL_MAX_AGE_HOURS`: upper bound for fresh-launch logic
- `CONTINUATION_SIGNAL_MAX_AGE_DAYS`: upper bound for the continuation archetype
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
- unusual 1h activity compared with 6h baselines
- unusual 6h activity compared with 24h baselines
- enough liquidity to trade without being completely fragile
- buy pressure that is strong but not absurdly one-sided
- enough transactions to avoid a single-wallet fake pump
- usable public footprint like website/socials
- community takeover or profile/order activity that often shows up on revivals

It now scores three separate setups and uses the strongest one:

- `Fresh Runner`: young pair, fast acceleration, healthy buyer participation
- `Continuation`: established runner holding strong across 1h/6h/24h windows
- `Revival`: old token that suddenly re-ignites with strong short-term concentration and volume

## Limits

The current version uses official DEX Screener endpoints only. That means it can do a lot with market structure and official profile/takeover metadata, but it does not yet have real wallet-age classification like fresh-wallet counts, OG-wallet participation, exact holder concentration, or honeypot checks.

If you want that next layer, the next step is adding extra on-chain or third-party enrichment for:

- fresh wallet counts
- returning wallet counts
- OG wallet labels / smart-money labels
- holder concentration
- honeypot and tax checks
- LP lock / renounce data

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
