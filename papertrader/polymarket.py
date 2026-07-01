"""Polymarket Gamma API'sinden halka açık piyasa verisi çeker (kimlik doğrulama gerekmez)."""

from __future__ import annotations

import json
from dataclasses import dataclass

import requests

GAMMA_BASE = "https://gamma-api.polymarket.com"
TIMEOUT = 30


@dataclass
class Market:
    id: str
    question: str
    slug: str
    outcomes: list[str]
    prices: list[float]
    volume_24h: float
    end_date: str | None
    closed: bool

    @property
    def is_binary(self) -> bool:
        return len(self.outcomes) == 2

    def price_of(self, outcome: str) -> float:
        return self.prices[self.outcomes.index(outcome)]

    def winning_outcome(self) -> str | None:
        """Kapanmış bir piyasada fiyatı ~1 olan sonucu döndürür; belirsizse None."""
        if not self.closed:
            return None
        for outcome, price in zip(self.outcomes, self.prices):
            if price >= 0.99:
                return outcome
        return None


def _parse_market(raw: dict) -> Market | None:
    try:
        outcomes = json.loads(raw.get("outcomes") or "[]")
        prices = [float(p) for p in json.loads(raw.get("outcomePrices") or "[]")]
    except (ValueError, TypeError):
        return None
    if not outcomes or len(outcomes) != len(prices):
        return None
    return Market(
        id=str(raw["id"]),
        question=raw.get("question", ""),
        slug=raw.get("slug", ""),
        outcomes=outcomes,
        prices=prices,
        volume_24h=float(raw.get("volume24hr") or 0),
        end_date=raw.get("endDate"),
        closed=bool(raw.get("closed")),
    )


def list_markets(limit: int = 20) -> list[Market]:
    """Aktif piyasaları 24 saatlik hacme göre sıralı getirir."""
    resp = requests.get(
        f"{GAMMA_BASE}/markets",
        params={
            "active": "true",
            "closed": "false",
            "order": "volume24hr",
            "ascending": "false",
            "limit": limit,
        },
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    markets = [_parse_market(raw) for raw in resp.json()]
    return [m for m in markets if m is not None]


def get_market(market_id: str) -> Market | None:
    resp = requests.get(f"{GAMMA_BASE}/markets/{market_id}", timeout=TIMEOUT)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return _parse_market(resp.json())
