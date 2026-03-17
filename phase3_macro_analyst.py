# ============================================
# phase3_macro_analyst.py — Macro & Geopolitical Analyst
# Phase 3 of your Portfolio AI Agent
#
# What it does:
#   1. Fetches latest market news (India + Global)
#   2. Tracks FII/DII activity
#   3. Monitors global indices (US, Asia, Europe)
#   4. Gets commodity prices (Gold, Oil, USD/INR)
#   5. AI analyzes impact on YOUR portfolio
#
# Install: pip install feedparser beautifulsoup4
# ============================================

import requests
import json
import os
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()

# ============================================
# CONFIGURATION
# ============================================

# Your sectors (used for targeted analysis)
MY_SECTORS = ["IT", "Banking", "Auto", "Pharma", "FMCG"]

# News RSS feeds — free, no API key needed
NEWS_FEEDS = {
    "MoneyControl": "https://www.moneycontrol.com/rss/marketreports.xml",
    "ET Markets": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
    "LiveMint": "https://www.livemint.com/rss/markets",
}


# ============================================
# STEP 1: Fetch Market News
# ============================================

def fetch_news():
    """
    Fetches latest market news from multiple RSS feeds.
    RSS feeds are like news subscriptions — free and no login needed.
    """
    print("📰 Fetching latest market news...")
    
    all_news = []
    
    try:
        import feedparser
    except ImportError:
        print("   ⚠️ feedparser not installed. Run: pip install feedparser")
        return fetch_news_fallback()
    
    for source, url in NEWS_FEEDS.items():
        try:
            feed = feedparser.parse(url)
            entries = feed.entries[:5]  # Top 5 from each source
            
            for entry in entries:
                all_news.append({
                    "source": source,
                    "title": entry.get("title", ""),
                    "summary": entry.get("summary", entry.get("description", ""))[:200],
                    "link": entry.get("link", ""),
                    "published": entry.get("published", ""),
                })
            
            print(f"   ✅ {source}: {len(entries)} articles")
            
        except Exception as e:
            print(f"   ⚠️ {source} failed: {e}")
    
    if not all_news:
        return fetch_news_fallback()
    
    return all_news


def fetch_news_fallback():
    """
    Fallback: If RSS fails, use a simple web search approach.
    """
    print("   Using fallback news method...")
    
    keywords = [
        "Indian stock market today",
        "RBI monetary policy",
        "FII DII activity",
        "Nifty sensex today",
    ]
    
    news = []
    for kw in keywords:
        news.append({
            "source": "Search",
            "title": kw,
            "summary": f"Search for latest: {kw}",
            "link": f"https://www.google.com/search?q={kw.replace(' ', '+')}&tbm=nws",
            "published": datetime.now().strftime("%d %b %Y"),
        })
    
    return news


# ============================================
# STEP 2: Fetch Global Market Data
# ============================================

def fetch_global_indices():
    """
    Fetches major global index data using Yahoo Finance.
    This tells us how world markets are performing — which
    directly impacts Indian markets.
    """
    print("🌍 Fetching global market indices...")
    
    import yfinance as yf
    
    indices = {
        # Indian
        "NIFTY 50": "^NSEI",
        "SENSEX": "^BSESN",
        "BANK NIFTY": "^NSEBANK",
        # US
        "S&P 500": "^GSPC",
        "NASDAQ": "^IXIC",
        "DOW JONES": "^DJI",
        # Asian
        "NIKKEI (Japan)": "^N225",
        "HANG SENG (HK)": "^HSI",
        "SHANGHAI": "000001.SS",
        # European
        "FTSE 100 (UK)": "^FTSE",
        # Commodities
        "GOLD (USD/oz)": "GC=F",
        "CRUDE OIL (USD)": "CL=F",
        # Currency
        "USD/INR": "USDINR=X",
    }
    
    results = {}
    
    for name, ticker in indices.items():
        try:
            data = yf.Ticker(ticker)
            hist = data.history(period="2d")
            
            if len(hist) >= 1:
                current = round(hist["Close"].iloc[-1], 2)
                
                if len(hist) >= 2:
                    previous = hist["Close"].iloc[-2]
                    change = round(current - previous, 2)
                    change_pct = round((change / previous) * 100, 2)
                else:
                    change = 0
                    change_pct = 0
                
                results[name] = {
                    "price": current,
                    "change": change,
                    "change_pct": change_pct,
                }
        except:
            pass
    
    return results


