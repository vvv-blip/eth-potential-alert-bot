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
                    hard_fail_reason=hard_fail,
                    reasons=(),
                    warnings=(hard_fail,),
                ),
            )

        reasons: list[str] = []
        warnings: list[str] = []
        score = 0.0

        projected_hour_from_m5 = snapshot.volume_m5 * 12
        projected_day_from_h1 = snapshot.volume_h1 * 24
        m5_vs_h1 = projected_hour_from_m5 / max(snapshot.volume_h1, 1.0)
        h1_vs_h24 = projected_day_from_h1 / max(snapshot.volume_h24, 1.0)
        total_tx_m5 = snapshot.buys_m5 + snapshot.sells_m5
        total_tx_h1 = snapshot.buys_h1 + snapshot.sells_h1
        buy_ratio_m5 = snapshot.buys_m5 / max(total_tx_m5, 1)
        volume_to_liquidity = snapshot.volume_h1 / max(snapshot.liquidity_usd, 1.0)
        mcap_to_liquidity = snapshot.market_cap_usd / max(snapshot.liquidity_usd, 1.0)

        volume_score = 25 * (
            0.65 * _scale(m5_vs_h1, 0.7, 3.0) +
            0.35 * _scale(h1_vs_h24, 0.7, 3.0)
        )
        score += volume_score
        if volume_score >= 17:
            reasons.append("Short-term volume is accelerating versus the recent baseline.")
        elif volume_score < 8:
            warnings.append("Volume spike is weak relative to the recent baseline.")

        liquidity_score = 15 * _scale(snapshot.liquidity_usd, self.settings.min_liquidity_usd, 150_000)
        score += liquidity_score
        if liquidity_score >= 10:
            reasons.append("Liquidity is decent for an early ETH coin.")
        else:
            warnings.append("Liquidity is still thin, so slippage risk remains high.")

        buy_pressure_score = 10 * _scale(buy_ratio_m5, 0.50, 0.72)
        score += buy_pressure_score
        if buy_ratio_m5 >= 0.58:
            reasons.append("Recent flow favors buyers without looking completely one-wallet.")
        elif buy_ratio_m5 < 0.48:
            warnings.append("Sell pressure is too high for a clean momentum setup.")

        tx_depth_score = 10 * (
            0.5 * _scale(total_tx_m5, 8, 40) +
            0.5 * _scale(total_tx_h1, 40, 220)
        )
        score += tx_depth_score
        if tx_depth_score >= 6:
            reasons.append("Transaction depth suggests more than a single-wallet push.")
        else:
            warnings.append("Participation is still shallow.")

        age_hours = snapshot.age_hours
        if 0.5 <= age_hours <= 24:
            age_score = 10
        elif 0.15 <= age_hours < 0.5 or 24 < age_hours <= 48:
            age_score = 6
        else:
            age_score = 3
        score += age_score
        if age_score >= 6:
            reasons.append("The pair age sits in the early-discovery window.")

        social_score = 10 * (
            0.55 * _scale(snapshot.website_count, 0, 1) +
            0.45 * _scale(snapshot.social_count, 0, 2)
        )
        score += social_score
        if social_score >= 6:
            reasons.append("Public footprint exists, which improves follow-through odds.")
        else:
            warnings.append("Limited socials or website footprint.")

        structure_score = 10 * (
            0.5 * _scale(volume_to_liquidity, 0.3, 2.5) +
            0.5 * (1 - _scale(mcap_to_liquidity, 20, 220))
        )
        score += structure_score
        if structure_score >= 6:
            reasons.append("Market cap, liquidity, and turnover look reasonably balanced.")
        else:
            warnings.append("Valuation and liquidity structure is stretched.")

        boost_score = min(snapshot.boost_count, 5)
        score += boost_score
        if boost_score >= 2:
            reasons.append("DEX Screener boost activity may help short-term visibility.")

        penalty = 0.0
        if snapshot.price_change_h1 > 140:
            penalty += 7
            warnings.append("The coin may already be overextended after a very large 1h move.")
        if snapshot.price_change_m5 > 35:
            penalty += 4
            warnings.append("The last 5m candle is overheated.")
        if snapshot.market_cap_usd > 0 and snapshot.market_cap_usd < snapshot.liquidity_usd * 3:
            penalty += 2
            warnings.append("Valuation is unusual relative to liquidity, double-check supply math.")
        if buy_ratio_m5 > 0.90 and total_tx_m5 < 12:
            penalty += 4
            warnings.append("Order flow is too one-sided and may be manufactured.")

        score = max(score - penalty, 0.0)
        rounded_score = int(round(_clamp(score, 0, 100)))

        if rounded_score >= 85:
            label = "House Alpha"
        elif rounded_score >= 75:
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
                hard_fail_reason=None,
                reasons=tuple(reasons[:5]),
                warnings=tuple(warnings[:4]),
            ),
        )

    def should_alert(self, result: ScanResult) -> bool:
        return (
            result.breakdown.hard_fail_reason is None
            and result.breakdown.score >= self.settings.alert_score_threshold
        )

    def _hard_fail_reason(self, snapshot: PairSnapshot) -> str | None:
        if snapshot.liquidity_usd < self.settings.min_liquidity_usd:
            return "Liquidity below configured floor."
        if snapshot.volume_m5 < self.settings.min_5m_volume_usd:
            return "5m volume is too low."
        if snapshot.volume_h1 < self.settings.min_1h_volume_usd:
            return "1h volume is too low."
        if snapshot.market_cap_usd and snapshot.market_cap_usd > self.settings.max_market_cap_usd:
            return "Market cap is above the configured maximum."
        if snapshot.age_minutes < self.settings.min_pair_age_minutes:
            return "Pair is too new; waiting for more data."
        if snapshot.age_hours > self.settings.max_pair_age_hours:
            return "Pair is older than the configured alpha window."
        if snapshot.buys_m5 + snapshot.sells_m5 < 4:
            return "Not enough 5m transactions."
        return None
