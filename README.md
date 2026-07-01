# Binance Futures Erken Yükseliş Tarayıcı Botu

Binance Futures'ta hacim, kısa vadeli fiyat hareketi, Open Interest, funding rate ve order book
imbalance kriterlerini birleştirerek erken yükseliş sinyalleri üretir ve Telegram'a bildirir.

## Nasıl çalışır?

1. **Stage 1 (hızlı tarama):** Tüm USDT-M Futures coinleri tek API çağrısıyla taranır.
   `PRICE_WINDOW_SECONDS` süresince fiyat ve hacim değişimi izlenir.
2. **Stage 2 (doğrulama):** Stage 1'i geçen coinler için Open Interest değişimi, funding rate ve
   order book bid/ask oranı kontrol edilir. Bu adım sadece adaylara uygulanır, böylece rate limit'e
   takılmadan yüzlerce coin taranabilir.
3. **Stage 3 (bildirim):** En az bir doğrulama kriterini geçen coinler için skorlu Telegram mesajı
   gönderilir. Aynı coin için `ALERT_COOLDOWN_SECONDS` süresi dolmadan tekrar bildirim gönderilmez.

## Replit'te Kurulum

1. Yeni bir Python Repl oluştur, bu dosyaları (`main.py`, `config.py`, `requirements.txt`) yükle.
2. Sol menüden **Secrets (Environment Variables)** sekmesine git ve şunları ekle:
   - `TELEGRAM_BOT_TOKEN` → BotFather'dan aldığın token
   - `TELEGRAM_CHAT_ID` → Bildirim göndereceğin chat/grup ID'si
3. Shell'de kütüphaneleri kur:
   ```
   pip install -r requirements.txt
   ```
4. `Run` butonuna bas veya:
   ```
   python main.py
   ```
5. Botu 7/24 açık tutmak istersen Replit'in "Always On" / "Deployments" özelliğini kullan,
   aksi halde Repl uykuya geçtiğinde bot durur.

## Telegram Bot Token / Chat ID Nasıl Alınır?

1. Telegram'da **@BotFather**'a git, `/newbot` komutuyla yeni bot oluştur, sana token verecek.
2. Botunu bir gruba ekle veya doğrudan kendine mesaj at.
3. Chat ID öğrenmek için: `https://api.telegram.org/bot<TOKEN>/getUpdates` adresine bir mesaj
   gönderdikten sonra tarayıcıdan git, JSON içinde `"chat":{"id": ...}` alanını bul.

## Ayarları özelleştirme (`config.py`)

| Parametre | Açıklama | Senin mevcut kriterin |
|---|---|---|
| `PRICE_CHANGE_THRESHOLD` | 60 saniyelik pencerede minimum % fiyat artışı | Senin "1dk %1 mum" kuralına denk |
| `VOLUME_INCREASE_THRESHOLD` | Aynı pencerede minimum % hacim artışı | Senin "hacim botu 0.11" kuralına denk |
| `RVOL_THRESHOLD` | Ortalamaya göre kaç kat hacim sinyal sayılsın | Düşük cap coinlerde (TLM gibi) erken yakalama için |
| `OI_CHANGE_THRESHOLD` | Open Interest artış eşiği | Gerçek trend mi yoksa geçici hareket mi ayrımı |
| `FUNDING_RATE_THRESHOLD` | Funding rate eşiği | Long tarafın agresifleşmesi |
| `ORDERBOOK_IMBALANCE_THRESHOLD` | Bid hacmi / Ask hacmi oranı | Alım baskısı tespiti |
| `MIN_QUOTE_VOLUME_USDT` | Minimum 24s USDT hacmi | Çok düşük likiditeli/manipülasyona açık coinleri eler |
| `SCAN_INTERVAL_SECONDS` | Tarama döngü sıklığı | Ne kadar sık kontrol edilsin |

Değerleri kendi risk iştahına göre ayarlaman gerekiyor — botu canlıya almadan önce birkaç saat
log çıktısını izleyerek eşiklerin ne sıklıkta tetiklendiğini gözlemlemen önerilir.

## Önemli Notlar

- Bu bot **sadece bilgi/sinyal** amaçlıdır, otomatik işlem (order) açmaz. İşlem otomasyonu
  eklemeden önce sinyallerin doğruluğunu manuel olarak birkaç gün test etmen önerilir.
- Binance Futures REST API'nin rate limitlerine dikkat et (dakikada ~2400 request ağırlığı).
  Bu botun mimarisi (bulk endpoint + sadece adaylara detay sorgusu) bu limitleri aşmamak için
  tasarlandı, ancak `SCAN_INTERVAL_SECONDS` değerini çok düşürürsen limit aşımı riski oluşur.
- Sinyaller yanlış pozitif üretebilir (fake pump, wick avlama, manipülasyon). Bu bir yatırım
  tavsiyesi değildir; pozisyon büyüklüğü ve stop-loss kurallarını kendi risk yönetimine göre belirle.
