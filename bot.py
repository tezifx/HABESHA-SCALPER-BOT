cat << 'EOF' > bot.py
import hashlib
import hmac
import os
import time
import urllib.parse
import urllib.request

BASE_URL = "https://api.binance.com"
API_KEY = os.getenv("BINANCE_API_KEY", "").strip()
API_SECRET = os.getenv("BINANCE_API_SECRET", "").strip()

SYMBOL = "BTCUSDT"
SIDE = "BUY"
ORDER_TYPE = "MARKET"
QUOTE_ORDER_QTY = "10"


def signed_request(method: str, path: str, params: dict | None = None) -> str:
    if not API_KEY or not API_SECRET:
        raise ValueError("BINANCE_API_KEY ወይም BINANCE_API_SECRET አልተዋቀረም።")

    query_params = dict(params or {})
    query_params["timestamp"] = int(time.time() * 1000)

    query_string = urllib.parse.urlencode(query_params)
    signature = hmac.new(
        API_SECRET.encode("utf-8"),
        query_string.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    full_query = f"{query_string}&signature={signature}"
    url = f"{BASE_URL}{path}"

    headers = {
        "X-MBX-APIKEY": API_KEY,
        "Content-Type": "application/x-www-form-urlencoded",
    }

    if method.upper() == "GET":
        req = urllib.request.Request(f"{url}?{full_query}", headers=headers, method="GET")
    else:
        req = urllib.request.Request(
            url, data=full_query.encode("utf-8"), headers=headers, method=method.upper()
        )

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code}: {body}") from e


def place_test_order():
    return signed_request(
        "POST",
        "/api/v3/order/test",
        {
            "symbol": SYMBOL,
            "side": SIDE,
            "type": ORDER_TYPE,
            "quoteOrderQty": QUOTE_ORDER_QTY,
        },
    )


def main():
    print("የBinance LIVE ግንኙነት በመሞከር ላይ...")
    account_info = signed_request("GET", "/api/v3/account")
    print("Account OK:", account_info[:300])

    test_result = place_test_order()
    print("Test Order OK:", test_result)


if __name__ == "__main__":
    main()
EOF
