# ============================================
# paper_trader.py — Virtual Paper Trading Tracker
#
# Practice trading WITHOUT real money.
# Logs every trade, tracks P&L, measures accuracy.
#
# Run: python paper_trader.py                 (menu)
# Run: python paper_trader.py --buy           (log a buy)
# Run: python paper_trader.py --sell          (close a trade)
# Run: python paper_trader.py --portfolio     (see open trades)
# Run: python paper_trader.py --history       (past trades)
# Run: python paper_trader.py --stats         (win rate, P&L)
# Run: python paper_trader.py --auto          (auto-log from scanner)
#
# Starting virtual capital: ₹1,00,000
# ============================================

import json
import os
import sys
import pandas as pd
from datetime import datetime

# ============================================
# CONFIG
# ============================================

TRADES_FILE = "data/paper_trades.json"
STARTING_CAPITAL = 100000  # ₹1 lakh virtual capital


# ============================================
# DATA STORAGE
# ============================================

def load_trades():
    """Load trades from file."""
    if os.path.exists(TRADES_FILE):
        with open(TRADES_FILE, "r") as f:
            return json.load(f)
    return {"capital": STARTING_CAPITAL, "open": [], "closed": []}


def save_trades(data):
    """Save trades to file."""
    os.makedirs("data", exist_ok=True)
    with open(TRADES_FILE, "w") as f:
        json.dump(data, f, indent=2)


# ============================================
# BUY — Enter a new paper trade
# ============================================

def buy_stock():
    """Log a new paper buy trade."""
    
    data = load_trades()
    
    print()
    print("  🟢 NEW PAPER TRADE — BUY")
    print("  " + "─" * 40)
    
    symbol = input("  Stock symbol (e.g., TATAMOTORS): ").strip().upper()
    if not symbol:
        print("  ❌ Cancelled"); return
    
    try:
        price = float(input("  Entry price (₹): "))
        qty = int(input("  Quantity: "))
        stop_loss = float(input("  Stop Loss (₹): "))
        target = float(input("  Target (₹): "))
    except ValueError:
        print("  ❌ Invalid number. Try again."); return
    
    trade_type = input("  Trade type (BTST/SWING/POSITIONAL) [SWING]: ").strip().upper() or "SWING"
    source = input("  Signal source (scanner/manual/tip) [scanner]: ").strip().lower() or "scanner"
    reason = input("  Why this trade? (brief note): ").strip() or "Scanner signal"
    
    cost = price * qty
    available = data["capital"] - sum(t["entry_price"] * t["qty"] for t in data["open"])
    
    if cost > available:
        print(f"\n  ❌ Not enough virtual capital!")
        print(f"     Need: ₹{cost:,.0f} | Available: ₹{available:,.0f}")
        print(f"     Close some trades first or reduce quantity.")
        return
    
    risk_pct = round(abs(price - stop_loss) / price * 100, 2)
    reward_pct = round(abs(target - price) / price * 100, 2)
    rr = round(reward_pct / risk_pct, 1) if risk_pct > 0 else 0
    
    trade = {
        "id": len(data["open"]) + len(data["closed"]) + 1,
        "symbol": symbol,
        "type": trade_type,
        "entry_price": price,
        "qty": qty,
        "stop_loss": stop_loss,
        "target": target,
        "risk_pct": risk_pct,
        "reward_pct": reward_pct,
        "rr_ratio": rr,
        "cost": cost,
        "entry_date": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "source": source,
        "reason": reason,
        "status": "OPEN",
    }
    
    data["open"].append(trade)
    save_trades(data)
    
    print()
    print(f"  ✅ TRADE LOGGED!")
    print(f"  {'─' * 40}")
    print(f"  📊 {symbol} — {trade_type}")
    print(f"  💰 BUY {qty} shares @ ₹{price}")
    print(f"  🎯 Target: ₹{target} (+{reward_pct}%)")
    print(f"  🛑 Stop Loss: ₹{stop_loss} (-{risk_pct}%)")
    print(f"  ⚖️  Risk:Reward = 1:{rr}")
    print(f"  💵 Invested: ₹{cost:,.0f}")
    print()