def display_global_indices(indices):
    """Prints global indices in a clean format."""
    
    if not indices:
        print("   ⚠️ Could not fetch global indices")
        return
    
    print()
    print("  🌍 GLOBAL MARKET SNAPSHOT")
    print("  " + "─" * 50)
    
    categories = {
        "🇮🇳 India": ["NIFTY 50", "SENSEX", "BANK NIFTY"],
        "🇺🇸 US": ["S&P 500", "NASDAQ", "DOW JONES"],
        "🌏 Asia": ["NIKKEI (Japan)", "HANG SENG (HK)", "SHANGHAI"],
        "🇬🇧 Europe": ["FTSE 100 (UK)"],
        "📦 Commodities": ["GOLD (USD/oz)", "CRUDE OIL (USD)"],
        "💱 Currency": ["USD/INR"],
    }
    
    for cat_name, cat_indices in categories.items():
        print(f"\n  {cat_name}:")
        for idx_name in cat_indices:
            if idx_name in indices:
                d = indices[idx_name]
                icon = "🟢" if d["change_pct"] >= 0 else "🔴"
                sign = "+" if d["change_pct"] >= 0 else ""
                print(f"    {icon} {idx_name:<20} {d['price']:>10,.2f}  "
                      f"{sign}{d['change_pct']:.2f}%")
    
    print()


# ============================================
# STEP 3: Fetch FII/DII Activity
# ============================================

def fetch_fii_dii_data():
    """
    Fetches FII (Foreign) and DII (Domestic) institutional
    buying/selling activity. This is a KEY indicator:
    - FII buying = bullish signal (foreign money flowing in)
    - FII selling = bearish signal (foreign money leaving)
    - DII buying during FII selling = market support
    """
    print("🏛️ Fetching FII/DII activity...")
    
    # Note: Real FII/DII data requires NSDL scraping or paid APIs
    # We'll use a news-based approach and AI analysis
    
    fii_dii_context = """
    FII/DII Activity Analysis Points:
    - Check if FII are net buyers or sellers this week
    - Check if DII are providing support during FII selling
    - Track continuous selling/buying streaks (5+ days is significant)
    - FII selling > ₹2000 Cr/day is heavy selling
    - Watch for FII positions in index futures (indicates direction)
    
    This data will be analyzed along with news for market direction signals.
    """
    
    return fii_dii_context


# ============================================
# STEP 4: Sector Impact Mapping
# ============================================

def get_sector_impact_rules():
    """
    Pre-built rules for how global events affect Indian sectors.
    The AI uses these as context for better analysis.
    """
    
    rules = {
        "US Fed Rate Hike": {
            "negative": ["IT (export earnings hit)", "Banking (global liquidity tightens)"],
            "positive": ["Gold (safe haven)", "FMCG (domestic focus)"],
        },
        "Oil Price Rise": {
            "negative": ["OMCs (BPCL, HPCL, IOC)", "Airlines", "Paints", "Auto"],
            "positive": ["ONGC, Oil India", "Reliance (refining margins)"],
        },
        "Rupee Depreciation": {
            "negative": ["Oil importers", "Companies with USD debt"],
            "positive": ["IT companies (earn in USD)", "Pharma exporters"],
        },
        "China Tensions / Supply Chain Issues": {
            "negative": ["Companies dependent on China imports"],
            "positive": ["Defense stocks", "Make-in-India beneficiaries", "Electronics manufacturing"],
        },
        "RBI Rate Cut": {
            "positive": ["Banking", "Real Estate", "Auto", "NBFCs"],
            "negative": ["None significant"],
        },
        "Election / Political Uncertainty": {
            "negative": ["Overall market sentiment", "Infrastructure"],
            "positive": ["Gold", "FMCG (defensive)"],
        },
        "Global Recession Fears": {
            "negative": ["IT (US client spending)", "Metals", "Auto"],
            "positive": ["Pharma (defensive)", "FMCG", "Utilities"],
        },
    }
    
    return rules


# ============================================
# STEP 5: AI Macro Analysis
# ============================================

