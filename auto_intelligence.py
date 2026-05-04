# ============================================
# auto_intelligence.py — Autonomous Market Intelligence v2
#
# FULLY AUTOMATED — Runs 24/7 in Railway cloud.
# NSE/BSE hours: Mon–Fri  9:15 AM – 3:30 PM IST
#
# SCHEDULE (IST → UTC conversion, Mon–Fri only):
#
#   09:00 AM IST → 03:30 AM UTC  Pre-market brief
#     Scans: global cues, geopolitical, all news feeds,
#     BSE/NSE filings, sector impact, portfolio status,
#     top stock picks — all ready before market opens.
#
#   09:30 AM IST → 04:00 AM UTC  Post-opening scan
#     First 15 min after open settled. Checks which stocks
#     are moving, WHY (news vs institutions), portfolio
#     holdings check, new buy recommendations.
#
#   11:45 AM IST → 06:15 AM UTC  Mid-morning check
#     Market 2.5 hrs in. Nifty pulse + portfolio movers
#     (>3% moves flagged). Quick situational awareness.
#
#   01:00 PM IST → 07:30 AM UTC  Mid-day scan
#     Only fires if strong signals (score ≥ 5) detected.
#
#   03:00 PM IST → 09:30 AM UTC  Pre-close check
#     30 min before market close. Full portfolio snapshot,
#     exit alerts (down >2% or up >4%), watchlist status.
#
#   03:30 PM IST → 10:00 AM UTC  End-of-day summary
#     Full portfolio P&L, day performance, tomorrow's picks.
#
# ON DEMAND (via Telegram):
#   /analyze RELIANCE  — Full 6-layer institutional + Claude AI
#   /analyze tata power — Plain names work too
#   /brief             — Trigger pre-market brief now
#   /postscan          — Trigger post-opening scan now
#   /watchlist SYMBOL  — Add stock to personal watchlist
#   /wbuy SYMBOL PRICE — Mark a buy from recommendation
#   /wpositions        — See all your tracked watchlist buys
#   /price TCS         — Live price
#   /buy /sell /trades — Paper trading
#
# DEPLOY: Railway reads Procfile -> worker: python auto_intelligence.py
# TIMEZONE: Schedule times in UTC (IST - 5:30). Railway = UTC.
#
# GERMAN TIME REFERENCE (for your info only):
#   CET  (winter, UTC+1): IST 9:00 = DE 4:30 AM
#   CEST (summer, UTC+2): IST 9:00 = DE 5:30 AM
#   Railway always runs UTC regardless of your local time.
# ============================================

import os
import sys
import json
import time
import asyncio
import logging
import threading
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
import schedule
import requests
import numpy as np

load_dotenv()

import yfinance as yf
import pandas as pd

try:
    import ta
    from ta.trend import MACD, EMAIndicator, SMAIndicator, ADXIndicator, CCIIndicator
    from ta.momentum import RSIIndicator, StochasticOscillator, WilliamsRIndicator, ROCIndicator
    from ta.volatility import BollingerBands, AverageTrueRange
    from ta.volume import OnBalanceVolumeIndicator, MFIIndicator, ChaikinMoneyFlowIndicator
except ImportError:
    print("❌ Run: pip install ta")
    sys.exit(1)

try:
    import feedparser
except ImportError:
    feedparser = None

try:
    from telegram import Update, Bot
    from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters
    from telegram.constants import ParseMode
except ImportError:
    print("❌ Run: pip install python-telegram-bot")
    sys.exit(1)

try:
    from db import db
    DB_OK = db.is_connected()
except:
    DB_OK = False

try:
    from portfolio_db import (get_portfolio, upsert_holding, save_recommendation,
                               get_open_recommendations, resolve_recommendation,
                               get_performance_stats, sync_from_groww)
    PORTFOLIO_DB_OK = True
except ImportError:
    PORTFOLIO_DB_OK = False
    def get_portfolio(): return []
    def save_recommendation(*a, **k): return None
    def get_performance_stats(): return None
    def sync_from_groww(): return []

try:
    from angel_data import get_ltp, get_quote, get_historical, is_angel_active, angel_status_line
    ANGEL_OK = True
except ImportError:
    ANGEL_OK = False
    def get_ltp(s): return None
    def get_quote(s): return None
    def get_historical(s, days=250): return pd.DataFrame()
    def is_angel_active(): return False
    def angel_status_line(): return "⚠️ angel_data.py not found"

try:
    from nse_data import (get_option_chain, get_nifty_pcr, get_sector_performance,
                          get_stock_sector, STOCK_SECTOR)
    NSE_DATA_OK = True
except ImportError:
    NSE_DATA_OK = False
    def get_option_chain(s): return None
    def get_nifty_pcr(): return None
    def get_sector_performance(): return {}
    def get_stock_sector(s): return None

# ============================================
# CONFIG
# ============================================

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID   = os.getenv("TELEGRAM_CHAT_ID")
ANTHROPIC_KEY = os.getenv("ANTHROPIC_API_KEY")

if not BOT_TOKEN or not CHAT_ID:
    print("❌ Need TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env")
    sys.exit(1)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger(__name__)

# Stores last set of recommendations so user can buy by number
LAST_RECOMMENDATIONS = []  # list of dicts: {num, symbol, price, sl, t1, t2, type, hold}
# Conversation state for interactive buy flow
PENDING_TRADES = {}  # chat_id → {step, symbol, price, rec}

# ============================================
# STOCK UNIVERSE
# ============================================

NIFTY_50 = [
    "RELIANCE.NS","TCS.NS","INFY.NS","HDFCBANK.NS","ICICIBANK.NS",
    "HINDUNILVR.NS","ITC.NS","SBIN.NS","BHARTIARTL.NS","KOTAKBANK.NS",
    "LT.NS","AXISBANK.NS","ASIANPAINT.NS","MARUTI.NS","TITAN.NS",
    "SUNPHARMA.NS","BAJFINANCE.NS","WIPRO.NS","HCLTECH.NS",
    "ULTRACEMCO.NS","NTPC.NS","POWERGRID.NS","ONGC.NS","COALINDIA.NS",
    "JSWSTEEL.NS","TATASTEEL.NS","TECHM.NS","INDUSINDBK.NS",
    "M&M.NS","NESTLEIND.NS","DRREDDY.NS","CIPLA.NS","DIVISLAB.NS",
    "APOLLOHOSP.NS","EICHERMOT.NS","BPCL.NS","GRASIM.NS",
    "BRITANNIA.NS","TATACONSUM.NS","HINDALCO.NS","ADANIENT.NS","ADANIPORTS.NS",
]

MIDCAP_ACTIVE = [
    "TATAPOWER.NS","IRFC.NS","IREDA.NS","SUZLON.NS","ADANIPOWER.NS",
    "JSWENERGY.NS","PNB.NS","BANKBARODA.NS","ZOMATO.NS","BSE.NS",
    "HAL.NS","BEL.NS","BHEL.NS","RVNL.NS","IRCTC.NS",
    "TRENT.NS","DMART.NS","POLYCAB.NS","PERSISTENT.NS",
    "NHPC.NS","SJVN.NS","RECLTD.NS","PFC.NS","GAIL.NS",
    "VEDL.NS","JINDALSTEL.NS","DLF.NS","TATATECH.NS",
    "TATAMOTOR.NS","SWIGGY.NS","MANKIND.NS","CHOLAFIN.NS",
]

ALL_STOCKS = NIFTY_50 + MIDCAP_ACTIVE

# Full name → ticker mapping (accepts plain English names)
NAME_TO_TICKER = {
    "RELIANCE":"RELIANCE.NS","TCS":"TCS.NS","INFOSYS":"INFY.NS","INFY":"INFY.NS",
    "HDFC":"HDFCBANK.NS","HDFCBANK":"HDFCBANK.NS","ICICI":"ICICIBANK.NS",
    "ICICIBANK":"ICICIBANK.NS","SBI":"SBIN.NS","SBIN":"SBIN.NS",
    "TATAMOTORS":"TATAMOTOR.NS","TATAMOTOR":"TATAMOTOR.NS",
    "TATAPOWER":"TATAPOWER.NS","TATA POWER":"TATAPOWER.NS",
    "ADANIPOWER":"ADANIPOWER.NS","ADANI POWER":"ADANIPOWER.NS",
    "ADANIGREEN":"ADANIGREEN.NS","ADANI GREEN":"ADANIGREEN.NS",
    "WIPRO":"WIPRO.NS","AIRTEL":"BHARTIARTL.NS","BHARTIAIRTEL":"BHARTIARTL.NS",
    "MAHINDRA":"M&M.NS","M&M":"M&M.NS","SUZLON":"SUZLON.NS",
    "BSE":"BSE.NS","ZOMATO":"ZOMATO.NS","SWIGGY":"SWIGGY.NS",
    "PAYTM":"PAYTM.NS","POWERGRID":"POWERGRID.NS","POWER GRID":"POWERGRID.NS",
    "HAL":"HAL.NS","BEL":"BEL.NS","BAJAJFINANCE":"BAJFINANCE.NS",
    "BAJFINANCE":"BAJFINANCE.NS","BAJAJ FINANCE":"BAJFINANCE.NS",
    "SUNPHARMA":"SUNPHARMA.NS","SUN PHARMA":"SUNPHARMA.NS",
    "MARUTI":"MARUTI.NS","TITAN":"TITAN.NS","ITC":"ITC.NS",
    "RVNL":"RVNL.NS","IRFC":"IRFC.NS","IREDA":"IREDA.NS",
    "NTPC":"NTPC.NS","ONGC":"ONGC.NS","COALINDIA":"COALINDIA.NS",
    "COAL INDIA":"COALINDIA.NS","LT":"LT.NS","LARSEN":"LT.NS",
    "AXISBANK":"AXISBANK.NS","AXIS BANK":"AXISBANK.NS",
    "KOTAKBANK":"KOTAKBANK.NS","KOTAK":"KOTAKBANK.NS",
    "HCLTECH":"HCLTECH.NS","HCL":"HCLTECH.NS","TECHM":"TECHM.NS",
    "TECH MAHINDRA":"TECHM.NS","DRREDDY":"DRREDDY.NS","DR REDDY":"DRREDDY.NS",
    "CIPLA":"CIPLA.NS","DIVISLAB":"DIVISLAB.NS","DIVI":"DIVISLAB.NS",
    "APOLLOHOSP":"APOLLOHOSP.NS","APOLLO":"APOLLOHOSP.NS",
    "JSWSTEEL":"JSWSTEEL.NS","JSW STEEL":"JSWSTEEL.NS",
    "TATASTEEL":"TATASTEEL.NS","TATA STEEL":"TATASTEEL.NS",
    "HINDALCO":"HINDALCO.NS","VEDL":"VEDL.NS","VEDANTA":"VEDL.NS",
    "DLF":"DLF.NS","IRCTC":"IRCTC.NS","BHEL":"BHEL.NS",
    "PNB":"PNB.NS","BANKBARODA":"BANKBARODA.NS","BANK OF BARODA":"BANKBARODA.NS",
    "NHPC":"NHPC.NS","SJVN":"SJVN.NS","RECLTD":"RECLTD.NS","REC":"RECLTD.NS",
    "PFC":"PFC.NS","GAIL":"GAIL.NS","JSWENERGY":"JSWENERGY.NS",
    "JSW ENERGY":"JSWENERGY.NS","TRENT":"TRENT.NS","DMART":"DMART.NS",
    "POLYCAB":"POLYCAB.NS","PERSISTENT":"PERSISTENT.NS","CHOLAFIN":"CHOLAFIN.NS",
    "CHOLA":"CHOLAFIN.NS","MANKIND":"MANKIND.NS","TATATECH":"TATATECH.NS",
    "TATA TECH":"TATATECH.NS","HAL":"HAL.NS","HINDUSTAN AERONAUTICS":"HAL.NS",
    "ADANIENT":"ADANIENT.NS","ADANIPORTS":"ADANIPORTS.NS","ADANI PORTS":"ADANIPORTS.NS",
    "ASIANPAINT":"ASIANPAINT.NS","ASIAN PAINTS":"ASIANPAINT.NS",
    "ULTRACEMCO":"ULTRACEMCO.NS","ULTRATECH":"ULTRACEMCO.NS",
    "HINDUNILVR":"HINDUNILVR.NS","HUL":"HINDUNILVR.NS",
    "NESTLEIND":"NESTLEIND.NS","NESTLE":"NESTLEIND.NS",
    "EICHERMOT":"EICHERMOT.NS","EICHER":"EICHERMOT.NS","ROYAL ENFIELD":"EICHERMOT.NS",
    "BPCL":"BPCL.NS","GRASIM":"GRASIM.NS","BRITANNIA":"BRITANNIA.NS",
    "TATACONSUM":"TATACONSUM.NS","TATA CONSUMER":"TATACONSUM.NS",
    "INDUSINDBK":"INDUSINDBK.NS","INDUSIND":"INDUSINDBK.NS",
}

# ============================================
# YOUR ACTUAL PORTFOLIO  (Groww, 14-Mar-2026)
# Update avg price when you buy/sell.
# ============================================

MY_PORTFOLIO = [
    {"symbol": "ADANIGREEN.NS",  "name": "Adani Green Energy",       "qty": 4,   "avg": 2240.70},
    {"symbol": "ADANIPORTS.NS",  "name": "Adani Ports & SEZ",         "qty": 3,   "avg": 828.25},
    {"symbol": "ADANIPOWER.NS",  "name": "Adani Power",               "qty": 100, "avg": 69.75},
    {"symbol": "JSWENERGY.NS",   "name": "JSW Energy",                "qty": 11,  "avg": 739.03},
    {"symbol": "KPIGREEN.NS",    "name": "KPI Green Energy",          "qty": 37,  "avg": 558.61},
    {"symbol": "NTPC.NS",        "name": "NTPC Ltd",                  "qty": 1,   "avg": 429.75},
    {"symbol": "TATAPOWER.NS",   "name": "Tata Power",                "qty": 19,  "avg": 140.10},
    {"symbol": "SUZLON.NS",      "name": "Suzlon Energy",             "qty": 53,  "avg": 70.26},
    {"symbol": "IREDA.NS",       "name": "Indian Renewable Energy",   "qty": 20,  "avg": 121.38},
    {"symbol": "POWERGRID.NS",   "name": "Power Grid Corp",           "qty": 15,  "avg": 239.60},
    {"symbol": "TATAMOTORS.NS",  "name": "Tata Motors",               "qty": 17,  "avg": 264.29},
    {"symbol": "M&M.NS",         "name": "Mahindra & Mahindra",       "qty": 5,   "avg": 3070.35},
    {"symbol": "ZOMATO.NS",      "name": "Eternal (Zomato)",          "qty": 100, "avg": 240.69},
    {"symbol": "SWIGGY.NS",      "name": "Swiggy",                    "qty": 20,  "avg": 508.75},
    {"symbol": "PAYTM.NS",       "name": "One97 (Paytm)",             "qty": 1,   "avg": 1108.00},
    {"symbol": "ZAGGLE.NS",      "name": "Zaggle Prepaid",            "qty": 20,  "avg": 354.00},
    {"symbol": "PNB.NS",         "name": "Punjab National Bank",      "qty": 10,  "avg": 86.15},
    {"symbol": "JMFINANCIL.NS",  "name": "JM Financial",              "qty": 45,  "avg": 124.60},
    {"symbol": "BSE.NS",         "name": "BSE Ltd",                   "qty": 3,   "avg": 1558.25},
    {"symbol": "BLISSGVS.NS",    "name": "Bliss GVS Pharma",          "qty": 5,   "avg": 181.40},
    {"symbol": "BLUEJET.NS",     "name": "Blue Jet Healthcare",       "qty": 14,  "avg": 714.55},
    {"symbol": "BIGBLOC.NS",     "name": "Bigbloc Construction",      "qty": 34,  "avg": 136.00},
    {"symbol": "RVNL.NS",        "name": "Rail Vikas Nigam",          "qty": 20,  "avg": 316.80},
    {"symbol": "SCI.NS",         "name": "Shipping Corp of India",    "qty": 25,  "avg": 232.24},
    {"symbol": "IRFC.NS",        "name": "Indian Railway Finance",    "qty": 14,  "avg": 76.90},
    {"symbol": "IOC.NS",         "name": "Indian Oil Corp",           "qty": 10,  "avg": 169.25},
    {"symbol": "TATATECH.NS",    "name": "Tata Technologies",         "qty": 30,  "avg": 500.00},
    {"symbol": "WAAREE.NS",      "name": "Waaree Energies",           "qty": 3,   "avg": 3113.35},
    {"symbol": "BLS.NS",         "name": "BLS International",         "qty": 10,  "avg": 402.60},
    {"symbol": "NSDL.NS",        "name": "NSDL",                      "qty": 5,   "avg": 1284.75},
    {"symbol": "CONCORDENV.NS",  "name": "Concord Enviro Systems",    "qty": 10,  "avg": 701.00},
]

PORTFOLIO_INVESTED = 226938.67   # Update when you trade


def get_active_portfolio():
    """Returns portfolio from Supabase if available, else hardcoded MY_PORTFOLIO."""
    if PORTFOLIO_DB_OK:
        db_holdings = get_portfolio()
        if db_holdings:
            # Convert Supabase format to MY_PORTFOLIO format
            return [
                {
                    "symbol": f"{h['symbol']}.NS",
                    "name":   h.get("name", h["symbol"]),
                    "qty":    h.get("qty", 0),
                    "avg":    float(h.get("avg_price", 0)),
                }
                for h in db_holdings if h.get("qty", 0) > 0
            ]
    return MY_PORTFOLIO  # fallback to hardcoded


