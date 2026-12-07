import os
import time
import asyncio
from datetime import datetime, timezone
from dotenv import load_dotenv
from supabase import create_client, Client
from metaapi_cloud_sdk import MetaApi

load_dotenv()

SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
METAAPI_TOKEN = os.environ["METAAPI_TOKEN"]
DEMO_ACCOUNT_ID = os.environ["METAAPI_DEMO_ACCOUNT_ID"]

sb: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
api = MetaApi(METAAPI_TOKEN)


def get_today_loss(user_id: str, account_mode: str) -> float:
    start_of_day = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    _ = (
        sb.table("trade_signals")
        .select("lot_size, sl_pips, status")
        .eq("user_id", user_id)
        .eq("account_mode", account_mode)
        .eq("status", "executed")
        .gte("created_at", start_of_day)
        .execute()
    )
    return 0.0


async def execute_mt5_order(signal: dict):
    account = await api.metatrader_account_api.get_account(DEMO_ACCOUNT_ID)
    if account.state != "DEPLOYED":
        await account.deploy()
    await account.wait_connected()

    connection = account.get_rpc_connection()
    await connection.connect()
    await connection.wait_synchronized()

    symbol = signal["symbol"]
    side = signal["side"].upper()
    volume = float(signal["lot_size"])
    sl_pips = float(signal["sl_pips"])
    tp_pips = float(signal["tp_pips"])

    price_info = await connection.get_symbol_price(symbol)
    pip_size = 0.10 if "XAU" in symbol.upper() else 0.0001

    if side == "BUY":
        entry = price_info["ask"]
        sl = round(entry - (sl_pips * pip_size), 2)
        tp = round(entry + (tp_pips * pip_size), 2)
        result = await connection.create_market_buy_order(symbol, volume, sl, tp)
    else:
        entry = price_info["bid"]
        sl = round(entry + (sl_pips * pip_size), 2)
        tp = round(entry - (tp_pips * pip_size), 2)
        result = await connection.create_market_sell_order(symbol, volume, sl, tp)

    return result


def poll_once():
    pending = (
        sb.table("trade_signals")
        .select("*")
        .eq("status", "pending")
        .eq("account_mode", "demo")
        .order("created_at", desc=False)
        .execute()
    )

    for sig in pending.data or []:
        user_id = sig["user_id"]
        prof_res = sb.table("profiles").select("max_daily_loss").eq("id", user_id).single().execute()
        max_loss = float((prof_res.data or {}).get("max_daily_loss") or 5.0)
        today_loss = get_today_loss(user_id, "demo")

        if today_loss >= max_loss:
            sb.table("trade_signals").update({"status": "cancelled"}).eq("id", sig["id"]).execute()
            continue

        try:
            asyncio.run(execute_mt5_order(sig))
            sb.table("trade_signals").update({
                "status": "executed",
                "executed_at": datetime.now(timezone.utc).isoformat()
            }).eq("id", sig["id"]).execute()
            print(f"Executed signal {sig['id']} ({sig['side']} {sig['symbol']})")
        except Exception as e:
            sb.table("trade_signals").update({"status": "failed"}).eq("id", sig["id"]).execute()
            print(f"Failed signal {sig['id']}: {e}")


if __name__ == "__main__":
    print("Habesha Scalper Demo Worker started...")
    while True:
        poll_once()
        time.sleep(3)
