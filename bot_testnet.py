import os
import time
import hmac
import hashlib
import urllib.request
import urllib.parse
import json

API_KEY = os.environ.get("BINANCE_TESTNET_API_KEY", "YOUR_TESTNET_API_KEY")
API_SECRET = os.environ.get("BINANCE_TESTNET_API_SECRET", "YOUR_TESTNET_API_SECRET")

BASE_URL = "https://testnet.binance.vision"
SYMBOL = "BTCUSDT"

BALANCE = 10.0
RISK_PER_TRADE = 0.30
MAX_TRADES = 3
MAX_DAILY_LOSS = 1.0

SL_DIST = 300.0
BE_TRIGGER_DIST = 300.0
TRAIL_STEP = 150.0

EXECUTE_TEST_ORDER = False

def sign_params(params, secret):
    query = urllib.parse.urlencode(params)
    signature = hmac.new(secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{query}&signature={signature}"

def api_request(method, path, params=None, signed=False):
    params = params or {}
    headers = {"X-MBX-APIKEY": API_KEY}
    if signed:
        params["timestamp"] = int(time.time() * 1000)
        query_str = sign_params(params, API_SECRET)
    else:
        query_str = urllib.parse.urlencode(params)

    url = f"{BASE_URL}{path}"
    if query_str:
        url = f"{url}?{query_str}"

    req = urllib.request.Request(url, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))

def get_btc_price():
    data = api_request("GET", "/api/v3/ticker/price", {"symbol": SYMBOL})
    return float(data["price"])

def get_usdt_balance():
    account = api_request("GET", "/api/v3/account", signed=True)
    for asset in account.get("balances", []):
        if asset["asset"] == "USDT":
            return float(asset["free"])
    return 0.0

def place_market_order(side, quote_usdt):
    params = {
        "symbol": SYMBOL,
        "side": side,
        "type": "MARKET",
        "quoteOrderQty": f"{quote_usdt:.2f}"
    }
    if not EXECUTE_TEST_ORDER:
        print(f"[DRY-RUN] {side} order prepared for {quote_usdt:.2f} USDT")
        return None
    return api_request("POST", "/api/v3/order", params, signed=True)

price = get_btc_price()
print(f"Testnet BTC Price: {price}")

if API_KEY != "YOUR_TESTNET_API_KEY":
    free_usdt = get_usdt_balance()
    print(f"Testnet Free USDT: {free_usdt:.2f}")
    place_market_order("BUY", min(BALANCE, free_usdt))
else:
    print("Set BINANCE_TESTNET_API_KEY and BINANCE_TESTNET_API_SECRET first.")
