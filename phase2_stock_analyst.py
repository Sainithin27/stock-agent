# ============================================
# phase2_stock_analyst.py — AI Stock Research Analyst
# CUSTOMIZED for Sai Nithin's Portfolio
#
# What it does:
#   1. Fetches stock fundamentals (PE, EPS, etc.)
#   2. Gets quarterly results & financials
#   3. Sends data to Claude AI for deep analysis
#   4. Generates Buy/Hold/Sell recommendations
#   5. Compares with sector peers
#
# Run: python phase2_stock_analyst.py            Full analysis
# Run: python phase2_stock_analyst.py --overview  Quick overview
# Run: python phase2_stock_analyst.py --losers    Analyze worst stocks
# Run: python phase2_stock_analyst.py --discover  Find new stocks
#
# Works WITHOUT AI credits (shows fundamentals)
# With AI credits ($5): adds full research reports
# Install: pip install yfinance
# ============================================

import yfinance as yf
import requests
import json
import os
import pandas as pd
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

# ============================================
# YOUR ACTUAL PORTFOLIO (Groww statement 14-Mar-2026)
# Total Invested: ₹2,26,938.67
# Current Value:  ₹2,02,625.73
# Unrealised P&L: -₹24,312.94
# ============================================

MY_STOCKS = [
    {"symbol": "ADANIGREEN.NS", "name": "Adani Green Energy", "qty": 4, "avg": 2240.70, "pnl_pct": -61.6},
    {"symbol": "ADANIPORTS.NS", "name": "Adani Ports & SEZ", "qty": 3, "avg": 828.25, "pnl_pct": 64.6},
    {"symbol": "ADANIPOWER.NS", "name": "Adani Power", "qty": 100, "avg": 69.75, "pnl_pct": 110.1},
    {"symbol": "JSWENERGY.NS", "name": "JSW Energy", "qty": 11, "avg": 739.03, "pnl_pct": -30.6},
    {"symbol": "KPIGREEN.NS", "name": "KPI Green Energy", "qty": 37, "avg": 558.61, "pnl_pct": -28.1},
    {"symbol": "NTPC.NS", "name": "NTPC Ltd", "qty": 1, "avg": 429.75, "pnl_pct": -10.5},
    {"symbol": "TATAPOWER.NS", "name": "Tata Power", "qty": 19, "avg": 140.10, "pnl_pct": 181.9},
    {"symbol": "SUZLON.NS", "name": "Suzlon Energy", "qty": 53, "avg": 70.26, "pnl_pct": -41.1},
    {"symbol": "IREDA.NS", "name": "Indian Renewable Energy", "qty": 20, "avg": 121.38, "pnl_pct": -5.4},
    {"symbol": "POWERGRID.NS", "name": "Power Grid Corp", "qty": 15, "avg": 239.60, "pnl_pct": 25.6},
    {"symbol": "TATAMOTORS.NS", "name": "Tata Motors", "qty": 17, "avg": 264.29, "pnl_pct": 61.0},
    {"symbol": "M&M.NS", "name": "Mahindra & Mahindra", "qty": 5, "avg": 3070.35, "pnl_pct": -4.5},
    {"symbol": "ZOMATO.NS", "name": "Eternal (Zomato)", "qty": 100, "avg": 240.69, "pnl_pct": -10.4},
    {"symbol": "SWIGGY.NS", "name": "Swiggy", "qty": 20, "avg": 508.75, "pnl_pct": -44.5},
    {"symbol": "PAYTM.NS", "name": "One97 (Paytm)", "qty": 1, "avg": 1108.00, "pnl_pct": -11.9},
    {"symbol": "ZAGGLE.NS", "name": "Zaggle Prepaid", "qty": 20, "avg": 354.00, "pnl_pct": -38.8},
    {"symbol": "PNB.NS", "name": "Punjab National Bank", "qty": 10, "avg": 86.15, "pnl_pct": 29.7},
    {"symbol": "JMFINANCIL.NS", "name": "JM Financial", "qty": 45, "avg": 124.60, "pnl_pct": -4.9},
    {"symbol": "BSE.NS", "name": "BSE Ltd", "qty": 3, "avg": 1558.25, "pnl_pct": 79.5},
    {"symbol": "BLISSGVS.NS", "name": "Bliss GVS Pharma", "qty": 5, "avg": 181.40, "pnl_pct": 12.1},
    {"symbol": "BLUEJET.NS", "name": "Blue Jet Healthcare", "qty": 14, "avg": 714.55, "pnl_pct": -49.8},
    {"symbol": "BIGBLOC.NS", "name": "Bigbloc Construction", "qty": 34, "avg": 136.00, "pnl_pct": -62.3},
    {"symbol": "RVNL.NS", "name": "Rail Vikas Nigam", "qty": 20, "avg": 316.80, "pnl_pct": -14.4},
    {"symbol": "SCI.NS", "name": "Shipping Corp of India", "qty": 25, "avg": 232.24, "pnl_pct": 2.9},
    {"symbol": "IRFC.NS", "name": "Indian Railway Finance", "qty": 14, "avg": 76.90, "pnl_pct": 26.4},
    {"symbol": "IOC.NS", "name": "Indian Oil Corp", "qty": 10, "avg": 169.25, "pnl_pct": -7.5},
    {"symbol": "TATATECH.NS", "name": "Tata Technologies", "qty": 30, "avg": 500.00, "pnl_pct": 8.1},
    {"symbol": "WAAREE.NS", "name": "Waaree Energies", "qty": 3, "avg": 3113.35, "pnl_pct": -12.4},
    {"symbol": "BLS.NS", "name": "BLS International", "qty": 10, "avg": 402.60, "pnl_pct": -38.7},
    {"symbol": "NSDL.NS", "name": "NSDL", "qty": 5, "avg": 1284.75, "pnl_pct": -32.4},
    {"symbol": "CONCORDENV.NS", "name": "Concord Enviro Systems", "qty": 10, "avg": 701.00, "pnl_pct": -65.2},
]

