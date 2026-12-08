import os
import time
from dotenv import load_dotenv
from supabase import create_client, Client

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
DEFAULT_MODE = os.getenv("DEFAULT_MODE", "DEMO")
POLL_INTERVAL_SECONDS = 3


def get_supabase_client() -> Client:
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        raise ValueError(
            "Missing SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY in environment/.env"
        )
    return create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)


def execute_scalp_signal(signal: dict) -> tuple[bool, str]:
    """
    Executes a single scalp signal.
    Replace the placeholder block below with MetaApi / broker execution logic
    when MetaApi credentials are configured.
    """
    signal_id = signal.get("id")
    symbol = signal.get("symbol")
    timeframe = signal.get("timeframe")
    side = (signal.get("side") or "").upper()
    entry_price = signal.get("entry_price")
    stop_loss = signal.get("stop_loss")
    take_profit = signal.get("take_profit")
    lot_size = signal.get("lot_size")
    mode = (signal.get("mode") or DEFAULT_MODE).upper()

    if not symbol or side not in ("BUY", "SELL"):
        return False, f"Invalid symbol or side for signal {signal_id}"

    print(
        f"[EXEC-{mode}] Signal #{signal_id} | {symbol} ({timeframe}) | "
        f"{side} | Lot: {lot_size} | Entry: {entry_price} | "
        f"SL: {stop_loss} | TP: {take_profit}"
    )

    # TODO: Connect MetaApi execution here using METAAPI_TOKEN and METAAPI_ACCOUNT_ID
    return True, "Executed successfully"


def update_signal_status(supabase: Client, signal_id, new_status: str) -> None:
    supabase.table("signals").update({"status": new_status}).eq("id", signal_id).execute()


def poll_once(supabase: Client) -> None:
    response = (
        supabase.table("signals")
        .select("*")
        .eq("status", "PENDING")
        .order("id", desc=False)
        .execute()
    )

    pending_signals = response.data or []
    for signal in pending_signals:
        signal_id = signal.get("id")
        try:
            # Mark as PROCESSING first to reduce duplicate picks
            update_signal_status(supabase, signal_id, "PROCESSING")

            ok, message = execute_scalp_signal(signal)
            final_status = "EXECUTED" if ok else "FAILED"
            update_signal_status(supabase, signal_id, final_status)
            print(f"[DONE] Signal #{signal_id} -> {final_status} ({message})")
        except Exception as exc:
            print(f"[ERROR] Signal #{signal_id} failed: {exc}")
            try:
                update_signal_status(supabase, signal_id, "FAILED")
            except Exception as update_exc:
                print(f"[ERROR] Could not update status for #{signal_id}: {update_exc}")


def main() -> None:
    print("Starting Habesha Scalper Bot worker...")
    supabase = get_supabase_client()
    print("Connected to Supabase. Watching 'signals' table for PENDING items...")

    while True:
        try:
            poll_once(supabase)
        except Exception as exc:
            print(f"[LOOP ERROR] {exc}")
        time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
