import hashlib, hmac, os, time, urllib.parse, urllib.request

BASE = "https://api.binance.com"
KEY = os.getenv("BINANCE_API_KEY", "").strip()
SEC = os.getenv("BINANCE_API_SECRET", "").strip()

def req(method, path, params=None):
    p = dict(params or {})
    p["timestamp"] = int(time.time() * 1000)
    qs = urllib.parse.urlencode(p)
    sig = hmac.new(SEC.encode(), qs.encode(), hashlib.sha256).hexdigest()
    url = f"{BASE}{path}?{qs}&signature={sig}" if method == "GET" else f"{BASE}{path}"
    data = None if method == "GET" else f"{qs}&signature={sig}".encode()
    r = urllib.request.Request(url, data=data, headers={"X-MBX-APIKEY": KEY}, method=method)
    with urllib.request.urlopen(r, timeout=15) as resp:
        return resp.read().decode()

print("Account OK:", req("GET", "/api/v3/account")[:200])
print("Test OK:", req("POST", "/api/v3/order/test", {"symbol": "BTCUSDT", "side": "BUY", "type": "MARKET", "quoteOrderQty": "10"}))
