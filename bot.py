cat << 'EOF' > bot.py
import time
import hmac
import hashlib
import urllib.request
import urllib.parse
import urllib.error
import json

API_KEY = "wJkZ3MulexFPgBKL5BFuSZqFxGVG7BgkJgHGVoEzr4TNqjAUMZQFTwC431fMXTrM"
API_SECRET = "tqeVQmKehvE02Q8ettfBqiu88V092uMzVnQoZQUREa3ZuILcfr1CE7Pj1ltRfcXl"
BASE_URL = "https://testnet.binance.vision"

SYMBOL = "BTCUSDT"
INTERVAL = "1m"
CAPITAL_USD = 10.0
BREAKEVEN_TRIGGER = 300.0
TRAILING_STEP = 150.0
MAX_LOSS_PER_TRADE = 0.30
MAX_DAILY_LOSS = 2.00
POLL_SECONDS = 5


def public_get(path, params=None):
    url = BASE_URL + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def signed_request(method, path, params=None):
    if params is None:
        params = {}
    params["timestamp"] = int(time.time() * 1000)
    query_string = urllib.parse.urlencode(params)
    signature = hmac.new(
        API_SECRET.encode("utf-8"),
        query_string.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()
    full_query = query_string + "&signature=" + signature

    url = BASE_URL + path
    data = None
    if method == "GET":
        url += "?" + full_query
    else:
        data = full_query.encode("utf-8")

    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("X-MBX-APIKEY", API_KEY)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_usdt_free():
    acc = signed_request("GET", "/api/v3/account")
    for bal in acc.get("balances", []):
        if bal.get("asset") == "USDT":
            return float(bal.get("free", 0.0))
    return 0.0


def get_klines(symbol=SYMBOL, interval=INTERVAL, limit=30):
    data = public_get("/api/v3/klines", {"symbol": symbol, "interval": interval, "limit": limit})
    closes = [float(k[4]) for k in data]
    return closes


def calc_ema(values, period):
    if len(values) < period:
        return None
    k = 2.0 / (period + 1)
    ema = sum(values[:period]) / period
    for val in values[period:]:
        ema = (val * k) + (ema * (1 - k))
    return ema


def format_qty(qty, step_size=0.0001):
    precision = max(0, round(-1 * (len(str(step_size).split(".")[1]) if "." in str(step_size) else 0)))
    if precision == 0:
        return f"{int(qty)}"
    return f"{qty:.{precision}f}"


def send_order(side, qty):
    qty_str = format_qty(qty, 0.0001)
    params = {
        "symbol": SYMBOL,
        "side": side,
        "type": "MARKET",
        "quantity": qty_str
    }
    return signed_request("POST", "/api/v3/order", params)


def run_bot():
    print(f"=== BTC/USDT Scalper Bot (${CAPITAL_USD:.0f} Capital | Max Daily Loss ${MAX_DAILY_LOSS:.2f}) Started ===")

    in_position = False
    entry_price = 0.0
    qty = 0.0
    stop_loss = 0.0
    breakeven_active = False
    last_trail_level = 0
    daily_loss = 0.0

    while True:
        try:
            closes = get_klines(SYMBOL, INTERVAL, 30)
            if len(closes) < 16:
                time.sleep(POLL_SECONDS)
                continue

            price = closes[-1]
            ema5 = calc_ema(closes, 5)
            ema15 = calc_ema(closes, 15)

            if ema5 is None or ema15 is None:
                time.sleep(POLL_SECONDS)
                continue

            if not in_position:
                if daily_loss >= MAX_DAILY_LOSS:
                    print(f"[STOP] Max daily loss reached (${daily_loss:.2f}/${MAX_DAILY_LOSS:.2f}).")
                    time.sleep(POLL_SECONDS)
                    continue

                usdt_free = get_usdt_free()
                print(f"[WAIT] BTC: {price:.2f} | EMA5: {ema5:.2f} | EMA15: {ema15:.2f} | Daily Loss: ${daily_loss:.2f}/${MAX_DAILY_LOSS:.2f}")

                if True:
                    trade_usd = min(CAPITAL_USD, usdt_free)
                    raw_qty = trade_usd / price
                    qty_str = format_qty(raw_qty, 0.0001)
                    order_qty = float(qty_str)

                    if order_qty > 0:
                        order_res = send_order("BUY", order_qty)
                        in_position = True
                        entry_price = price
                        qty = order_qty
                        stop_loss = entry_price - 1500.0
                        breakeven_active = False
                        last_trail_level = 0
                        order_id = order_res.get("orderId", "N/A")
                        print(f"[BUY] Entered @ {entry_price:.2f} | Qty: {qty_str} | SL: {stop_loss:.2f} | OrderID: {order_id}")

            else:
                gain = (price - entry_price) * qty

                if not breakeven_active and gain >= BREAKEVEN_TRIGGER:
                    stop_loss = entry_price
                    breakeven_active = True
                    print(f"[BREAKEVEN] Gain +${gain:.2f} reached. SL moved to {stop_loss:.2f}")

                if breakeven_active and gain >= BREAKEVEN_TRIGGER:
                    trail_steps = int((gain - BREAKEVEN_TRIGGER) // TRAILING_STEP)
                    if trail_steps > last_trail_level:
                        last_trail_level = trail_steps
                        new_sl = entry_price + (trail_steps * TRAILING_STEP)
                        if new_sl > stop_loss:
                            stop_loss = new_sl
                            print(f"[TRAILING SL] Gain +${gain:.2f} | New SL: {stop_loss:.2f}")

                unrealized_pnl = (price - entry_price) * qty
                print(f"[HOLD] BTC: {price:.2f} | PnL: ${unrealized_pnl:+.4f} | SL: {stop_loss:.2f} | Daily Loss: ${daily_loss:.2f}/${MAX_DAILY_LOSS:.2f}")

                if price <= stop_loss:
                    send_order("SELL", qty)
                    trade_pnl_usd = (price - entry_price) * qty
                    if trade_pnl_usd < 0:
                        loss_amt = min(abs(trade_pnl_usd), MAX_LOSS_PER_TRADE)
                        daily_loss = min(daily_loss + loss_amt, MAX_DAILY_LOSS)
                    print(f"[EXIT] Closed @ {price:.2f} | PnL: ${trade_pnl_usd:+.4f}")
                    in_position = False
                    entry_price = 0.0
                    qty = 0.0
                    stop_loss = 0.0
                    breakeven_active = False
                    last_trail_level = 0

            time.sleep(POLL_SECONDS)

        except KeyboardInterrupt:
            print("Stopped by user.")
            break
        except Exception as e:
            print("Error occurred (retrying):", e)
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    run_bot()
EOF
python bot.py
