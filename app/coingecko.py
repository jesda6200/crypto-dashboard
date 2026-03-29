from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import httpx

COINGECKO_IDS = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
    "SOL": "solana",
    "BNB": "binancecoin",
    "ADA": "cardano",
}

COIN_NAMES = {
    "BTC": "Bitcoin",
    "ETH": "Ethereum",
    "SOL": "Solana",
    "BNB": "BNB",
    "ADA": "Cardano",
}


@dataclass(slots=True)
class CoinSnapshot:
    symbol: str
    name: str
    price_usd: float
    change_24h: float | None
    fetched_at: str


class CoinGeckoClient:
    def __init__(
        self,
        base_url: str = "https://api.coingecko.com",
        timeout: float = 10.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._client = client or httpx.Client(timeout=timeout)

    def fetch_prices(self) -> dict[str, dict[str, Any]]:
        ids = ",".join(COINGECKO_IDS.values())
        response = self._client.get(
            f"{self.base_url}/api/v3/simple/price",
            params={
                "ids": ids,
                "vs_currencies": "usd",
                "include_24hr_change": "true",
            },
        )
        response.raise_for_status()
        payload = response.json()
        fetched_at = datetime.now(timezone.utc).isoformat()
        result: dict[str, dict[str, Any]] = {}

        for symbol, coin_id in COINGECKO_IDS.items():
            row = payload.get(coin_id) or {}
            price = row.get("usd")
            if price is None:
                continue
            result[symbol] = {
                "symbol": symbol,
                "name": COIN_NAMES[symbol],
                "price_usd": float(price),
                "change_24h": (
                    float(row["usd_24h_change"]) if row.get("usd_24h_change") is not None else None
                ),
                "fetched_at": fetched_at,
            }
        return result
