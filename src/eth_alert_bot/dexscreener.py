from __future__ import annotations

from collections.abc import Iterable

from .http import HttpClient
from .models import PairSnapshot


DEX_BASE_URL = "https://api.dexscreener.com"


class DexScreenerClient:
    def __init__(self, http: HttpClient) -> None:
        self.http = http

    def fetch_discovery_token_addresses(self, chain_id: str) -> list[tuple[str, str]]:
        discovered: dict[str, set[str]] = {}
        for tag, endpoint in (
            ("profile", "/token-profiles/latest/v1"),
            ("boosted", "/token-boosts/latest/v1"),
            ("top_boosted", "/token-boosts/top/v1"),
        ):
            rows = self.http.get_json(f"{DEX_BASE_URL}{endpoint}")
            if not isinstance(rows, list):
                continue
            for row in rows:
                if row.get("chainId") != chain_id:
                    continue
                address = row.get("tokenAddress")
                if not address:
                    continue
                discovered.setdefault(address.lower(), set()).add(tag)
        return [(address, ",".join(sorted(tags))) for address, tags in discovered.items()]

    def fetch_pairs_for_tokens(self, chain_id: str, token_addresses: Iterable[str]) -> list[PairSnapshot]:
        tokens = [token.lower() for token in token_addresses]
        snapshots: list[PairSnapshot] = []
        for index in range(0, len(tokens), 30):
            batch = tokens[index : index + 30]
            rows = self.http.get_json(f"{DEX_BASE_URL}/tokens/v1/{chain_id}/" + ",".join(batch))
            if not isinstance(rows, list):
                continue
            for row in rows:
                snapshot = self._parse_pair_row(row)
                if snapshot:
                    snapshots.append(snapshot)
        return snapshots

    def discover_pairs(self, chain_id: str) -> list[PairSnapshot]:
        discovered = self.fetch_discovery_token_addresses(chain_id)
        source_map = {address: tuple(tags.split(",")) for address, tags in discovered}
        snapshots = self.fetch_pairs_for_tokens(chain_id, source_map.keys())
        enriched: list[PairSnapshot] = []
        for snapshot in snapshots:
            tags = source_map.get(snapshot.token_address.lower(), ())
            enriched.append(
                PairSnapshot(
                    **{**snapshot.__dict__, "source_tags": tags},
                )
            )
        return enriched

    def _parse_pair_row(self, row: dict) -> PairSnapshot | None:
        quote_token = row.get("quoteToken") or {}
        base_token = row.get("baseToken") or {}
        if (quote_token.get("symbol") or "").upper() not in {"WETH", "ETH"}:
            return None
        token_address = (base_token.get("address") or "").lower()
        pair_address = row.get("pairAddress") or ""
        if not token_address or not pair_address:
            return None

        info = row.get("info") or {}
        txns = row.get("txns") or {}
        volume = row.get("volume") or {}
        price_change = row.get("priceChange") or {}
        boosts = row.get("boosts") or {}

        return PairSnapshot(
            token_address=token_address,
            pair_address=pair_address,
            symbol=base_token.get("symbol") or "?",
            name=base_token.get("name") or "Unknown",
            dex_id=row.get("dexId") or "?",
            price_usd=float(row.get("priceUsd") or 0),
            market_cap_usd=float(row.get("marketCap") or row.get("fdv") or 0),
            liquidity_usd=float((row.get("liquidity") or {}).get("usd") or 0),
            volume_m5=float(volume.get("m5") or 0),
            volume_h1=float(volume.get("h1") or 0),
            volume_h24=float(volume.get("h24") or 0),
            buys_m5=int((txns.get("m5") or {}).get("buys") or 0),
            sells_m5=int((txns.get("m5") or {}).get("sells") or 0),
            buys_h1=int((txns.get("h1") or {}).get("buys") or 0),
            sells_h1=int((txns.get("h1") or {}).get("sells") or 0),
            price_change_m5=float(price_change.get("m5") or 0),
            price_change_h1=float(price_change.get("h1") or 0),
            pair_created_at_ms=int(row.get("pairCreatedAt") or 0),
            pair_url=row.get("url") or "",
            website_count=len(info.get("websites") or []),
            social_count=len(info.get("socials") or []),
            boost_count=int(boosts.get("active") or 0),
        )
