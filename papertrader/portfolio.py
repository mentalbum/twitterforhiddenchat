"""Sanal cüzdan: bakiye, açık pozisyonlar ve işlem geçmişi bir JSON dosyasında tutulur.

Gerçek para veya cüzdan anahtarı ile hiçbir teması yoktur.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

STARTING_CASH = 100.0
DEFAULT_STATE_FILE = Path("paper_state.json")


class Portfolio:
    def __init__(self, state_file: Path = DEFAULT_STATE_FILE):
        self.state_file = state_file
        if state_file.exists():
            self.state = json.loads(state_file.read_text())
        else:
            self.state = {"cash": STARTING_CASH, "positions": [], "history": []}

    # -- persistence ---------------------------------------------------------

    def save(self) -> None:
        self.state_file.write_text(json.dumps(self.state, indent=2, ensure_ascii=False))

    # -- accessors -----------------------------------------------------------

    @property
    def cash(self) -> float:
        return self.state["cash"]

    @property
    def positions(self) -> list[dict]:
        return self.state["positions"]

    def open_market_ids(self) -> set[str]:
        return {p["market_id"] for p in self.positions}

    # -- trading -------------------------------------------------------------

    def buy(self, market_id: str, question: str, outcome: str, price: float, usd: float,
            reasoning: str = "") -> dict:
        if not 0 < price < 1:
            raise ValueError(f"Geçersiz fiyat: {price} (0 ile 1 arasında olmalı)")
        if usd <= 0:
            raise ValueError("Tutar pozitif olmalı")
        if usd > self.cash + 1e-9:
            raise ValueError(f"Yetersiz sanal bakiye: {self.cash:.2f}$ var, {usd:.2f}$ istendi")

        shares = usd / price
        position = {
            "market_id": market_id,
            "question": question,
            "outcome": outcome,
            "entry_price": price,
            "shares": round(shares, 6),
            "cost_usd": round(usd, 2),
            "opened_at": datetime.now(timezone.utc).isoformat(),
            "reasoning": reasoning,
        }
        self.state["cash"] = round(self.cash - usd, 6)
        self.positions.append(position)
        self.state["history"].append({"type": "buy", **position})
        self.save()
        return position

    def settle(self, market_id: str, winning_outcome: str) -> list[dict]:
        """Kapanan piyasadaki pozisyonları sonuçlandırır; kazananlar hisse başına 1$ öder."""
        settled = []
        remaining = []
        for pos in self.positions:
            if pos["market_id"] != market_id:
                remaining.append(pos)
                continue
            won = pos["outcome"] == winning_outcome
            payout = pos["shares"] if won else 0.0
            self.state["cash"] = round(self.cash + payout, 6)
            record = {
                "type": "settle",
                "market_id": market_id,
                "question": pos["question"],
                "outcome": pos["outcome"],
                "winning_outcome": winning_outcome,
                "cost_usd": pos["cost_usd"],
                "payout_usd": round(payout, 2),
                "pnl_usd": round(payout - pos["cost_usd"], 2),
                "settled_at": datetime.now(timezone.utc).isoformat(),
            }
            self.state["history"].append(record)
            settled.append(record)
        self.state["positions"] = remaining
        self.save()
        return settled

    # -- reporting -----------------------------------------------------------

    def total_pnl(self) -> float:
        return round(sum(h["pnl_usd"] for h in self.state["history"] if h["type"] == "settle"), 2)

    def summary(self, current_prices: dict[str, dict[str, float]] | None = None) -> str:
        """current_prices: {market_id: {outcome: price}} — verilirse pozisyonlar piyasaya göre değerlenir."""
        lines = [f"Sanal bakiye: {self.cash:.2f}$  (başlangıç: {STARTING_CASH:.2f}$)"]
        mark_total = 0.0
        for pos in self.positions:
            mark = ""
            if current_prices and pos["market_id"] in current_prices:
                px = current_prices[pos["market_id"]].get(pos["outcome"])
                if px is not None:
                    value = pos["shares"] * px
                    mark_total += value
                    mark = f" | güncel değer: {value:.2f}$"
            lines.append(
                f"  [{pos['market_id']}] {pos['question'][:60]} → {pos['outcome']} "
                f"@ {pos['entry_price']:.2f} ({pos['cost_usd']:.2f}$){mark}"
            )
        if not self.positions:
            lines.append("  Açık pozisyon yok.")
        if current_prices:
            lines.append(f"Toplam (nakit + pozisyonlar): {self.cash + mark_total:.2f}$")
        lines.append(f"Gerçekleşmiş kâr/zarar: {self.total_pnl():+.2f}$")
        return "\n".join(lines)
