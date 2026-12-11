cat << 'EOF' > habesha_scalper_bot.py
import random
from dataclasses import dataclass

# ==========================================
# MT5 BRIDGE PLACEHOLDER (Windows MT5)
# ==========================================
# When running on Windows with MetaTrader 5:
#   import MetaTrader5 as mt5
#   mt5.initialize()
#   tick = mt5.symbol_info_tick("XAUUSD")
#
# In this Demo simulation, price ticks are simulated
# so you can test risk, TP/SL, and tithing safely.
# ==========================================

@dataclass
class HabeshaSignal:
    trade_no: int
    side: str
    entry: float
    sl: float
    tp1: float
    tp2: float
    tp3: float
    status: str = "OPEN"

def get_habesha_signal(price: float, prev_price: float, step: float = 1.20) -> HabeshaSignal | None:
    diff = price - prev_price
    if abs(diff) < 0.45:
        return None
    side = "BUY" if diff > 0 else "SELL"
    entry = round(price, 2)
    if side == "BUY":
        sl = round(entry - step, 2)
        tp1 = round(entry + step * 1.0, 2)
        tp2 = round(entry + step * 1.8, 2)
        tp3 = round(entry + step * 2.5, 2)
    else:
        sl = round(entry + step, 2)
        tp1 = round(entry - step * 1.0, 2)
        tp2 = round(entry - step * 1.8, 2)
        tp3 = round(entry - step * 2.5, 2)
    return HabeshaSignal(0, side, entry, sl, tp1, tp2, tp3)

def run_habesha_demo(
    start_balance: float = 10.0,
    start_price: float = 2650.00,
    ticks: int = 35,
    risk_pct: float = 3.0,
    tithing_pct: float = 10.0,
    win_bias: float = 0.72,
):
    balance = start_balance
    price = start_price
    total_tithing = 0.0
    wins = 0
    losses = 0
    trade_count = 0

    print(f"=== HABESHA SCALPER BOT (DEMO) | Start: ${balance:.2f} | Tithing: {tithing_pct:.0f}% ===")

    for _ in range(ticks):
        prev_price = price
        price = round(max(100.0, price + random.uniform(-1.3, 1.3)), 2)

        sig = get_habesha_signal(price, prev_price)
        if not sig or balance <= 0.10:
            continue

        trade_count += 1
        sig.trade_no = trade_count
        risk_usd = round(balance * (risk_pct / 100.0), 4)

        if random.random() < win_bias:
            rr = random.choice([1.0, 1.8, 2.5])
            profit = round(risk_usd * rr, 4)
            tithe = round(profit * (tithing_pct / 100.0), 4)
            net_profit = round(profit - tithe, 4)

            balance = round(balance + net_profit, 4)
            total_tithing = round(total_tithing + tithe, 4)
            wins += 1
            tp_hit = "TP1" if rr == 1.0 else ("TP2" if rr == 1.8 else "TP3")
            result_msg = f"WIN ({tp_hit}) +${profit:.2f} | Tithe -${tithe:.2f}"
        else:
            balance = round(max(0.0, balance - risk_usd), 4)
            losses += 1
            result_msg = f"LOSS (SL) -${risk_usd:.2f}"

        print(
            f"#{sig.trade_no:02d} {sig.side:4s} | Entry:{sig.entry:.2f} SL:{sig.sl:.2f} "
            f"TP1:{sig.tp1:.2f} TP2:{sig.tp2:.2f} TP3:{sig.tp3:.2f} | {result_msg} | Bal:${balance:.2f}"
        )

    total = wins + losses
    win_rate = (wins / total * 100.0) if total > 0 else 0.0
    net_pct = ((balance - start_balance) / start_balance) * 100.0

    print("\n--- HABESHA SCALPER SUMMARY ---")
    print(f"Trades        : {total} ({wins}W / {losses}L)")
    print(f"Win Rate      : {win_rate:.1f}%")
    print(f"Total Tithing : ${total_tithing:.2f}")
    print(f"Final Balance : ${balance:.2f} ({net_pct:+.2f}%)")

if __name__ == "__main__":
    run_habesha_demo()
EOF
