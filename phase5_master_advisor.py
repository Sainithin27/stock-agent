# ============================================
# phase5_master_advisor.py — The Master AI Advisor
# Phase 5 (FINAL) of your Portfolio AI Agent
#
# What it does:
#   1. Runs ALL agents (Portfolio, Research, Macro, Trading)
#   2. Collects insights from each agent
#   3. AI "Fund Manager" synthesizes everything
#   4. Gives FINAL recommendations with confidence scores
#   5. Generates a complete daily/weekly report
#   6. Sends alerts via console (add Telegram later)
#
# This is the BOSS agent that makes the final call.
# 
# Install: pip install schedule
# ============================================

import json
import os
import time
import schedule
from datetime import datetime
from dotenv import load_dotenv
import requests

load_dotenv()


# ============================================
# STEP 1: Run All Agents & Collect Intelligence
# ============================================

def collect_portfolio_data():
    """Runs Phase 1 — gets your current holdings."""
    print("  📊 Agent 1: Portfolio Monitor...")
    try:
        from groww_auth import get_groww_client
        from portfolio_monitor import (
            fetch_holdings, fetch_live_prices, 
            build_portfolio_table
        )
        
        groww = get_groww_client()
        if not groww:
            return {"status": "error", "message": "Groww login failed"}
        
        holdings = fetch_holdings(groww)
        if not holdings:
            return {"status": "empty", "message": "No holdings"}
        
        prices = fetch_live_prices(groww, holdings)
        rows = build_portfolio_table(holdings, prices)
        
        # Calculate summary
        total_invested = sum(r["Invested ₹"] for r in rows if isinstance(r["Invested ₹"], (int, float)))
        total_current = sum(r["Current ₹"] for r in rows if isinstance(r["Current ₹"], (int, float)))
        total_pnl = total_current - total_invested
        
        return {
            "status": "success",
            "holdings_count": len(rows),
            "total_invested": total_invested,
            "total_current": total_current,
            "total_pnl": round(total_pnl, 2),
            "total_pnl_pct": round((total_pnl / total_invested * 100), 2) if total_invested > 0 else 0,
            "stocks": [
                {
                    "name": r["Stock"],
                    "qty": r["Qty"],
                    "invested": r["Invested ₹"],
                    "current": r["Current ₹"],
                    "pnl": r["P&L ₹"],
                    "pnl_pct": r["P&L %"],
                }
                for r in rows
            ],
            "losers": [r for r in rows if isinstance(r["P&L %"], (int, float)) and r["P&L %"] < -3],
            "winners": [r for r in rows if isinstance(r["P&L %"], (int, float)) and r["P&L %"] > 5],
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


def collect_research_data():
    """Runs Phase 2 — fundamental analysis on your stocks."""
    print("  🔍 Agent 2: Stock Research Analyst...")
    try:
        from phase2_stock_analyst import MY_STOCKS, fetch_stock_data
        
        research = []
        for stock in MY_STOCKS[:5]:  # Limit to 5 to save time
            data = fetch_stock_data(stock["symbol"])
            if data:
                research.append(data)
        
        return {
            "status": "success",
            "stocks_analyzed": len(research),
            "data": research,
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


def collect_macro_data():
    """Runs Phase 3 — macro & global market data."""
    print("  🌍 Agent 3: Macro Analyst...")
    try:
        from phase3_macro_analyst import fetch_news, fetch_global_indices
        
        news = fetch_news()
        global_data = fetch_global_indices()
        
        return {
            "status": "success",
            "news_count": len(news),
            "top_headlines": [n["title"] for n in news[:5]],
            "global_indices": global_data,
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


def collect_trading_signals():
    """Runs Phase 4 — technical analysis signals."""
    print("  📈 Agent 4: Trading Strategist...")
    try:
        from phase4_trading_strategist import (
            fetch_price_history, calculate_indicators,
            generate_signals, backtest_rsi_strategy, WATCHLIST
        )
        
        signals = []
        for symbol in WATCHLIST[:10]:  # Limit to top 10
            df = fetch_price_history(symbol, days=120)
            if df is None:
                continue
            
            df = calculate_indicators(df)
            signal = generate_signals(df, symbol)
            signal["backtest"] = backtest_rsi_strategy(df)
            signals.append(signal)
        
        buy_signals = [s for s in signals if "BUY" in s["signal"]]
        sell_signals = [s for s in signals if "SELL" in s["signal"]]
        
        return {
            "status": "success",
            "stocks_scanned": len(signals),
            "buy_signals": buy_signals,
            "sell_signals": sell_signals,
            "strongest_buy": max(signals, key=lambda x: x["score"]) if buy_signals else None,
            "strongest_sell": min(signals, key=lambda x: x["score"]) if sell_signals else None,
            "all_signals": signals,
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ============================================
# STEP 2: The Master AI Fund Manager
# ============================================

def master_analysis(portfolio, research, macro, trading):
    """
    The BOSS agent — takes input from all 4 agents and gives
    final, actionable recommendations.
    """
    
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        print("❌ Need Anthropic API key for Master Advisor")
        return None
    
    # Prepare all intelligence
    intel = {
        "portfolio_summary": {
            "total_invested": portfolio.get("total_invested"),
            "total_current": portfolio.get("total_current"),
            "total_pnl": portfolio.get("total_pnl"),
            "total_pnl_pct": portfolio.get("total_pnl_pct"),
            "holdings": portfolio.get("stocks", []),
            "big_losers": portfolio.get("losers", []),
            "big_winners": portfolio.get("winners", []),
        },
        "fundamentals": research.get("data", []),
        "macro": {
            "headlines": macro.get("top_headlines", []),
            "global_indices": macro.get("global_indices", {}),
        },
        "technical_signals": {
            "buy_signals": trading.get("buy_signals", []),
            "sell_signals": trading.get("sell_signals", []),
            "strongest_buy": trading.get("strongest_buy"),
            "strongest_sell": trading.get("strongest_sell"),
        }
    }
    
    intel_json = json.dumps(intel, indent=2, default=str)
    
    prompt = f"""You are the Chief Investment Officer (CIO) of a ₹50 crore Indian equity fund.
You have 30 years of experience. You lead a team of 4 analysts who just gave you their reports.

TODAY: {datetime.now().strftime('%d %B %Y, %I:%M %p IST')}

COMBINED INTELLIGENCE FROM YOUR TEAM:

{intel_json}

Based on ALL inputs from your team, provide your MASTER RECOMMENDATION:

╔══════════════════════════════════════════════╗
║  🧠 MASTER ADVISOR — DAILY BRIEF            ║
║  {datetime.now().strftime('%d %b %Y')}                               ║
╚══════════════════════════════════════════════╝

📊 PORTFOLIO HEALTH CHECK:
- Overall Grade: [A+ to F]
- Portfolio P&L: [actual numbers]
- Risk Level: [LOW / MODERATE / HIGH / CRITICAL]
- Diversification: [GOOD / NEEDS WORK / POOR]

🎯 TODAY'S ACTION ITEMS (most important first):

ACTION 1: [URGENT / IMPORTANT / MONITOR]
Stock: [name]
Action: [BUY / SELL / HOLD / ADD MORE / REDUCE / SET STOP-LOSS]
Reason: [combining fundamental + technical + macro reasoning]
Specific instruction: [exact price, quantity suggestion as % of portfolio]

ACTION 2: [priority level]
[same format]

ACTION 3: [priority level]
[same format]

(List up to 5 actions maximum)

📈 WHAT TO BUY (New Positions):
For each recommendation:
- Stock: [name] at ₹[price]
- Why: [fundamental + technical + macro reason combined]
- Allocation: [X]% of portfolio
- Entry: ₹[price] | Target: ₹[price] | Stop Loss: ₹[price]
- Confidence: [HIGH / MEDIUM / LOW]
- Time Horizon: [duration]

📉 WHAT TO SELL / AVOID:
- [Stock]: [reason] — Action: [sell now / set trailing SL / reduce position]

🔄 PORTFOLIO REBALANCING:
- [Any shifts needed between sectors, stocks, or asset classes]
- Current allocation vs ideal allocation

⚠️ RISK ALERTS:
- [Top risk and what to watch for]
- [Macro risk that could impact portfolio]
- [Any stock-specific red flag]

💰 WEEKLY OUTLOOK:
- Market direction: [BULLISH / BEARISH / SIDEWAYS]
- Key events this week: [earnings, policy, global events]
- Strategy: [aggressive / defensive / balanced]

🏁 ONE-LINE SUMMARY:
[The single most important thing to do today]

RULES:
- Be SPECIFIC with prices, quantities, and percentages
- Every recommendation must have a stop-loss
- Never recommend more than 5% of portfolio in a single new position
- Think about RISK FIRST, then returns
- Use actual data from the reports — don't be generic
- If conflicting signals exist, explain the conflict and your resolution
"""

    try:
        headers = {
            "x-api-key": api_key,
            "content-type": "application/json",
            "anthropic-version": "2023-06-01"
        }
        
        body = {
            "model": "claude-sonnet-4-20250514",
            "max_tokens": 4000,
            "messages": [{"role": "user", "content": prompt}]
        }
        
        print()
        print("  🧠 Master AI Fund Manager synthesizing all data...")
        response = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers=headers,
            json=body,
            timeout=120
        )
        
        if response.status_code == 200:
            return response.json()["content"][0]["text"]
        else:
            error = response.json().get("error", {}).get("message", "Unknown")
            print(f"  ❌ AI error: {error}")
            return None
            
    except Exception as e:
        print(f"  ❌ Master analysis failed: {e}")
        return None


# ============================================
# STEP 3: Report Generation & Alerts
# ============================================

def save_report(report, report_type="daily"):
    """Saves the master report to a file."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    filename = f"data/master_{report_type}_{timestamp}.txt"
    
    try:
        with open(filename, "w", encoding="utf-8") as f:
            f.write(f"MASTER ADVISOR REPORT — {datetime.now().strftime('%d %b %Y %I:%M %p')}\n")
            f.write("=" * 60 + "\n\n")
            f.write(report)
        print(f"  💾 Report saved: {filename}")
        return filename
    except Exception as e:
        print(f"  ⚠️ Could not save report: {e}")
        return None


def print_agent_status(name, result):
    """Shows status of each agent's data collection."""
    status = result.get("status", "unknown")
    if status == "success":
        print(f"    ✅ {name}: Ready")
    elif status == "empty":
        print(f"    ⚠️ {name}: No data")
    else:
        print(f"    ❌ {name}: {result.get('message', 'Failed')}")


# ============================================
# MAIN — Run the Full Multi-Agent System
# ============================================

def run_master_advisor():
    """
    The complete pipeline:
    1. All 4 agents collect data
    2. Master AI synthesizes everything
    3. Generates actionable report
    """
    
    print()
    print("╔" + "═" * 58 + "╗")
    print("║" + "                                                          " + "║")
    print("║" + " 🧠 MASTER AI ADVISOR — Full Multi-Agent System ".center(58) + "║")
    print("║" + f" {datetime.now().strftime('%I:%M %p, %d %b %Y')} ".center(58) + "║")
    print("║" + "                                                          " + "║")
    print("╚" + "═" * 58 + "╝")
    print()
    
    start_time = time.time()
    
    # ---- Phase 1: Collect Intelligence ----
    print("━" * 55)
    print("  🔄 COLLECTING INTELLIGENCE FROM ALL AGENTS...")
    print("━" * 55)
    print()
    
    portfolio = collect_portfolio_data()
    print_agent_status("Portfolio Monitor", portfolio)
    
    research = collect_research_data()
    print_agent_status("Research Analyst", research)
    
    macro = collect_macro_data()
    print_agent_status("Macro Analyst", macro)
    
    trading = collect_trading_signals()
    print_agent_status("Trading Strategist", trading)
    
    elapsed = time.time() - start_time
    print(f"\n  ⏱️ Data collection: {elapsed:.0f} seconds")
    
    # ---- Quick Stats ----
    print()
    print("━" * 55)
    print("  📋 QUICK STATS")
    print("━" * 55)
    
    if portfolio.get("status") == "success":
        pnl = portfolio.get("total_pnl", 0)
        icon = "🟢" if pnl >= 0 else "🔴"
        sign = "+" if pnl >= 0 else ""
        print(f"  💼 Portfolio: ₹{portfolio.get('total_current', 0):,.0f} "
              f"({icon} {sign}₹{pnl:,.0f} / {sign}{portfolio.get('total_pnl_pct', 0):.1f}%)")
        print(f"     Holdings: {portfolio.get('holdings_count', 0)} stocks")
        
        if portfolio.get("losers"):
            print(f"     ⚠️ {len(portfolio['losers'])} stocks down >3%")
        if portfolio.get("winners"):
            print(f"     🎉 {len(portfolio['winners'])} stocks up >5%")
    
    if trading.get("status") == "success":
        buys = len(trading.get("buy_signals", []))
        sells = len(trading.get("sell_signals", []))
        print(f"  📈 Signals: {buys} BUY, {sells} SELL out of {trading.get('stocks_scanned', 0)} scanned")
        
        strongest = trading.get("strongest_buy")
        if strongest:
            print(f"     🟢 Strongest BUY: {strongest['symbol']} (Score: {strongest['score']:+d})")
    
    if macro.get("status") == "success":
        print(f"  📰 News: {macro.get('news_count', 0)} articles analyzed")
        nifty = macro.get("global_indices", {}).get("NIFTY 50", {})
        if nifty:
            n_icon = "🟢" if nifty.get("change_pct", 0) >= 0 else "🔴"
            print(f"  {n_icon} NIFTY: {nifty.get('price', 'N/A')} ({nifty.get('change_pct', 0):+.2f}%)")
    
    # ---- Phase 2: Master AI Analysis ----
    print()
    print("━" * 55)
    print("  🧠 MASTER AI FUND MANAGER ANALYSIS")
    print("━" * 55)
    
    report = master_analysis(portfolio, research, macro, trading)
    
    if report:
        print()
        print(report)
        save_report(report)
    else:
        print()
        print("  ⚠️ AI analysis not available.")
        print("  Possible reasons:")
        print("    - Anthropic API credits needed ($5)")
        print("    - Network issue")
        print("  Raw data from agents is still available above.")
    
    # ---- Done ----
    total_time = time.time() - start_time
    print()
    print("━" * 55)
    print(f"  🏁 Complete! Total time: {total_time:.0f} seconds")
    print("━" * 55)
    print()


# ============================================
# SCHEDULING — Auto-run modes
# ============================================

def run_market_hours():
    """Runs during market hours (9:15 AM - 3:30 PM IST)"""
    now = datetime.now()
    hour = now.hour
    minute = now.minute
    
    # Only run during market hours
    if (hour == 9 and minute >= 15) or (10 <= hour <= 14) or (hour == 15 and minute <= 30):
        run_master_advisor()
    else:
        print(f"  ⏸️ Market closed ({now.strftime('%I:%M %p')}). Skipping scan.")


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "--auto":
        print("🔄 AUTO MODE — Running every 15 minutes during market hours")
        print("   Market hours: 9:15 AM — 3:30 PM IST")
        print("   Press Ctrl+C to stop")
        print()
        
        # Run once immediately
        run_master_advisor()
        
        # Schedule during market hours
        schedule.every(15).minutes.do(run_market_hours)
        
        while True:
            schedule.run_pending()
            time.sleep(1)
    
    elif len(sys.argv) > 1 and sys.argv[1] == "--quick":
        # Quick mode — just portfolio + signals, no AI
        print("⚡ QUICK MODE — Portfolio + Signals only (no AI)")
        print()
        portfolio = collect_portfolio_data()
        if portfolio.get("status") == "success":
            print(f"\n💼 Portfolio: ₹{portfolio['total_current']:,.0f} "
                  f"(P&L: ₹{portfolio['total_pnl']:,.0f})")
            for s in portfolio.get("stocks", []):
                pnl = s.get("pnl")
                icon = "🟢" if isinstance(pnl, (int,float)) and pnl >= 0 else "🔴"
                print(f"  {icon} {s['name']:<15} P&L: {s.get('pnl_pct', 'N/A')}%")
        
        trading = collect_trading_signals()
        if trading.get("status") == "success":
            for s in trading.get("buy_signals", []):
                print(f"\n  🟢 BUY: {s['symbol']} @ ₹{s['price']} (Score: {s['score']:+d})")
            for s in trading.get("sell_signals", []):
                print(f"\n  🔴 SELL: {s['symbol']} @ ₹{s['price']} (Score: {s['score']:+d})")
    
    else:
        # Full analysis
        run_master_advisor()
        print()
        print("💡 OTHER MODES:")
        print("   python phase5_master_advisor.py --auto    (auto every 15 min)")
        print("   python phase5_master_advisor.py --quick   (fast, no AI)")
