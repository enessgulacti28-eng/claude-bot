"""
Bot ayarları. Telegram token/chat_id gibi gizli bilgileri Replit "Secrets" (ortam değişkenleri)
kısmına ekle, bu dosyaya doğrudan yazma.
"""

import os

# --- Telegram ayarları (Replit Secrets üzerinden set edilecek) ---
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

# --- Tarama sıklığı ---
SCAN_INTERVAL_SECONDS = 15          # Her kaç saniyede bir tüm coinler taransın

# --- Stage 1: Fiyat / Hacim eşikleri ---
PRICE_WINDOW_SECONDS = 60           # Kaç saniyelik pencerede fiyat değişimine bakılsın (senin 1dk mumuna denk)
PRICE_CHANGE_THRESHOLD = 1.0        # % - senin kullandığın "1dk'da %1 üstü mum" kriterine denk
VOLUME_INCREASE_THRESHOLD = 15.0    # % - pencere içinde hacim artışı eşiği
MIN_QUOTE_VOLUME_USDT = 500_000     # Bu değerin altındaki düşük likiditeli coinleri eleme (manipülasyon riski)

# --- RVOL (Relatif Hacim) ---
RVOL_LOOKBACK_PERIODS = 60          # Kaç tarama döngüsü geriye bakarak ortalama hacim hesaplansın
RVOL_THRESHOLD = 2.5                # Ortalamanın kaç katı hacim RVOL sinyali sayılsın

# --- Stage 2: Doğrulama eşikleri ---
OI_CHANGE_THRESHOLD = 3.0                  # % - Open Interest artış eşiği
FUNDING_RATE_THRESHOLD = 0.0005            # Funding rate bu değerin üzerindeyse (pozitif/agresif long) sinyal güçlenir
ORDERBOOK_IMBALANCE_THRESHOLD = 1.5        # Bid hacmi / Ask hacmi oranı bu değerin üzerindeyse alım baskısı var demektir

# --- Bildirim ayarları ---
ALERT_COOLDOWN_SECONDS = 900        # Aynı coin için tekrar bildirim göndermeden önce bekleme süresi (15 dk)

# --- Taramadan hariç tutulacak semboller (örn. stablecoin çiftleri) ---
EXCLUDE_SYMBOLS = {
    "USDCUSDT", "FDUSDUSDT", "TUSDUSDT", "BUSDUSDT",
}