# ============================================
# WATCHLIST TRACKING
# When the bot recommends a stock and you say "I'll buy this",
# type /wbuy SYMBOL PRICE  — it saves here and checks every 15 min.
# Storage: data/watchlist_buys.json
# ============================================

# Nifty benchmark cache (refreshed hourly)
_NIFTY_CACHE = {"data": None, "ts": 0}

def _get_nifty_close():
    """Returns Nifty 50 close series, cached for 1 hour."""
    global _NIFTY_CACHE
    now_ts = time.time()
    if _NIFTY_CACHE["data"] is None or now_ts - _NIFTY_CACHE["ts"] > 3600:
        try:
            nf = yf.download("^NSEI", period="60d", interval="1d", progress=False)
            if isinstance(nf.columns, pd.MultiIndex):
                nf.columns = nf.columns.get_level_values(0)
            _NIFTY_CACHE["data"] = nf["Close"]
            _NIFTY_CACHE["ts"]   = now_ts
        except: pass
    return _NIFTY_CACHE["data"]

# Sector performance cache (refreshed every 30 min)
_SECTOR_CACHE = {"data": {}, "ts": 0}

def _get_sector_data():
    """Returns sector performance dict, cached 30 min."""
    global _SECTOR_CACHE
    if time.time() - _SECTOR_CACHE["ts"] < 1800 and _SECTOR_CACHE["data"]:
        return _SECTOR_CACHE["data"]
    data = get_sector_performance()
    if data:
        _SECTOR_CACHE = {"data": data, "ts": time.time()}
    return _SECTOR_CACHE["data"]

WATCHLIST_FILE = "data/watchlist_buys.json"

def _load_watchlist():
    try:
        os.makedirs("data", exist_ok=True)
        if os.path.exists(WATCHLIST_FILE):
            with open(WATCHLIST_FILE, "r") as f:
                return json.load(f)
    except:
        pass
    return []

def _save_watchlist(items):
    try:
        os.makedirs("data", exist_ok=True)
        with open(WATCHLIST_FILE, "w") as f:
            json.dump(items, f, indent=2)
    except Exception as e:
        logger.error(f"Watchlist save error: {e}")

def add_watchlist_buy(symbol, buy_price, sl=None, target=None, trade_type="SWING", reason=""):
    """Add a stock to the watchlist tracker after user decides to buy."""
    ticker = resolve_ticker(symbol)
    clean  = ticker.replace(".NS", "")
    items  = _load_watchlist()
    # avoid duplicates
    items = [i for i in items if i["symbol"] != clean]
    entry = {
        "symbol":     clean,
        "ticker":     ticker,
        "buy_price":  buy_price,
        "sl":         sl,
        "target":     target,
        "type":       trade_type,
        "reason":     reason,
        "added_ist":  now_ist().strftime("%d %b %Y %I:%M %p"),
        "status":     "WATCHING",   # WATCHING → HIT_TARGET / HIT_SL / MANUAL_EXIT
        "peak":       buy_price,
    }
    items.append(entry)
    _save_watchlist(items)
    return entry

def check_watchlist_positions():
    """
    Called every 15 min during market hours.
    Fetches live price for each watchlist position.
    Sends alert if SL hit, target hit, or +5% move.
    """
    items = _load_watchlist()
    if not items:
        return
    active = [i for i in items if i["status"] == "WATCHING"]
    if not active:
        return

    alerts = []
    updated = False

    for pos in active:
        try:
            # Try Angel One live price first; fall back to yfinance if unavailable
            symbol_clean = pos["ticker"].replace(".NS", "").replace(".BO", "")
            ltp = get_ltp(symbol_clean)
            if ltp is None:
                d = yf.download(pos["ticker"], period="1d", interval="1m", progress=False)
                if isinstance(d.columns, pd.MultiIndex):
                    d.columns = d.columns.get_level_values(0)
                if d.empty:
                    continue
                ltp = float(d["Close"].iloc[-1])
            bp  = float(pos["buy_price"])
            chg = round((ltp - bp) / bp * 100, 2)

            # Update peak
            if ltp > float(pos.get("peak", bp)):
                pos["peak"] = ltp
                updated = True

            sl  = pos.get("sl")
            tgt = pos.get("target")
            sym = pos["symbol"]

            # Target hit
            if tgt and ltp >= float(tgt):
                pos["status"] = "HIT_TARGET"
                updated = True
                alerts.append(
                    f"🎯 TARGET HIT: {sym}\n"
                    f"  Bought @ Rs{bp:.0f} → Now Rs{ltp:.0f} (+{chg:.1f}%)\n"
                    f"  Target was Rs{tgt:.0f} ✅\n"
                    f"  Book profit: /sell {sym} {ltp:.0f}"
                )
            # SL hit
            elif sl and ltp <= float(sl):
                pos["status"] = "HIT_SL"
                updated = True
                alerts.append(
                    f"🛑 STOP LOSS HIT: {sym}\n"
                    f"  Bought @ Rs{bp:.0f} → Now Rs{ltp:.0f} ({chg:.1f}%)\n"
                    f"  SL was Rs{sl:.0f}\n"
                    f"  Exit now to limit loss: /sell {sym} {ltp:.0f}"
                )
            # Big move alert (+5% unrealised gain)
            elif chg >= 5 and not pos.get("alerted_5pct"):
                pos["alerted_5pct"] = True
                updated = True
                alerts.append(
                    f"🚀 UP +{chg:.1f}%: {sym} @ Rs{ltp:.0f}\n"
                    f"  Bought @ Rs{bp:.0f}. Consider partial profit or raise SL."
                )
            # Down -3% warning
            elif chg <= -3 and not pos.get("alerted_down3"):
                pos["alerted_down3"] = True
                updated = True
                alerts.append(
                    f"⚠️ DOWN {chg:.1f}%: {sym} @ Rs{ltp:.0f}\n"
                    f"  Bought @ Rs{bp:.0f}. Watch your SL at Rs{sl:.0f if sl else 'not set'}."
                )
        except:
            continue

    if updated:
        _save_watchlist(items)

    for alert in alerts:
        send_telegram_plain(alert)

# News sources — Indian finance RSS feeds
NEWS_FEEDS = {
    "MoneyControl": "https://www.moneycontrol.com/rss/marketreports.xml",
    "ET Markets":   "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
    "LiveMint":     "https://www.livemint.com/rss/markets",
    "BSE India":    "https://www.bseindia.com/xml-data/corpfiling/AttachLive/rss.xml",
    "NSE India":    "https://www1.nseindia.com/content/RSS/latest_announcements.xml",
}

# Geopolitical / macro event keywords → sector impact mapping
GEO_SECTOR_MAP = {
    "us fed rate":      {"bullish": ["IT","Pharma","Export"], "bearish": ["Real Estate","NBFC","Auto"]},
    "oil price":        {"bullish": ["OMC","Tyre","Aviation-neg"], "bearish": ["Paint","Aviation","Chemicals"]},
    "rupee fall":       {"bullish": ["IT","Pharma","Textile"], "bearish": ["Auto","Chemicals","Metal"]},
    "china tension":    {"bullish": ["Pharma","Chemicals","Defence"], "bearish": ["Electronics","EV"]},
    "rbi rate":         {"bullish": ["Bank","Real Estate","Auto"], "bearish": ["Fixed Income"]},
    "election":         {"bullish": ["Infrastructure","Defence","PSU"], "bearish": []},
    "inflation":        {"bullish": ["Metal","Oil","FMCG-neg"], "bearish": ["Consumer Durables","Auto"]},
    "recession":        {"bullish": ["FMCG","Pharma","IT-neg"], "bearish": ["Metal","Auto","Real Estate"]},
    "ukraine":          {"bullish": ["Defence","Oil"], "bearish": ["Aviation","Fertilizer"]},
    "pakistan":         {"bullish": ["Defence","Aerospace"], "bearish": []},
    "iran":             {"bullish": ["Oil","Defence"], "bearish": ["Aviation","Chemicals"]},
    "tariff":           {"bullish": ["Domestic IT","Pharma"], "bearish": ["Export","Auto"]},
    "monsoon":          {"bullish": ["FMCG","Agri","Tractor"], "bearish": []},
    "budget":           {"bullish": ["Infrastructure","PSU","Defence"], "bearish": ["Luxury","Import"]},
}


# ============================================
# HELPERS
# ============================================

def now_ist():
    """Current time in IST."""
    return datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)


def now_german():
    """Returns (german_datetime, label) — auto-detects CET vs CEST by month.
    CEST (summer, UTC+2): April–October  → IST - 3h30m
    CET  (winter, UTC+1): November–March → IST - 4h30m
    """
    ist = now_ist()
    if 4 <= ist.month <= 10:
        return ist - timedelta(hours=3, minutes=30), "CEST"
    else:
        return ist - timedelta(hours=4, minutes=30), "CET"


def is_trading_day():
    """True only Mon–Fri IST."""
    return now_ist().weekday() < 5


def send_telegram(text, parse_mode="Markdown"):
    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
        chunks = [text[i:i+4000] for i in range(0, len(text), 4000)]
        for chunk in chunks:
            requests.post(url, json={"chat_id": CHAT_ID, "text": chunk,
                                     "parse_mode": parse_mode}, timeout=30)
            time.sleep(0.5)
    except Exception as e:
        logger.error(f"Telegram error: {e}")


def send_telegram_plain(text):
    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
        chunks = [text[i:i+4000] for i in range(0, len(text), 4000)]
        for chunk in chunks:
            requests.post(url, json={"chat_id": CHAT_ID, "text": chunk}, timeout=30)
            time.sleep(0.5)
    except Exception as e:
        logger.error(f"Telegram error: {e}")


def resolve_ticker(symbol_input):
    """Convert any stock name/alias to a .NS ticker string."""
    s = symbol_input.strip().upper()
    # direct map
    if s in NAME_TO_TICKER:
        return NAME_TO_TICKER[s]
    # already has .NS
    if s.endswith(".NS"):
        return s
    # fallback: append .NS
    return f"{s}.NS"


def _safe(val):
    """Return val if it's a valid float, else None."""
    try:
        if val is None or pd.isna(val):
            return None
        return float(val)
    except:
        return None


def calculate_position_size(price, sl, capital_options=None):
    """
    Calculate position sizing math for a trade.
    Shows how many shares to buy for different risk amounts.

    Args:
        price: entry price
        sl: stop loss price
        capital_options: list of capital amounts to calculate for
    Returns: dict with sizing info
    """
    if capital_options is None:
        capital_options = [5000, 10000, 25000, 50000]

    risk_per_share = abs(price - sl)
    risk_pct = round(risk_per_share / price * 100, 2) if price > 0 else 0

    sizing = []
    for capital in capital_options:
        if risk_per_share > 0:
            qty = int(capital / risk_per_share)  # shares to risk that capital on SL
            qty = max(1, qty)
            total_inv = round(qty * price, 0)
            actual_risk = round(qty * risk_per_share, 0)
            sizing.append({
                "risk_capital": capital,
                "qty": qty,
                "total_investment": total_inv,
                "actual_risk": actual_risk,
            })

    return {
        "price": price,
        "sl": sl,
        "risk_per_share": round(risk_per_share, 2),
        "risk_pct": risk_pct,
        "sizing": sizing,
    }


def compute_indicators(df):
    """Add 20+ technical indicators to a daily OHLCV dataframe."""
    if len(df) < 20:
        return df

    close  = df["Close"]
    high   = df["High"]
    low    = df["Low"]
    volume = df["Volume"]

    # Trend
    df["EMA_9"]   = EMAIndicator(close, 9).ema_indicator()
    df["EMA_21"]  = EMAIndicator(close, 21).ema_indicator()
    df["SMA_50"]  = SMAIndicator(close, 50).sma_indicator()
    df["SMA_200"] = close.rolling(200).mean()

    # Momentum
    df["RSI"]   = RSIIndicator(close, 14).rsi()
    df["RSI_7"] = RSIIndicator(close, 7).rsi()

    macd = MACD(close)
    df["MACD"]      = macd.macd()
    df["MACD_Sig"]  = macd.macd_signal()
    df["MACD_Hist"] = macd.macd_diff()

    stoch = StochasticOscillator(high, low, close)
    df["STOCH_K"] = stoch.stoch()
    df["STOCH_D"] = stoch.stoch_signal()

    df["WILLR"] = WilliamsRIndicator(high, low, close).williams_r()

    adx = ADXIndicator(high, low, close)
    df["ADX"]    = adx.adx()
    df["ADX_POS"] = adx.adx_pos()
    df["ADX_NEG"] = adx.adx_neg()

    try:
        df["ROC"]  = ROCIndicator(close, 12).roc()
        df["CCI"]  = CCIIndicator(high, low, close).cci()
    except:
        pass

    # Volatility
    bb = BollingerBands(close)
    df["BB_UP"]    = bb.bollinger_hband()
    df["BB_LOW"]   = bb.bollinger_lband()
    df["BB_MID"]   = bb.bollinger_mavg()
    df["BB_WIDTH"] = bb.bollinger_wband()
    df["ATR"]      = AverageTrueRange(high, low, close).average_true_range()

    # Volume
    df["VOL_AVG"]   = volume.rolling(20).mean()
    df["VOL_RATIO"] = volume / df["VOL_AVG"].replace(0, np.nan)
    df["OBV"]       = OnBalanceVolumeIndicator(close, volume).on_balance_volume()
    if len(df) >= 20:
        df["MFI"] = MFIIndicator(high, low, close, volume, 14).money_flow_index()
        df["CMF"] = ChaikinMoneyFlowIndicator(high, low, close, volume).chaikin_money_flow()

    # Pivot Points (classic, using previous day H/L/C)
    pivot        = (df["High"].shift(1) + df["Low"].shift(1) + df["Close"].shift(1)) / 3
    df["PIVOT"]  = pivot
    df["R1"]     = 2 * pivot - df["Low"].shift(1)
    df["S1"]     = 2 * pivot - df["High"].shift(1)
    df["R2"]     = pivot + (df["High"].shift(1) - df["Low"].shift(1))
    df["S2"]     = pivot - (df["High"].shift(1) - df["Low"].shift(1))

    # 52-Week High/Low position
    df["HIGH_52W"]  = df["Close"].rolling(252, min_periods=50).max()
    df["LOW_52W"]   = df["Close"].rolling(252, min_periods=50).min()
    df["RANGE_POS"] = (df["Close"] - df["LOW_52W"]) / (df["HIGH_52W"] - df["LOW_52W"] + 0.001)

    return df


