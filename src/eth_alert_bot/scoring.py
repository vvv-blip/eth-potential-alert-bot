from __future__ import annotations

from dataclasses import dataclass

from .config import Settings
from .models import PairSnapshot, ScanResult, ScoreBreakdown


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def _scale(value: float, lower: float, upper: float) -> float:
    if upper <= lower:
        return 0.0
    return _clamp((value - lower) / (upper - lower), 0.0, 1.0)


@dataclass(frozen=True)
class MarketMetrics:
    total_tx_m5: int
    total_tx_h1: int
    total_tx_h6: int
    total_tx_h24: int
    buy_ratio_m5: float
    buy_ratio_h1: float
    buy_ratio_h6: float
    m5_vs_h1: float
    h1_vs_h6: float
    h6_vs_h24: float
    h1_share_of_h24: float
    h6_share_of_h24: float
    m5_share_of_h1: float
    volume_to_liquidity_h1: float
    volume_to_liquidity_h24: float
    mcap_to_liquidity: float
    age_hours: float
    age_days: float


@dataclass
class TokenScorer:
    settings: Settings

    def evaluate(self, snapshot: PairSnapshot) -> ScanResult:
        hard_fail = self._hard_fail_reason(snapshot)
        if hard_fail:
            return ScanResult(
                snapshot=snapshot,
                breakdown=ScoreBreakdown(
                    score=0,
                    confidence_label="Rejected",
                    archetype="Rejected",
                    hard_fail_reason=hard_fail,
                    reasons=(),
                    warnings=(hard_fail,),
                ),
            )

        metrics = self._metrics(snapshot)
        fresh_score, fresh_reasons, fresh_warnings = self._score_fresh_runner(snapshot, metrics)
        continuation_score, continuation_reasons, continuation_warnings = self._score_continuation(snapshot, metrics)
        revival_score, revival_reasons, revival_warnings = self._score_revival(snapshot, metrics)

        archetype = "Fresh Runner"
        score = fresh_score
        reasons = fresh_reasons
        warnings = fresh_warnings

        if continuation_score > score:
            archetype = "Continuation"
            score = continuation_score
            reasons = continuation_reasons
            warnings = continuation_warnings

        if revival_score > score:
            archetype = "Revival"
            score = revival_score
            reasons = revival_reasons
            warnings = revival_warnings

        rounded_score = int(round(_clamp(score, 0, 100)))

        if rounded_score >= 90:
            label = "House Alpha"
        elif rounded_score >= 82:
            label = "Strong"
        elif rounded_score >= self.settings.alert_score_threshold:
            label = "Watch"
        else:
            label = "Weak"

        return ScanResult(
            snapshot=snapshot,
            breakdown=ScoreBreakdown(
                score=rounded_score,
                confidence_label=label,
                archetype=archetype,
                hard_fail_reason=None,
                reasons=tuple(reasons[:6]),
                warnings=tuple(warnings[:5]),
            ),
        )

    def should_alert(self, result: ScanResult) -> bool:
        return (
            result.breakdown.hard_fail_reason is None
            and result.breakdown.score >= self.settings.alert_score_threshold
        )

    def _metrics(self, snapshot: PairSnapshot) -> MarketMetrics:
        total_tx_m5 = snapshot.buys_m5 + snapshot.sells_m5
        total_tx_h1 = snapshot.buys_h1 + snapshot.sells_h1
        total_tx_h6 = snapshot.buys_h6 + snapshot.sells_h6
        total_tx_h24 = snapshot.buys_h24 + snapshot.sells_h24

        return MarketMetrics(
            total_tx_m5=total_tx_m5,
            total_tx_h1=total_tx_h1,
            total_tx_h6=total_tx_h6,
            total_tx_h24=total_tx_h24,
            buy_ratio_m5=snapshot.buys_m5 / max(total_tx_m5, 1),
            buy_ratio_h1=snapshot.buys_h1 / max(total_tx_h1, 1),
            buy_ratio_h6=snapshot.buys_h6 / max(total_tx_h6, 1),
            m5_vs_h1=(snapshot.volume_m5 * 12) / max(snapshot.volume_h1, 1.0),
            h1_vs_h6=(snapshot.volume_h1 * 6) / max(snapshot.volume_h6, 1.0),
            h6_vs_h24=(snapshot.volume_h6 * 4) / max(snapshot.volume_h24, 1.0),
            h1_share_of_h24=snapshot.volume_h1 / max(snapshot.volume_h24, 1.0),
            h6_share_of_h24=snapshot.volume_h6 / max(snapshot.volume_h24, 1.0),
            m5_share_of_h1=snapshot.volume_m5 / max(snapshot.volume_h1, 1.0),
            volume_to_liquidity_h1=snapshot.volume_h1 / max(snapshot.liquidity_usd, 1.0),
            volume_to_liquidity_h24=snapshot.volume_h24 / max(snapshot.liquidity_usd, 1.0),
            mcap_to_liquidity=snapshot.market_cap_usd / max(snapshot.liquidity_usd, 1.0),
            age_hours=snapshot.age_hours,
            age_days=snapshot.age_hours / 24,
        )

    def _shared_quality_score(
        self,
        snapshot: PairSnapshot,
        metrics: MarketMetrics,
        reasons: list[str],
        warnings: list[str],
    ) -> float:
        score = 0.0

        liquidity_score = 14 * _scale(snapshot.liquidity_usd, self.settings.min_liquidity_usd, 350_000)
        score += liquidity_score
        if liquidity_score >= 8:
            reasons.append("Liquidity is strong enough to support a real move.")
        else:
            warnings.append("Liquidity is still on the thinner side.")

        tx_depth_score = 12 * (
            0.20 * _scale(metrics.total_tx_m5, 8, 45)
            + 0.35 * _scale(metrics.total_tx_h1, 50, 300)
            + 0.45 * _scale(metrics.total_tx_h6, 160, 1200)
        )
        score += tx_depth_score
        if tx_depth_score >= 7:
            reasons.append("Transaction depth is broad enough to avoid a one-wallet mirage.")
        else:
            warnings.append("Participation depth is still shallow.")

        flow_score = 10 * (
            0.45 * _scale(metrics.buy_ratio_m5, 0.50, 0.72)
            + 0.35 * _scale(metrics.buy_ratio_h1, 0.50, 0.68)
            + 0.20 * _scale(metrics.buy_ratio_h6, 0.50, 0.64)
        )
        score += flow_score
        if flow_score >= 6:
            reasons.append("Order flow stays constructive across multiple windows.")
        else:
            warnings.append("Buy pressure is not convincing enough yet.")

        structure_score = 10 * (
            0.55 * _scale(metrics.volume_to_liquidity_h1, 0.25, 2.8)
            + 0.45 * (1 - _scale(metrics.mcap_to_liquidity, 35, 280))
        )
        score += structure_score
        if structure_score >= 6:
            reasons.append("Volume, liquidity, and valuation are in a workable range.")
        else:
            warnings.append("The market-cap-to-liquidity structure is stretched.")

        metadata_score = 9 * (
            0.25 * _scale(snapshot.website_count, 0, 1)
            + 0.20 * _scale(snapshot.social_count, 0, 2)
            + 0.20 * _scale(snapshot.boost_count, 0, 5)
            + 0.20 * _scale(snapshot.approved_order_count, 0, 2)
            + 0.15 * (1.0 if snapshot.community_takeover or snapshot.profile_cto else 0.0)
        )
        score += metadata_score
        if metadata_score >= 5:
            reasons.append("DEX Screener metadata suggests the token is getting attention.")
        elif snapshot.social_count == 0 and snapshot.website_count == 0:
            warnings.append("Social and profile footprint is weak.")

        if snapshot.boost_count >= 1:
            reasons.append("Boost activity may help accelerate discovery.")
        if snapshot.community_takeover:
            reasons.append("Community takeover activity often lines up with old-token revivals.")

        penalty = 0.0
        if snapshot.price_change_m5 > 25:
            penalty += 3
            warnings.append("The most recent 5m move is getting crowded.")
        if snapshot.price_change_h1 > 220:
            penalty += 7
            warnings.append("The 1h move is already very extended.")
        if metrics.buy_ratio_m5 > 0.92 and metrics.total_tx_m5 < 15:
            penalty += 5
            warnings.append("Near one-sided 5m order flow can be synthetic.")
        if snapshot.market_cap_usd > 0 and snapshot.market_cap_usd < snapshot.liquidity_usd * 2:
            penalty += 2
            warnings.append("Valuation looks unusual relative to liquidity.")

        return score - penalty

    def _score_fresh_runner(self, snapshot: PairSnapshot, metrics: MarketMetrics) -> tuple[float, list[str], list[str]]:
        reasons: list[str] = []
        warnings: list[str] = []

        score = self._shared_quality_score(snapshot, metrics, reasons, warnings)
        age_fit = 1.0 - _scale(metrics.age_hours, self.settings.fresh_signal_max_age_hours, self.settings.fresh_signal_max_age_hours * 2)
        score += 18 * age_fit

        impulse_score = 24 * (
            0.45 * _scale(metrics.m5_vs_h1, 0.8, 3.4)
            + 0.35 * _scale(metrics.h1_vs_h6, 0.8, 2.7)
            + 0.20 * _scale(metrics.m5_share_of_h1, 0.05, 0.28)
        )
        score += impulse_score
        if impulse_score >= 14:
            reasons.append("Short-term acceleration looks like a real fresh breakout.")
        else:
            warnings.append("Fresh-runner acceleration is not explosive enough.")

        if metrics.age_hours <= self.settings.fresh_signal_max_age_hours:
            reasons.append("The pair is still inside the early discovery window.")
        else:
            warnings.append("This setup may already be past the earliest phase.")

        return score, reasons, warnings

    def _score_continuation(self, snapshot: PairSnapshot, metrics: MarketMetrics) -> tuple[float, list[str], list[str]]:
        reasons: list[str] = []
        warnings: list[str] = []

        score = self._shared_quality_score(snapshot, metrics, reasons, warnings)

        age_fit = (
            _scale(metrics.age_hours, 12, 48)
            if metrics.age_days <= self.settings.continuation_signal_max_age_days
            else 0.25
        )
        score += 8 * age_fit

        continuation_score = 24 * (
            0.35 * _scale(metrics.h1_vs_h6, 0.9, 2.6)
            + 0.35 * _scale(metrics.h6_vs_h24, 0.8, 2.0)
            + 0.30 * _scale(metrics.h1_share_of_h24, 0.04, 0.22)
        )
        score += continuation_score
        if continuation_score >= 14:
            reasons.append("The token is sustaining momentum across 1h and 6h windows.")
        else:
            warnings.append("Continuation structure is not strong yet.")

        if snapshot.price_change_h24 < -20:
            score -= 6
            warnings.append("The daily trend is still fighting overhead pressure.")

        return score, reasons, warnings

    def _score_revival(self, snapshot: PairSnapshot, metrics: MarketMetrics) -> tuple[float, list[str], list[str]]:
        reasons: list[str] = []
        warnings: list[str] = []

        score = self._shared_quality_score(snapshot, metrics, reasons, warnings)

        if metrics.age_days < self.settings.revival_min_age_days:
            score -= 16
            warnings.append("This is not old enough to qualify as a real revival.")
        else:
            reasons.append("Pair age fits the dormant-token revival pattern.")
            score += 18

        revival_score = 36 * (
            0.30 * _scale(metrics.h1_vs_h6, 0.95, 3.4)
            + 0.25 * _scale(metrics.h6_vs_h24, 0.9, 2.8)
            + 0.25 * _scale(metrics.h1_share_of_h24, 0.05, 0.30)
            + 0.20 * _scale(snapshot.volume_h24, 120_000, 2_500_000)
        )
        score += revival_score
        if revival_score >= 17:
            reasons.append("Older token volume has re-ignited sharply versus its recent baseline.")
        else:
            warnings.append("Revival flow is present, but not forceful enough yet.")

        catalyst_score = 12 * (
            0.40 * (1.0 if snapshot.community_takeover else 0.0)
            + 0.25 * (1.0 if snapshot.profile_cto else 0.0)
            + 0.20 * _scale(snapshot.approved_order_count, 0, 2)
            + 0.15 * _scale(snapshot.boost_count, 0, 4)
        )
        score += catalyst_score
        if catalyst_score >= 3:
            reasons.append("CTO/profile/boost activity supports the revival thesis.")

        if snapshot.price_change_h24 > 450:
            score -= 8
            warnings.append("Revival may already be too far gone for an early entry.")
        elif snapshot.price_change_h24 > 70:
            reasons.append("The token is already waking up on the daily tape.")

        return score, reasons, warnings

    def _hard_fail_reason(self, snapshot: PairSnapshot) -> str | None:
        if snapshot.liquidity_usd < self.settings.min_liquidity_usd:
            return "Liquidity below configured floor."
        if snapshot.volume_m5 < self.settings.min_5m_volume_usd:
            return "5m volume is too low."
        if snapshot.volume_h1 < self.settings.min_1h_volume_usd:
            return "1h volume is too low."
        if self.settings.max_market_cap_usd > 0 and snapshot.market_cap_usd and snapshot.market_cap_usd > self.settings.max_market_cap_usd:
            return "Market cap is above the configured maximum."
        if snapshot.age_minutes < self.settings.min_pair_age_minutes:
            return "Pair is too new; waiting for more data."
        if self.settings.max_pair_age_hours > 0 and snapshot.age_hours > self.settings.max_pair_age_hours:
            return "Pair is older than the configured maximum age."
        if (snapshot.buys_m5 + snapshot.sells_m5) < 4 and (snapshot.buys_h1 + snapshot.sells_h1) < 25:
            return "Not enough transaction activity."
        return None
