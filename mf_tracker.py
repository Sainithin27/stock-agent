# ============================================
# mf_tracker.py — Mutual Fund Portfolio Tracker
# Uses free MFAPI.in to get live NAV data.
# You enter your MF holdings once below.
# ============================================

import requests
import pandas as pd
from datetime import datetime

# ============================================
# 📝 ENTER YOUR MUTUAL FUND HOLDINGS BELOW
# ============================================
# To find your fund's code:
#   1. Go to: https://www.mfapi.in
#   2. Search for your fund name
#   3. Copy the scheme code (number)
#
# Example entry:
#   {"code": "119551", "name": "SBI Blue Chip Fund",
#    "units": 150.5, "buy_nav": 65.20}
#
# "units" = number of units you own (check Groww app)
# "buy_nav" = your average purchase NAV (check Groww app)
# ============================================

MY_MUTUAL_FUNDS = [
    # ---- REPLACE THESE WITH YOUR ACTUAL FUNDS ----
    {
        "code": "119551",
        "name": "SBI Bluechip Fund - Direct Growth",
        "units": 100.00,
        "buy_nav": 72.50,
    },
    {
        "code": "120503",
        "name": "Axis Long Term Equity Fund - Direct Growth",
        "units": 200.00,
        "buy_nav": 55.00,
    },
    # Add more funds here following the same format:
    # {
    #     "code": "SCHEME_CODE",
    #     "name": "Fund Name",
    #     "units": YOUR_UNITS,
    #     "buy_nav": YOUR_AVG_BUY_NAV,
    # },
]


def fetch_nav(scheme_code):
    """
    Fetches the latest NAV for a mutual fund scheme.
    Uses the free MFAPI.in API — no key needed!
    """
    try:
        url = f"https://api.mfapi.in/mf/{scheme_code}"
        response = requests.get(url, timeout=10)
        
        if response.status_code == 200:
            data = response.json()
            latest = data["data"][0]  # First entry = latest NAV
            return {
                "nav": float(latest["nav"]),
                "date": latest["date"],
            }
    except Exception as e:
        print(f"   ⚠️  Error fetching NAV for {scheme_code}: {e}")
    
    return None


def track_mutual_funds():
    """
    Fetches live NAV for all your funds and shows P&L.
    """
    
    if not MY_MUTUAL_FUNDS:
        print("   ℹ️  No mutual funds configured.")
        print("   Open mf_tracker.py and add your funds!")
        return
    
    print("🏦 Fetching Mutual Fund NAVs...")
    print()
    
    rows = []
    
    for fund in MY_MUTUAL_FUNDS:
        nav_data = fetch_nav(fund["code"])
        
        if nav_data:
            current_nav = nav_data["nav"]
            nav_date = nav_data["date"]
            units = fund["units"]
            buy_nav = fund["buy_nav"]
            
            invested = round(units * buy_nav, 2)
            current = round(units * current_nav, 2)
            pnl = round(current - invested, 2)
            pnl_pct = round((pnl / invested) * 100, 2) if invested > 0 else 0
            
            icon = "🟢" if pnl >= 0 else "🔴"
            sign = "+" if pnl >= 0 else ""
            
            rows.append({
                "Fund": fund["name"][:35],
                "Units": units,
                "Buy NAV": buy_nav,
                "Current NAV": current_nav,
                "Invested ₹": invested,
                "Current ₹": current,
                "P&L ₹": pnl,
                "P&L %": pnl_pct,
            })
            
            print(f"  {icon} {fund['name'][:35]}")
            print(f"     Units: {units} | Buy NAV: ₹{buy_nav} | "
                  f"Now: ₹{current_nav} (as of {nav_date})")
            print(f"     Invested: ₹{invested:,.2f} | "
                  f"Current: ₹{current:,.2f} | "
                  f"P&L: {sign}₹{pnl:,.2f} ({sign}{pnl_pct}%)")
            print()
        else:
            print(f"  ⚠️  {fund['name']} — Could not fetch NAV")
            print()
    
    # Totals
    if rows:
        total_invested = sum(r["Invested ₹"] for r in rows)
        total_current = sum(r["Current ₹"] for r in rows)
        total_pnl = total_current - total_invested
        total_pct = round((total_pnl / total_invested) * 100, 2) if total_invested > 0 else 0
        icon = "🟢" if total_pnl >= 0 else "🔴"
        sign = "+" if total_pnl >= 0 else ""
        
        print("-" * 60)
        print(f"  💼 MF Invested:   ₹{total_invested:,.2f}")
        print(f"  📈 MF Current:    ₹{total_current:,.2f}")
        print(f"  {icon} MF P&L:        {sign}₹{total_pnl:,.2f} ({sign}{total_pct}%)")
        print()
        
        # Save CSV
        try:
            df = pd.DataFrame(rows)
            df.to_csv("data/mf_snapshot.csv", index=False)
            print("  💾 Saved to data/mf_snapshot.csv")
        except Exception as e:
            print(f"  ⚠️  CSV save error: {e}")
    
    return rows


# Run directly
if __name__ == "__main__":
    print()
    print("🏦 MUTUAL FUND TRACKER")
    print("=" * 50)
    print()
    track_mutual_funds()
    print()
    print("📌 To update your funds, edit MY_MUTUAL_FUNDS")
    print("   list at the top of mf_tracker.py")