PORTFOLIO_SUMMARY = {
    "total_invested": 226938.67,
    "current_value": 202625.73,
    "unrealised_pnl": -24312.94,
    "total_stocks": 39,
}


def fetch_stock_data(symbol):
    """Fetches fundamentals from Yahoo Finance."""
    try:
        stock = yf.Ticker(symbol)
        info = stock.info
        data = {
            "symbol": symbol.replace(".NS", ""),
            "name": info.get("longName", symbol),
            "sector": info.get("sector", "Unknown"),
            "industry": info.get("industry", "Unknown"),
            "market_cap_cr": round(info.get("marketCap", 0) / 1e7, 2),
            "pe_ratio": info.get("trailingPE"),
            "forward_pe": info.get("forwardPE"),
            "pb_ratio": info.get("priceToBook"),
            "current_price": info.get("currentPrice", info.get("regularMarketPrice")),
            "52w_high": info.get("fiftyTwoWeekHigh"),
            "52w_low": info.get("fiftyTwoWeekLow"),
            "50d_avg": info.get("fiftyDayAverage"),
            "200d_avg": info.get("twoHundredDayAverage"),
            "profit_margin": info.get("profitMargins"),
            "roe": info.get("returnOnEquity"),
            "revenue_growth": info.get("revenueGrowth"),
            "earnings_growth": info.get("earningsGrowth"),
            "dividend_yield": info.get("dividendYield"),
            "debt_to_equity": info.get("debtToEquity"),
            "current_ratio": info.get("currentRatio"),
            "target_price": info.get("targetMeanPrice"),
            "recommendation": info.get("recommendationKey"),
            "num_analysts": info.get("numberOfAnalystOpinions"),
        }
        if data["current_price"] and data["52w_high"]:
            data["pct_from_52w_high"] = round(((data["current_price"] - data["52w_high"]) / data["52w_high"]) * 100, 2)
        if data["current_price"] and data["52w_low"]:
            data["pct_from_52w_low"] = round(((data["current_price"] - data["52w_low"]) / data["52w_low"]) * 100, 2)
        return data
    except Exception as e:
        print(f"   ❌ Error: {e}")
        return None


