from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os


ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
STATE_PATH = DATA_DIR / "state.json"
ENV_PATH = ROOT_DIR / ".env"


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def _get_required(key: str) -> str:
    value = os.getenv(key, "").strip()
    if not value:
        raise ValueError(f"Missing required environment variable: {key}")
    return value


def _get_float(key: str, default: float) -> float:
    value = os.getenv(key)
    return float(value) if value else default


def _get_int(key: str, default: int) -> int:
    value = os.getenv(key)
    return int(value) if value else default


def _get_chat_ids(key: str) -> tuple[int, ...]:
    raw = os.getenv(key, "").strip()
    if not raw:
        return ()
    return tuple(int(part.strip()) for part in raw.split(",") if part.strip())


def _get_path(key: str, default: Path) -> Path:
    raw = os.getenv(key, "").strip()
    if not raw:
        return default
    return Path(raw)


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str
    scan_interval_seconds: int
    alert_score_threshold: int
    min_liquidity_usd: float
    min_5m_volume_usd: float
    min_1h_volume_usd: float
    max_market_cap_usd: float
    min_pair_age_minutes: int
    max_pair_age_hours: int
    revival_min_age_days: int
    fresh_signal_max_age_hours: int
    continuation_signal_max_age_days: int
    dedup_alert_hours: int
    telegram_poll_timeout_seconds: int
    allowed_chat_ids: tuple[int, ...]
    bind_host: str
    port: int
    chain_id: str = "ethereum"
    state_path: Path = STATE_PATH


def load_settings() -> Settings:
    load_dotenv(ENV_PATH)
    DATA_DIR.mkdir(exist_ok=True)
    return Settings(
        telegram_bot_token=_get_required("TELEGRAM_BOT_TOKEN"),
        scan_interval_seconds=_get_int("SCAN_INTERVAL_SECONDS", 90),
        alert_score_threshold=_get_int("ALERT_SCORE_THRESHOLD", 72),
        min_liquidity_usd=_get_float("MIN_LIQUIDITY_USD", 25_000),
        min_5m_volume_usd=_get_float("MIN_5M_VOLUME_USD", 5_000),
        min_1h_volume_usd=_get_float("MIN_1H_VOLUME_USD", 25_000),
        max_market_cap_usd=_get_float("MAX_MARKET_CAP_USD", 0),
        min_pair_age_minutes=_get_int("MIN_PAIR_AGE_MINUTES", 5),
        max_pair_age_hours=_get_int("MAX_PAIR_AGE_HOURS", 0),
        revival_min_age_days=_get_int("REVIVAL_MIN_AGE_DAYS", 45),
        fresh_signal_max_age_hours=_get_int("FRESH_SIGNAL_MAX_AGE_HOURS", 24),
        continuation_signal_max_age_days=_get_int("CONTINUATION_SIGNAL_MAX_AGE_DAYS", 30),
        dedup_alert_hours=_get_int("DEDUP_ALERT_HOURS", 6),
        telegram_poll_timeout_seconds=_get_int("TELEGRAM_POLL_TIMEOUT_SECONDS", 30),
        allowed_chat_ids=_get_chat_ids("ALLOWED_CHAT_IDS"),
        bind_host=os.getenv("BIND_HOST", "0.0.0.0"),
        port=_get_int("PORT", 10000),
        state_path=_get_path("STATE_PATH", STATE_PATH),
    )
