from __future__ import annotations

from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import traceback
import threading
import time

from .config import Settings, load_settings
from .dexscreener import DexScreenerClient
from .http import HttpClient
from .models import ScanResult
from .scoring import TokenScorer
from .storage import StateStore
from .telegram import TelegramClient


def format_money(value: float) -> str:
    if value >= 1_000_000:
        return f"${value / 1_000_000:.2f}M"
    if value >= 1_000:
        return f"${value / 1_000:.2f}K"
    return f"${value:.0f}"


def format_alert(result: ScanResult) -> str:
    s = result.snapshot
    b = result.breakdown
    source_tags = ", ".join(tag.replace("_", " ") for tag in s.source_tags) or "discovery"
    reasons = "\n".join(f"• {reason}" for reason in b.reasons[:4]) or "• Momentum score passed the threshold."
    warnings = "\n".join(f"• {warning}" for warning in b.warnings[:2])

    lines = [
        f"NEW CALL • {b.confidence_label} • {b.archetype}",
        f"{s.name} (${s.symbol})",
        f"Score {b.score}/100",
        s.token_address,
        "",
        f"MC {format_money(s.market_cap_usd)} • Liq {format_money(s.liquidity_usd)}",
        f"5m {format_money(s.volume_m5)} • 1h {format_money(s.volume_h1)} • 6h {format_money(s.volume_h6)} • 24h {format_money(s.volume_h24)}",
        f"5m B/S {s.buys_m5}/{s.sells_m5} • 1h B/S {s.buys_h1}/{s.sells_h1} • Dex {s.dex_id}",
        f"Price 5m {s.price_change_m5:+.1f}% • 1h {s.price_change_h1:+.1f}% • 6h {s.price_change_h6:+.1f}% • 24h {s.price_change_h24:+.1f}%",
        f"Age {int(s.age_minutes)}m • Boosts {s.boost_count} • CTO {('yes' if s.community_takeover or s.profile_cto else 'no')} • Orders {s.approved_order_count}",
        f"Sources: {source_tags}",
        "",
        reasons,
    ]
    if warnings:
        lines.extend(["", "Warnings", warnings])
    if s.pair_url:
        lines.extend(["", f"Chart: {s.pair_url}"])
    return "\n".join(lines)


class EthAlertBot:
    def __init__(
        self,
        settings: Settings,
        telegram: TelegramClient,
        dexscreener: DexScreenerClient,
        scorer: TokenScorer,
        store: StateStore,
    ) -> None:
        self.settings = settings
        self.telegram = telegram
        self.dexscreener = dexscreener
        self.scorer = scorer
        self.store = store
        self.next_scan_at = 0.0
        self.started_at = datetime.now(timezone.utc)

    def run_forever(self) -> None:
        while True:
            try:
                self._poll_updates()
                now = time.time()
                if now >= self.next_scan_at:
                    self.scan_and_alert()
                    self.next_scan_at = now + self.settings.scan_interval_seconds
            except Exception as exc:
                print(
                    f"[{datetime.now(timezone.utc).isoformat()}] "
                    f"Bot loop error: {exc}",
                    flush=True,
                )
                traceback.print_exc()
                time.sleep(5)

    def _poll_updates(self) -> None:
        offset = self.store.get_last_update_id() + 1
        updates = self.telegram.get_updates(offset, self.settings.telegram_poll_timeout_seconds)
        max_update_id = None
        for update in updates:
            max_update_id = max(max_update_id or 0, update.get("update_id", 0))
            self._handle_update(update)
        if max_update_id is not None:
            self.store.set_last_update_id(max_update_id)

    def _handle_update(self, update: dict) -> None:
        message = update.get("message") or {}
        chat = message.get("chat") or {}
        chat_id = chat.get("id")
        text = (message.get("text") or "").strip()
        if not chat_id or not text.startswith("/"):
            return
        if self.settings.allowed_chat_ids and chat_id not in self.settings.allowed_chat_ids:
            self.telegram.send_message(chat_id, "This chat is not allowed for this bot.")
            return

        if text.startswith("/start"):
            self.store.add_subscriber(chat_id)
            self.telegram.send_message(
                chat_id,
                "You are subscribed to ETH potential alerts.\nUse /status to inspect the current thresholds.",
            )
        elif text.startswith("/help"):
            self.telegram.send_message(
                chat_id,
                "/start subscribe\n/help show commands\n/status show scan settings\n/scan run a scan now",
            )
        elif text.startswith("/status"):
            subscribers = len(self.store.get_subscribers())
            self.telegram.send_message(
                chat_id,
                "\n".join(
                    [
                        "ETH Potential Alert Bot",
                        f"Threshold: {self.settings.alert_score_threshold}",
                        f"Min liquidity: {format_money(self.settings.min_liquidity_usd)}",
                        f"Min 5m volume: {format_money(self.settings.min_5m_volume_usd)}",
                        f"Min 1h volume: {format_money(self.settings.min_1h_volume_usd)}",
                        f"Max market cap: {('disabled' if self.settings.max_market_cap_usd <= 0 else format_money(self.settings.max_market_cap_usd))}",
                        f"Min age: {self.settings.min_pair_age_minutes}m",
                        f"Fresh max age: {self.settings.fresh_signal_max_age_hours}h",
                        f"Revival min age: {self.settings.revival_min_age_days}d",
                        f"Subscribers: {subscribers}",
                    ]
                ),
            )
        elif text.startswith("/scan"):
            sent = self.scan_and_alert()
            self.telegram.send_message(chat_id, f"Scan complete. Sent {sent} alert(s).")

    def scan_and_alert(self) -> int:
        subscribers = self.store.get_subscribers()
        if not subscribers:
            return 0

        snapshots = self.dexscreener.discover_pairs(self.settings.chain_id)
        results = [self.scorer.evaluate(snapshot) for snapshot in snapshots]
        results.sort(key=lambda item: item.breakdown.score, reverse=True)

        sent = 0
        for result in results:
            if not self.scorer.should_alert(result):
                continue
            if self.store.was_alerted_recently(result.snapshot.token_address, self.settings.dedup_alert_hours):
                continue
            text = format_alert(result)
            for chat_id in subscribers:
                self.telegram.send_message(chat_id, text)
            self.store.record_alert(result.snapshot.token_address)
            sent += 1
        return sent


def create_health_server(bot: EthAlertBot, settings: Settings) -> ThreadingHTTPServer:
    class HealthHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path not in {"/", "/healthz"}:
                self.send_response(404)
                self.end_headers()
                self.wfile.write(b"Not found")
                return

            body = json.dumps(
                {
                    "ok": True,
                    "service": "eth-alert-bot",
                    "startedAt": bot.started_at.isoformat(),
                    "subscribers": len(bot.store.get_subscribers()),
                    "nextScanInSeconds": max(int(bot.next_scan_at - time.time()), 0),
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args) -> None:
            return

    return ThreadingHTTPServer((settings.bind_host, settings.port), HealthHandler)


def run() -> None:
    settings = load_settings()
    http = HttpClient()
    telegram = TelegramClient(settings.telegram_bot_token, http)
    dexscreener = DexScreenerClient(http)
    scorer = TokenScorer(settings)
    store = StateStore(settings.state_path)

    bot = EthAlertBot(settings, telegram, dexscreener, scorer, store)
    server = create_health_server(bot, settings)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()

    print(
        f"[{datetime.now(timezone.utc).isoformat()}] ETH alert bot started "
        f"on {settings.bind_host}:{settings.port}",
        flush=True,
    )
    bot.run_forever()
