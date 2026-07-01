"""
Binance Futures Erken Yükseliş Tarayıcı Botu
==============================================
3 aşamalı filtreleme ile potansiyel pump coinlerini tespit eder ve Telegram'a bildirim gönderir.

Stage 1 (ucuz/hızlı): Tüm coinlerde hacim artışı + kısa vadeli fiyat değişimi taraması
Stage 2 (detaylı):     Adaylarda Open Interest, Funding Rate, Order Book imbalance kontrolü
Stage 3:               Skorlu Telegram bildirimi

Kullanım: Replit üzerinde `python main.py` ile çalıştır. Ortam değişkenlerini (Secrets) ayarlamayı unutma.
"""

import time
import logging
import requests
from collections import deque
from datetime import datetime

from config import (
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHAT_ID,
    SCAN_INTERVAL_SECONDS,
    PRICE_WINDOW_SECONDS,
    PRICE_CHANGE_THRESHOLD,
    VOLUME_INCREASE_THRESHOLD,
    OI_CHANGE_THRESHOLD,
    FUNDING_RATE_THRESHOLD,
    ORDERBOOK_IMBALANCE_THRESHOLD,
    RVOL_THRESHOLD,
    RVOL_LOOKBACK_PERIODS,
    MIN_QUOTE_VOLUME_USDT,
    ALERT_COOLDOWN_SECONDS,
    EXCLUDE_SYMBOLS,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("scanner")

BASE_URL = "https://fapi.binance.com"

# --- Bellek içi geçmiş veri yapıları ---
# Her sembol için (timestamp, price) çiftlerini tutan pencere -> kısa vadeli % değişim hesaplamak için
price_history = {}
# Her sembol için (timestamp, quoteVolume) çiftleri -> hacim artışını hesaplamak için
volume_history = {}
# RVOL için uzun vadeli hacim ortalaması
rvol_history = {}
# Son sinyal zamanları -> aynı coin için spam bildirim atmamak için
last_alert_time = {}


def send_telegram_message(text: str):
    """Telegram'a mesaj gönderir."""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        log.warning("Telegram token/chat_id ayarlanmamış, mesaj gönderilemedi.")
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    try:
        r = requests.post(url, data=payload, timeout=10)
        if r.status_code != 200:
            log.error(f"Telegram gönderim hatası: {r.status_code} {r.text}")
    except Exception as e:
        log.error(f"Telegram gönderim istisnası: {e}")


def get_all_tickers():
    """Tüm futures sembollerinin 24 saatlik ticker verisini tek çağrıda çeker."""
    url = f"{BASE_URL}/fapi/v1/ticker/24hr"
    r = requests.get(url, timeout=10)
    r.raise_for_status()
    return r.json()


def get_open_interest(symbol: str):
    url = f"{BASE_URL}/fapi/v1/openInterest"
    r = requests.get(url, params={"symbol": symbol}, timeout=10)
    r.raise_for_status()
    return float(r.json()["openInterest"])


def get_funding_rate(symbol: str):
    url = f"{BASE_URL}/fapi/v1/premiumIndex"
    r = requests.get(url, params={"symbol": symbol}, timeout=10)
    r.raise_for_status()
    data = r.json()
    return float(data["lastFundingRate"])


def get_orderbook_imbalance(symbol: str, limit: int = 20):
    """Bid hacmi / Ask hacmi oranını hesaplar. >1 ise alım baskısı, <1 ise satım baskısı."""
    url = f"{BASE_URL}/fapi/v1/depth"
    r = requests.get(url, params={"symbol": symbol, "limit": limit}, timeout=10)
    r.raise_for_status()
    data = r.json()
    bid_volume = sum(float(qty) for _, qty in data["bids"])
    ask_volume = sum(float(qty) for _, qty in data["asks"])
    if ask_volume == 0:
        return None
    return bid_volume / ask_volume


def update_history(store: dict, symbol: str, timestamp: float, value: float, max_age: float):
    """Geçmiş verideki eski kayıtları temizler ve yeni kaydı ekler."""
    if symbol not in store:
        store[symbol] = deque()
    dq = store[symbol]
    dq.append((timestamp, value))
    while dq and (timestamp - dq[0][0]) > max_age:
        dq.popleft()


def pct_change_over_window(dq: deque):
    """Pencere içindeki ilk ve son değer arasındaki yüzde değişimi döndürür."""
    if len(dq) < 2:
        return 0.0
    first_val = dq[0][1]
    last_val = dq[-1][1]
    if first_val == 0:
        return 0.0
    return ((last_val - first_val) / first_val) * 100


def stage1_scan(tickers):
    """Hızlı ön eleme: kısa vadeli fiyat değişimi + hacim artışı."""
    now = time.time()
    candidates = []

    for t in tickers:
        symbol = t["symbol"]

        if not symbol.endswith("USDT"):
            continue
        if symbol in EXCLUDE_SYMBOLS:
            continue

        try:
            last_price = float(t["lastPrice"])
            quote_volume = float(t["quoteVolume"])
        except (KeyError, ValueError):
            continue

        if quote_volume < MIN_QUOTE_VOLUME_USDT:
            continue

        # Geçmiş verileri güncelle
        update_history(price_history, symbol, now, last_price, PRICE_WINDOW_SECONDS)
        update_history(volume_history, symbol, now, quote_volume, PRICE_WINDOW_SECONDS)
        update_history(rvol_history, symbol, now, quote_volume, RVOL_LOOKBACK_PERIODS * SCAN_INTERVAL_SECONDS)

        price_change_pct = pct_change_over_window(price_history[symbol])
        volume_change_pct = pct_change_over_window(volume_history[symbol])

        # RVOL: mevcut hacim / geçmiş ortalama hacim
        rvol_dq = rvol_history[symbol]
        if len(rvol_dq) >= 3:
            avg_vol = sum(v for _, v in rvol_dq) / len(rvol_dq)
            rvol = (quote_volume / avg_vol) if avg_vol > 0 else 0
        else:
            rvol = 0

        meets_price = price_change_pct >= PRICE_CHANGE_THRESHOLD
        meets_volume = volume_change_pct >= VOLUME_INCREASE_THRESHOLD
        meets_rvol = rvol >= RVOL_THRESHOLD

        # En az fiyat + (hacim VEYA rvol) şartını arıyoruz
        if meets_price and (meets_volume or meets_rvol):
            candidates.append({
                "symbol": symbol,
                "price": last_price,
                "price_change_pct": price_change_pct,
                "volume_change_pct": volume_change_pct,
                "rvol": rvol,
                "quote_volume": quote_volume,
            })

    return candidates


def stage2_verify(candidate: dict):
    """Adayı OI, funding rate ve order book verisiyle doğrular. Bir skor ve detay döndürür."""
    symbol = candidate["symbol"]
    score = 0
    details = []

    # --- Open Interest değişimi ---
    try:
        oi_now = get_open_interest(symbol)
        oi_key = f"oi_{symbol}"
        update_history(rvol_history, oi_key, time.time(), oi_now, PRICE_WINDOW_SECONDS)
        oi_change_pct = pct_change_over_window(rvol_history[oi_key])
        if oi_change_pct >= OI_CHANGE_THRESHOLD:
            score += 1
            details.append(f"OI değişimi: +{oi_change_pct:.2f}%")
    except Exception as e:
        log.debug(f"{symbol} OI alınamadı: {e}")

    # --- Funding rate ---
    try:
        funding = get_funding_rate(symbol)
        if funding >= FUNDING_RATE_THRESHOLD:
            score += 1
            details.append(f"Funding rate: {funding * 100:.4f}%")
    except Exception as e:
        log.debug(f"{symbol} funding alınamadı: {e}")

    # --- Order book imbalance ---
    try:
        imbalance = get_orderbook_imbalance(symbol)
        if imbalance is not None and imbalance >= ORDERBOOK_IMBALANCE_THRESHOLD:
            score += 1
            details.append(f"Bid/Ask oranı: {imbalance:.2f}")
    except Exception as e:
        log.debug(f"{symbol} orderbook alınamadı: {e}")

    return score, details


def format_alert(candidate: dict, score: int, details: list):
    symbol = candidate["symbol"]
    binance_link = f"https://www.binance.com/en/futures/{symbol}"
    lines = [
        f"🚀 <b>SİNYAL: {symbol}</b>",
        f"Fiyat: {candidate['price']:.6f}",
        f"Kısa vadeli fiyat değişimi: +{candidate['price_change_pct']:.2f}%",
        f"Hacim değişimi: +{candidate['volume_change_pct']:.2f}%",
        f"RVOL: {candidate['rvol']:.2f}x",
        f"Doğrulama skoru: {score}/3",
    ]
    if details:
        lines.append("Detaylar:")
        lines.extend(f"• {d}" for d in details)
    lines.append(f"<a href='{binance_link}'>Binance Futures'ta Aç</a>")
    lines.append(f"Zaman: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC")
    return "\n".join(lines)


def should_alert(symbol: str) -> bool:
    """Cooldown süresini kontrol eder, spam bildirim önler."""
    now = time.time()
    last = last_alert_time.get(symbol, 0)
    if now - last >= ALERT_COOLDOWN_SECONDS:
        last_alert_time[symbol] = now
        return True
    return False


def run_scan_cycle():
    try:
        tickers = get_all_tickers()
    except Exception as e:
        log.error(f"Ticker verisi alınamadı: {e}")
        return

    candidates = stage1_scan(tickers)
    log.info(f"Stage 1 tarama tamamlandı. {len(candidates)} aday bulundu.")

    for candidate in candidates:
        symbol = candidate["symbol"]
        if not should_alert(symbol):
            continue

        score, details = stage2_verify(candidate)
        log.info(f"{symbol} -> skor {score}/3, detay: {details}")

        # En az 1 doğrulama kriteri geçilmişse bildirim gönder
        if score >= 1:
            message = format_alert(candidate, score, details)
            send_telegram_message(message)
            log.info(f"Telegram bildirimi gönderildi: {symbol}")


def main():
    log.info("Binance Futures tarayıcı botu başlatıldı.")
    send_telegram_message("✅ Tarayıcı bot başlatıldı, coinler taranıyor...")

    while True:
        start = time.time()
        try:
            run_scan_cycle()
        except Exception as e:
            log.exception(f"Tarama döngüsünde hata: {e}")

        elapsed = time.time() - start
        sleep_time = max(0.0, SCAN_INTERVAL_SECONDS - elapsed)
        time.sleep(sleep_time)


if __name__ == "__main__":
    main()
