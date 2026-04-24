from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass(frozen=True)
class PairSnapshot:
    token_address: str
    pair_address: str
    symbol: str
    name: str
    dex_id: str
    price_usd: float
    market_cap_usd: float
    liquidity_usd: float
    volume_m5: float
    volume_h1: float
    volume_h6: float
    volume_h24: float
    buys_m5: int
    sells_m5: int
    buys_h1: int
    sells_h1: int
    buys_h6: int
    sells_h6: int
    buys_h24: int
    sells_h24: int
    price_change_m5: float
    price_change_h1: float
    price_change_h6: float
    price_change_h24: float
    pair_created_at_ms: int
    pair_url: str
    website_count: int
    social_count: int
    boost_count: int
    label_count: int = 0
    community_takeover: bool = False
    profile_cto: bool = False
    approved_order_count: int = 0
    approved_order_types: tuple[str, ...] = field(default_factory=tuple)
    source_tags: tuple[str, ...] = field(default_factory=tuple)

    @property
    def age_minutes(self) -> float:
        created = datetime.fromtimestamp(self.pair_created_at_ms / 1000, tz=timezone.utc)
        return max((datetime.now(tz=timezone.utc) - created).total_seconds() / 60, 0.0)

    @property
    def age_hours(self) -> float:
        return self.age_minutes / 60


@dataclass(frozen=True)
class ScoreBreakdown:
    score: int
    confidence_label: str
    archetype: str
    hard_fail_reason: str | None
    reasons: tuple[str, ...]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class ScanResult:
    snapshot: PairSnapshot
    breakdown: ScoreBreakdown