def score_stock(df, pcr_data=None):
    """
    Multi-factor scoring system.
    Returns (score, reasons_list).
    Positive = bullish, Negative = bearish.
    pcr_data: optional dict from get_option_chain() — adds NSE options PCR layer.
    """
    if len(df) < 30:
        return 0, []

    L = df.iloc[-1]
    P = df.iloc[-2]
    score   = 0
    reasons = []

    # RSI
    rsi  = _safe(L.get("RSI"))
    prsi = _safe(P.get("RSI"))
    if rsi is not None:
        if rsi < 30:
            score += 3; reasons.append(f"RSI oversold ({rsi:.0f}) — strong bounce zone")
        elif rsi < 40 and prsi and rsi > prsi:
            score += 2; reasons.append(f"RSI {rsi:.0f} rising from low — momentum building")
        elif prsi and prsi < 50 and rsi >= 50:
            score += 2; reasons.append("RSI crossed above 50 — trend turning bullish")
        elif rsi > 70:
            score -= 2; reasons.append(f"RSI overbought ({rsi:.0f}) — caution")
        elif rsi > 65:
            score -= 1; reasons.append(f"RSI elevated ({rsi:.0f})")

    # MACD histogram crossover
    mh = _safe(L.get("MACD_Hist"))
    ph = _safe(P.get("MACD_Hist"))
    if mh is not None and ph is not None:
        if ph < 0 < mh:
            score += 3; reasons.append("MACD bullish crossover — trend reversal UP")
        elif ph > 0 > mh:
            score -= 3; reasons.append("MACD bearish crossover — trend reversal DOWN")
        elif mh > 0 and mh > ph:
            score += 1; reasons.append("MACD histogram expanding upward — momentum rising")

    # EMA alignment
    e9  = _safe(L.get("EMA_9"))
    e21 = _safe(L.get("EMA_21"))
    pe9  = _safe(P.get("EMA_9"))
    pe21 = _safe(P.get("EMA_21"))
    if e9 and e21:
        if e9 > e21:
            score += 1; reasons.append("EMA 9 above 21 — short-term uptrend")
        else:
            score -= 1
        # Golden / Death cross detection
        if pe9 and pe21:
            if pe9 <= pe21 and e9 > e21:
                score += 2; reasons.append("EMA 9/21 GOLDEN CROSS — trend reversal confirmed")
            elif pe9 >= pe21 and e9 < e21:
                score -= 2; reasons.append("EMA 9/21 DEATH CROSS — bearish reversal")

    # Price vs 50SMA
    s50  = _safe(L.get("SMA_50"))
    price = float(L["Close"])
    if s50:
        if price > s50:
            score += 1; reasons.append(f"Price above 50-SMA (Rs{s50:.0f}) — medium-term trend bullish")
        else:
            score -= 1; reasons.append(f"Price below 50-SMA (Rs{s50:.0f}) — medium-term trend bearish")

    # Bollinger
    bbl = _safe(L.get("BB_LOW"))
    bbu = _safe(L.get("BB_UP"))
    bbw = _safe(L.get("BB_WIDTH"))
    if bbl and price <= bbl * 1.01:
        score += 2; reasons.append(f"At Bollinger lower band (Rs{bbl:.0f}) — oversold bounce zone")
    if bbu and price >= bbu * 0.99:
        score -= 1; reasons.append("At Bollinger upper band — overbought")
    if bbw is not None:
        avg_bbw = _safe(df["BB_WIDTH"].tail(20).mean())
        if avg_bbw and bbw < avg_bbw * 0.6:
            reasons.append("Bollinger SQUEEZE — low volatility, explosive move imminent")

    # Stochastic
    sk = _safe(L.get("STOCH_K"))
    sd = _safe(L.get("STOCH_D"))
    if sk and sd:
        if sk < 20 and sk > sd:
            score += 2; reasons.append(f"Stochastic oversold + bullish cross ({sk:.0f})")
        elif sk > 80 and sk < sd:
            score -= 2; reasons.append(f"Stochastic overbought + bearish cross ({sk:.0f})")

    # Williams %R
    wr = _safe(L.get("WILLR"))
    if wr and wr < -80:
        score += 1; reasons.append(f"Williams %R oversold ({wr:.0f})")

    # Volume spike
    vr = _safe(L.get("VOL_RATIO"))
    if vr and vr > 1.8:
        direction = "buying" if price > float(L.get("Open", price)) else "selling"
        reasons.append(f"Volume spike {vr:.1f}x average — institutional {direction}")
        score += 1 if direction == "buying" else -1

    # MFI (money flow)
    mfi = _safe(L.get("MFI"))
    if mfi:
        if mfi < 20:
            score += 1; reasons.append(f"MFI oversold ({mfi:.0f}) — smart money accumulating")
        elif mfi > 80:
            score -= 1; reasons.append(f"MFI overbought ({mfi:.0f}) — distribution")

    # ADX trend strength
    adx = _safe(L.get("ADX"))
    adxp = _safe(L.get("ADX_POS"))
    adxn = _safe(L.get("ADX_NEG"))
    if adx and adx > 25:
        if adxp and adxn:
            if adxp > adxn:
                score += 1; reasons.append(f"Strong UPTREND (ADX {adx:.0f}) — institutional trend")
            else:
                score -= 1; reasons.append(f"Strong DOWNTREND (ADX {adx:.0f})")

    # OBV divergence
    obv = df.get("OBV")
    if obv is not None and len(obv) >= 5:
        obv_now = _safe(obv.iloc[-1])
        obv_5d  = _safe(obv.iloc[-5])
        if obv_now and obv_5d:
            price_5d = _safe(df["Close"].iloc[-5])
            if price_5d:
                price_up = price > price_5d
                obv_up   = obv_now > obv_5d
                if price_up and not obv_up:
                    score -= 1; reasons.append("OBV divergence — price up but volume declining (weak rally)")
                elif not price_up and obv_up:
                    score += 2; reasons.append("Positive OBV divergence — accumulation during price dip")

    # --- Pivot Point proximity ---
    pivot_val = _safe(L.get("PIVOT"))
    s1_val    = _safe(L.get("S1"))
    s2_val    = _safe(L.get("S2"))
    r1_val    = _safe(L.get("R1"))
    r2_val    = _safe(L.get("R2"))
    if s1_val and abs(price - s1_val) / price < 0.012:
        score += 1; reasons.append(f"Near Pivot S1 (Rs{s1_val:.0f}) — bounce zone")
    elif s2_val and abs(price - s2_val) / price < 0.012:
        score += 2; reasons.append(f"At Pivot S2 (Rs{s2_val:.0f}) — strong support")
    if r1_val and abs(price - r1_val) / price < 0.012:
        score -= 1; reasons.append(f"Near Pivot R1 (Rs{r1_val:.0f}) — resistance overhead")
    elif r2_val and abs(price - r2_val) / price < 0.012:
        score -= 1; reasons.append(f"Near Pivot R2 (Rs{r2_val:.0f}) — strong resistance")

    # --- 52-Week Range Position ---
    rp = _safe(L.get("RANGE_POS"))
    h52 = _safe(L.get("HIGH_52W"))
    l52 = _safe(L.get("LOW_52W"))
    if rp is not None:
        if rp < 0.15:
            score += 2; reasons.append(f"Near 52-week LOW (Rs{l52:.0f}) — deep value zone")
        elif rp > 0.9:
            if vr and vr > 1.5:
                score += 2; reasons.append(f"Near 52-week HIGH (Rs{h52:.0f}) with volume — breakout momentum")
            else:
                score -= 1; reasons.append(f"Near 52-week HIGH (Rs{h52:.0f}) — resistance, wait for breakout confirm")
        elif 0.4 < rp < 0.65:
            reasons.append(f"Mid-range position ({rp*100:.0f}% of 52w range) — balanced zone")

    # --- RSI Divergence Detection ---
    rsi_series   = df["RSI"].tail(10) if "RSI" in df.columns else None
    close_series = df["Close"].tail(10)
    if rsi_series is not None and len(rsi_series) >= 8:
        try:
            # Find local lows in price and RSI
            price_low_idx = close_series.idxmin()
            price_high_idx = close_series.idxmax()
            rsi_at_price_low  = _safe(rsi_series.loc[price_low_idx])  if price_low_idx in rsi_series.index else None
            rsi_at_price_high = _safe(rsi_series.loc[price_high_idx]) if price_high_idx in rsi_series.index else None
            rsi_low  = _safe(rsi_series.min())
            rsi_high = _safe(rsi_series.max())
            rsi_last = _safe(rsi_series.iloc[-1])
            price_last = float(close_series.iloc[-1])
            price_first = float(close_series.iloc[0])
            rsi_first  = _safe(rsi_series.iloc[0])
            # Bullish divergence: price lower, RSI higher
            if price_last < price_first and rsi_last and rsi_first and rsi_last > rsi_first + 3:
                score += 2; reasons.append("Bullish RSI divergence — price falling but RSI rising, reversal likely")
            # Bearish divergence: price higher, RSI lower
            elif price_last > price_first and rsi_last and rsi_first and rsi_last < rsi_first - 3:
                score -= 2; reasons.append("Bearish RSI divergence — price rising but RSI falling, momentum fading")
        except: pass

    # --- Relative Strength vs Nifty (20-day) ---
    try:
        nifty_close = _get_nifty_close()
        if nifty_close is not None and len(df) >= 20:
            stock_ret = (float(df["Close"].iloc[-1]) / float(df["Close"].iloc[-20]) - 1) * 100
            nifty_ret = (float(nifty_close.iloc[-1]) / float(nifty_close.iloc[-20]) - 1) * 100
            rel_str   = round(stock_ret - nifty_ret, 1)
            if rel_str > 6:
                score += 1; reasons.append(f"Outperforming Nifty by {rel_str:.1f}% over 20 days — strong RS")
            elif rel_str < -6:
                score -= 1; reasons.append(f"Underperforming Nifty by {abs(rel_str):.1f}% — weak RS")
    except: pass

    # --- AI News Sentiment Score ---
    # This is passed in via deep_analyze/post_opening_scan if available
    # Uses the ai_score field from fetch_stock_news enrichment

    # --- NSE Options PCR (if available) ---
    if pcr_data:
        pcr = pcr_data.get("pcr", 1.0)
        sig = pcr_data.get("oi_signal", "NEUTRAL")
        if sig == "STRONGLY_BULLISH":
            score += 2; reasons.append(f"🏦 PCR {pcr:.2f} — institutional floor forming, strongly bullish OI")
        elif sig == "BULLISH":
            score += 1; reasons.append(f"🏦 PCR {pcr:.2f} — put writers active, bullish OI buildup")
        elif sig == "BEARISH":
            score -= 1; reasons.append(f"🏦 PCR {pcr:.2f} — call writers dominant, bearish signal")
        elif sig == "STRONGLY_BEARISH":
            score -= 2; reasons.append(f"🏦 PCR {pcr:.2f} — very bearish OI, avoid")

    return score, reasons


def detect_candlestick_patterns(df):
    """Detect key candlestick patterns. Returns list of pattern strings."""
    patterns = []
    if len(df) < 5:
        return patterns

    close  = df["Close"]
    high_s = df["High"]
    low_s  = df["Low"]
    open_s = df["Open"]
    volume = df["Volume"]

    c1 = df.iloc[-1]
    c2 = df.iloc[-2]
    c3 = df.iloc[-3]

    body1     = abs(float(c1["Close"]) - float(c1["Open"]))
    body2     = abs(float(c2["Close"]) - float(c2["Open"]))
    range1    = float(c1["High"]) - float(c1["Low"])
    low_wick1 = min(float(c1["Close"]), float(c1["Open"])) - float(c1["Low"])
    up_wick1  = float(c1["High"]) - max(float(c1["Close"]), float(c1["Open"]))

    # Bullish Engulfing
    if (float(c2["Open"]) > float(c2["Close"]) and
        float(c1["Close"]) > float(c1["Open"]) and
        body1 > body2 * 1.3 and
        float(c1["Open"]) <= float(c2["Close"])):
        patterns.append("Bullish Engulfing — strong reversal candle")

    # Bearish Engulfing
    if (float(c2["Close"]) > float(c2["Open"]) and
        float(c1["Open"]) > float(c1["Close"]) and
        body1 > body2 * 1.3):
        patterns.append("Bearish Engulfing — sellers overpowered buyers")

    # Hammer at support
    support20 = low_s.tail(20).min()
    if (body1 > 0 and low_wick1 > body1 * 2 and up_wick1 < body1 * 0.5 and
        float(c1["Low"]) <= float(support20) * 1.02):
        patterns.append(f"Hammer at support Rs{support20:.0f} — reversal signal")

    # Morning Star
    if (float(c3["Close"]) < float(c3["Open"]) and
        abs(float(c2["Close"]) - float(c2["Open"])) < abs(float(c3["Close"]) - float(c3["Open"])) * 0.3 and
        float(c1["Close"]) > float(c1["Open"]) and
        float(c1["Close"]) > (float(c3["Open"]) + float(c3["Close"])) / 2):
        patterns.append("Morning Star — 3-candle bullish reversal pattern")

    # Doji
    if range1 > 0 and body1 / range1 < 0.1:
        patterns.append("Doji — market indecision, big move expected soon")

    # Breakout above 20-day resistance
    resistance20 = high_s.iloc[-25:-3].max() if len(df) > 25 else high_s.max()
    vol_ratio = _safe(df["VOL_RATIO"].iloc[-1]) if "VOL_RATIO" in df.columns else 1
    if float(c1["Close"]) > float(resistance20) and float(c2["Close"]) <= float(resistance20):
        if vol_ratio and vol_ratio > 1.3:
            patterns.append(f"BREAKOUT above Rs{resistance20:.0f} on high volume — very bullish")

    # Support breakdown
    support20b = low_s.iloc[-25:-3].min() if len(df) > 25 else low_s.min()
    if float(c1["Close"]) < float(support20b) and float(c2["Close"]) >= float(support20b):
        patterns.append(f"BREAKDOWN below support Rs{support20b:.0f} — bearish signal")

    # Higher lows trend (healthy uptrend)
    if len(df) >= 20:
        lows_weekly = [low_s.iloc[i:i+5].min() for i in range(len(df)-20, len(df)-3, 5)]
        if len(lows_weekly) >= 3 and lows_weekly[-1] > lows_weekly[-2] > lows_weekly[-3]:
            patterns.append("Higher lows pattern — healthy uptrend structure")

    return patterns


# ============================================
# NEWS & GEOPOLITICAL ENGINE
# ============================================

def fetch_all_news(max_items=30):
    """
    Fetch news from all Indian financial RSS feeds including BSE/NSE.
    Returns list of {title, source, link} dicts.
    """
    items = []
    if not feedparser:
        return items

    for source, url in NEWS_FEEDS.items():
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:8]:
                title = entry.get("title", "").strip()
                link  = entry.get("link", "")
                if title:
                    items.append({"title": title, "source": source, "link": link})
        except:
            continue

    return items[:max_items]


def fetch_stock_news(clean_name):
    """
    Search all RSS feeds for news about a specific stock.
    Returns list of {title, source, sentiment} dicts.
    """
    pos_words = [
        "order win","contract","acquire","acquisition","partnership","expansion",
        "record","beat","upgrade","buy rating","dividend","buyback","new plant",
        "deal","approval","patent","growth","outperform","bullish","raised target",
        "market share","revenue up","profit up","strong result","invested","launch",
    ]
    neg_words = [
        "loss","decline","downgrade","sell rating","debt concern","investigation",
        "fraud","penalty","fine","layoff","slowdown","miss estimate","warning",
        "default","probe","sebi notice","audit","resignation","crash","weak result",
        "margin pressure","underperform","cut target","regulatory","dispute",
    ]

    results = []
    if not feedparser:
        return results

    search_term = clean_name.lower().replace("&","")
    # Also try expanded names
    name_aliases = {
        "sbin": "state bank", "infy": "infosys", "hdfcbank": "hdfc bank",
        "icicibank": "icici bank", "tatamotor": "tata motors",
        "tatapower": "tata power", "adanipower": "adani power",
        "bhartiartl": "airtel bharti", "m&m": "mahindra", "bel": "bharat electronics",
        "hal": "hindustan aeronautics", "bhel": "bharat heavy",
        "coalindia": "coal india", "hindunilvr": "hindustan unilever hul",
        "ultracemco": "ultratech cement", "eichermot": "eicher royal enfield",
    }
    alt_name = name_aliases.get(search_term, "")

    for source, url in NEWS_FEEDS.items():
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:15]:
                title   = entry.get("title", "").lower()
                summary = entry.get("summary", "").lower()
                text    = title + " " + summary
                if search_term in text or (alt_name and any(a in text for a in alt_name.split())):
                    pos   = sum(1 for w in pos_words if w in text)
                    neg   = sum(1 for w in neg_words if w in text)
                    sent  = "POSITIVE" if pos > neg else "NEGATIVE" if neg > pos else "NEUTRAL"
                    results.append({
                        "title":     entry.get("title", "")[:100],
                        "source":    source,
                        "sentiment": sent,
                        "pos":       pos,
                        "neg":       neg,
                    })
        except:
            continue

    # AI sentiment scoring for the batch
    if results:
        sentiment_result = ai_sentiment_score(results, clean_name)
        for item in results:
            item["ai_score"]    = sentiment_result["score"]
            item["ai_summary"]  = sentiment_result["summary"]
            item["ai_catalyst"] = sentiment_result["catalyst"]
        results[0]["is_key_news"] = True  # mark top item

    return results


def ai_sentiment_score(headlines, stock_name):
    """
    Use Claude AI to score sentiment of news headlines for a specific stock.
    Returns: {"score": float (-1 to +1), "summary": str, "key_news": str}
    Falls back to keyword scoring if Claude API unavailable.
    """
    if not ANTHROPIC_KEY or not headlines:
        return _keyword_sentiment(headlines)

    headlines_text = "\n".join([f"- {h['title']}" for h in headlines[:8]])
    prompt = f"""You are an expert Indian stock market analyst with 15+ years experience.

Analyze these news headlines for {stock_name} and provide sentiment analysis:

{headlines_text}

Respond in this EXACT format (no extra text):
SCORE: [number from -1.0 to +1.0, where -1=very bearish, 0=neutral, +1=very bullish]
SUMMARY: [one sentence explaining the overall sentiment]
KEY_NEWS: [the single most impactful headline and why it matters for the stock price]
CATALYST: [BULLISH/BEARISH/NEUTRAL]
TIMEFRAME: [SHORT_TERM/MEDIUM_TERM/LONG_TERM impact]"""

    try:
        result = ai_call(prompt, max_tokens=300, timeout=30)
        lines = result.strip().split("\n")
        parsed = {}
        for line in lines:
            if ":" in line:
                key, val = line.split(":", 1)
                parsed[key.strip()] = val.strip()

        score = float(parsed.get("SCORE", 0))
        score = max(-1.0, min(1.0, score))  # clamp
        return {
            "score":     score,
            "summary":   parsed.get("SUMMARY", "No summary"),
            "key_news":  parsed.get("KEY_NEWS", ""),
            "catalyst":  parsed.get("CATALYST", "NEUTRAL"),
            "timeframe": parsed.get("TIMEFRAME", "SHORT_TERM"),
            "source":    "claude_ai",
        }
    except Exception as e:
        logger.warning(f"AI sentiment failed for {stock_name}: {e}")
        return _keyword_sentiment(headlines)


def _keyword_sentiment(headlines):
    """Fallback keyword-based sentiment when Claude AI unavailable."""
    if not headlines:
        return {"score": 0, "summary": "No news", "key_news": "", "catalyst": "NEUTRAL", "timeframe": "SHORT_TERM", "source": "keyword"}

    positive_words = ["surge", "jump", "rally", "gain", "record", "strong", "beat", "profit",
                      "growth", "upgrade", "buy", "bullish", "dividend", "win", "order", "contract",
                      "expansion", "launch", "partnership", "milestone", "breakthrough"]
    negative_words = ["fall", "drop", "decline", "loss", "miss", "weak", "downgrade", "sell",
                      "bearish", "cut", "reduce", "penalty", "fraud", "debt", "risk", "concern",
                      "probe", "investigation", "exit", "resign", "delay", "recall"]

    pos = sum(1 for h in headlines for w in positive_words if w in h["title"].lower())
    neg = sum(1 for h in headlines for w in negative_words if w in h["title"].lower())
    total = pos + neg
    score = (pos - neg) / max(total, 1)

    sentiment = "BULLISH" if score > 0.2 else "BEARISH" if score < -0.2 else "NEUTRAL"
    return {
        "score":     round(score, 2),
        "summary":   f"{pos} positive, {neg} negative signals in {len(headlines)} headlines",
        "key_news":  headlines[0]["title"] if headlines else "",
        "catalyst":  sentiment,
        "timeframe": "SHORT_TERM",
        "source":    "keyword",
    }


