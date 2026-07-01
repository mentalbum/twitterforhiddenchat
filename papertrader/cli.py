"""Komut satırı arayüzü.

  python -m papertrader markets            # en hacimli aktif piyasaları listele
  python -m papertrader analyze <id>       # bir piyasa için Claude tahmini al (işlem yapmaz)
  python -m papertrader auto               # üst piyasaları tara, pozitif kenar varsa kâğıt-işlem aç
  python -m papertrader trade <id> <sonuç> <usd>   # elle kâğıt-işlem
  python -m papertrader resolve            # kapanan piyasaları sonuçlandır
  python -m papertrader status             # bakiye ve pozisyonlar
"""

from __future__ import annotations

import argparse
import sys

from . import polymarket, strategy
from .portfolio import Portfolio


def cmd_markets(args) -> None:
    for m in polymarket.list_markets(limit=args.limit):
        prices = ", ".join(f"{o}={p:.2f}" for o, p in zip(m.outcomes, m.prices))
        print(f"[{m.id}] {m.question}\n    {prices} | 24s hacim: {m.volume_24h:,.0f}$\n")


def cmd_analyze(args) -> None:
    market = polymarket.get_market(args.market_id)
    if market is None:
        sys.exit(f"Piyasa bulunamadı: {args.market_id}")
    forecast = strategy.forecast_market(market)
    decision = strategy.decide(market, forecast)
    print(f"Soru: {market.question}")
    print(f"Piyasa fiyatı ({market.outcomes[0]}): {market.prices[0]:.2f}")
    print(f"Model tahmini: {forecast.probability:.2f} (güven: {forecast.confidence}, "
          f"güncellik riski: {'evet' if forecast.stale_knowledge_risk else 'hayır'})")
    print(f"Gerekçe: {forecast.reasoning}")
    print(f"Karar: {decision.action} (kenar: {decision.edge:+.2f})")


def cmd_trade(args) -> None:
    market = polymarket.get_market(args.market_id)
    if market is None:
        sys.exit(f"Piyasa bulunamadı: {args.market_id}")
    if args.outcome not in market.outcomes:
        sys.exit(f"Geçersiz sonuç: {args.outcome}. Seçenekler: {market.outcomes}")
    pf = Portfolio()
    pos = pf.buy(market.id, market.question, args.outcome,
                 market.price_of(args.outcome), args.usd, reasoning="manuel")
    print(f"Kâğıt-işlem açıldı: {pos['shares']:.2f} hisse {args.outcome} @ {pos['entry_price']:.2f}")
    print(f"Kalan sanal bakiye: {pf.cash:.2f}$")


def cmd_auto(args) -> None:
    pf = Portfolio()
    if pf.cash < 1:
        sys.exit("Sanal bakiye tükendi. Deney bitti — sonuçlara 'status' ile bakın.")
    stake = round(pf.cash / args.slots, 2)
    opened = 0
    skip_ids = pf.open_market_ids()
    print(f"Bakiye {pf.cash:.2f}$, slot başına {stake:.2f}$, en fazla {args.slots} yeni pozisyon.\n")

    for market in polymarket.list_markets(limit=args.scan):
        if opened >= args.slots or pf.cash < stake:
            break
        if market.id in skip_ids or not market.is_binary:
            continue
        try:
            forecast = strategy.forecast_market(market)
        except Exception as exc:  # tek piyasa hatası taramayı durdurmasın
            print(f"[{market.id}] tahmin alınamadı: {exc}")
            continue
        decision = strategy.decide(market, forecast)
        print(f"[{market.id}] {market.question[:70]}")
        print(f"    fiyat {market.prices[0]:.2f} | tahmin {forecast.probability:.2f} "
              f"| kenar {decision.edge:+.2f} | {decision.action}")
        if decision.action == "skip":
            continue
        outcome = market.outcomes[0] if decision.action == "buy_yes" else market.outcomes[1]
        pos = pf.buy(market.id, market.question, outcome,
                     market.price_of(outcome), stake, reasoning=forecast.reasoning)
        opened += 1
        print(f"    → AÇILDI: {pos['shares']:.2f} hisse {outcome} @ {pos['entry_price']:.2f}")

    print(f"\n{opened} pozisyon açıldı. Kalan sanal bakiye: {pf.cash:.2f}$")


def cmd_resolve(args) -> None:
    pf = Portfolio()
    if not pf.positions:
        print("Sonuçlandırılacak pozisyon yok.")
        return
    for market_id in sorted(pf.open_market_ids()):
        market = polymarket.get_market(market_id)
        if market is None or not market.closed:
            continue
        winner = market.winning_outcome()
        if winner is None:
            print(f"[{market_id}] kapandı ama kazanan henüz net değil, bekleniyor.")
            continue
        for record in pf.settle(market_id, winner):
            print(f"[{market_id}] {record['question'][:60]}")
            print(f"    kazanan: {winner} | pozisyon: {record['outcome']} "
                  f"| kâr/zarar: {record['pnl_usd']:+.2f}$")
    print(f"\nSanal bakiye: {pf.cash:.2f}$ | gerçekleşmiş k/z: {pf.total_pnl():+.2f}$")


def cmd_status(args) -> None:
    pf = Portfolio()
    prices: dict[str, dict[str, float]] = {}
    for market_id in pf.open_market_ids():
        market = polymarket.get_market(market_id)
        if market:
            prices[market_id] = dict(zip(market.outcomes, market.prices))
    print(pf.summary(prices or None))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="papertrader",
                                     description="Polymarket kâğıt-işlem botu (gerçek para YOK)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("markets", help="aktif piyasaları listele")
    p.add_argument("--limit", type=int, default=15)
    p.set_defaults(func=cmd_markets)

    p = sub.add_parser("analyze", help="tek piyasa için tahmin al (işlem yapmaz)")
    p.add_argument("market_id")
    p.set_defaults(func=cmd_analyze)

    p = sub.add_parser("trade", help="elle kâğıt-işlem aç")
    p.add_argument("market_id")
    p.add_argument("outcome")
    p.add_argument("usd", type=float)
    p.set_defaults(func=cmd_trade)

    p = sub.add_parser("auto", help="tara ve kenar varsa kâğıt-işlem aç")
    p.add_argument("--slots", type=int, default=4, help="bakiyenin bölüneceği parça sayısı (3-5 önerilir)")
    p.add_argument("--scan", type=int, default=20, help="taranacak piyasa sayısı")
    p.set_defaults(func=cmd_auto)

    p = sub.add_parser("resolve", help="kapanan piyasaları sonuçlandır")
    p.set_defaults(func=cmd_resolve)

    p = sub.add_parser("status", help="bakiye ve pozisyonları göster")
    p.set_defaults(func=cmd_status)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
