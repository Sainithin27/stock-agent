# ============================================
# portfolio_monitor.py — Your Portfolio Monitor Agent
# Connects to Groww, fetches your holdings,
# gets live prices, and shows your P&L.
# ============================================

import pandas as pd
from datetime import datetime
from groww_auth import get_groww_client

def fetch_holdings(groww):
    """
    Fetches all stocks you own from your Groww DEMAT account.
    Returns a list of your holdings with quantities and buy prices.
    """
    print("📂 Fetching your holdings from Groww...")
    
    try:
        response = groww.get_holdings_for_user(timeout=10)
        
        # The response contains a 'holdings' list
        holdings = response.get("holdings", [])
        
        if not holdings:
            print("   ℹ️  No holdings found in your account.")
            print("   (If you have stocks, they might be in")
            print("    a different segment like F&O)")
            return []
        
        print(f"   ✅ Found {len(holdings)} stocks in your portfolio!")
        return holdings
        
    except Exception as e:
        print(f"   ❌ Error fetching holdings: {e}")
        return []


def fetch_live_prices(groww, holdings):
    """
    Gets the current live price for each stock you hold.
    Uses Groww's LTP (Last Traded Price) API.
    Can fetch up to 50 stocks in one call!
    """
    print("💰 Fetching live prices...")
    
    if not holdings:
        return {}
    
    prices = {}
    
    # Build list of symbols for LTP call
    # Format: "NSE_SYMBOL" (e.g., "NSE_RELIANCE")
    symbols = []
    for h in holdings:
        symbol = h.get("trading_symbol", "")
        if symbol:
            # Remove any suffix like "-EQ"
            clean = symbol.replace("-EQ", "").replace("-BE", "")
            symbols.append(f"NSE_{clean}")
    
    if not symbols:
        print("   ⚠️  No valid symbols found")
        return prices
    
    try:
        # Fetch LTP for all stocks at once (max 50 per call)
        # Process in batches of 50
        for i in range(0, len(symbols), 50):
            batch = tuple(symbols[i:i+50])
            
            ltp_response = groww.get_ltp(
                segment=groww.SEGMENT_CASH,
                exchange_trading_symbols=batch if len(batch) > 1 else batch[0]
            )
            
            # Parse the response to extract prices
            if isinstance(ltp_response, dict):
                # Handle different response formats
                if "ltp" in ltp_response:
                    prices.update(ltp_response)
                else:
                    for key, val in ltp_response.items():
                        if isinstance(val, dict) and "ltp" in val:
                            prices[key] = val["ltp"]
                        elif isinstance(val, (int, float)):
                            prices[key] = val
        
        print(f"   ✅ Got prices for {len(prices)} stocks")
        
    except Exception as e:
        print(f"   ⚠️  LTP fetch issue: {e}")
        print("   Trying individual price lookups...")
        
        # Fallback: fetch one by one
        for sym in symbols:
            try:
                resp = groww.get_ltp(
                    segment=groww.SEGMENT_CASH,
                    exchange_trading_symbols=sym
                )
                if isinstance(resp, dict) and "ltp" in resp:
                    prices[sym] = resp["ltp"]
            except:
                pass
    
    return prices


def build_portfolio_table(holdings, prices):
    """
    Combines holdings + live prices into a nice table.
    Calculates P&L (Profit & Loss) for each stock.
    """
    
    rows = []
    
    for h in holdings:
        symbol = h.get("trading_symbol", "Unknown")
        clean_symbol = symbol.replace("-EQ", "").replace("-BE", "")
        quantity = h.get("quantity", 0)
        avg_price = h.get("average_price", 0)
        
        # Find the live price
        ltp_key = f"NSE_{clean_symbol}"
        live_price = None
        
        # Try different key formats
        if ltp_key in prices:
            live_price = prices[ltp_key]
        elif isinstance(prices, dict):
            # Search through nested structures
            for key, val in prices.items():
                if clean_symbol.upper() in str(key).upper():
                    if isinstance(val, (int, float)):
                        live_price = val
                    elif isinstance(val, dict) and "ltp" in val:
                        live_price = val["ltp"]
                    break
        
        # Calculate values
        invested = round(quantity * avg_price, 2)
        current = round(quantity * live_price, 2) if live_price else None
        pnl = round(current - invested, 2) if current else None
        pnl_pct = round((pnl / invested) * 100, 2) if (pnl is not None and invested > 0) else None
        
        rows.append({
            "Stock": clean_symbol,
            "Qty": quantity,
            "Avg Buy ₹": round(avg_price, 2),
            "Live ₹": round(live_price, 2) if live_price else "N/A",
            "Invested ₹": invested,
            "Current ₹": current if current else "N/A",
            "P&L ₹": pnl if pnl is not None else "N/A",
            "P&L %": pnl_pct if pnl_pct is not None else "N/A",
        })
    
    return rows