def display_fundamentals(data, portfolio_ctx=None):
    """Shows stock fundamentals — works WITHOUT AI credits."""
    print()
    price = data.get("current_price", "N/A")
    print(f"  📊 {data.get('name', '?')}")
    print(f"  {'─' * 45}")
    print(f"  Price: ₹{price}  |  Sector: {data.get('sector', '?')}")
    print(f"  Market Cap: ₹{data.get('market_cap_cr', 'N/A')} Cr")
    
    # Valuation
    pe = data.get("pe_ratio")
    if pe:
        v = "CHEAP" if pe < 15 else "FAIR" if pe < 25 else "EXPENSIVE" if pe < 40 else "VERY EXPENSIVE"
        print(f"  PE: {pe:.1f} ({v})", end="")
    pb = data.get("pb_ratio")
    if pb:
        print(f"  |  P/B: {pb:.1f}", end="")
    print()
    
    # 52-week position
    h52, l52 = data.get("52w_high"), data.get("52w_low")
    if h52 and l52 and price != "N/A":
        pos = (price - l52) / (h52 - l52) * 100 if h52 != l52 else 50
        bar = "█" * int(pos / 5) + "░" * (20 - int(pos / 5))
        print(f"  52W: ₹{l52:.0f} [{bar}] ₹{h52:.0f} ({pos:.0f}%)")
        if pos < 25:
            print(f"  → Near 52W LOW — Potential value zone 🟢")
        elif pos > 80:
            print(f"  → Near 52W HIGH — May be overextended 🔴")
    
    # Trend
    s50, s200 = data.get("50d_avg"), data.get("200d_avg")
    if s50 and s200:
        trend = "BULLISH ↑" if s50 > s200 else "BEARISH ↓"
        print(f"  Trend: {trend} (50D: ₹{s50:.0f} vs 200D: ₹{s200:.0f})")
    
    # Growth
    rg = data.get("revenue_growth")
    eg = data.get("earnings_growth")
    roe = data.get("roe")
    if rg: print(f"  Revenue Growth: {'🟢' if rg > 0 else '🔴'} {rg*100:.1f}%", end="")
    if eg: print(f"  |  Earnings: {'🟢' if eg > 0 else '🔴'} {eg*100:.1f}%", end="")
    if roe: print(f"  |  ROE: {roe*100:.1f}%", end="")
    if rg or eg or roe: print()
    
    # Health
    de = data.get("debt_to_equity")
    if de:
        icon = "🟢" if de < 50 else "🟡" if de < 100 else "🔴"
        print(f"  {icon} Debt/Equity: {de:.0f}%", end="")
    cr = data.get("current_ratio")
    if cr:
        print(f"  |  Current Ratio: {cr:.2f}", end="")
    if de or cr: print()
    
    # Analyst target
    target = data.get("target_price")
    rec = data.get("recommendation")
    if target and price != "N/A":
        upside = ((target - price) / price) * 100
        print(f"  🎯 Analyst: {(rec or '').upper()} | Target: ₹{target:.0f} ({upside:+.1f}%)")
    
    # Your position
    if portfolio_ctx:
        pnl = portfolio_ctx["pnl_pct"]
        icon = "🟢" if pnl > 0 else "🔴"
        invested = portfolio_ctx['qty'] * portfolio_ctx['avg']
        alloc = invested / PORTFOLIO_SUMMARY['total_invested'] * 100
        print(f"  📌 YOUR: {portfolio_ctx['qty']} shares @ ₹{portfolio_ctx['avg']:.0f} | "
              f"{icon} P&L: {pnl:+.1f}% | Weight: {alloc:.1f}%")
        
        if pnl < -40: print(f"  ⚠️ DEEP LOSS — Seriously review if you should hold")
        elif pnl < -20: print(f"  🟡 Significant loss — Check if fundamentals support holding")
        elif pnl > 80: print(f"  💰 HUGE WINNER — Strongly consider booking partial profits")
        elif pnl > 30: print(f"  🟢 Good profit — Set trailing stop-loss to protect gains")
    print()


def analyze_with_ai(stock_data, portfolio_ctx=None):
    """AI analysis — only works with credits."""
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key or api_key == "paste_your_sk-ant_key_here":
        return None
    
    try:
        # Test if credits available
        info = json.dumps(stock_data, indent=2, default=str)
        ctx = ""
        if portfolio_ctx:
            ctx = f"\nHolder has {portfolio_ctx['qty']} shares at avg ₹{portfolio_ctx['avg']}, P&L: {portfolio_ctx['pnl_pct']}%"
        
        prompt = f"""SEBI-registered analyst. Analyze this Indian stock briefly.
{info}{ctx}
Give: Recommendation (BUY/HOLD/SELL), Fair Value ₹, Target ₹, Stop Loss ₹, 
2 strengths, 2 risks, and specific advice for the holder's position. Keep it under 200 words."""

        headers = {"x-api-key": api_key, "content-type": "application/json", "anthropic-version": "2023-06-01"}
        body = {"model": "claude-sonnet-4-20250514", "max_tokens": 800, "messages": [{"role": "user", "content": prompt}]}
        resp = requests.post("https://api.anthropic.com/v1/messages", headers=headers, json=body, timeout=45)
        if resp.status_code == 200:
            return resp.json()["content"][0]["text"]
    except:
        pass
    return None


