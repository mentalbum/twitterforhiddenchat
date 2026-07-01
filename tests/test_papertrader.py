"""Ağ gerektirmeyen birim testleri: cüzdan muhasebesi, karar mantığı, veri ayrıştırma."""

import tempfile
import unittest
from pathlib import Path

from papertrader.polymarket import Market, _parse_market
from papertrader.portfolio import Portfolio
from papertrader.strategy import Decision, Forecast, decide


def make_market(prices=(0.60, 0.40), closed=False) -> Market:
    return Market(
        id="123", question="Test sorusu?", slug="test",
        outcomes=["Yes", "No"], prices=list(prices),
        volume_24h=1000.0, end_date="2026-12-31", closed=closed,
    )


class PortfolioTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pf = Portfolio(Path(self.tmp.name) / "state.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_starts_with_100(self):
        self.assertEqual(self.pf.cash, 100.0)

    def test_buy_deducts_cash_and_computes_shares(self):
        pos = self.pf.buy("123", "Soru?", "Yes", price=0.50, usd=25.0)
        self.assertAlmostEqual(self.pf.cash, 75.0)
        self.assertAlmostEqual(pos["shares"], 50.0)

    def test_cannot_overspend(self):
        with self.assertRaises(ValueError):
            self.pf.buy("123", "Soru?", "Yes", price=0.50, usd=200.0)

    def test_invalid_price_rejected(self):
        for bad in (0, 1, 1.5, -0.2):
            with self.assertRaises(ValueError):
                self.pf.buy("123", "Soru?", "Yes", price=bad, usd=10.0)

    def test_winning_settlement_pays_one_per_share(self):
        self.pf.buy("123", "Soru?", "Yes", price=0.50, usd=20.0)  # 40 hisse
        records = self.pf.settle("123", "Yes")
        self.assertAlmostEqual(self.pf.cash, 120.0)  # 80 + 40
        self.assertAlmostEqual(records[0]["pnl_usd"], 20.0)
        self.assertEqual(self.pf.positions, [])

    def test_losing_settlement_pays_nothing(self):
        self.pf.buy("123", "Soru?", "Yes", price=0.50, usd=20.0)
        self.pf.settle("123", "No")
        self.assertAlmostEqual(self.pf.cash, 80.0)
        self.assertAlmostEqual(self.pf.total_pnl(), -20.0)

    def test_settle_only_touches_target_market(self):
        self.pf.buy("123", "A?", "Yes", price=0.50, usd=10.0)
        self.pf.buy("456", "B?", "No", price=0.25, usd=10.0)
        self.pf.settle("123", "No")
        self.assertEqual(len(self.pf.positions), 1)
        self.assertEqual(self.pf.positions[0]["market_id"], "456")

    def test_state_persists_across_instances(self):
        self.pf.buy("123", "Soru?", "Yes", price=0.50, usd=10.0)
        reloaded = Portfolio(self.pf.state_file)
        self.assertAlmostEqual(reloaded.cash, 90.0)
        self.assertEqual(len(reloaded.positions), 1)


class DecideTests(unittest.TestCase):
    def forecast(self, p, confidence="high", stale=False):
        return Forecast(probability=p, confidence=confidence,
                        stale_knowledge_risk=stale, reasoning="test")

    def test_positive_edge_buys_yes(self):
        d = decide(make_market(prices=(0.40, 0.60)), self.forecast(0.70))
        self.assertEqual(d.action, "buy_yes")
        self.assertAlmostEqual(d.edge, 0.30)

    def test_negative_edge_buys_no(self):
        d = decide(make_market(prices=(0.80, 0.20)), self.forecast(0.50))
        self.assertEqual(d.action, "buy_no")

    def test_small_edge_skips(self):
        d = decide(make_market(prices=(0.60, 0.40)), self.forecast(0.65))
        self.assertEqual(d.action, "skip")

    def test_low_confidence_skips_even_with_big_edge(self):
        d = decide(make_market(prices=(0.40, 0.60)), self.forecast(0.90, confidence="low"))
        self.assertEqual(d.action, "skip")

    def test_stale_knowledge_skips(self):
        d = decide(make_market(prices=(0.40, 0.60)), self.forecast(0.90, stale=True))
        self.assertEqual(d.action, "skip")


class MarketParsingTests(unittest.TestCase):
    def test_parse_market_roundtrip(self):
        raw = {
            "id": 42, "question": "Q?", "slug": "q",
            "outcomes": '["Yes", "No"]', "outcomePrices": '["0.62", "0.38"]',
            "volume24hr": "1234.5", "endDate": "2026-12-31", "closed": False,
        }
        m = _parse_market(raw)
        self.assertEqual(m.id, "42")
        self.assertAlmostEqual(m.prices[0], 0.62)
        self.assertTrue(m.is_binary)

    def test_malformed_market_returns_none(self):
        self.assertIsNone(_parse_market({"id": 1, "outcomes": "bozuk", "outcomePrices": "[]"}))

    def test_winning_outcome_detection(self):
        m = make_market(prices=(1.0, 0.0), closed=True)
        self.assertEqual(m.winning_outcome(), "Yes")
        self.assertIsNone(make_market(prices=(0.6, 0.4), closed=False).winning_outcome())
        # kapalı ama fiyatlar netleşmemiş
        self.assertIsNone(make_market(prices=(0.6, 0.4), closed=True).winning_outcome())


if __name__ == "__main__":
    unittest.main()
