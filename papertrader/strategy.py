"""Claude tabanlı tahminci: bir piyasa için olasılık tahmini üretir.

ÖNEMLİ UYARI: Modelin canlı haber erişimi yoktur ve bilgisi güncel değildir.
Bu tahminlerin piyasa fiyatını tutarlı şekilde yenebileceğine dair hiçbir kanıt
yoktur — bu modül tam da bunu ÖLÇMEK için vardır. Sadece kâğıt üzerinde işlem yapın.
"""

from __future__ import annotations

from typing import Literal

import anthropic
from pydantic import BaseModel, Field

from .polymarket import Market

MODEL = "claude-opus-4-8"

# Tahmin ile piyasa fiyatı arasındaki fark bu eşiğin altındaysa işlem önerilmez.
# Küçük farklar model gürültüsüdür; spread ve hata payını karşılamaz.
MIN_EDGE = 0.10


class Forecast(BaseModel):
    probability: float = Field(description="İlk sonucun (genelde 'Yes') gerçekleşme olasılığı, 0-1 arası")
    confidence: Literal["low", "medium", "high"] = Field(
        description="Tahmine duyulan güven. Güncel habere bağlı sorularda 'low' olmalı."
    )
    stale_knowledge_risk: bool = Field(
        description="Sorunun cevabı eğitim verisi kesim tarihinden sonraki gelişmelere bağlıysa true"
    )
    reasoning: str = Field(description="Tahminin 2-3 cümlelik gerekçesi")


class Decision(BaseModel):
    action: Literal["buy_yes", "buy_no", "skip"]
    edge: float
    forecast: Forecast


def forecast_market(market: Market, client: anthropic.Anthropic | None = None) -> Forecast:
    client = client or anthropic.Anthropic()
    outcomes = ", ".join(f"{o} @ {p:.2f}" for o, p in zip(market.outcomes, market.prices))
    response = client.messages.parse(
        model=MODEL,
        max_tokens=16000,
        thinking={"type": "adaptive"},
        system=(
            "Sen bir tahmin piyasası analistisin. Sana bir Polymarket sorusu verilecek. "
            "Kendi bilgin ışığında ilk sonucun gerçekleşme olasılığını tahmin et. "
            "Bilgin güncel değil: soru son haberlere bağlıysa bunu stale_knowledge_risk=true "
            "ve confidence='low' ile açıkça belirt. Piyasa fiyatını kopyalama; bağımsız tahmin yap."
        ),
        messages=[{
            "role": "user",
            "content": (
                f"Soru: {market.question}\n"
                f"Sonuçlar ve güncel piyasa fiyatları: {outcomes}\n"
                f"Piyasa kapanış tarihi: {market.end_date or 'bilinmiyor'}"
            ),
        }],
        output_format=Forecast,
    )
    if response.parsed_output is None:
        raise RuntimeError("Model geçerli bir tahmin döndürmedi")
    return response.parsed_output


def decide(market: Market, forecast: Forecast) -> Decision:
    """Tahmin ile fiyat arasındaki farka göre kâğıt-işlem kararı üretir."""
    if not market.is_binary:
        return Decision(action="skip", edge=0.0, forecast=forecast)

    yes_price = market.prices[0]
    edge = forecast.probability - yes_price

    # Güvenilmez tahminlerle işlem açılmaz — bot burada bilerek korkaktır.
    if forecast.stale_knowledge_risk or forecast.confidence == "low":
        return Decision(action="skip", edge=edge, forecast=forecast)
    if abs(edge) < MIN_EDGE:
        return Decision(action="skip", edge=edge, forecast=forecast)

    return Decision(action="buy_yes" if edge > 0 else "buy_no", edge=edge, forecast=forecast)