def analyze_geopolitical(news_items):
    """
    Scan news headlines for geopolitical/macro keywords.
    Returns dict with detected events and their sector impacts.
    """
    geo_events   = []
    sector_bulls = {}
    sector_bears = {}

    all_text = " ".join(n["title"].lower() for n in news_items)

    for keyword, impacts in GEO_SECTOR_MAP.items():
        if keyword in all_text:
            geo_events.append(keyword.title())
            for sec in impacts.get("bullish", []):
                sector_bulls[sec] = sector_bulls.get(sec, 0) + 1
            for sec in impacts.get("bearish", []):
                sector_bears[sec] = sector_bears.get(sec, 0) + 1

    return {
        "events":         geo_events,
        "bullish_sectors": sorted(sector_bulls, key=sector_bulls.get, reverse=True),
        "bearish_sectors": sorted(sector_bears, key=sector_bears.get, reverse=True),
    }


# ============================================
# FUNDAMENTALS  (for /analyze and pre-market)
# ============================================

def fetch_fundamentals(ticker):
    """Fetch key fundamental metrics from yfinance."""
    try:
        info = yf.Ticker(ticker).info
        return {
            "pe":       info.get("trailingPE"),
            "fpe":      info.get("forwardPE"),
            "pb":       info.get("priceToBook"),
            "roe":      info.get("returnOnEquity"),
            "de":       info.get("debtToEquity"),
            "rg":       info.get("revenueGrowth"),
            "eg":       info.get("earningsGrowth"),
            "pm":       info.get("profitMargins"),
            "target":   info.get("targetMeanPrice"),
            "rec":      info.get("recommendationKey"),
            "mcap":     (info.get("marketCap") or 0) / 1e7,
            "category": ("Large Cap" if (info.get("marketCap",0)/1e7) > 100000
                         else "Mid Cap" if (info.get("marketCap",0)/1e7) > 20000 else "Small Cap"),
        }
    except:
        return {}


def fundamental_score(f):
    """Score fundamentals. Returns (score, signals)."""
    score   = 0
    signals = []
    pe = f.get("pe"); fpe = f.get("fpe"); pb = f.get("pb")
    roe = f.get("roe"); de = f.get("de"); rg = f.get("rg"); eg = f.get("eg")
    target = f.get("target"); rec = f.get("rec")

    if pe:
        if pe < 12:   score += 2; signals.append(f"P/E {pe:.1f} — undervalued")
        elif pe < 20: score += 1; signals.append(f"P/E {pe:.1f} — fair value")
        elif pe > 40: score -= 2; signals.append(f"P/E {pe:.1f} — expensive")
    if fpe and pe and fpe < pe * 0.8:
        score += 1; signals.append(f"Forward P/E ({fpe:.1f}) < trailing — earnings set to grow")
    if pb:
        if pb < 1:  score += 2; signals.append(f"P/B {pb:.1f} — below book value (deep value)")
        elif pb < 3: score += 1
    if roe:
        if roe > 0.20: score += 2; signals.append(f"ROE {roe*100:.0f}% — excellent capital efficiency")
        elif roe > 0.12: score += 1; signals.append(f"ROE {roe*100:.0f}% — decent")
        elif roe < 0.05: score -= 1; signals.append(f"ROE {roe*100:.0f}% — poor capital use")
    if de:
        if de < 30:   score += 1; signals.append(f"Low debt (D/E {de:.0f}%)")
        elif de > 100: score -= 2; signals.append(f"High debt (D/E {de:.0f}%) — risk")
    if rg:
        if rg > 0.20: score += 2; signals.append(f"Revenue growing {rg*100:.0f}% — strong")
        elif rg < 0:  score -= 2; signals.append(f"Revenue declining {rg*100:.0f}% — red flag")
    if eg:
        if eg > 0.25:  score += 2; signals.append(f"Earnings growing {eg*100:.0f}%")
        elif eg < -0.10: score -= 2; signals.append(f"Earnings falling {eg*100:.0f}%")
    if target and rec:
        signals.append(f"Analyst consensus: {rec.upper()}, target Rs{target:.0f}")

    return score, signals


def ai_call(prompt, max_tokens=2500, timeout=90):
    """Make a Claude API call. Returns response text or None."""
    if not ANTHROPIC_KEY or ANTHROPIC_KEY == "paste_your_sk-ant_key_here":
        return None
    try:
        headers = {"x-api-key": ANTHROPIC_KEY, "content-type": "application/json",
                   "anthropic-version": "2023-06-01"}
        body = {"model": "claude-sonnet-4-5", "max_tokens": max_tokens,
                "messages": [{"role": "user", "content": prompt}]}
        r = requests.post("https://api.anthropic.com/v1/messages",
                          headers=headers, json=body, timeout=timeout)
        if r.status_code == 200:
            return r.json()["content"][0]["text"]
        else:
            logger.warning(f"AI call HTTP {r.status_code}: {r.text[:300]}")
    except Exception as e:
        logger.warning(f"AI call failed: {e}")
    return None


# ============================================
# TASK 1:  PRE-MARKET BRIEF  (7:30 AM IST)
# ============================================

