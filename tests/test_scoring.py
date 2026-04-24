from datetime import datetime, timedelta, timezone
from pathlib import Path
import os
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ.setdefault("TELEGRAM_BOT_TOKEN", "test-token")
os.environ["MAX_PAIR_AGE_HOURS"] = "0"
os.environ["MAX_MARKET_CAP_USD"] = "0"

from src.eth_alert_bot.config import load_settings
from src.eth_alert_bot.models import PairSnapshot
from src.eth_alert_bot.scoring import TokenScorer


def make_snapshot(**overrides) -> PairSnapshot:
    created_at_ms = int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp() * 1000)
    base = {
        "token_address": "0xabc",
        "pair_address": "0xpair",
        "symbol": "TEST",
        "name": "Test Coin",
        "dex_id": "uniswap",
        "price_usd": 0.001,
        "market_cap_usd": 800_000,
        "liquidity_usd": 125_000,
        "volume_m5": 26_000,
        "volume_h1": 95_000,
        "volume_h6": 240_000,
        "volume_h24": 530_000,
        "buys_m5": 24,
        "sells_m5": 9,
        "buys_h1": 170,
        "sells_h1": 88,
        "buys_h6": 430,
        "sells_h6": 215,
        "buys_h24": 1320,
        "sells_h24": 760,
        "price_change_m5": 7,
        "price_change_h1": 27,
        "price_change_h6": 43,
        "price_change_h24": 105,
        "pair_created_at_ms": created_at_ms,
        "pair_url": "https://dexscreener.com/ethereum/0xpair",
        "website_count": 1,
        "social_count": 2,
        "boost_count": 2,
        "label_count": 1,
        "community_takeover": False,
        "profile_cto": False,
        "approved_order_count": 1,
        "approved_order_types": ("tokenProfile",),
        "source_tags": ("profile", "boosted"),
    }
    base.update(overrides)
    return PairSnapshot(**base)


class TokenScorerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = load_settings()
        self.scorer = TokenScorer(self.settings)

    def test_strong_setup_alerts(self) -> None:
        result = self.scorer.evaluate(make_snapshot())
        self.assertGreaterEqual(result.breakdown.score, self.settings.alert_score_threshold)
        self.assertTrue(self.scorer.should_alert(result))

    def test_low_liquidity_is_rejected(self) -> None:
        result = self.scorer.evaluate(make_snapshot(liquidity_usd=8_000))
        self.assertEqual(result.breakdown.score, 0)
        self.assertIn("Liquidity", result.breakdown.warnings[0])

    def test_overheated_setup_gets_penalized(self) -> None:
        calm = self.scorer.evaluate(make_snapshot(price_change_m5=9, price_change_h1=25))
        overheated = self.scorer.evaluate(make_snapshot(price_change_m5=48, price_change_h1=180))
        self.assertLess(overheated.breakdown.score, calm.breakdown.score)

    def test_old_revival_can_alert(self) -> None:
        created_at_ms = int((datetime.now(timezone.utc) - timedelta(days=700)).timestamp() * 1000)
        result = self.scorer.evaluate(
            make_snapshot(
                pair_created_at_ms=created_at_ms,
                market_cap_usd=10_500_000,
                liquidity_usd=420_000,
                volume_m5=8_200,
                volume_h1=140_000,
                volume_h6=520_000,
                volume_h24=1_900_000,
                buys_m5=11,
                sells_m5=7,
                buys_h1=95,
                sells_h1=70,
                buys_h6=410,
                sells_h6=280,
                buys_h24=1800,
                sells_h24=1300,
                price_change_m5=1.4,
                price_change_h1=22,
                price_change_h6=41,
                price_change_h24=135,
                community_takeover=True,
                profile_cto=True,
                boost_count=1,
            )
        )
        self.assertGreaterEqual(result.breakdown.score, self.settings.alert_score_threshold)
        self.assertEqual(result.breakdown.archetype, "Revival")


if __name__ == "__main__":
    unittest.main()