def portfolio_overview():
    """Quick portfolio health check."""
    print()
    print("╔" + "═" * 58 + "╗")
    print("║" + " 📊 PORTFOLIO OVERVIEW — Sai Nithin ".center(58) + "║")
    print("╚" + "═" * 58 + "╝")
    print()
    pnl = PORTFOLIO_SUMMARY['unrealised_pnl']
    pnl_pct = pnl / PORTFOLIO_SUMMARY['total_invested'] * 100
    icon = "🟢" if pnl >= 0 else "🔴"
    print(f"  💼 Invested:  ₹{PORTFOLIO_SUMMARY['total_invested']:>10,.0f}")
    print(f"  📈 Current:   ₹{PORTFOLIO_SUMMARY['current_value']:>10,.0f}")
    print(f"  {icon} P&L:      ₹{pnl:>+10,.0f} ({pnl_pct:+.1f}%)")
    print()
    
    winners = sorted([s for s in MY_STOCKS if s["pnl_pct"] > 0], key=lambda x: -x["pnl_pct"])
    losers = sorted([s for s in MY_STOCKS if s["pnl_pct"] <= 0], key=lambda x: x["pnl_pct"])
    print(f"  🟢 Profitable: {len(winners)}  |  🔴 Loss: {len(losers)}")
    print()
    print("  🏆 TOP WINNERS:")
    for s in winners[:5]:
        print(f"    🟢 {s['name']:<25} {s['pnl_pct']:>+7.1f}%")
    print()
    print("  💀 TOP LOSERS:")
    for s in losers[:5]:
        print(f"    🔴 {s['name']:<25} {s['pnl_pct']:>+7.1f}%")
    print()


def analyze_losers():
    """Deep dive into your worst stocks."""
    losers = sorted(MY_STOCKS, key=lambda x: x["pnl_pct"])[:8]
    print()
    print("╔" + "═" * 58 + "╗")
    print("║" + " 🔴 LOSER ANALYSIS — Should You Hold or Sell? ".center(58) + "║")
    print("╚" + "═" * 58 + "╝")
    
    for stock in losers:
        print(f"\n{'━' * 55}")
        loss_amt = stock["qty"] * stock["avg"] * stock["pnl_pct"] / 100
        print(f"  🔴 {stock['name']} | {stock['pnl_pct']:+.1f}% (₹{loss_amt:+,.0f})")
        print(f"{'━' * 55}")
        
        data = fetch_stock_data(stock["symbol"])
        if data:
            display_fundamentals(data, stock)
            ai = analyze_with_ai(data, stock)
            if ai:
                print(f"  🤖 AI SAYS:\n{ai}")
            else:
                print("  💡 Add $5 Anthropic credits for AI hold/sell recommendation")
        else:
            print(f"  ⚠️ Could not fetch data for {stock['symbol']}")


def analyze_portfolio():
    """Full analysis of all stocks."""
    print()
    print("╔" + "═" * 58 + "╗")
    print("║" + " 🔍 STOCK RESEARCH ANALYST — Phase 2 ".center(58) + "║")
    print("║" + f" {datetime.now().strftime('%I:%M %p, %d %b %Y')} ".center(58) + "║")
    print("╚" + "═" * 58 + "╝")
    
    portfolio_overview()
    
    for stock in MY_STOCKS:
        print(f"{'━' * 55}")
        data = fetch_stock_data(stock["symbol"])
        if data:
            display_fundamentals(data, stock)
            ai = analyze_with_ai(data, stock)
            if ai: print(f"  🤖 AI:\n{ai}\n")
        else:
            print(f"  ⚠️ {stock['name']}: Could not fetch data\n")
    
    print("🏁 Analysis complete!")


if __name__ == "__main__":
    import sys
    mode = sys.argv[1] if len(sys.argv) > 1 else None
    
    if mode == "--discover":
        # Discovery code placeholder
        print("🔍 Stock Discovery mode")
        print("Scanning top 20 NSE stocks for opportunities...")
        POOL = ["RELIANCE.NS","TCS.NS","INFY.NS","HDFCBANK.NS","ICICIBANK.NS",
                "HINDUNILVR.NS","ITC.NS","SBIN.NS","BHARTIARTL.NS","LT.NS",
                "TITAN.NS","SUNPHARMA.NS","BAJFINANCE.NS","HCLTECH.NS","ASIANPAINT.NS"]
        for sym in POOL:
            d = fetch_stock_data(sym)
            if d:
                pe = d.get("pe_ratio","N/A")
                p = d.get("current_price","?")
                v = "⭐VALUE" if isinstance(pe,(int,float)) and pe<15 else "🟢FAIR" if isinstance(pe,(int,float)) and pe<25 else "🟡" 
                print(f"  {v:<8} {d['name'][:25]:<25} ₹{p:<10} PE:{pe}")
    elif mode == "--losers":
        analyze_losers()
    elif mode == "--overview":
        portfolio_overview()
    else:
        analyze_portfolio()