def premarket_brief():
    """
    Runs at 9:00 AM IST — 15 minutes before market opens at 9:15 AM.
    Does deep research from ~8:30 AM so results are ready by 9:00 AM.
    Covers: global cues, India VIX, geopolitical triggers,
    sector impacts, portfolio status, top stock picks, Claude AI outlook.
    """
    logger.info("Running pre-market brief (9:00 AM IST)...")

    # Sync portfolio from Groww every morning
    if PORTFOLIO_DB_OK:
        try:
            sync_from_groww()
        except: pass

    t = now_ist()

    msg  = "☀ PRE-MARKET BRIEF\n"
    msg += f"📅 {t.strftime('%A, %d %b %Y')} | {t.strftime('%I:%M %p')} IST\n"
    de_time, de_label = now_german()
    msg += f"🇩🇪 German time: {de_time.strftime('%I:%M %p')} {de_label}\n"
    msg += "━" * 32 + "\n\n"

    # ── 1. GLOBAL MARKETS ──────────────────────────
    msg += "🌍 GLOBAL CUES:\n"
    global_map = {
        "S&P 500":"^GSPC","NASDAQ":"^IXIC","DOW":"^DJI",
        "NIKKEI":"^N225","HANG SENG":"^HSI","FTSE 100":"^FTSE",
        "Gold":"GC=F","Crude Oil":"CL=F","USD/INR":"USDINR=X",
    }
    bulls = 0; bears = 0
    crude_chg = 0.0; usd_inr = 0.0
    for name, sym in global_map.items():
        try:
            d = yf.download(sym, period="3d", interval="1d", progress=False)
            if isinstance(d.columns, pd.MultiIndex):
                d.columns = d.columns.get_level_values(0)
            if len(d) >= 2:
                p = float(d["Close"].iloc[-1]); pv = float(d["Close"].iloc[-2])
                chg = round((p / pv - 1) * 100, 2)
                icon = "🟢" if chg >= 0 else "🔴"
                msg += f"  {icon} {name}: {p:,.2f} ({chg:+.2f}%)\n"
                if chg > 0.3: bulls += 1
                elif chg < -0.3: bears += 1
                if name == "Crude Oil": crude_chg = chg
                if name == "USD/INR":  usd_inr = p
        except: pass

    if bulls > bears + 2:
        mood = "BULLISH — expect gap-up opening"
    elif bears > bulls + 2:
        mood = "BEARISH — expect weak opening"
    else:
        mood = "MIXED — wait for direction at 9:15"
    msg += f"\n  Global mood: {mood}\n"

    # ── 2. INDIA VIX ───────────────────────────────
    vix_val = 0.0
    try:
        vx = yf.download("^INDIAVIX", period="5d", interval="1d", progress=False)
        if isinstance(vx.columns, pd.MultiIndex):
            vx.columns = vx.columns.get_level_values(0)
        if not vx.empty:
            vix_val   = float(vx["Close"].iloc[-1])
            vix_prev  = float(vx["Close"].iloc[-2]) if len(vx) >= 2 else vix_val
            vix_trend = "rising" if vix_val > vix_prev else "falling"
            vix_label = ("extreme low" if vix_val < 11 else
                         "low" if vix_val < 15 else
                         "normal" if vix_val < 20 else
                         "elevated" if vix_val < 25 else "HIGH FEAR")
            msg += f"\n🌡 India VIX: {vix_val:.1f} ({vix_label}, {vix_trend})\n"
    except: pass

    # ── 3. NIFTY LEVELS ────────────────────────────
    try:
        ni = yf.download("^NSEI", period="10d", interval="1d", progress=False)
        if isinstance(ni.columns, pd.MultiIndex):
            ni.columns = ni.columns.get_level_values(0)
        if len(ni) >= 5:
            nc = float(ni["Close"].iloc[-1])
            np_ = float(ni["Close"].iloc[-2])
            nchg = round((nc / np_ - 1) * 100, 2)
            sup  = round(float(ni["Low"].tail(5).min()), 0)
            res  = round(float(ni["High"].tail(5).max()), 0)
            msg += f"📊 Nifty 50: {nc:,.0f} ({nchg:+.2f}%)\n"
            msg += f"   Support: {sup:,.0f} | Resistance: {res:,.0f}\n"
    except: pass

    # ── 3b. NIFTY PCR ──────────────────────────────
    nifty_pcr = get_nifty_pcr()
    if nifty_pcr:
        pcr_val  = nifty_pcr["pcr"]
        pcr_mood = "Bullish" if pcr_val > 1.1 else "Bearish" if pcr_val < 0.8 else "Neutral"
        msg += f"\n📐 Nifty PCR: {pcr_val:.2f} — Market sentiment: {pcr_mood}\n"

    # ── 3c. SECTOR PERFORMANCE ─────────────────────
    sector_data = _get_sector_data()
    if sector_data:
        msg += "\n📊 SECTOR PERFORMANCE:\n"
        sorted_sectors = sorted(sector_data.items(), key=lambda x: x[1].get("change_pct", 0), reverse=True)
        for name, info in sorted_sectors:
            chg  = info.get("change_pct", 0)
            icon = "🟢" if chg >= 0 else "🔴"
            msg += f"  {icon} {name.replace('NIFTY ','')}: {chg:+.2f}%\n"

    # ── 4. NEWS & GEOPOLITICAL ─────────────────────
    msg += "\n📰 LATEST NEWS & TRIGGERS:\n"
    all_news = fetch_all_news(max_items=30)
    geo_data = analyze_geopolitical(all_news)

    # Show top 6 headlines
    for n in all_news[:6]:
        msg += f"  [{n['source']}] {n['title'][:70]}\n"

    # Geopolitical impact
    if geo_data["events"]:
        msg += f"\n⚡ MACRO TRIGGERS DETECTED: {', '.join(geo_data['events'][:4])}\n"
    if geo_data["bullish_sectors"]:
        msg += f"  Sectors likely to BENEFIT: {', '.join(geo_data['bullish_sectors'][:4])}\n"
    if geo_data["bearish_sectors"]:
        msg += f"  Sectors likely IMPACTED: {', '.join(geo_data['bearish_sectors'][:4])}\n"

    # ── 5. OIL & RUPEE IMPACT ──────────────────────
    if abs(crude_chg) > 1:
        if crude_chg > 1:
            msg += f"\n🛢 Crude up {crude_chg:+.1f}% — Bearish for Aviation, Paints; Bullish for OMCs\n"
        else:
            msg += f"\n🛢 Crude down {crude_chg:.1f}% — Positive for Airlines, Tyre, Paint companies\n"
    if usd_inr > 84:
        msg += f"💵 USD/INR {usd_inr:.1f} — High rupee = Positive IT/Pharma exports, Negative importers\n"

    # ── 6. YOUR PORTFOLIO SNAPSHOT ─────────────────
    msg += "\n💼 YOUR PORTFOLIO SNAPSHOT:\n"
    port_current = 0.0
    port_alerts  = []
    try:
        for h in get_active_portfolio()[:15]:   # top 15 for speed in pre-market
            try:
                d = yf.download(h["symbol"], period="2d", interval="1d", progress=False)
                if isinstance(d.columns, pd.MultiIndex):
                    d.columns = d.columns.get_level_values(0)
                if len(d) >= 1:
                    ltp   = float(d["Close"].iloc[-1])
                    pnl   = round((ltp - h["avg"]) / h["avg"] * 100, 1)
                    val   = ltp * h["qty"]
                    port_current += val
                    # flag big movers in portfolio
                    if pnl <= -5:
                        port_alerts.append(f"  🔴 {h['name'][:20]}: Rs{ltp:.0f} ({pnl:+.1f}%) — watch stop loss")
                    elif pnl >= 10:
                        port_alerts.append(f"  🟢 {h['name'][:20]}: Rs{ltp:.0f} ({pnl:+.1f}%) — consider partial profit")
            except:
                continue
        port_pnl = round(port_current - PORTFOLIO_INVESTED, 0)
        port_pnl_pct = round(port_pnl / PORTFOLIO_INVESTED * 100, 1) if PORTFOLIO_INVESTED else 0
        icon = "🟢" if port_pnl >= 0 else "🔴"
        msg += f"  {icon} Invested: Rs{PORTFOLIO_INVESTED:,.0f}\n"
        if port_current > 0:
            msg += f"  {icon} Current:  Rs{port_current:,.0f}\n"
            msg += f"  {icon} P&L:      Rs{port_pnl:+,.0f} ({port_pnl_pct:+.1f}%)\n"
        if port_alerts:
            msg += "  Stocks needing attention:\n"
            for a in port_alerts[:5]:
                msg += f"{a}\n"
    except Exception as e:
        msg += f"  Could not load portfolio: {e}\n"

    # ── 7. TOP STOCK PICKS FOR TODAY ───────────────
    msg += "\n🔍 TOP STOCKS TO WATCH TODAY:\n"
    picks = []

    for sym in ALL_STOCKS[:40]:
        try:
            df = yf.download(sym, period="120d", interval="1d", progress=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            if df.empty or len(df) < 30: continue
            df = df.reset_index()
            df = compute_indicators(df)
            score, reasons = score_stock(df)
            if score < 3: continue

            clean = sym.replace(".NS", "")
            price = float(df["Close"].iloc[-1])
            atr   = _safe(df["ATR"].iloc[-1]) or price * 0.02
            rsi   = _safe(df["RSI"].iloc[-1])

            # Weekly trend check
            wk_ok = True
            try:
                wk = yf.download(sym, period="6mo", interval="1wk", progress=False)
                if isinstance(wk.columns, pd.MultiIndex):
                    wk.columns = wk.columns.get_level_values(0)
                if len(wk) >= 8:
                    wk_e8  = float(wk["Close"].ewm(span=8).mean().iloc[-1])
                    wk_e21 = float(wk["Close"].ewm(span=21).mean().iloc[-1])
                    if wk_e8 < wk_e21 and score < 5:
                        wk_ok = False
            except: pass
            if not wk_ok: continue

            # Fetch stock-specific news
            stock_news = fetch_stock_news(clean)
            news_sent  = sum(1 for n in stock_news if n["sentiment"] == "POSITIVE") - \
                         sum(1 for n in stock_news if n["sentiment"] == "NEGATIVE")

            # Determine trade type
            if score >= 5:
                trade_type = "BTST"
                t1 = round(price + 1.5 * atr, 0)
                sl = round(price - 1.2 * atr, 0)
            else:
                trade_type = "SWING"
                t1 = round(price + 3 * atr, 0)
                sl = round(price - 2 * atr, 0)

            patterns = detect_candlestick_patterns(df)

            picks.append({
                "symbol": clean, "price": price, "score": score,
                "rsi": rsi, "atr": atr, "t1": t1, "sl": sl,
                "type": trade_type, "reasons": reasons[:3],
                "patterns": patterns[:1], "news_sent": news_sent,
                "stock_news": stock_news[:2],
            })
        except: continue

    picks.sort(key=lambda x: (x["score"] + x["news_sent"]), reverse=True)

    for i, s in enumerate(picks[:6], 1):
        icon = "🔥" if s["type"] == "BTST" else "📈"
        rsi_str = f"{s['rsi']:.0f}" if s['rsi'] else "?"
        msg += f"\n  {icon} #{i} {s['symbol']} @ Rs{s['price']:.0f}\n"
        msg += f"     [{s['type']}] Score:{s['score']} RSI:{rsi_str} | T:Rs{s['t1']:.0f} SL:Rs{s['sl']:.0f}\n"
        msg += f"     Why: {', '.join(s['reasons'][:2])}\n"
        if s["patterns"]:
            msg += f"     Pattern: {s['patterns'][0]}\n"
        for n in s["stock_news"][:1]:
            msg += f"     News [{n['sentiment']}]: {n['title'][:60]}\n"

    if not picks:
        msg += "  No strong setups found. Stay in cash today.\n"

    # ── 7. AI MARKET OUTLOOK ───────────────────────
    if ANTHROPIC_KEY and ANTHROPIC_KEY != "paste_your_sk-ant_key_here":
        top_picks_text = "\n".join(
            f"- {p['symbol']}: Score {p['score']}, {p['type']}, RSI {p['rsi']:.0f if p['rsi'] else '?'}, "
            f"Target Rs{p['t1']:.0f}, SL Rs{p['sl']:.0f}, Reasons: {', '.join(p['reasons'][:2])}"
            for p in picks[:6]
        )
        news_text = "\n".join(n["title"] for n in all_news[:8])
        geo_text = f"Events: {', '.join(geo_data['events'][:5])}" if geo_data["events"] else "No major geo events"

        ai_prompt = f"""You are a SEBI-registered research analyst preparing a pre-market brief for an Indian retail investor.

TODAY'S DATE: {t.strftime('%d %b %Y')}
GLOBAL MOOD: {mood}
INDIA VIX: {vix_val:.1f}
CRUDE OIL CHANGE: {crude_chg:+.1f}%
USD/INR: {usd_inr:.1f}
GEOPOLITICAL: {geo_text}
BULLISH SECTORS TODAY: {', '.join(geo_data['bullish_sectors'][:3]) or 'None identified'}
BEARISH SECTORS TODAY: {', '.join(geo_data['bearish_sectors'][:3]) or 'None identified'}

TOP NEWS:
{news_text}

TOP STOCK PICKS FROM SCANNER:
{top_picks_text}

Write a concise 5-6 line pre-market outlook covering:
1. Overall market direction expectation for today
2. Which 2-3 sectors to focus on and why
3. Key risk to watch out for today
4. One-line strategy advice (buy on dips / avoid / wait for direction)
Keep it sharp and actionable for a retail trader. No fluff."""

        ai_out = ai_call(ai_prompt, max_tokens=400)
        if ai_out:
            msg += f"\n🤖 AI OUTLOOK:\n{ai_out}\n"

    msg += f"\n━" * 32
    msg += f"\n⏰ Next: Post-opening scan at 9:45 AM IST\n"
    msg += "Commands: /analyze STOCKNAME | /postscan | /price STOCKNAME"

    send_telegram_plain(msg)
    if DB_OK:
        try: db.save_macro_report({}, msg[:5000])
        except: pass
    logger.info("Pre-market brief sent!")


# ============================================
# TASK 2:  POST-OPENING SCAN  (9:45 AM IST)
# ============================================

def _detect_move_reason(sym, clean, df, stock_news):
    """
    Determine WHY a stock is moving today.
    Returns: reason_type ("NEWS_DRIVEN" / "INSTITUTIONAL" / "TECHNICAL" / "UNKNOWN"), explanation string.
    """
    L  = df.iloc[-1]
    P  = df.iloc[-2]

    price     = float(L["Close"])
    prev      = float(P["Close"])
    day_chg   = (price - prev) / prev * 100
    vol_ratio = _safe(L.get("VOL_RATIO")) or 1.0
    mfi       = _safe(L.get("MFI"))
    cmf       = _safe(L.get("CMF"))
    obv_now   = _safe(df["OBV"].iloc[-1]) if "OBV" in df.columns else None
    obv_5d    = _safe(df["OBV"].iloc[-5]) if "OBV" in df.columns and len(df) >= 5 else None

    # News-driven: stock has positive news AND volume spike
    pos_news = [n for n in stock_news if n["sentiment"] == "POSITIVE"]
    neg_news = [n for n in stock_news if n["sentiment"] == "NEGATIVE"]

    if pos_news and vol_ratio and vol_ratio > 1.5:
        headline = pos_news[0]["title"][:70]
        return "NEWS_DRIVEN", f"Moving on news: {headline}"

    # Institutional: high volume + MFI/CMF showing money inflow but no specific news
    inst_signals = []
    if vol_ratio and vol_ratio > 2.0:
        inst_signals.append(f"Volume {vol_ratio:.1f}x average")
    if mfi and mfi > 60:
        inst_signals.append(f"MFI {mfi:.0f} (money inflow)")
    if cmf and cmf > 0.15:
        inst_signals.append(f"CMF {cmf:.2f} (Chaikin inflow)")
    if obv_now and obv_5d and obv_now > obv_5d and day_chg > 0:
        inst_signals.append("OBV rising with price (institutional accumulation)")
    if len(inst_signals) >= 2 and not pos_news:
        return "INSTITUTIONAL", "Likely institutional buying: " + ", ".join(inst_signals[:2])

    # Technical: classic indicator triggers
    rsi  = _safe(L.get("RSI"))
    macd = _safe(L.get("MACD_Hist"))
    pmacd= _safe(P.get("MACD_Hist"))
    if rsi and rsi < 35:
        return "TECHNICAL", f"Oversold bounce — RSI {rsi:.0f}, technical support triggered"
    if macd and pmacd and pmacd < 0 < macd:
        return "TECHNICAL", "MACD bullish crossover — technical momentum shift"

    if neg_news:
        return "NEWS_DRIVEN", f"Moving on negative news: {neg_news[0]['title'][:70]}"

    return "UNKNOWN", "No clear catalyst identified — monitoring"


def post_opening_scan():
    """
    Runs at 9:30 AM IST — 15 minutes after market opens.
    Opening volatility has settled. Confirms setups with live data.
    Detects WHY each stock is moving (news vs institutions vs technical).
    Also checks your portfolio holdings for alerts.
    """
    logger.info("Running post-opening scan (9:30 AM IST)...")
    t = now_ist()

    msg  = "🔔 POST-OPENING SCAN\n"
    msg += f"📅 {t.strftime('%d %b %Y, %I:%M %p')} IST\n"
    msg += "Market open 15 min. Here are confirmed setups:\n"
    msg += "━" * 32 + "\n\n"

    # ── A. PORTFOLIO HOLDINGS ALERT ────────────────
    msg += "💼 YOUR HOLDINGS STATUS:\n"
    holding_alerts = []
    for h in get_active_portfolio():
        try:
            d = yf.download(h["symbol"], period="2d", interval="1d", progress=False)
            if isinstance(d.columns, pd.MultiIndex):
                d.columns = d.columns.get_level_values(0)
            if len(d) < 1: continue
            ltp  = float(d["Close"].iloc[-1])
            prev = float(d["Close"].iloc[-2]) if len(d) >= 2 else ltp
            day_chg   = round((ltp - prev) / prev * 100, 1)
            total_pnl = round((ltp - h["avg"]) / h["avg"] * 100, 1)

            if abs(day_chg) >= 2 or abs(total_pnl) >= 8:
                day_icon  = "🟢" if day_chg >= 0 else "🔴"
                port_icon = "✅" if total_pnl >= 0 else "⚠️"
                # Check news for this holding
                holding_news = fetch_stock_news(h["symbol"].replace(".NS", ""))
                news_note = ""
                if holding_news:
                    top = holding_news[0]
                    news_note = f" | [{top['sentiment']}] {top['title'][:40]}"
                holding_alerts.append(
                    f"  {day_icon} {h['name'][:18]}: Rs{ltp:.0f} ({day_chg:+.1f}% today, {port_icon}{total_pnl:+.1f}% overall){news_note}"
                )
        except: continue

    if holding_alerts:
        for a in holding_alerts[:8]:
            msg += f"{a}\n"
    else:
        msg += "  All holdings quiet. No major moves.\n"

    msg += "\n"

    # ── B. NEW BUY RECOMMENDATIONS ─────────────────
    msg += "📊 STOCKS TO BUY TODAY:\n\n"
    confirmed = []

    for sym in ALL_STOCKS:
        try:
            df = yf.download(sym, period="120d", interval="1d", progress=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            if df.empty or len(df) < 30: continue
            df = df.reset_index()
            df = compute_indicators(df)
            score, reasons = score_stock(df)

            # Sector context filter — don't recommend against sector trend
            _clean_tmp = sym.replace(".NS", "")
            _sector_name = get_stock_sector(_clean_tmp)
            if _sector_name:
                _sector_data = _get_sector_data()
                if _sector_name in _sector_data:
                    _sector_chg = _sector_data[_sector_name].get("change_pct", 0)
                    if _sector_chg < -1.5:
                        score -= 2  # sector is bearish, penalise stock
                        reasons.append(f"⚠️ Sector ({_sector_name}) down {_sector_chg:.1f}% — headwind")
                    elif _sector_chg > 1.5:
                        score += 1  # sector tailwind
                        reasons.append(f"✅ Sector ({_sector_name}) up {_sector_chg:.1f}% — tailwind")

            if score < 3: continue

            L     = df.iloc[-1]
            price = float(L["Close"])
            atr   = _safe(L.get("ATR")) or price * 0.02

            # Smart filters
            avg_vol = _safe(L.get("VOL_AVG")) or 0
            if avg_vol < 500000: continue
            if price < 30: continue
            daily_rets = df["Close"].pct_change().tail(5).abs()
            if daily_rets.max() > 0.15: continue

            # Weekly trend check
            try:
                wk = yf.download(sym, period="6mo", interval="1wk", progress=False)
                if isinstance(wk.columns, pd.MultiIndex):
                    wk.columns = wk.columns.get_level_values(0)
                if len(wk) >= 8:
                    we8  = float(wk["Close"].ewm(span=8).mean().iloc[-1])
                    we21 = float(wk["Close"].ewm(span=21).mean().iloc[-1])
                    if we8 < we21 and score < 5: continue
            except: pass

            clean      = sym.replace(".NS", "")
            patterns   = detect_candlestick_patterns(df)

            # AI-powered sentiment scoring
            stock_news = fetch_stock_news(clean)
            if stock_news and stock_news[0].get("ai_score") is not None:
                ai_sent_score = stock_news[0]["ai_score"]  # -1 to +1
                news_sent = ai_sent_score  # use AI score directly
                if ai_sent_score > 0.3:
                    score += 2
                    reasons.append(f"📰 AI: Bullish news sentiment ({ai_sent_score:+.2f}) — {stock_news[0].get('ai_catalyst','')}")
                elif ai_sent_score > 0.1:
                    score += 1
                    reasons.append(f"📰 AI: Mildly positive news ({ai_sent_score:+.2f})")
                elif ai_sent_score < -0.3:
                    score -= 2
                    reasons.append(f"📰 AI: Bearish news ({ai_sent_score:+.2f}) — avoid")
                elif ai_sent_score < -0.1:
                    score -= 1
            else:
                news_sent = sum(1 for n in stock_news if n["sentiment"] == "POSITIVE") - \
                            sum(1 for n in stock_news if n["sentiment"] == "NEGATIVE")

            # WHY is it moving?
            move_type, move_reason = _detect_move_reason(sym, clean, df, stock_news)

            rsi = _safe(L.get("RSI"))
            if score >= 5:
                trade_type = "BTST"
                t1 = round(price + 1.5 * atr, 2)
                t2 = round(price + 2.5 * atr, 2)
                sl = round(price - 1.2 * atr, 2)
                hold = "1-2 days"
            else:
                trade_type = "SWING"
                t1 = round(price + 3 * atr, 2)
                t2 = round(price + 5 * atr, 2)
                sl = round(price - 2 * atr, 2)
                hold = "5-15 days"

            risk   = round(abs(price - sl) / price * 100, 1)
            reward = round(abs(t1 - price) / price * 100, 1)
            rr     = round(reward / risk, 1) if risk > 0 else 0
            if rr < 1.2: continue

            confirmed.append({
                "symbol": clean, "ticker": sym, "price": price,
                "score": score, "rsi": rsi, "atr": atr,
                "type": trade_type, "t1": t1, "t2": t2, "sl": sl,
                "risk": risk, "reward": reward, "rr": rr, "hold": hold,
                "reasons": reasons[:3], "patterns": patterns[:1],
                "news_sent": news_sent, "stock_news": stock_news[:2],
                "move_type": move_type, "move_reason": move_reason,
            })
        except: continue

    confirmed.sort(key=lambda x: (x["score"] + x["news_sent"]), reverse=True)

    if confirmed:
        for i, tr in enumerate(confirmed[:6], 1):
            icon    = "🔥" if tr["type"] == "BTST" else "📈"
            rsi_s   = f"{tr['rsi']:.0f}" if tr["rsi"] else "?"
            mt_icon = ("📰" if tr["move_type"] == "NEWS_DRIVEN" else
                       "🏦" if tr["move_type"] == "INSTITUTIONAL" else
                       "📊" if tr["move_type"] == "TECHNICAL" else "❓")

            msg += f"{icon} #{i} [{tr['type']}] {tr['symbol']} @ Rs{tr['price']}\n"
            msg += f"  Score:{tr['score']} | RSI:{rsi_s} | R:R 1:{tr['rr']}\n"
            msg += f"  {mt_icon} WHY MOVING: {tr['move_reason']}\n"
            msg += f"  Target1: Rs{tr['t1']} (+{tr['reward']}%)\n"
            msg += f"  Target2: Rs{tr['t2']}\n"
            msg += f"  Stop Loss: Rs{tr['sl']} (-{tr['risk']}%)\n"
            msg += f"  Hold: {tr['hold']}\n"
            msg += f"  Signals: {', '.join(tr['reasons'][:2])}\n"
            if tr["patterns"]:
                msg += f"  Pattern: {tr['patterns'][0]}\n"
            for n in tr["stock_news"][:1]:
                msg += f"  News [{n['sentiment']}]: {n['title'][:65]}\n"
            sizing_str = format_position_sizing(tr["price"], tr["sl"], tr["t1"], tr.get("t2"))
            if sizing_str:
                msg += sizing_str
            msg += f"  👉 To track this buy: /wbuy {tr['symbol']} {tr['price']}\n\n"

        msg += f"Scanned {len(ALL_STOCKS)} stocks. {len(confirmed)} passed all filters.\n"
        msg += "React to any pick with /wbuy SYMBOL PRICE to track it."
    else:
        msg += "No confirmed setups after opening scan.\n"
        msg += "Market may be choppy. Next scan at 1:00 PM IST."

    if DB_OK:
        for tr in confirmed[:6]:
            try: db.save_signal(tr)
            except: pass

    if PORTFOLIO_DB_OK:
        for tr in confirmed[:6]:
            save_recommendation(
                symbol=tr["symbol"], entry_price=tr["price"],
                sl=tr["sl"], target1=tr["t1"], target2=tr["t2"],
                trade_type=tr["type"], score=tr["score"],
                reasons=tr.get("reasons", [])
            )

    # Store recommendations for interactive buy flow
    global LAST_RECOMMENDATIONS
    LAST_RECOMMENDATIONS = [
        {"num": i, "symbol": tr["symbol"], "price": tr["price"],
         "sl": tr["sl"], "t1": tr["t1"], "t2": tr["t2"],
         "type": tr["type"], "hold": tr["hold"]}
        for i, tr in enumerate(confirmed[:6], 1)
    ]

    if confirmed:
        msg += "\n💡 Reply with a number (1-6) to track a buy instantly."

    send_telegram_plain(msg)
    logger.info(f"Post-opening scan sent. {len(confirmed)} trades found.")


# ============================================
# TASK 3:  MID-DAY SCAN  (1:00 PM IST)
# ============================================

def midday_scan():
    """Only fires if score >= 5 (strong signals only) at 1 PM."""
    logger.info("Running mid-day scan...")
    t = now_ist()
    strong = []

    for sym in ALL_STOCKS[:50]:
        try:
            df = yf.download(sym, period="60d", interval="1d", progress=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            if df.empty or len(df) < 30: continue
            df = df.reset_index()
            df = compute_indicators(df)
            score, reasons = score_stock(df)
            if score >= 5:
                price = float(df["Close"].iloc[-1])
                strong.append(f"🔥 {sym.replace('.NS','')} @ Rs{price:.0f} (Score:{score}) — {', '.join(reasons[:2])}")
        except: continue

    if strong:
        msg  = "⚡ MID-DAY ALERT\n"
        msg += f"{t.strftime('%I:%M %p')} IST | Only strong signals:\n\n"
        for s in strong[:4]:
            msg += f"{s}\n\n"
        msg += "Full analysis: /analyze STOCKNAME"
        send_telegram_plain(msg)
    logger.info(f"Mid-day done. {len(strong)} strong signals.")


# ============================================
# TASK 4:  EOD SUMMARY  (3:45 PM IST)
# ============================================

def eod_summary():
    """
    Runs at 3:30 PM IST (10:00 UTC) — market closed.
    Full portfolio P&L, today's picks performance, tomorrow's top picks.
    """
    logger.info("Running EOD summary (3:30 PM IST)...")
    t = now_ist()
    de_time, de_label = now_german()

    msg  = "🌙 END OF DAY SUMMARY\n"
    msg += f"📅 {t.strftime('%A, %d %b %Y')} | Market Closed\n"
    msg += f"🇩🇪 {de_time.strftime('%I:%M %p')} {de_label}\n"
    msg += "━" * 32 + "\n\n"

    # ── 1. INDEX PERFORMANCE ──
    msg += "📊 INDEX PERFORMANCE:\n"
    for name, ticker in [("Nifty 50", "^NSEI"), ("Sensex", "^BSESN"), ("Bank Nifty", "^NSEBANK")]:
        try:
            d = yf.download(ticker, period="2d", interval="1d", progress=False)
            if isinstance(d.columns, pd.MultiIndex):
                d.columns = d.columns.get_level_values(0)
            if len(d) >= 2:
                curr = float(d["Close"].iloc[-1])
                prev = float(d["Close"].iloc[-2])
                chg  = round((curr - prev) / prev * 100, 2)
                icon = "🟢" if chg >= 0 else "🔴"
                msg += f"  {icon} {name}: {curr:,.0f} ({chg:+.2f}%)\n"
        except: pass
    msg += "\n"

    # ── 2. YOUR PORTFOLIO P&L ──
    msg += "💼 PORTFOLIO P&L TODAY:\n"
    total_curr_val = 0
    gainers = []
    losers  = []
    for h in get_active_portfolio():
        try:
            d = yf.download(h["symbol"], period="2d", interval="1d", progress=False)
            if isinstance(d.columns, pd.MultiIndex):
                d.columns = d.columns.get_level_values(0)
            if len(d) < 1: continue
            ltp  = float(d["Close"].iloc[-1])
            prev = float(d["Close"].iloc[-2]) if len(d) >= 2 else ltp
            day_chg   = round((ltp - prev) / prev * 100, 2)
            total_pnl = round((ltp - h["avg"]) / h["avg"] * 100, 2)
            curr_val  = ltp * h["qty"]
            pnl_rs    = round((ltp - h["avg"]) * h["qty"], 0)
            total_curr_val += curr_val
            entry = {"name": h["name"], "day_chg": day_chg, "total_pnl": total_pnl,
                     "ltp": ltp, "pnl_rs": pnl_rs}
            if day_chg >= 0:
                gainers.append(entry)
            else:
                losers.append(entry)
        except: continue

    gainers.sort(key=lambda x: x["day_chg"], reverse=True)
    losers.sort(key=lambda x: x["day_chg"])

    msg += f"  🏆 Top Gainers Today:\n"
    for g in gainers[:3]:
        msg += f"    🟢 {g['name'][:18]}: Rs{g['ltp']:.0f} ({g['day_chg']:+.1f}%) | Overall: {g['total_pnl']:+.1f}%\n"
    msg += f"  📉 Top Losers Today:\n"
    for l in losers[:3]:
        msg += f"    🔴 {l['name'][:18]}: Rs{l['ltp']:.0f} ({l['day_chg']:+.1f}%) | Overall: {l['total_pnl']:+.1f}%\n"

    total_invested = PORTFOLIO_INVESTED
    port_pnl = round(total_curr_val - total_invested, 0)
    port_pnl_pct = round((total_curr_val - total_invested) / total_invested * 100, 2) if total_invested > 0 else 0
    port_icon = "🟢" if port_pnl >= 0 else "🔴"
    msg += f"\n{port_icon} Portfolio: Rs{total_curr_val:,.0f} | Invested: Rs{total_invested:,.0f}\n"
    msg += f"  Total P&L: Rs{port_pnl:+,.0f} ({port_pnl_pct:+.2f}%)\n\n"

    # ── 3. TODAY'S RECOMMENDATIONS PERFORMANCE ──
    global LAST_RECOMMENDATIONS
    if LAST_RECOMMENDATIONS:
        msg += "📈 TODAY'S PICKS PERFORMANCE:\n"
        for rec in LAST_RECOMMENDATIONS:
            try:
                sym = rec["symbol"] + ".NS" if not rec["symbol"].endswith(".NS") else rec["symbol"]
                d = yf.download(sym, period="2d", interval="1d", progress=False)
                if isinstance(d.columns, pd.MultiIndex):
                    d.columns = d.columns.get_level_values(0)
                if len(d) >= 1:
                    curr_p = float(d["Close"].iloc[-1])
                    buy_p  = rec["price"]
                    ret    = round((curr_p - buy_p) / buy_p * 100, 2)
                    icon   = "🟢" if ret >= 0 else "🔴"
                    hit_sl = curr_p <= rec.get("sl", buy_p * 0.95)
                    hit_t1 = curr_p >= rec.get("t1", buy_p * 1.08)
                    status = "🎯 T1 HIT" if hit_t1 else "🛑 SL HIT" if hit_sl else "⏳ Open"
                    msg += f"  {icon} {rec['symbol']}: Rs{curr_p:.0f} ({ret:+.1f}%) [{status}]\n"
            except: continue
        msg += "\n"

    # ── 4. TOMORROW'S TOP PICKS ──
    msg += "🔭 TOMORROW'S WATCHLIST (top signals):\n"
    tomorrow_picks = []
    for sym in ALL_STOCKS[:60]:
        try:
            df = yf.download(sym, period="120d", interval="1d", progress=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            if df.empty or len(df) < 30: continue
            df = df.reset_index()
            df = compute_indicators(df)
            score, reasons = score_stock(df)
            if score >= 4:
                price = float(df["Close"].iloc[-1])
                tomorrow_picks.append({"symbol": sym.replace(".NS",""), "score": score,
                                       "price": price, "reason": reasons[0] if reasons else ""})
        except: continue

    tomorrow_picks.sort(key=lambda x: x["score"], reverse=True)
    if tomorrow_picks:
        for p in tomorrow_picks[:4]:
            msg += f"  ⭐ {p['symbol']} @ Rs{p['price']:.0f} (Score:{p['score']}) — {p['reason'][:50]}\n"
    else:
        msg += "  No strong setups detected for tomorrow. Wait for pre-market brief.\n"

    msg += f"\n⏰ Next pre-market brief at 9:00 AM IST tomorrow.\n"
    msg += "Good night! 🌙"

    send_telegram_plain(msg)
    if DB_OK:
        try: db.save_macro_report({}, msg[:5000])
        except: pass
    logger.info("EOD summary sent.")


# ============================================
# TASK 5:  ON-DEMAND FULL INSTITUTIONAL ANALYSIS
# /analyze STOCKNAME  (or full name like "tata power")
# ============================================

def deep_analyze(symbol_input):
    """
    Full 6-layer institutional analysis + Claude AI synthesis.
    Works with any stock name, alias, or NSE symbol.
    Returns the complete analysis as a string (sent to Telegram).
    """
    ticker = resolve_ticker(symbol_input.strip().upper())
    clean  = ticker.replace(".NS", "")
    t = now_ist()

    # Fetch price data
    try:
        df = yf.download(ticker, period="250d", interval="1d", progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df = df.reset_index()
    except:
        return f"Could not fetch data for '{symbol_input}'. Check the name and try again."

    if len(df) < 30:
        return f"Not enough historical data for {clean}."

    df    = compute_indicators(df)
    L     = df.iloc[-1]
    price = float(L["Close"])

    # ── LAYER 1: TECHNICALS ────────────────────────
    tech_score, tech_reasons = score_stock(df)
    patterns = detect_candlestick_patterns(df)

    rsi  = _safe(L.get("RSI"))
    e9   = _safe(L.get("EMA_9"))
    e21  = _safe(L.get("EMA_21"))
    s50  = _safe(L.get("SMA_50"))
    s200 = _safe(L.get("SMA_200"))
    atr  = _safe(L.get("ATR")) or price * 0.02
    adx  = _safe(L.get("ADX"))
    mfi  = _safe(L.get("MFI"))
    cmf  = _safe(L.get("CMF"))
    vr   = _safe(L.get("VOL_RATIO"))

    msg  = f"DEEP ANALYSIS: {clean}\n"
    msg += f"⏰ {t.strftime('%I:%M %p, %d %b %Y')} IST\n"
    msg += "━" * 32 + "\n\n"

    msg += "📊 LAYER 1: TECHNICALS\n"
    msg += f"  Price: Rs{price:.2f}\n"
    if rsi:
        label = " [OVERSOLD]" if rsi < 30 else " [OVERBOUGHT]" if rsi > 70 else ""
        msg += f"  RSI(14): {rsi:.1f}{label}\n"
    if e9 and e21:
        trend = "BULLISH (9>21)" if e9 > e21 else "BEARISH (9<21)"
        msg += f"  EMA Trend: {trend}\n"
    if s50:
        pos = "ABOVE" if price > s50 else "BELOW"
        msg += f"  50-SMA: Rs{s50:.0f} (price {pos})\n"
    if s200:
        pos = "ABOVE (bull zone)" if price > s200 else "BELOW (bear zone)"
        msg += f"  200-SMA: Rs{s200:.0f} — {pos}\n"
    if adx:
        msg += f"  ADX: {adx:.0f} ({'Strong trend' if adx > 25 else 'Weak/choppy'})\n"
    if mfi:
        msg += f"  MFI: {mfi:.0f}\n"
    if vr:
        msg += f"  Volume Ratio: {vr:.1f}x\n"
    msg += f"  Technical Score: {tech_score:+d}\n"
    for r in tech_reasons[:5]:
        msg += f"  > {r}\n"
    if patterns:
        msg += "  Patterns:\n"
        for p in patterns[:3]:
            msg += f"  > {p}\n"

    # ── LAYER 2: FUNDAMENTALS ──────────────────────
    msg += "\n📋 LAYER 2: FUNDAMENTALS\n"
    fund = fetch_fundamentals(ticker)
    f_score, f_signals = fundamental_score(fund)

    pe = fund.get("pe"); fpe = fund.get("fpe"); pb = fund.get("pb")
    roe = fund.get("roe"); de = fund.get("de"); rg = fund.get("rg"); eg = fund.get("eg")
    target = fund.get("target"); rec = fund.get("rec"); mcap = fund.get("mcap",0)
    cat = fund.get("category","")

    if pe:    msg += f"  P/E: {pe:.1f}\n"
    if fpe:   msg += f"  Forward P/E: {fpe:.1f}\n"
    if pb:    msg += f"  P/B: {pb:.1f}\n"
    if roe:   msg += f"  ROE: {roe*100:.1f}%\n"
    if de:    msg += f"  Debt/Equity: {de:.0f}%\n"
    if rg:    msg += f"  Revenue Growth: {rg*100:.1f}%\n"
    if eg:    msg += f"  Earnings Growth: {eg*100:.1f}%\n"
    if mcap:  msg += f"  Market Cap: Rs{mcap:,.0f} Cr ({cat})\n"
    if target and price:
        upside = (target - price) / price * 100
        msg += f"  Analyst Target: Rs{target:.0f} ({upside:+.1f}% upside)\n"
    if rec:   msg += f"  Analyst Consensus: {rec.upper()}\n"
    msg += f"  Fundamental Score: {f_score:+d}\n"
    for s in f_signals[:4]:
        msg += f"  > {s}\n"

    # ── LAYER 3: MOMENTUM ──────────────────────────
    msg += "\n💰 LAYER 3: MOMENTUM\n"
    close = df["Close"]
    ret_5d = ret_20d = ret_60d = rel_str = 0.0
    try:
        if len(close) >= 60:
            ret_5d  = round((float(close.iloc[-1]) / float(close.iloc[-5])  - 1) * 100, 1)
            ret_20d = round((float(close.iloc[-1]) / float(close.iloc[-20]) - 1) * 100, 1)
            ret_60d = round((float(close.iloc[-1]) / float(close.iloc[-60]) - 1) * 100, 1)
            msg += f"  5-day return:  {ret_5d:+.1f}%\n"
            msg += f"  20-day return: {ret_20d:+.1f}%\n"
            msg += f"  60-day return: {ret_60d:+.1f}%\n"

        ni = yf.download("^NSEI", period="30d", interval="1d", progress=False)
        if isinstance(ni.columns, pd.MultiIndex):
            ni.columns = ni.columns.get_level_values(0)
        if len(ni) >= 20:
            n_ret   = round((float(ni["Close"].iloc[-1]) / float(ni["Close"].iloc[-20]) - 1) * 100, 1)
            rel_str = round(ret_20d - n_ret, 1)
            msg += f"  Relative Strength vs Nifty: {rel_str:+.1f}%\n"
            if rel_str > 3:   msg += "  >> OUTPERFORMING market\n"
            elif rel_str < -3: msg += "  >> UNDERPERFORMING market\n"
    except: pass

    # ── LAYER 4: NEWS & CORPORATE FILINGS ─────────
    msg += "\n📰 LAYER 4: NEWS & CORPORATE EVENTS\n"
    stock_news = fetch_stock_news(clean)
    pos_n = sum(1 for n in stock_news if n["sentiment"] == "POSITIVE")
    neg_n = sum(1 for n in stock_news if n["sentiment"] == "NEGATIVE")
    news_score = min(5, max(-5, pos_n - neg_n))

    if stock_news:
        for n in stock_news[:4]:
            icon = "🟢" if n["sentiment"] == "POSITIVE" else "🔴" if n["sentiment"] == "NEGATIVE" else "⚪"
            msg += f"  {icon} [{n['source']}] {n['title'][:70]}\n"
        msg += f"  Sentiment: {pos_n} positive, {neg_n} negative articles\n"
        # AI Sentiment Summary
        if stock_news[0].get("ai_summary"):
            msg += f"\n  🤖 AI Assessment: {stock_news[0]['ai_summary']}\n"
            msg += f"  Catalyst: {stock_news[0].get('ai_catalyst','?')} | Impact: {stock_news[0].get('timeframe','?')}\n"
    else:
        msg += "  No recent news — quiet period\n"

    # ── LAYER 5: HISTORICAL / SUPPORT-RESISTANCE ───
    msg += "\n📍 LAYER 5: KEY LEVELS & HISTORY\n"
    h52 = round(float(df["High"].max()), 0)
    l52 = round(float(df["Low"].min()), 0)
    sup = round(float(df["Low"].tail(20).min()), 0)
    res = round(float(df["High"].tail(20).max()), 0)
    pos_52 = round((price - l52) / (h52 - l52) * 100, 0) if h52 != l52 else 50

    msg += f"  52W High: Rs{h52:.0f}\n"
    msg += f"  52W Low: Rs{l52:.0f}\n"
    msg += f"  52W Position: {pos_52:.0f}% (0=low, 100=high)\n"
    msg += f"  20d Support: Rs{sup:.0f}\n"
    msg += f"  20d Resistance: Rs{res:.0f}\n"

    # Monthly seasonality
    try:
        df_s = df.copy()
        df_s["Month"]  = pd.to_datetime(df_s["Date"]).dt.month
        df_s["Return"] = df_s["Close"].pct_change()
        cm_ret = df_s[df_s["Month"] == t.month]["Return"].dropna()
        if len(cm_ret) > 8:
            avg_r = cm_ret.mean() * 100
            wr    = (cm_ret > 0).mean() * 100
            month_n = t.strftime("%B")
            msg += f"  Seasonality ({month_n}): avg {avg_r:+.1f}%, win rate {wr:.0f}%\n"
    except: pass

    # ── LAYER 6: MARKET SENTIMENT ──────────────────
    msg += "\n🌡 LAYER 6: MARKET SENTIMENT\n"
    sent_score = 0
    try:
        vx = yf.download("^INDIAVIX", period="5d", interval="1d", progress=False)
        if isinstance(vx.columns, pd.MultiIndex):
            vx.columns = vx.columns.get_level_values(0)
        if not vx.empty:
            vix_now  = float(vx["Close"].iloc[-1])
            vix_prev = float(vx["Close"].iloc[-2]) if len(vx) >= 2 else vix_now
            trend_v  = "rising" if vix_now > vix_prev else "falling"
            msg += f"  India VIX: {vix_now:.1f} ({trend_v})\n"
            if vix_now > 22 and trend_v == "falling":
                sent_score += 1; msg += "  >> VIX falling from high = fear subsiding (bullish for stocks)\n"
            elif vix_now > 22:
                sent_score -= 1; msg += "  >> VIX high and rising = avoid aggressive longs\n"
    except: pass
    try:
        ni = yf.download("^NSEI", period="15d", interval="1d", progress=False)
        if isinstance(ni.columns, pd.MultiIndex):
            ni.columns = ni.columns.get_level_values(0)
        if len(ni) >= 10:
            n_10d = ((float(ni["Close"].iloc[-1]) / float(ni["Close"].iloc[-10])) - 1) * 100
            label = "bullish" if n_10d > 2 else "bearish" if n_10d < -2 else "sideways"
            msg += f"  Nifty 10d trend: {n_10d:+.1f}% ({label})\n"
            if n_10d > 2: sent_score += 1
            elif n_10d < -2: sent_score -= 1
    except: pass

    # LAYER 7: PIVOT & RANGE ANALYSIS
    msg += "\n📐 LAYER 7: PIVOT & RANGE ANALYSIS\n"
    pivot_v = _safe(L.get("PIVOT"))
    s1_v = _safe(L.get("S1")); s2_v = _safe(L.get("S2"))
    r1_v = _safe(L.get("R1")); r2_v = _safe(L.get("R2"))
    rp_v = _safe(L.get("RANGE_POS"))
    h52_v = _safe(L.get("HIGH_52W")); l52_v = _safe(L.get("LOW_52W"))
    if pivot_v:
        msg += f"  Pivot:  Rs{pivot_v:.2f}\n"
        msg += f"  R2/R1:  Rs{r2_v:.2f} / Rs{r1_v:.2f}\n" if r1_v and r2_v else ""
        msg += f"  S1/S2:  Rs{s1_v:.2f} / Rs{s2_v:.2f}\n" if s1_v and s2_v else ""
    if rp_v is not None:
        msg += f"  52W Range: {rp_v*100:.0f}% | Low: Rs{l52_v:.0f} | High: Rs{h52_v:.0f}\n" if l52_v and h52_v else ""
        zone = "Deep Value (bottom 15%)" if rp_v < 0.15 else "Breakout Zone (top 10%)" if rp_v > 0.9 else "Mid Range"
        msg += f"  Position: {zone}\n"

    # ── COMPOSITE SCORE + VERDICT ──────────────────
    total_score = tech_score + f_score + news_score + sent_score
    msg += "\n" + "━" * 32 + "\n"

    if total_score >= 8:
        verdict = "STRONG BUY"; vicon = "🟢🟢"
    elif total_score >= 5:
        verdict = "BUY";         vicon = "🟢"
    elif total_score >= 2:
        verdict = "WEAK BUY";   vicon = "🟡"
    elif total_score <= -8:
        verdict = "STRONG SELL"; vicon = "🔴🔴"
    elif total_score <= -4:
        verdict = "SELL";        vicon = "🔴"
    else:
        verdict = "HOLD / NEUTRAL"; vicon = "⚪"

    msg += f"\n{vicon} VERDICT: {verdict}\n"
    msg += f"Composite Score: {total_score:+d}\n"
    msg += f"  Technical: {tech_score:+d}  Fundamental: {f_score:+d}  News: {news_score:+d}  Sentiment: {sent_score:+d}\n"

    # ── TRADE PLAN ────────────────────────────────
    if total_score >= 2:
        msg += "\n💰 TRADE PLAN:\n"
        if total_score >= 5:
            msg += f"  BTST:  Entry Rs{price:.0f} | Target Rs{price+1.5*atr:.0f} | SL Rs{price-1.2*atr:.0f} | Hold 1-2d\n"
        msg += f"  SWING: Entry Rs{price:.0f} | Target Rs{price+3*atr:.0f} | SL Rs{price-2*atr:.0f} | Hold 5-15d\n"
        msg += f"  POSITIONAL: Target Rs{price+5*atr:.0f} | SL Rs{price-2.5*atr:.0f} | Hold 1-3m\n"
        msg += f"\n  Quick buy: /buy {clean} {price:.0f} 10 {price-2*atr:.0f} {price+3*atr:.0f}\n"

        # Position sizing
        atr_val = _safe(L.get("ATR")) or price * 0.02
        sl_price = round(price - 2 * atr_val, 2)
        t1_price = round(price + 3 * atr_val, 2)
        sizing_str = format_position_sizing(price, sl_price, t1_price)
        if sizing_str:
            msg += f"\n{sizing_str}"

        # Explain WHY to buy
        msg += "\n  WHY BUY:\n"
        for r in tech_reasons[:3]:
            msg += f"  + {r}\n"
        for s in f_signals[:2]:
            msg += f"  + {s}\n"
        if stock_news:
            pos_titles = [n["title"] for n in stock_news if n["sentiment"] == "POSITIVE"]
            for pt in pos_titles[:1]:
                msg += f"  + News: {pt[:70]}\n"

        # Why to be careful
        risk_flags = [r for r in tech_reasons if any(w in r.lower() for w in
                      ["overbought","bearish","declining","below","breakdown","weak"])]
        if risk_flags:
            msg += "\n  RISKS TO WATCH:\n"
            for rf in risk_flags[:2]:
                msg += f"  - {rf}\n"

    elif total_score <= -4:
        msg += "\n⚠️ AVOID BUYING.\n"
        msg += f"  Watch level: Rs{sup:.0f} (if this holds, re-evaluate)\n"
        msg += "  WHY NOT BUY:\n"
        for r in tech_reasons[:3]:
            msg += f"  - {r}\n"
    else:
        msg += "\n⏸ NEUTRAL — No clear edge. Wait for stronger signal.\n"
        msg += f"  Watchlist it. Alert when price reaches Rs{sup:.0f} (support).\n"

    # Return msg + ai_data dict for separate debate call
    ai_data = {
        "clean": clean, "price": price, "total_score": total_score,
        "tech_score": tech_score, "f_score": f_score,
        "news_score": news_score, "sent_score": sent_score,
        "tech_reasons": tech_reasons, "patterns": patterns,
        "pe": pe, "fpe": fpe, "roe": roe, "de": de,
        "rg": rg, "eg": eg, "target": target, "rec": rec,
        "ret_5d": ret_5d, "ret_20d": ret_20d, "ret_60d": ret_60d,
        "rel_str": rel_str, "pos_n": pos_n, "neg_n": neg_n,
        "stock_news": stock_news, "l52": l52, "h52": h52,
        "pos_52": pos_52, "sup": sup, "res": res, "atr": atr,
    }
    return msg, ai_data


def deep_analyze_split(symbol_input):
    """Wrapper that calls deep_analyze and returns (msg, ai_data)."""
    return deep_analyze(symbol_input)


def run_ai_debate(ai_data):
    """Run the Bull/Bear/CIO AI debate using pre-collected stock data. Returns debate string."""
    try:
        clean       = ai_data["clean"]
        price       = ai_data["price"]
        total_score = ai_data["total_score"]
        tech_score  = ai_data["tech_score"]
        f_score     = ai_data["f_score"]
        news_score  = ai_data["news_score"]
        sent_score  = ai_data["sent_score"]
        tech_reasons= ai_data["tech_reasons"]
        patterns    = ai_data["patterns"]
        pe          = ai_data["pe"]
        fpe         = ai_data["fpe"]
        roe         = ai_data["roe"]
        de          = ai_data["de"]
        rg          = ai_data["rg"]
        eg          = ai_data["eg"]
        target      = ai_data["target"]
        rec         = ai_data["rec"]
        ret_5d      = ai_data["ret_5d"]
        ret_20d     = ai_data["ret_20d"]
        ret_60d     = ai_data["ret_60d"]
        rel_str     = ai_data["rel_str"]
        pos_n       = ai_data["pos_n"]
        neg_n       = ai_data["neg_n"]
        stock_news  = ai_data["stock_news"]
        l52         = ai_data["l52"]
        h52         = ai_data["h52"]
        pos_52      = ai_data["pos_52"]
        sup         = ai_data["sup"]
        res         = ai_data["res"]
        atr         = ai_data["atr"]

        stock_context = f"""STOCK: {clean} | PRICE: Rs{price:.2f}
COMPOSITE SCORE: {total_score} | TECHNICAL: {tech_score} | FUNDAMENTAL: {f_score} | NEWS: {news_score} | SENTIMENT: {sent_score}
TECHNICAL SIGNALS: {', '.join(tech_reasons[:5])}
CHART PATTERNS: {', '.join(patterns[:3]) if patterns else 'None'}
FUNDAMENTALS: PE={pe}, FwdPE={fpe}, ROE={round(roe*100,1) if roe else 'N/A'}%, D/E={de}, RevGrowth={round(rg*100,1) if rg else 'N/A'}%, EPS Growth={round(eg*100,1) if eg else 'N/A'}%
ANALYST TARGET: Rs{int(target) if target else 'N/A'} ({round((target-price)/price*100,1) if target and price else 'N/A'}% upside) | CONSENSUS: {rec}
MOMENTUM: 5d={ret_5d:+.1f}% | 20d={ret_20d:+.1f}% | 60d={ret_60d:+.1f}% | vs Nifty={rel_str:+.1f}%
NEWS: {pos_n} positive, {neg_n} negative | Headlines: {'; '.join(n['title'][:55] for n in stock_news[:3])}
52W RANGE: Rs{l52:.0f}–Rs{h52:.0f} | Position: {pos_52:.0f}% from low
KEY LEVELS: Support Rs{sup:.0f} | Resistance Rs{res:.0f} | ATR=Rs{atr:.1f}"""

        bull_prompt = f"""You are a BULL analyst at an Indian equity fund. Find the STRONGEST reasons to BUY {clean} right now.
Be aggressive, specific, use exact rupee numbers. Do NOT mention risks.

{stock_context}

Format:
🐂 BULL CASE — {clean}
1. [Technical reason with exact price levels]
2. [Fundamental reason with exact numbers]
3. [Catalyst or momentum reason]
PRICE TARGET: Rs? | ENTRY ZONE: Rs? | STOP: Rs?"""

        bear_prompt = f"""You are a BEAR analyst at an Indian equity fund. Find the STRONGEST reasons to AVOID {clean} right now.
Be aggressive, specific, use exact rupee numbers. Do NOT mention positives.

{stock_context}

Format:
🐻 BEAR CASE — {clean}
1. [Technical risk with exact price levels]
2. [Fundamental weakness with exact numbers]
3. [Macro or sector risk]
DOWNSIDE TARGET: Rs? | AVOID BELOW: Rs?"""

        arb_prompt = f"""You are the CIO of a ₹500 crore Indian equity fund. Give the FINAL verdict on {clean}.

{stock_context}

⚖️ CIO VERDICT — {clean}
DECISION: [STRONG BUY/BUY/HOLD/SELL/STRONG SELL]
CONVICTION: [1-10]/10
FAIR VALUE: Rs?
12M TARGET: Rs?
STOP LOSS: Rs?
RISK:REWARD = ?:?
SWING TRADE: Entry Rs{price:.0f} → Target Rs? | SL Rs? (5-15 days)
KEY INSIGHT: [One sentence — most important thing to know right now]"""

        bull_out = ai_call(bull_prompt, 400)
        bear_out = ai_call(bear_prompt, 400)
        arb_out  = ai_call(arb_prompt, 500) if (bull_out or bear_out) else None

        debate = "━" * 32 + "\n🤖 AI ANALYST DEBATE\n" + "━" * 32 + "\n"
        if bull_out: debate += f"\n{bull_out}\n"
        if bear_out: debate += f"\n{bear_out}\n"
        if arb_out:  debate += f"\n{arb_out}\n"
        if not (bull_out or bear_out):
            debate += "\n⚠️ AI debate failed — check Railway logs for API error.\n"
        return debate
    except Exception as e:
        logger.warning(f"run_ai_debate error: {e}")
        return f"⚠️ AI debate error: {e}"


# ============================================
# TELEGRAM COMMAND HANDLERS
# ============================================

# ── POSITION SIZING ───────────────────────────────────────────────


def mid_morning_check():
    """Runs at 11:45 AM IST (06:15 UTC) — market update 2.5 hours in."""
    logger.info("Running mid-morning check (11:45 AM IST)...")
    t = now_ist()
    de_time, de_label = now_german()
    msg  = "☀️ MID-MORNING CHECK\n"
    msg += f"📅 {t.strftime('%I:%M %p, %d %b %Y')} IST | {de_time.strftime('%I:%M %p')} {de_label}\n"
    msg += "Market 2.5 hrs in. Quick pulse:\n"
    msg += "━" * 32 + "\n\n"

    try:
        nifty = yf.download("^NSEI", period="2d", interval="1d", progress=False)
        if isinstance(nifty.columns, pd.MultiIndex):
            nifty.columns = nifty.columns.get_level_values(0)
        if len(nifty) >= 2:
            n_curr = float(nifty["Close"].iloc[-1])
            n_prev = float(nifty["Close"].iloc[-2])
            n_chg  = round((n_curr - n_prev) / n_prev * 100, 2)
            icon   = "🟢" if n_chg >= 0 else "🔴"
            msg += f"{icon} Nifty 50: {n_curr:,.0f} ({n_chg:+.2f}%)\n\n"
    except: pass

    msg += "💼 PORTFOLIO MOVERS (>3%):\n"
    found = False
    for h in get_active_portfolio():
        try:
            d = yf.download(h["symbol"], period="2d", interval="1d", progress=False)
            if isinstance(d.columns, pd.MultiIndex):
                d.columns = d.columns.get_level_values(0)
            if len(d) < 2: continue
            ltp  = float(d["Close"].iloc[-1])
            prev = float(d["Close"].iloc[-2])
            day_chg = round((ltp - prev) / prev * 100, 2)
            if abs(day_chg) >= 3:
                icon = "🟢" if day_chg >= 0 else "🔴"
                msg += f"  {icon} {h['name'][:18]}: {day_chg:+.1f}% (Rs{ltp:.0f})\n"
                found = True
        except: continue
    if not found:
        msg += "  No major portfolio moves yet.\n"

    msg += "\nNext: Mid-day scan at 1:00 PM IST | Pre-close at 3:00 PM IST"
    check_watchlist_positions()
    send_telegram_plain(msg)
    logger.info("Mid-morning check sent.")


def pre_close_check():
    """Runs at 3:00 PM IST (09:30 UTC) — 30 min before market close."""
    logger.info("Running pre-close check (3:00 PM IST)...")
    t = now_ist()
    de_time, de_label = now_german()
    msg  = "⏰ PRE-CLOSE CHECK\n"
    msg += f"📅 {t.strftime('%I:%M %p, %d %b %Y')} IST | {de_time.strftime('%I:%M %p')} {de_label}\n"
    msg += "30 minutes to market close. Portfolio status:\n"
    msg += "━" * 32 + "\n\n"

    alerts = []
    holdings_summary = []
    for h in get_active_portfolio():
        try:
            d = yf.download(h["symbol"], period="2d", interval="1d", progress=False)
            if isinstance(d.columns, pd.MultiIndex):
                d.columns = d.columns.get_level_values(0)
            if len(d) < 1: continue
            ltp  = float(d["Close"].iloc[-1])
            prev = float(d["Close"].iloc[-2]) if len(d) >= 2 else ltp
            day_chg   = round((ltp - prev) / prev * 100, 2)
            total_pnl = round((ltp - h["avg"]) / h["avg"] * 100, 2)
            curr_val  = round(ltp * h["qty"], 0)
            pnl_rs    = round(curr_val - h["avg"] * h["qty"], 0)
            icon = "🟢" if day_chg >= 0 else "🔴"
            if day_chg <= -2.0:
                alerts.append(f"🚨 EXIT ALERT: {h['name'][:18]} down {day_chg:.1f}% — consider cutting loss")
            elif day_chg >= 4.0:
                alerts.append(f"💰 PROFIT ALERT: {h['name'][:18]} up {day_chg:.1f}% — consider booking partial profit")
            holdings_summary.append(
                f"  {icon} {h['name'][:16]}: Rs{ltp:.0f} ({day_chg:+.1f}% day | {total_pnl:+.1f}% overall | P&L: Rs{pnl_rs:+.0f})"
            )
        except: continue

    if alerts:
        msg += "🚨 ACTION ALERTS:\n"
        for a in alerts:
            msg += f"{a}\n"
        msg += "\n"

    msg += "📊 HOLDINGS SNAPSHOT:\n"
    for line in holdings_summary[:12]:
        msg += f"{line}\n"

    msg += f"\n⏳ Market closes in 30 min. Review positions carefully.\n"
    msg += "Use /wpositions to see watchlist tracker status."
    check_watchlist_positions()
    send_telegram_plain(msg)
    logger.info("Pre-close check sent.")


def weekly_performance_report():
    """Runs every Sunday — sends weekly performance summary."""
    try:
        stats = get_performance_stats()
        if not stats:
            return
        open_recs = get_open_recommendations()
        t = now_ist()
        msg  = f"📊 WEEKLY PERFORMANCE REPORT\n"
        msg += f"Week ending {t.strftime('%d %b %Y')}\n"
        msg += f"━━━━━━━━━━━━━━━━━━━━━━\n"
        msg += f"Win Rate:    {stats['win_rate']}%\n"
        msg += f"Avg Return:  {stats['avg_return']:+.2f}%\n"
        msg += f"Total Calls: {stats['total']} | Wins: {stats['wins']} | Losses: {stats['losses']}\n"
        msg += f"Open Now:    {len(open_recs) if open_recs else 0} positions\n"
        msg += "View full dashboard on Railway web URL."
        send_telegram_plain(msg)
    except Exception as e:
        logger.error(f"Weekly report error: {e}")


def _run_if_trading(fn):
    if is_trading_day():
        fn()
    else:
        logger.info(f"⏭ Skipping {fn.__name__} — weekend (IST)")


def _watchlist_check_if_market_open():
    if not is_trading_day():
        return
    now = now_ist()
    market_open  = now.replace(hour=9,  minute=15, second=0, microsecond=0)
    market_close = now.replace(hour=15, minute=30, second=0, microsecond=0)
    if market_open <= now <= market_close:
        check_watchlist_positions()


def run_scheduler():
    schedule.every().day.at("03:30").do(lambda: _run_if_trading(premarket_brief))
    schedule.every().day.at("04:00").do(lambda: _run_if_trading(post_opening_scan))
    schedule.every().day.at("06:15").do(lambda: _run_if_trading(mid_morning_check))
    schedule.every().day.at("07:30").do(lambda: _run_if_trading(midday_scan))
    schedule.every().day.at("09:30").do(lambda: _run_if_trading(pre_close_check))
    schedule.every().day.at("10:00").do(lambda: _run_if_trading(eod_summary))
    schedule.every().sunday.at("08:00").do(weekly_performance_report)

    for utc_h in range(3, 11):
        for utc_m in [0, 15, 30, 45]:
            total_min = utc_h * 60 + utc_m
            if total_min < 3*60+45 or total_min > 10*60:
                continue
            schedule.every().day.at(f"{utc_h:02d}:{utc_m:02d}").do(_watchlist_check_if_market_open)

    logger.info("⏰ Scheduler started:")
    logger.info("   03:30 UTC (09:00 IST) — Pre-market brief")
    logger.info("   04:00 UTC (09:30 IST) — Post-opening scan")
    logger.info("   06:15 UTC (11:45 IST) — Mid-morning check")
    logger.info("   07:30 UTC (13:00 IST) — Mid-day alert")
    logger.info("   09:30 UTC (15:00 IST) — Pre-close check")
    logger.info("   10:00 UTC (15:30 IST) — EOD summary")
    logger.info("   Sunday 08:00 UTC — Weekly performance report")

    while True:
        schedule.run_pending()
        time.sleep(30)

def format_position_sizing(price, sl, t1, t2=None):
    if price <= 0 or sl <= 0:
        return ""
    risk_per_share = abs(price - sl)
    if risk_per_share <= 0:
        return ""
    risk_pct   = round(risk_per_share / price * 100, 2)
    reward_t1  = round(abs(t1 - price) / price * 100, 2) if t1 else 0
    rr         = round(reward_t1 / risk_pct, 1) if risk_pct > 0 else 0
    qty_5k  = max(1, int(5000  / risk_per_share))
    qty_15k = max(1, int(15000 / risk_per_share))
    inv_5k  = round(qty_5k  * price, 0)
    inv_15k = round(qty_15k * price, 0)
    lines  = f"  💰 POSITION SIZING:\n"
    lines += f"     Risk/share: Rs{risk_per_share:.2f} ({risk_pct}% SL) | R:R = 1:{rr}\n"
    lines += f"     Rs5,000 risk  → {qty_5k} shares  (invest Rs{inv_5k:,.0f})\n"
    lines += f"     Rs15,000 risk → {qty_15k} shares (invest Rs{inv_15k:,.0f})\n"
    return lines


# ── TELEGRAM COMMANDS ─────────────────────────────────────────────

async def cmd_analyze(update, context):
    if str(update.effective_chat.id) != str(CHAT_ID):
        return
    if not context.args:
        await update.message.reply_text(
            "Usage: /analyze RELIANCE\nOr: /analyze tata power\n\nTakes 60-90 seconds."
        )
        return
    symbol = " ".join(context.args).strip()
    if symbol.startswith("-"):
        await update.message.reply_text(
            "⚠️ That doesn't look like a stock name.\n\n"
            "Usage: /analyze RELIANCE\nFor macro use: /macro\nFor brief use: /brief"
        )
        return
    await update.message.reply_text(f"🔍 Analyzing {symbol.upper()}...\nReady in ~60-90 seconds.")
    loop = asyncio.get_event_loop()

    # Step 1: Run the main analysis (no AI calls) — fast
    result, ai_data = await loop.run_in_executor(None, deep_analyze_split, symbol)

    # Step 2: Send main analysis immediately
    for chunk in [result[i:i+4000] for i in range(0, len(result), 4000)]:
        await update.message.reply_text(chunk)

    # Step 3: Run AI debate separately and send as second message
    if ai_data and ANTHROPIC_KEY and ANTHROPIC_KEY != "paste_your_sk-ant_key_here":
        await update.message.reply_text("🤖 Running AI analyst debate...")
        debate = await loop.run_in_executor(None, run_ai_debate, ai_data)
        if debate:
            for chunk in [debate[i:i+4000] for i in range(0, len(debate), 4000)]:
                await update.message.reply_text(chunk)


async def cmd_brief(update, context):
    if str(update.effective_chat.id) != str(CHAT_ID):
        return
    await update.message.reply_text("📊 Generating pre-market brief... (~2-3 min)")
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, premarket_brief)


async def cmd_postscan(update, context):
    if str(update.effective_chat.id) != str(CHAT_ID):
        return
    await update.message.reply_text("🔍 Running post-opening scan... (~3-5 min)")
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, post_opening_scan)


async def cmd_wbuy(update, context):
    if str(update.effective_chat.id) != str(CHAT_ID):
        return
    args = context.args
    if not args or len(args) < 2:
        await update.message.reply_text("Usage: /wbuy SYMBOL PRICE [SL] [TARGET]")
        return
    try:
        symbol    = args[0].upper()
        buy_price = float(args[1])
        sl        = float(args[2]) if len(args) > 2 else round(buy_price * 0.95, 2)
        target    = float(args[3]) if len(args) > 3 else round(buy_price * 1.10, 2)
        add_watchlist_buy(symbol, buy_price, sl=sl, target=target)
        await update.message.reply_text(
            f"✅ Added: {symbol} @ Rs{buy_price}\n  SL: Rs{sl} | Target: Rs{target}"
        )
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")


async def cmd_wpositions(update, context):
    if str(update.effective_chat.id) != str(CHAT_ID):
        return
    try:
        with open(WATCHLIST_FILE) as f:
            positions = json.load(f)
    except:
        positions = []
    watching = [p for p in positions if p.get("status") == "WATCHING"]
    if not watching:
        await update.message.reply_text("No active watchlist positions.")
        return
    msg = "📋 WATCHLIST POSITIONS:\n━━━━━━━━━━━━━━━━━━━━━━\n"
    for p in watching:
        try:
            ltp = get_ltp(p["symbol"]) or 0
            if not ltp:
                d = yf.download(p["symbol"] + ".NS", period="1d", interval="1d", progress=False)
                if isinstance(d.columns, pd.MultiIndex): d.columns = d.columns.get_level_values(0)
                ltp = float(d["Close"].iloc[-1]) if len(d) >= 1 else 0
            pnl = round((ltp - p["buy_price"]) / p["buy_price"] * 100, 2) if p.get("buy_price") else 0
            icon = "🟢" if pnl >= 0 else "🔴"
            msg += f"{icon} {p['symbol']} | Buy: Rs{p['buy_price']} | Now: Rs{ltp:.0f} ({pnl:+.1f}%)\n"
            msg += f"   SL: Rs{p.get('sl','?')} | T: Rs{p.get('target','?')} | {p.get('trade_type','')}\n"
        except:
            msg += f"  {p['symbol']} @ Rs{p.get('buy_price','?')}\n"
    await update.message.reply_text(msg)


async def cmd_wclear(update, context):
    if str(update.effective_chat.id) != str(CHAT_ID):
        return
    try:
        with open(WATCHLIST_FILE) as f:
            positions = json.load(f)
        active = [p for p in positions if p.get("status") == "WATCHING"]
        with open(WATCHLIST_FILE, "w") as f:
            json.dump(active, f, indent=2)
        await update.message.reply_text(f"✅ Cleared. {len(active)} active remaining.")
    except:
        await update.message.reply_text("No watchlist file found.")


async def cmd_price(update, context):
    if str(update.effective_chat.id) != str(CHAT_ID):
        return
    if not context.args:
        await update.message.reply_text("Usage: /price TCS")
        return
    sym = resolve_ticker(" ".join(context.args))
    try:
        clean = sym.replace(".NS", "")
        ltp = get_ltp(clean)
        if not ltp:
            d = yf.download(sym, period="2d", interval="1d", progress=False)
            if isinstance(d.columns, pd.MultiIndex): d.columns = d.columns.get_level_values(0)
            ltp  = float(d["Close"].iloc[-1])
            prev = float(d["Close"].iloc[-2]) if len(d) >= 2 else ltp
            chg  = round((ltp - prev) / prev * 100, 2)
        else:
            chg = 0
        icon = "🟢" if chg >= 0 else "🔴"
        await update.message.reply_text(f"{icon} {clean}: Rs{ltp:.2f} ({chg:+.2f}%)")
    except Exception as e:
        await update.message.reply_text(f"Could not fetch {sym}: {e}")


async def cmd_size(update, context):
    if str(update.effective_chat.id) != str(CHAT_ID):
        return
    args = context.args
    if not args or len(args) < 2:
        await update.message.reply_text("Usage: /size PRICE SL [TARGET]\nExample: /size 1328 1251 1443")
        return
    try:
        price = float(args[0])
        sl    = float(args[1])
        t1    = float(args[2]) if len(args) > 2 else round(price * 1.08, 2)
        risk_per_share = abs(price - sl)
        risk_pct       = round(risk_per_share / price * 100, 2)
        reward_pct     = round(abs(t1 - price) / price * 100, 2)
        rr             = round(reward_pct / risk_pct, 1) if risk_pct > 0 else 0
        msg  = f"📐 POSITION SIZING\n"
        msg += f"━━━━━━━━━━━━━━━━━━━━━━\n"
        msg += f"Entry: Rs{price:.2f} | SL: Rs{sl:.2f} ({risk_pct}% risk)\n"
        msg += f"Target: Rs{t1:.2f} ({reward_pct}%) | R:R = 1:{rr}\n"
        msg += f"Risk/share: Rs{risk_per_share:.2f}\n"
        msg += f"━━━━━━━━━━━━━━━━━━━━━━\n"
        for cap in [2000, 5000, 10000, 15000, 25000, 50000]:
            qty    = max(1, int(cap / risk_per_share))
            total  = round(qty * price, 0)
            loss   = round(qty * risk_per_share, 0)
            profit = round(qty * abs(t1 - price), 0)
            msg += f"Rs{cap:,} risk → {qty} shares | Invest Rs{total:,.0f} | Loss Rs{loss:,} | Profit Rs{profit:,}\n"
        await update.message.reply_text(msg)
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")


async def cmd_performance(update, context):
    if str(update.effective_chat.id) != str(CHAT_ID):
        return
    await update.message.reply_text("📊 Fetching performance stats...")
    try:
        stats = get_performance_stats()
        open_recs = get_open_recommendations()
        if not stats or stats.get("total", 0) == 0:
            await update.message.reply_text(
                f"No closed recommendations yet.\nOpen positions being tracked: {len(open_recs) if open_recs else 0}"
            )
            return
        icon = "🟢" if stats["win_rate"] >= 50 else "🔴"
        msg  = f"📊 BOT PERFORMANCE\n━━━━━━━━━━━━━━━━━━━━━━\n"
        msg += f"Total Calls:  {stats['total']}\n"
        msg += f"Wins:         {stats['wins']} ✅\n"
        msg += f"Losses:       {stats['losses']} ❌\n"
        msg += f"Win Rate:     {icon} {stats['win_rate']}%\n"
        msg += f"Avg Return:   {stats['avg_return']:+.2f}%\n"
        msg += f"Best Call:    +{stats['best']:.2f}%\n"
        msg += f"Worst Call:   {stats['worst']:.2f}%\n"
        msg += f"Open Now:     {len(open_recs) if open_recs else 0}\n"
        await update.message.reply_text(msg)
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")


async def cmd_updateportfolio(update, context):
    if str(update.effective_chat.id) != str(CHAT_ID):
        return
    args = context.args
    if not args or len(args) < 3:
        await update.message.reply_text(
            "Usage: /updateportfolio SYMBOL PRICE QTY\nExample: /updateportfolio TATAPOWER 145.50 20"
        )
        return
    try:
        symbol = args[0].upper().replace(".NS", "")
        price  = float(args[1])
        qty    = int(args[2])
        name   = " ".join(args[3:]) if len(args) > 3 else symbol
        ok = upsert_holding(symbol, name, qty, price, source="manual")
        if ok:
            action = "✅ Updated" if qty > 0 else "🚪 Exited"
            await update.message.reply_text(f"{action}: {symbol} | Qty: {qty} | Avg: Rs{price:.2f}")
        else:
            await update.message.reply_text("❌ Failed. Check Supabase connection.")
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")


async def cmd_syncportfolio(update, context):
    if str(update.effective_chat.id) != str(CHAT_ID):
        return
    await update.message.reply_text("🔄 Syncing from Groww...")
    synced = sync_from_groww()
    if synced:
        lines = "\n".join([f"  {h['symbol']}: {h['qty']} @ Rs{h['avg']:.2f}" for h in synced[:10]])
        await update.message.reply_text(f"✅ Synced {len(synced)} holdings:\n{lines}")
    else:
        await update.message.reply_text("⚠️ Groww sync failed. Use /updateportfolio to add manually.")


async def handle_text_message(update, context):
    """Interactive buy flow — reply with number after scan to track a buy."""
    if str(update.effective_chat.id) != str(CHAT_ID):
        return
    text    = update.message.text.strip()
    chat_id = str(update.effective_chat.id)

    if chat_id in PENDING_TRADES:
        state = PENDING_TRADES[chat_id]
        if state["step"] == "awaiting_price":
            try:
                buy_price = float(text.replace(",","").replace("Rs","").replace("₹","").strip())
                PENDING_TRADES[chat_id]["buy_price"] = buy_price
                PENDING_TRADES[chat_id]["step"]      = "awaiting_qty"
                await update.message.reply_text(
                    f"Got it — {state['symbol']} @ Rs{buy_price:.2f}\nHow many shares did you buy?"
                )
            except:
                await update.message.reply_text("Please send a valid price. Example: 1328")
            return
        if state["step"] == "awaiting_qty":
            try:
                qty        = int(text.strip())
                buy_price  = state["buy_price"]
                symbol     = state["symbol"]
                rec        = state.get("rec", {})
                total_inv  = round(buy_price * qty, 2)
                sl         = rec.get("sl",  round(buy_price * 0.95, 2))
                t1         = rec.get("t1",  round(buy_price * 1.08, 2))
                t2         = rec.get("t2",  round(buy_price * 1.15, 2))
                hold       = rec.get("hold", "5-15 days")
                trade_type = rec.get("type", "SWING")
                add_watchlist_buy(symbol, buy_price, sl=sl, target=t1,
                                  trade_type=trade_type, reason=f"User buy | qty={qty}")
                del PENDING_TRADES[chat_id]
                await update.message.reply_text(
                    f"✅ TRADE SAVED\n━━━━━━━━━━━━━━━━━━━━━━\n"
                    f"Stock: {symbol} | Buy: Rs{buy_price:.2f} | Qty: {qty}\n"
                    f"Total: Rs{total_inv:,.2f} | Type: {trade_type}\n"
                    f"SL: Rs{sl:.2f} | T1: Rs{t1:.2f} | T2: Rs{t2:.2f}\n"
                    f"I'll alert you when SL or target is hit.\n"
                    f"Use /wpositions to see all tracked buys."
                )
            except:
                await update.message.reply_text("Please send a valid quantity. Example: 10")
            return

    if text.isdigit():
        num = int(text)
        if 1 <= num <= len(LAST_RECOMMENDATIONS):
            rec = LAST_RECOMMENDATIONS[num - 1]
            PENDING_TRADES[chat_id] = {"step": "awaiting_price", "symbol": rec["symbol"], "rec": rec}
            await update.message.reply_text(
                f"📈 Selected #{num}: {rec['symbol']}\n"
                f"Suggested price: Rs{rec['price']:.2f}\n\nWhat price did you buy at?"
            )
        elif LAST_RECOMMENDATIONS:
            await update.message.reply_text(
                f"Send a number 1–{len(LAST_RECOMMENDATIONS)}, or /wbuy SYMBOL PRICE."
            )
        else:
            await update.message.reply_text(
                "No recent recommendations. Use /brief or /postscan to generate some."
            )


# ── DASHBOARD SERVER (runs in background thread) ──────────────────

def _start_dashboard_server():
    """Start a minimal HTTP server on Railway's PORT so the web process stays alive."""
    try:
        from http.server import HTTPServer, BaseHTTPRequestHandler
        port = int(os.getenv("PORT", 8080))

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, *a): pass  # silence access logs
            def do_GET(self):
                body = b"<html><body><h2>Stock Intelligence Bot is ONLINE</h2><p>Telegram bot is running. Dashboard coming soon.</p></body></html>"
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = HTTPServer(("0.0.0.0", port), _Handler)
        logger.info(f"Dashboard HTTP server listening on port {port}")
        server.serve_forever()
    except Exception as e:
        logger.warning(f"Dashboard server failed to start: {e}")


# ── MAIN ──────────────────────────────────────────────────────────

def main():
    t = now_ist()
    de_time, de_label = now_german()

    # Start HTTP server in background (Railway requires a web process to bind PORT)
    dash_thread = threading.Thread(target=_start_dashboard_server, daemon=True)
    dash_thread.start()

    print()
    print("=" * 55)
    print("  Market Intelligence Bot v3 — STARTING")
    print(f"  {t.strftime('%I:%M %p, %d %b %Y')} IST | {de_time.strftime('%I:%M %p')} {de_label}")
    print(f"  {angel_status_line()}")
    print("=" * 55)
    print()
    print("  Schedule (IST → UTC):")
    print("  09:00 → 03:30  Pre-market brief")
    print("  09:30 → 04:00  Post-opening scan")
    print("  11:45 → 06:15  Mid-morning check")
    print("  01:00 → 07:30  Mid-day alert")
    print("  03:00 → 09:30  Pre-close check")
    print("  03:30 → 10:00  EOD summary")
    print()

    sched_thread = threading.Thread(target=run_scheduler, daemon=True)
    sched_thread.start()

    send_telegram_plain(
        f"🤖 Market Intelligence Bot v3 ONLINE\n"
        f"⏰ {t.strftime('%I:%M %p, %d %b %Y')} IST | {de_time.strftime('%I:%M %p')} {de_label}\n"
        f"{angel_status_line()}\n\n"
        f"Schedule (Mon–Fri IST):\n"
        f"  09:00 AM — Pre-market brief\n"
        f"  09:30 AM — Post-opening scan\n"
        f"  11:45 AM — Mid-morning check\n"
        f"  01:00 PM — Mid-day alert\n"
        f"  03:00 PM — Pre-close check\n"
        f"  03:30 PM — EOD summary\n"
        f"  Every 15 min — Watchlist tracker\n\n"
        f"New commands:\n"
        f"  /size PRICE SL TARGET — Position sizing\n"
        f"  /performance — Win rate & stats\n"
        f"  /updateportfolio SYMBOL PRICE QTY\n"
        f"  /syncportfolio — Sync from Groww\n"
        f"  Reply 1-6 after any scan to track a buy instantly."
    )

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("analyze",          cmd_analyze))
    app.add_handler(CommandHandler("a",                cmd_analyze))
    app.add_handler(CommandHandler("brief",            cmd_brief))
    app.add_handler(CommandHandler("postscan",         cmd_postscan))
    app.add_handler(CommandHandler("wbuy",             cmd_wbuy))
    app.add_handler(CommandHandler("wpositions",       cmd_wpositions))
    app.add_handler(CommandHandler("wp",               cmd_wpositions))
    app.add_handler(CommandHandler("wclear",           cmd_wclear))
    app.add_handler(CommandHandler("price",            cmd_price))
    app.add_handler(CommandHandler("size",             cmd_size))
    app.add_handler(CommandHandler("performance",      cmd_performance))
    app.add_handler(CommandHandler("perf",             cmd_performance))
    app.add_handler(CommandHandler("updateportfolio",  cmd_updateportfolio))
    app.add_handler(CommandHandler("syncportfolio",    cmd_syncportfolio))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_message))

    print("  ✅ Bot is ONLINE!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
