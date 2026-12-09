import os
import time
import hmac
import hashlib
import urllib.parse
import requests

API_KEY = os.getenv("BINANCE_API_KEY", "")
API_SECRET = os.getenv("BINANCE_API_SECRET", "")
BASE_URL = "https://testnet.binance.vision"

SYMBOL = "BTCUSDT"
INTERVAL = "1m"
CAPITAL_USD = 10.0
MAX_DAILY_LOSS = 2.0
POLL_SEC = 5


def get_klines(symbol=SYMBOL, interval=INTERVAL, limit=50):
    url = f"{BASE_URL}/api/v3/klines"
    params = {"symbol": symbol, "interval": interval, "limit": limit}
    resp = requests.get(url, params=params, timeout=10)
    resp.raise_for_status()
    data = resp.json()
    return [float(c[4]) for c in data]


def calc_ema(values, period):
    if len(values) < period:
        return None
    k = 2 / (period + 1)
    ema = sum(values[:period]) / period
    for price in values[period:]:
        ema = price * k + ema * (1 - k)
    return ema


def signed_request(method, path, params=None):
    if params is None:
        params = {}
    params["timestamp"] = int(time.time() * 1000)
    query = urllib.parse.urlencode(params)
    signature = hmac.new(
        API_SECRET.encode("utf-8"),
        query.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    headers = {"X-MBX-APIKEY": API_KEY}
    url = f"{BASE_URL}{path}?{query}&signature={signature}"
    if method == "GET":
        resp = requests.get(url, headers=headers, timeout=10)
    else:
        resp = requests.post(url, headers=headers, timeout=10)
    resp.raise_for_status()
    return resp.json()


def get_usdt_balance():
    if not API_KEY or not API_SECRET:
        return CAPITAL_USD
    account = signed_request("GET", "/api/v3/account")
    for asset in account.get("balances", []):
        if asset.get("asset") == "USDT":
            return float(asset.get("free", 0.0))
    return 0.0


def place_market_buy(quote_qty):
    if not API_KEY or not API_SECRET:
        return {"status": "SIMULATED_BUY", "quoteOrderQty": round(quote_qty, 2)}
    params = {
        "symbol": SYMBOL,
        "side": "BUY",
        "type": "MARKET",
        "quoteOrderQty": f"{quote_qty:.2f}",
    }
    return signed_request("POST", "/api/v3/order", params)


def run_bot():
    in_position = False
    entry_price = 0.0
    breakeven_active = False
    last_trail_level = 0.0
    daily_loss = 0.0

    while True:
        try:
            closes = get_klines(SYMBOL, INTERVAL, limit=50)
            if len(closes) < 16:
                time.sleep(POLL_SEC)
                continue

            price = closes[-1]
            ema5 = calc_ema(closes, 5)
            ema15 = calc_ema(closes, 15)

            if ema5 is None or ema15 is None:
                time.sleep(POLL_SEC)
                continue

            if not in_position:
                if daily_loss >= MAX_DAILY_LOSS:
                    print(f"[STOP] Daily Loss: ${daily_loss:.2f}/${MAX_DAILY_LOSS:.2f}")
                    time.sleep(POLL_SEC)
                    continue

                if True:
                    usdt_free = get_usdt_balance()
                    trade_usd = min(CAPITAL_USD, usdt_free)
                    if trade_usd >= 5.0:
                        order = place_market_buy(trade_usd)
                        in_position = True
                        entry_price = price
                        breakeven_active = False
                        last_trail_level = entry_price
                        print(f"[BUY] {SYMBOL} @ {price:.2f} | Size: ${trade_usd:.2f} | {order}")
                    else:
                        print(f"[WAIT] {SYMBOL}: {price:.2f} | EMA5: {ema5:.2f} | EMA15: {ema15:.2f} | Daily Loss: ${daily_loss:.2f}/${MAX_DAILY_LOSS:.2f}")
            else:
                pnl_pct = ((price - entry_price) / entry_price) * 100
                if pnl_pct >= 0.4:
                    breakeven_active = True
                if breakeven_active and price <= entry_price:
                    in_position = False
                    print(f"[EXIT-BE] {SYMBOL} @ {price:.2f} | Entry: {entry_price:.2f}")
                elif price > last_trail_level * 1.003:
                    last_trail_level = price
                elif pnl_pct <= -0.5:
                    loss_est = abs((price - entry_price) / entry_price) * CAPITAL_USD
                    daily_loss += loss_est
                    in_position = False
                    print(f"[SL] {SYMBOL} @ {price:.2f} | Daily Loss: ${daily_loss:.2f}/${MAX_DAILY_LOSS:.2f}")

            time.sleep(POLL_SEC)

        except KeyboardInterrupt:
            print("\n[STOPPED] Bot stopped by user.")
            break
        except Exception as e:
            print(f"[ERROR] {e}")
            time.sleep(POLL_SEC)


if __name__ == "__main__":
    run_bot()
