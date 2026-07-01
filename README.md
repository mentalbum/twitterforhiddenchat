# Polymarket Kâğıt-İşlem Botu (Paper Trading)

Bu bot **gerçek para kullanmaz**. Polymarket'in halka açık fiyat verisini çeker,
Claude'a "bu piyasada gerçekleşme olasılığı nedir?" diye sorar ve **sanal** 100$
bakiye ile kâğıt üzerinde işlem açar. Amacı para kazanmak değil, şu soruyu
**ölçmek**tir: *bir yapay zeka modeli tahmin piyasasını gerçekten yenebiliyor mu?*

Birkaç hafta çalıştırın. Sanal bakiye büyümüyorsa (büyük ihtimalle büyümeyecek),
gerçek paranızı bağlamamış olursunuz — deneyin tüm amacı budur.

## Dürüst uyarılar

- Polymarket fiyatları binlerce kişinin parasıyla oluşan toplu tahmindir; onu
  tutarlı şekilde yenmek son derece zordur.
- Claude'un **canlı haber erişimi yoktur** ve bilgisi günceldir değildir. Bot bu
  yüzden habere bağlı sorularda bilerek işlem açmaz (`stale_knowledge_risk`).
- Bu depodaki hiçbir kod gerçek cüzdan, özel anahtar veya emir gönderme API'si
  içermez ve içermemelidir.
- Polymarket'e erişim ve kullanım bulunduğunuz ülkede kısıtlı olabilir
  (Türkiye'de erişim engeli uygulanmıştır). Yerel mevzuatı kendiniz doğrulayın.

## Kurulum

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...   # Claude tahminleri için
```

## Kullanım

```bash
python -m papertrader markets              # en hacimli aktif piyasalar
python -m papertrader analyze <market_id>  # tek piyasa için tahmin (işlem yok)
python -m papertrader auto --slots 4       # bakiyeyi 4'e böl, kenar bulursa aç
python -m papertrader trade <id> Yes 25    # elle kâğıt-işlem
python -m papertrader resolve              # kapanan piyasaları sonuçlandır
python -m papertrader status               # bakiye, pozisyonlar, kâr/zarar
```

Durum `paper_state.json` dosyasında tutulur (git'e girmez). Deneyi sıfırlamak
için dosyayı silin.

## Botun karar mantığı

1. 24 saatlik hacme göre üst piyasalar taranır (yalnızca iki sonuçlu piyasalar).
2. Claude her soru için bağımsız bir olasılık tahmini üretir
   (`claude-opus-4-8`, yapılandırılmış çıktı ile).
3. Tahmin ile piyasa fiyatı arasındaki fark (%10 eşiği) **ve** modelin kendi
   güven beyanı yeterliyse sanal işlem açılır; aksi halde geçilir.
4. Piyasa kapanınca `resolve` kazananı tespit eder, kazanan hisseler 1$ öder.

## Test

```bash
python -m unittest discover -s tests
```