def display_portfolio(rows):
    """
    Prints a clean, formatted portfolio summary.
    Shows each stock and the total portfolio value.
    """
    
    if not rows:
        print("No data to display.")
        return
    
    # Create DataFrame for pretty display
    df = pd.DataFrame(rows)
    
    # Header
    print()
    print("=" * 70)
    print(f"📊 PORTFOLIO SUMMARY — {datetime.now().strftime('%I:%M %p, %d %b %Y')}")
    print("=" * 70)
    print()
    
    # Print each stock
    for _, row in df.iterrows():
        symbol = row["Stock"]
        pnl = row["P&L ₹"]
        pnl_pct = row["P&L %"]
        
        # Color indicator
        if isinstance(pnl, (int, float)):
            if pnl > 0:
                indicator = "🟢"
                sign = "+"
            elif pnl < 0:
                indicator = "🔴"
                sign = ""
            else:
                indicator = "⚪"
                sign = ""
        else:
            indicator = "⚪"
            sign = ""
        
        print(f"  {indicator} {symbol:<15} | Qty: {row['Qty']:<5} | "
              f"Buy: ₹{row['Avg Buy ₹']:<10} | "
              f"Now: ₹{str(row['Live ₹']):<10} | "
              f"P&L: {sign}{pnl} ({sign}{pnl_pct}%)" if isinstance(pnl, (int, float)) else
              f"  {indicator} {symbol:<15} | Qty: {row['Qty']:<5} | "
              f"Buy: ₹{row['Avg Buy ₹']:<10} | Price: N/A")
    
    # Portfolio Totals
    print()
    print("-" * 70)
    
    # Calculate totals (only for rows with numeric data)
    total_invested = sum(r["Invested ₹"] for r in rows if isinstance(r["Invested ₹"], (int, float)))
    total_current = sum(r["Current ₹"] for r in rows if isinstance(r["Current ₹"], (int, float)))
    total_pnl = total_current - total_invested
    total_pnl_pct = (total_pnl / total_invested * 100) if total_invested > 0 else 0
    
    pnl_icon = "🟢" if total_pnl >= 0 else "🔴"
    sign = "+" if total_pnl >= 0 else ""
    
    print(f"  💼 Total Invested:   ₹{total_invested:,.2f}")
    print(f"  📈 Current Value:    ₹{total_current:,.2f}")
    print(f"  {pnl_icon} Total P&L:        {sign}₹{total_pnl:,.2f} ({sign}{total_pnl_pct:.2f}%)")
    print()
    print("=" * 70)
    
    # Save to CSV
    try:
        csv_path = "data/portfolio_snapshot.csv"
        df.to_csv(csv_path, index=False)
        print(f"  💾 Saved snapshot to {csv_path}")
    except Exception as e:
        print(f"  ⚠️  Could not save CSV: {e}")
    
    print()


def check_alerts(rows):
    """
    Checks for stocks that need attention:
    - Dropped more than 3% (danger zone)
    - Gained more than 5% (profit booking opportunity)
    """
    
    alerts = []
    
    for r in rows:
        pnl_pct = r["P&L %"]
        if not isinstance(pnl_pct, (int, float)):
            continue
        
        if pnl_pct <= -3:
            alerts.append(f"  🔴 ALERT: {r['Stock']} is DOWN {pnl_pct}% — Review this position!")
        elif pnl_pct <= -5:
            alerts.append(f"  🚨 WARNING: {r['Stock']} is DOWN {pnl_pct}% — Consider stop-loss!")
        elif pnl_pct >= 10:
            alerts.append(f"  💰 PROFIT: {r['Stock']} is UP +{pnl_pct}% — Consider partial booking!")
        elif pnl_pct >= 5:
            alerts.append(f"  🟢 GOOD: {r['Stock']} is UP +{pnl_pct}% — Trailing stop-loss?")
    
    if alerts:
        print("🔔 ALERTS:")
        print("-" * 50)
        for a in alerts:
            print(a)
        print()
    else:
        print("✅ No alerts — all positions within normal range.")
        print()


# ============================================
# MAIN — Run the Portfolio Monitor
# ============================================
if __name__ == "__main__":
    print()
    print("🤖 STOCK PORTFOLIO MONITOR AGENT — Phase 1")
    print("=" * 50)
    print()
    
    # Step 1: Connect to Groww
    groww = get_groww_client()
    
    if not groww:
        print("Cannot continue without Groww connection.")
        print("Fix the login issue above and try again.")
        exit()
    
    # Step 2: Get your holdings
    holdings = fetch_holdings(groww)
    
    if not holdings:
        print()
        print("No holdings found. Possible reasons:")
        print("  1. You don't have any stocks in Groww")
        print("  2. Your stocks are in a different segment")
        print("  3. API permissions need to be updated")
        print()
        print("If you have stocks but see this error,")
        print("check your Groww app to confirm holdings exist.")
        exit()
    
    # Step 3: Get live prices
    prices = fetch_live_prices(groww, holdings)
    
    # Step 4: Build the portfolio table
    rows = build_portfolio_table(holdings, prices)
    
    # Step 5: Display everything
    display_portfolio(rows)
    
    # Step 6: Check for alerts
    check_alerts(rows)
    
    print("🏁 Portfolio scan complete!")
    print("Run this again anytime: python portfolio_monitor.py")
    print()
    print("📌 NEXT: Phase 1.5 — Add Mutual Fund tracking")
    print("   and set up auto-monitoring every 30 minutes!")