# ============================================
# SELL — Close an open trade
# ============================================

def sell_stock():
    """Close an open paper trade."""
    
    data = load_trades()
    
    if not data["open"]:
        print("\n  ℹ️ No open trades to close.")
        return
    
    print()
    print("  🔴 CLOSE PAPER TRADE — SELL")
    print("  " + "─" * 40)
    print()
    
    # Show open trades
    for i, t in enumerate(data["open"], 1):
        print(f"  [{i}] {t['symbol']:<12} {t['qty']} shares @ ₹{t['entry_price']}"
              f"  (SL: ₹{t['stop_loss']} | Target: ₹{t['target']})")
    
    print()
    try:
        choice = int(input("  Select trade number to close: ")) - 1
        if choice < 0 or choice >= len(data["open"]):
            print("  ❌ Invalid choice"); return
        
        exit_price = float(input("  Exit price (₹): "))
    except (ValueError, IndexError):
        print("  ❌ Invalid input"); return
    
    trade = data["open"].pop(choice)
    
    # Calculate P&L
    pnl = (exit_price - trade["entry_price"]) * trade["qty"]
    pnl_pct = round((exit_price - trade["entry_price"]) / trade["entry_price"] * 100, 2)
    
    # Determine result
    hit_target = exit_price >= trade["target"]
    hit_sl = exit_price <= trade["stop_loss"]
    
    if hit_target:
        result = "TARGET HIT ✅"
    elif hit_sl:
        result = "STOP LOSS HIT ❌"
    elif pnl > 0:
        result = "PROFIT (partial) 🟢"
    else:
        result = "LOSS (manual exit) 🔴"
    
    exit_reason = input("  Why exiting? (target/stoploss/manual/other) [manual]: ").strip() or "manual"
    
    trade["exit_price"] = exit_price
    trade["exit_date"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    trade["pnl"] = round(pnl, 2)
    trade["pnl_pct"] = pnl_pct
    trade["result"] = result
    trade["exit_reason"] = exit_reason
    trade["status"] = "CLOSED"
    
    # Calculate hold duration
    entry_dt = datetime.strptime(trade["entry_date"], "%Y-%m-%d %H:%M")
    exit_dt = datetime.strptime(trade["exit_date"], "%Y-%m-%d %H:%M")
    hold_days = (exit_dt - entry_dt).days
    trade["hold_days"] = hold_days
    
    data["closed"].append(trade)
    data["capital"] += pnl  # Update virtual capital
    save_trades(data)
    
    icon = "🟢" if pnl > 0 else "🔴"
    sign = "+" if pnl > 0 else ""
    
    print()
    print(f"  {icon} TRADE CLOSED!")
    print(f"  {'─' * 40}")
    print(f"  📊 {trade['symbol']} — {result}")
    print(f"  💰 Buy: ₹{trade['entry_price']} → Sell: ₹{exit_price}")
    print(f"  {icon} P&L: {sign}₹{pnl:,.2f} ({sign}{pnl_pct}%)")
    print(f"  ⏱️ Held for {hold_days} days")
    print(f"  💵 Virtual Capital: ₹{data['capital']:,.2f}")
    print()


# ============================================
# PORTFOLIO — View open trades
# ============================================

def show_portfolio():
    """Show all open paper trades with live status."""
    
    data = load_trades()
    
    print()
    print("╔" + "═" * 58 + "╗")
    print("║" + " 📋 PAPER TRADING PORTFOLIO ".center(58) + "║")
    print("╚" + "═" * 58 + "╝")
    print()
    
    available = data["capital"] - sum(t["entry_price"] * t["qty"] for t in data["open"])
    invested = sum(t["entry_price"] * t["qty"] for t in data["open"])
    
    print(f"  💵 Starting Capital: ₹{STARTING_CAPITAL:,.0f}")
    print(f"  💰 Current Capital:  ₹{data['capital']:,.2f}")
    print(f"  📊 Invested:         ₹{invested:,.0f}")
    print(f"  💸 Available:        ₹{available:,.0f}")
    
    overall_pnl = data["capital"] - STARTING_CAPITAL
    icon = "🟢" if overall_pnl >= 0 else "🔴"
    sign = "+" if overall_pnl >= 0 else ""
    print(f"  {icon} Overall P&L:      {sign}₹{overall_pnl:,.2f} ({sign}{overall_pnl/STARTING_CAPITAL*100:.1f}%)")
    print()
    
    if not data["open"]:
        print("  ℹ️ No open trades. Run the scanner and log some trades!")
        print()
        return
    
    print(f"  📂 OPEN TRADES ({len(data['open'])})")
    print(f"  {'─' * 52}")
    print(f"  {'#':<3} {'Stock':<12} {'Qty':>4} {'Entry':>8} {'SL':>8} {'Target':>8} {'Type':<8} {'Days':>4}")
    print(f"  {'─'*3} {'─'*12} {'─'*4} {'─'*8} {'─'*8} {'─'*8} {'─'*8} {'─'*4}")
    
    for i, t in enumerate(data["open"], 1):
        entry_dt = datetime.strptime(t["entry_date"], "%Y-%m-%d %H:%M")
        days = (datetime.now() - entry_dt).days
        print(f"  {i:<3} {t['symbol']:<12} {t['qty']:>4} ₹{t['entry_price']:>6.0f} "
              f"₹{t['stop_loss']:>6.0f} ₹{t['target']:>6.0f} {t['type']:<8} {days:>4}")
    
    print()
    print("  💡 To close a trade: python paper_trader.py --sell")
    print()


# ============================================
# HISTORY — View closed trades
# ============================================

def show_history():
    """Show all closed trades."""
    
    data = load_trades()
    
    print()
    print("╔" + "═" * 58 + "╗")
    print("║" + " 📜 TRADE HISTORY ".center(58) + "║")
    print("╚" + "═" * 58 + "╝")
    print()
    
    if not data["closed"]:
        print("  ℹ️ No closed trades yet. Complete some trades first!")
        print()
        return
    
    print(f"  {'#':<3} {'Stock':<12} {'Entry':>7} {'Exit':>7} {'P&L':>10} {'%':>7} {'Days':>5} {'Result'}")
    print(f"  {'─'*3} {'─'*12} {'─'*7} {'─'*7} {'─'*10} {'─'*7} {'─'*5} {'─'*20}")
    
    for t in data["closed"]:
        icon = "🟢" if t["pnl"] > 0 else "🔴"
        sign = "+" if t["pnl"] > 0 else ""
        print(f"  {t['id']:<3} {t['symbol']:<12} ₹{t['entry_price']:>5.0f} ₹{t['exit_price']:>5.0f} "
              f"{sign}₹{t['pnl']:>8,.0f} {sign}{t['pnl_pct']:>5.1f}% {t.get('hold_days',0):>5} "
              f"{icon} {t['result'][:20]}")
    
    print()
    
    # Save as CSV
    try:
        df = pd.DataFrame(data["closed"])
        df.to_csv("data/paper_trade_history.csv", index=False)
        print("  💾 Saved to data/paper_trade_history.csv")
    except:
        pass
    print()


# ============================================
# STATS — Performance analytics
# ============================================

def show_stats():
    """Shows detailed trading statistics."""
    
    data = load_trades()
    
    print()
    print("╔" + "═" * 58 + "╗")
    print("║" + " 📊 PAPER TRADING STATISTICS ".center(58) + "║")
    print("╚" + "═" * 58 + "╝")
    print()
    
    closed = data["closed"]
    
    if not closed:
        print("  ℹ️ Need at least 1 closed trade for stats.")
        print("  Start trading and come back!")
        print()
        return
    
    # Basic stats
    total = len(closed)
    winners = [t for t in closed if t["pnl"] > 0]
    losers = [t for t in closed if t["pnl"] <= 0]
    
    win_rate = round(len(winners) / total * 100, 1) if total > 0 else 0
    
    total_pnl = sum(t["pnl"] for t in closed)
    total_profit = sum(t["pnl"] for t in winners) if winners else 0
    total_loss = sum(t["pnl"] for t in losers) if losers else 0
    
    avg_win = total_profit / len(winners) if winners else 0
    avg_loss = total_loss / len(losers) if losers else 0
    
    avg_win_pct = sum(t["pnl_pct"] for t in winners) / len(winners) if winners else 0
    avg_loss_pct = sum(t["pnl_pct"] for t in losers) / len(losers) if losers else 0
    
    avg_hold = sum(t.get("hold_days", 0) for t in closed) / total if total > 0 else 0
    
    best = max(closed, key=lambda x: x["pnl"])
    worst = min(closed, key=lambda x: x["pnl"])
    
    # Profit factor
    profit_factor = round(abs(total_profit / total_loss), 2) if total_loss != 0 else float('inf')
    
    # Expectancy (how much you expect to make per trade)
    expectancy = round(total_pnl / total, 2) if total > 0 else 0
    
    icon = "🟢" if total_pnl > 0 else "🔴"
    sign = "+" if total_pnl > 0 else ""
    
    print(f"  📈 OVERALL PERFORMANCE")
    print(f"  {'─' * 45}")
    print(f"  {icon} Total P&L:        {sign}₹{total_pnl:,.2f}")
    print(f"  📊 Capital:          ₹{data['capital']:,.2f} (started: ₹{STARTING_CAPITAL:,.0f})")
    print(f"  📈 Return:           {sign}{(total_pnl/STARTING_CAPITAL*100):.1f}%")
    print()
    
    print(f"  🎯 TRADE ACCURACY")
    print(f"  {'─' * 45}")
    print(f"  Total Trades:     {total}")
    print(f"  🟢 Winners:        {len(winners)} ({win_rate}%)")
    print(f"  🔴 Losers:         {len(losers)} ({100-win_rate:.1f}%)")
    print(f"  📊 Win Rate:       {win_rate}%")
    print()
    
    # Win rate verdict
    if win_rate >= 60:
        print(f"  ⭐ EXCELLENT win rate! You're ready for real trading.")
    elif win_rate >= 50:
        print(f"  🟢 GOOD win rate. Keep going for 30+ trades to confirm.")
    elif win_rate >= 40:
        print(f"  🟡 AVERAGE. Need to improve entry or exit criteria.")
    else:
        print(f"  🔴 LOW win rate. Do NOT use real money yet. Review signals.")
    print()
    
    print(f"  💰 MONEY MANAGEMENT")
    print(f"  {'─' * 45}")
    print(f"  Avg Win:           +₹{avg_win:,.0f} (+{avg_win_pct:.1f}%)")
    print(f"  Avg Loss:          ₹{avg_loss:,.0f} ({avg_loss_pct:.1f}%)")
    print(f"  Profit Factor:     {profit_factor} {'✅ Good' if profit_factor > 1.5 else '⚠️ Needs improvement'}")
    print(f"  Expectancy/Trade:  {sign}₹{expectancy:,.0f}")
    print(f"  Avg Hold Period:   {avg_hold:.1f} days")
    print()
    
    print(f"  🏆 Best Trade:     {best['symbol']} (+₹{best['pnl']:,.0f}, +{best['pnl_pct']:.1f}%)")
    print(f"  💀 Worst Trade:    {worst['symbol']} (₹{worst['pnl']:,.0f}, {worst['pnl_pct']:.1f}%)")
    print()
    
    # By trade type
    types = {}
    for t in closed:
        tp = t.get("type", "UNKNOWN")
        if tp not in types:
            types[tp] = {"trades": 0, "wins": 0, "pnl": 0}
        types[tp]["trades"] += 1
        if t["pnl"] > 0:
            types[tp]["wins"] += 1
        types[tp]["pnl"] += t["pnl"]
    
    if len(types) > 1:
        print(f"  📊 BY TRADE TYPE")
        print(f"  {'─' * 45}")
        for tp, stats in types.items():
            wr = round(stats["wins"] / stats["trades"] * 100, 0) if stats["trades"] > 0 else 0
            s = "+" if stats["pnl"] > 0 else ""
            print(f"  {tp:<12} Trades: {stats['trades']}  Win: {wr:.0f}%  P&L: {s}₹{stats['pnl']:,.0f}")
        print()
    
    # By signal source
    sources = {}
    for t in closed:
        src = t.get("source", "unknown")
        if src not in sources:
            sources[src] = {"trades": 0, "wins": 0, "pnl": 0}
        sources[src]["trades"] += 1
        if t["pnl"] > 0:
            sources[src]["wins"] += 1
        sources[src]["pnl"] += t["pnl"]
    
    if sources:
        print(f"  📡 BY SIGNAL SOURCE (which scanner works best?)")
        print(f"  {'─' * 45}")
        for src, stats in sources.items():
            wr = round(stats["wins"] / stats["trades"] * 100, 0) if stats["trades"] > 0 else 0
            s = "+" if stats["pnl"] > 0 else ""
            print(f"  {src:<12} Trades: {stats['trades']}  Win: {wr:.0f}%  P&L: {s}₹{stats['pnl']:,.0f}")
        print()
    
    # Recommendation
    print(f"  🎯 RECOMMENDATION")
    print(f"  {'─' * 45}")
    if total < 20:
        print(f"  📌 Keep paper trading. Need at least 20-30 trades")
        print(f"     for reliable statistics. You have {total} so far.")
    elif win_rate >= 55 and profit_factor >= 1.5:
        print(f"  ✅ Statistics look good! You could consider starting")
        print(f"     real trading with SMALL positions (max 2% risk per trade).")
    else:
        print(f"  ⚠️ Not ready for real money yet. Focus on improving:")
        if win_rate < 50:
            print(f"     - Win rate ({win_rate}%) needs to be above 50%")
        if profit_factor < 1.5:
            print(f"     - Profit factor ({profit_factor}) needs to be above 1.5")
        print(f"     - Review losing trades and find patterns")
    print()


# ============================================
# AUTO LOG — Pull signals from scanner
# ============================================

def auto_log_from_scanner():
    """
    Runs the realtime scanner and automatically logs 
    top trades to paper portfolio.
    """
    
    print()
    print("  🤖 AUTO-LOG: Running scanner → logging top trades")
    print("  " + "─" * 45)
    print()
    
    try:
        from realtime_scanner import run_scanner
        trades = run_scanner("all")
        
        if not trades:
            print("  ℹ️ No qualified trades found today.")
            return
        
        data = load_trades()
        available = data["capital"] - sum(t["entry_price"] * t["qty"] for t in data["open"])
        
        logged = 0
        for t in trades[:3]:  # Top 3 only
            # Calculate position size (max 10% of capital per trade)
            max_invest = min(available * 0.1, available)
            qty = max(1, int(max_invest / t["price"]))
            cost = qty * t["price"]
            
            if cost > available:
                continue
            
            trade = {
                "id": len(data["open"]) + len(data["closed"]) + 1,
                "symbol": t["symbol"],
                "type": t["type"],
                "entry_price": t["price"],
                "qty": qty,
                "stop_loss": t["stop_loss"],
                "target": t["target1"],
                "risk_pct": t["risk_pct"],
                "reward_pct": t["reward_pct"],
                "rr_ratio": t["rr_ratio"],
                "cost": cost,
                "entry_date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "source": "scanner",
                "reason": f"Quality: {t['quality']} | {', '.join(t.get('patterns', [])[:2])}",
                "status": "OPEN",
                "quality_grade": t.get("quality", "?"),
            }
            
            data["open"].append(trade)
            available -= cost
            logged += 1
            
            print(f"  ✅ Logged: {t['type']} {t['symbol']} x{qty} @ ₹{t['price']}"
                  f" (SL: ₹{t['stop_loss']} | Target: ₹{t['target1']})")
        
        save_trades(data)
        print(f"\n  📋 {logged} trades auto-logged to paper portfolio")
        
    except ImportError:
        print("  ❌ realtime_scanner.py not found in this folder.")
        print("     Make sure both files are in C:\\stock-agent\\")
    except Exception as e:
        print(f"  ❌ Error: {e}")
    
    print()


# ============================================
# INTERACTIVE MENU
# ============================================

def show_menu():
    """Interactive menu for paper trading."""
    
    print()
    print("╔" + "═" * 58 + "╗")
    print("║" + " 📝 PAPER TRADING TRACKER ".center(58) + "║")
    print("║" + " Practice trading with ₹1,00,000 virtual capital ".center(58) + "║")
    print("╚" + "═" * 58 + "╝")
    print()
    
    data = load_trades()
    pnl = data["capital"] - STARTING_CAPITAL
    icon = "🟢" if pnl >= 0 else "🔴"
    sign = "+" if pnl >= 0 else ""
    
    print(f"  💵 Capital: ₹{data['capital']:,.2f} ({icon} {sign}₹{pnl:,.0f})")
    print(f"  📂 Open: {len(data['open'])} trades | 📜 Closed: {len(data['closed'])} trades")
    print()
    
    while True:
        print("  ┌─────────────────────────────────────┐")
        print("  │  [1] 🟢 Buy (log new trade)         │")
        print("  │  [2] 🔴 Sell (close a trade)        │")
        print("  │  [3] 📋 Portfolio (open trades)     │")
        print("  │  [4] 📜 History (closed trades)     │")
        print("  │  [5] 📊 Stats (win rate, P&L)       │")
        print("  │  [6] 🤖 Auto-log from scanner       │")
        print("  │  [7] 🔄 Reset (start over)          │")
        print("  │  [0] ❌ Exit                         │")
        print("  └─────────────────────────────────────┘")
        
        choice = input("\n  Choose (0-7): ").strip()
        print()
        
        if choice == "1":
            buy_stock()
        elif choice == "2":
            sell_stock()
        elif choice == "3":
            show_portfolio()
        elif choice == "4":
            show_history()
        elif choice == "5":
            show_stats()
        elif choice == "6":
            auto_log_from_scanner()
        elif choice == "7":
            confirm = input("  ⚠️ Reset all trades? Type YES to confirm: ").strip()
            if confirm == "YES":
                save_trades({"capital": STARTING_CAPITAL, "open": [], "closed": []})
                print("  ✅ Reset complete. Starting fresh with ₹1,00,000")
            else:
                print("  Cancelled.")
        elif choice == "0":
            print("  👋 Happy trading!")
            break
        else:
            print("  Invalid choice. Try 0-7.")
        
        print()


# ============================================
# MAIN
# ============================================

if __name__ == "__main__":
    if len(sys.argv) > 1:
        arg = sys.argv[1].replace("--", "")
        if arg == "buy": buy_stock()
        elif arg == "sell": sell_stock()
        elif arg == "portfolio": show_portfolio()
        elif arg == "history": show_history()
        elif arg == "stats": show_stats()
        elif arg == "auto": auto_log_from_scanner()
        elif arg == "reset":
            save_trades({"capital": STARTING_CAPITAL, "open": [], "closed": []})
            print("✅ Reset complete.")
        else:
            show_menu()
    else:
        show_menu()
