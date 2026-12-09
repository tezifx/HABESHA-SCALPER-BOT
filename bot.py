import time
import hmac
import hashlib
import urllib.request
import urllib.parse
import urllib.error
import json

API_KEY = "wJkZ3MulexFPgBKL5BFuSZqFxGVG7BgkJgHGVoEzr4TNqjAUMZQFTwC431fMXTrM".strip()
API_SECRET = "tqeVQmKehvE02Q8ettfBqiu88V092uMzVnQoZQUREa3ZuILcfr1CE7Pj1ltRfcXl".strip()
BASE_URL = "https://testnet.binance.vision"

SYMBOL = "BTCUSDT"
CAPITAL_USD = 10.0
BREAKEVEN_TRIGGER = 300.0
TRAILING_STEP = 150.0
MAX_LOSS_PER_TRADE = 0.30
MAX_DAILY_LOSS = 2.00
POLL_SECONDS = 5

def public_get(path, params=None):
    qs = "?" + urllib.parse.urlencode(params) if params else ""
    url = f"{BASE_URL}{path}{qs}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))

def get_server_time_ms():
    return int(public_get("/api/v3/time")["serverTime"])

def signed_request(method, path, params=None):
    p = dict(params) if params else {}
    p["timestamp"] = get_server_time_ms()
    p["recvWindow"] = 10000
    query = urllib.parse.urlencode(p)
    sig = hmac.new(API_SECRET.encode("utf-8"), query.encode("utf-8"), hashlib.sha256).hexdigest()
    url = f"{BASE_URL}{path}?{query}&signature={sig}"
    req = urllib.request.Request(url, method=method, headers={
        "X-MBX-APIKEY": API_KEY,
        "User-Agent": "Mozilla/5.0"
    })
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"HTTP {e.code} on {path}: {detail}")

def get_price(symbol=SYMBOL):
    return float(public_get("/api/v3/ticker/price", {"symbol": symbol})["price"])

def get_usdt_balance():
    data = signed_request("GET", "/api/v3/account")
    for b in data.get("balances", []):
        if b["asset"] == "USDT":
            return float(b["free"])
    return 0.0

def get_recent_closes(symbol=SYMBOL, interval="1m", limit=25):
    klines = public_get("/api/v3/klines", {"symbol": symbol, "interval": interval, "limit": limit})
    return [float(k[4]) for k in klines]

def calc_ema(values, period):
    if len(values) < period:
        return sum(values) / len(values)
    k = 2 / (period + 1)
    ema = sum(values[:period]) / period
    for v in values[period:]:
        ema = v * k + ema * (1 - k)
    return ema

def calc_qty(price, available_usdt):
    effective_cap = min(CAPITAL_USD, available_usdt) if available_usdt > 0 else CAPITAL_USD
    risk_qty = MAX_LOSS_PER_TRADE / 100.0
    cap_qty = (effective_cap * 0.95) / max(price, 1.0)
    return max(round(min(risk_qty, cap_qty), 5), 0.00001)

def send_order(side, qty):
    return signed_request("POST", "/api/v3/order", {
        "symbol": SYMBOL,
        "side": side,
        "type": "MARKET",
        "quantity": f"{qty:.5f}"
    })

def run_bot():
    print("=== BTC/USDT Scalper Bot ($10 Capital | Max Daily Loss $2.00) Started ===")
    try:
        start_price = get_price()
        usdt_bal = get_usdt_balance()
        print(f"BTC Price: {start_price}")
        print(f"USDT Free: {usdt_bal}")
    except Exception as e:
        print("Initial connection error:", e)
        return

    daily_loss = 0.0
    in_position = False
    entry_price = 0.0
    qty = 0.0
    stop_loss = 0.0
    breakeven_active = False
    last_trail_level = 0

    while True:
        try:
            if daily_loss >= MAX_DAILY_LOSS:
                print(f"Max daily loss (${MAX_DAILY_LOSS:.2f}) reached. Bot stopped.")
                break

            price = get_price()
            closes = get_recent_closes()
            fast_ema = calc_ema(closes, 5)
            slow_ema = calc_ema(closes, 15)

            if not in_position:
                if len(closes) >= 2 and fast_ema > slow_ema and closes[-1] > closes[-2]:
                    bal = get_usdt_balance()
                    qty = calc_qty(price, bal)
                    order = send_order("BUY", qty)
                    entry_price = price
                    stop_loss = entry_price - (MAX_LOSS_PER_TRADE / max(qty, 1e-8))
                    breakeven_active = False
                    last_trail_level = 0
                    in_position = True
                    print(f"[BUY] Entered @ {entry_price:.2f} | Qty: {qty} | SL: {stop_loss:.2f} | OrderID: {order.get('orderId')}")
                else:
                    print(f"[WAIT] BTC: {price:.2f} | EMA5: {fast_ema:.2f} | EMA15: {slow_ema:.2f} | Daily Loss: ${daily_loss:.2f}/${MAX_DAILY_LOSS:.2f}")
            else:
                gain = price - entry_price
                if not breakeven_active and gain >= BREAKEVEN_TRIGGER:
                    stop_loss = entry_price
                    breakeven_active = True
                    print(f"[BREAKEVEN] Gain +${gain:.2f} reached. SL moved to Entry ({stop_loss:.2f}).")

                if breakeven_active and gain >= BREAKEVEN_TRIGGER + TRAILING_STEP:
                    trail_steps = int((gain - BREAKEVEN_TRIGGER) // TRAILING_STEP)
                    if trail_steps > last_trail_level:
                        last_trail_level = trail_steps
                        new_sl = entry_price + (trail_steps * TRAILING_STEP)
                        if new_sl > stop_loss:
                            stop_loss = new_sl
                            print(f"[TRAILING SL] Gain +${gain:.2f}. SL moved up to {stop_loss:.2f}.")

                if price <= stop_loss:
                    sell_order = send_order("SELL", qty)
                    trade_pnl_usd = (price - entry_price) * qty
                    if trade_pnl_usd < 0:
                        loss_amt = min(abs(trade_pnl_usd), MAX_LOSS_PER_TRADE)
                        daily_loss = min(daily_loss + loss_amt, MAX_DAILY_LOSS)
                    print(f"[EXIT] Closed @ {price:.2f} | PnL: ${trade_pnl_usd:+.4f} | Daily Loss: ${daily_loss:.2f}/${MAX_DAILY_LOSS:.2f} | OrderID: {sell_order.get('orderId')}")
                    in_position = False

            time.sleep(POLL_SECONDS)

        except KeyboardInterrupt:
            print("Stopped by user.")
            break
        except Exception as e:
            print("Error occurred (retrying):", e)
            time.sleep(POLL_SECONDS)

if __name__ == "__main__":
    run_bot()
