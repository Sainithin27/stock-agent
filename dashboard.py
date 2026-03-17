# ============================================
# dashboard.py — Full Portfolio Dashboard
# Shows stocks (from Groww) + MFs (from MFAPI)
# Can auto-refresh every 30 minutes!
# ============================================

import time
import schedule
from datetime import datetime
from groww_auth import get_groww_client
from portfolio_monitor import (
    fetch_holdings, 
    fetch_live_prices, 
    build_portfolio_table, 
    display_portfolio, 
    check_alerts
)
from mf_tracker import track_mutual_funds

def run_full_scan():
    """Runs a complete portfolio scan — stocks + MFs"""
    
    print()
    print("╔" + "═" * 58 + "╗")
    print("║" + " 🤖 AI PORTFOLIO DASHBOARD ".center(58) + "║")
    print("║" + f" {datetime.now().strftime('%I:%M %p, %d %b %Y')} ".center(58) + "║")
    print("╚" + "═" * 58 + "╝")
    print()
    
    # ---- STOCKS ----
    print("━" * 60)
    print("  📊 STOCK PORTFOLIO (Groww)")
    print("━" * 60)
    
    groww = get_groww_client()
    
    if groww:
        holdings = fetch_holdings(groww)
        if holdings:
            prices = fetch_live_prices(groww, holdings)
            rows = build_portfolio_table(holdings, prices)
            display_portfolio(rows)
            check_alerts(rows)
        else:
            print("  No stock holdings found.")
            print()
    else:
        print("  ❌ Could not connect to Groww")
        print()
    
    # ---- MUTUAL FUNDS ----
    print("━" * 60)
    print("  🏦 MUTUAL FUND PORTFOLIO")
    print("━" * 60)
    print()
    
    track_mutual_funds()
    
    print()
    print("🏁 Full scan complete!")
    print()


# ============================================
# MAIN — Choose mode
# ============================================
if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "--auto":
        # AUTO MODE: Runs every 30 minutes
        print("🔄 AUTO MODE — Scanning every 30 minutes")
        print("   Press Ctrl+C to stop")
        print()
        
        # Run once immediately
        run_full_scan()
        
        # Then schedule every 30 minutes
        schedule.every(30).minutes.do(run_full_scan)
        
        while True:
            schedule.run_pending()
            time.sleep(1)
    else:
        # SINGLE RUN MODE
        run_full_scan()
        print("💡 TIP: Run with --auto flag for continuous monitoring:")
        print("   python dashboard.py --auto")