def run_macro_analysis(news, global_data, your_stocks=None):
    """
    Sends all collected data to Claude AI for a comprehensive
    macro analysis with impact on Indian market and YOUR portfolio.
    """
    
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        print("❌ Anthropic API key not found")
        return None
    
    # Prepare data for AI
    news_text = "\n".join([
        f"- [{n['source']}] {n['title']}: {n['summary']}"
        for n in news[:15]
    ])
    
    global_text = json.dumps(global_data, indent=2, default=str)
    sector_rules = json.dumps(get_sector_impact_rules(), indent=2)
    fii_context = fetch_fii_dii_data()
    
    stocks_text = ""
    if your_stocks:
        stocks_text = f"\nUSER'S PORTFOLIO STOCKS: {', '.join(your_stocks)}\n"
    
    prompt = f"""You are a senior macro strategist at a top Indian asset management company.
You have 25 years of experience analyzing how global events impact Indian markets.

TODAY'S DATE: {datetime.now().strftime('%d %B %Y')}

LATEST MARKET NEWS:
{news_text}

GLOBAL MARKET DATA:
{global_text}

SECTOR IMPACT RULES (your knowledge base):
{sector_rules}

FII/DII CONTEXT:
{fii_context}
{stocks_text}

Provide your daily macro analysis in this format:

📊 DAILY MACRO DIGEST
━━━━━━━━━━━━━━━━━━━━
Date: {datetime.now().strftime('%d %b %Y')}

🌍 GLOBAL SENTIMENT: [BULLISH / BEARISH / NEUTRAL]
Reason: [1-2 sentences]

🇮🇳 INDIA MARKET OUTLOOK: [BULLISH / BEARISH / CAUTIOUS]
Reason: [1-2 sentences]

📰 TOP 3 EVENTS THAT MATTER:
1. [Event] — Impact: [HIGH/MEDIUM/LOW]
   → Sectors affected: [list]
   → What to do: [action]

2. [Event] — Impact: [HIGH/MEDIUM/LOW]
   → Sectors affected: [list]
   → What to do: [action]

3. [Event] — Impact: [HIGH/MEDIUM/LOW]
   → Sectors affected: [list]
   → What to do: [action]

🏛️ FII/DII SIGNAL:
- FII trend: [buying/selling/mixed] — [interpretation]
- DII trend: [buying/selling/mixed] — [interpretation]
- Net signal: [what this means for market direction]

📈 SECTORS TO WATCH:
🟢 Bullish: [sectors and why]
🔴 Bearish: [sectors and why]
⚪ Neutral: [sectors]

💰 COMMODITIES & CURRENCY IMPACT:
- Gold: [trend and what it signals]
- Oil: [trend and impact on India]
- USD/INR: [trend and who benefits/suffers]

{"📋 IMPACT ON YOUR PORTFOLIO:" if your_stocks else ""}
{"For each of your stocks, briefly note if any macro event affects them." if your_stocks else ""}

🎯 ACTION ITEMS FOR TODAY:
1. [specific action]
2. [specific action]
3. [specific action]

⚠️ KEY RISK TO MONITOR THIS WEEK:
[Most important risk and what trigger to watch for]

Be specific. Use actual data from the indices provided. Don't be generic.
If US markets fell, say by how much and why it matters for India.
"""

    try:
        headers = {
            "x-api-key": api_key,
            "content-type": "application/json",
            "anthropic-version": "2023-06-01"
        }
        
        body = {
            "model": "claude-sonnet-4-20250514",
            "max_tokens": 3000,
            "messages": [{"role": "user", "content": prompt}]
        }
        
        print("🤖 AI Macro Strategist analyzing...")
        response = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers=headers,
            json=body,
            timeout=90
        )
        
        if response.status_code == 200:
            result = response.json()
            analysis = result["content"][0]["text"]
            return analysis
        else:
            error = response.json().get("error", {}).get("message", "Unknown")
            print(f"   ❌ AI error: {error}")
            return None
            
    except Exception as e:
        print(f"   ❌ Analysis failed: {e}")
        return None


# ============================================
# MAIN
# ============================================

def run_daily_digest(include_portfolio=True):
    """Run the complete daily macro analysis."""
    
    print()
    print("╔" + "═" * 58 + "╗")
    print("║" + " 🌍 MACRO & GEOPOLITICAL ANALYST — Phase 3 ".center(58) + "║")
    print("║" + f" {datetime.now().strftime('%I:%M %p, %d %b %Y')} ".center(58) + "║")
    print("╚" + "═" * 58 + "╝")
    print()
    
    # Step 1: Fetch news
    news = fetch_news()
    
    # Step 2: Fetch global indices
    global_data = fetch_global_indices()
    display_global_indices(global_data)
    
    # Step 3: Your stocks (for targeted analysis)
    your_stocks = None
    if include_portfolio:
        from phase2_stock_analyst import MY_STOCKS
        your_stocks = [s["name"] for s in MY_STOCKS]
    
    # Step 4: AI Analysis
    print("━" * 55)
    analysis = run_macro_analysis(news, global_data, your_stocks)
    
    if analysis:
        print()
        print(analysis)
        
        # Save report
        filename = f"data/macro_digest_{datetime.now().strftime('%Y%m%d')}.txt"
        with open(filename, "w", encoding="utf-8") as f:
            f.write(f"Macro Digest — {datetime.now().strftime('%d %b %Y %I:%M %p')}\n")
            f.write("=" * 60 + "\n\n")
            f.write(analysis)
        
        print(f"\n💾 Saved to {filename}")
    else:
        print("⚠️ AI analysis not available. Showing raw data only.")
    
    print()
    print("🏁 Macro analysis complete!")


if __name__ == "__main__":
    run_daily_digest()
