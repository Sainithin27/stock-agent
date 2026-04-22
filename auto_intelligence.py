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
#   01:00 PM IST → 07:30 AM UTC  Mid-day scan
#     Only fires if strong signals (score ≥ 5) detected.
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

# ============================================
# WATCHLIST TRACKING
# When the bot recommends a stock and you say "I'll buy this",
# type /wbuy SYMBOL PRICE  — it saves here and checks every 15 min.
# Storage: data/watchlist_buys.json
# ============================================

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


# ============================================
# INDICATOR ENGINE  (used by all tasks)
# ============================================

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

    return df


def score_stock(df):
    """
    Multi-factor scoring system.
    Returns (score, reasons_list).
    Positive = bullish, Negative = bearish.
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

    return results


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
        body = {"model": "claude-sonnet-4-20250514", "max_tokens": max_tokens,
                "messages": [{"role": "user", "content": prompt}]}
        r = requests.post("https://api.anthropic.com/v1/messages",
                          headers=headers, json=body, timeout=timeout)
        if r.status_code == 200:
            return r.json()["content"][0]["text"]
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
        for h in MY_PORTFOLIO[:15]:   # top 15 for speed in pre-market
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
    for h in MY_PORTFOLIO:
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
            stock_news = fetch_stock_news(clean)
            news_sent  = sum(1 for n in stock_news if n["sentiment"] == "POSITIVE") - \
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
    Runs at 3:30 PM IST — exactly at market close.
    Full portfolio P&L, day performance, market movers,
    watchlist position status, tomorrow's swing picks.
    """
    logger.info("Running EOD summary (3:30 PM IST)...")
    t = now_ist()

    msg  = "🌙 END OF DAY SUMMARY\n"
    msg += f"📅 {t.strftime('%A, %d %b %Y')} IST\n"
    msg += "━" * 32 + "\n\n"

    # ── 1. NIFTY CLOSE ─────────────────────────────
    try:
        ni = yf.download("^NSEI", period="2d", interval="1d", progress=False)
        if isinstance(ni.columns, pd.MultiIndex):
            ni.columns = ni.columns.get_level_values(0)
        if len(ni) >= 2:
            c = float(ni["Close"].iloc[-1]); p = float(ni["Close"].iloc[-2])
            chg = round((c / p - 1) * 100, 2)
            msg += f"{'🟢' if chg >= 0 else '🔴'} Nifty 50 closed: {c:,.0f} ({chg:+.2f}%)\n\n"
    except: pass

    # ── 2. YOUR PORTFOLIO — FULL P&L TODAY ─────────
    msg += "💼 YOUR PORTFOLIO TODAY:\n"
    port_rows   = []
    port_cur    = 0.0
    day_gain    = 0.0
    best_stock  = None; best_chg  = -999
    worst_stock = None; worst_chg = 999

    for h in MY_PORTFOLIO:
        try:
            d = yf.download(h["symbol"], period="3d", interval="1d", progress=False)
            if isinstance(d.columns, pd.MultiIndex):
                d.columns = d.columns.get_level_values(0)
            if len(d) < 2: continue
            ltp  = float(d["Close"].iloc[-1])
            prev = float(d["Close"].iloc[-2])
            dchg = round((ltp - prev) / prev * 100, 1)
            opnl = round((ltp - h["avg"]) / h["avg"] * 100, 1)
            val  = ltp * h["qty"]
            dpnl = (ltp - prev) * h["qty"]
            port_cur  += val
            day_gain  += dpnl
            port_rows.append({
                "name": h["name"], "symbol": h["symbol"].replace(".NS",""),
                "ltp": ltp, "dchg": dchg, "opnl": opnl,
                "qty": h["qty"], "val": val, "dpnl": dpnl,
            })
            if dchg > best_chg:
                best_chg = dchg; best_stock = h["name"]
            if dchg < worst_chg:
                worst_chg = dchg; worst_stock = h["name"]
        except: continue

    port_total_pnl     = round(port_cur - PORTFOLIO_INVESTED, 0)
    port_total_pnl_pct = round(port_total_pnl / PORTFOLIO_INVESTED * 100, 1) if PORTFOLIO_INVESTED else 0
    p_icon   = "🟢" if port_total_pnl >= 0 else "🔴"
    day_icon = "🟢" if day_gain >= 0 else "🔴"

    msg += f"  Invested:      Rs{PORTFOLIO_INVESTED:,.0f}\n"
    msg += f"  Current Value: Rs{port_cur:,.0f}\n"
    msg += f"  {p_icon} Overall P&L:  Rs{port_total_pnl:+,.0f} ({port_total_pnl_pct:+.1f}%)\n"
    msg += f"  {day_icon} Today's Move: Rs{day_gain:+,.0f}\n"
    if best_stock:  msg += f"  Best today:  {best_stock[:22]} ({best_chg:+.1f}%)\n"
    if worst_stock: msg += f"  Worst today: {worst_stock[:22]} ({worst_chg:+.1f}%)\n"

    # Holdings needing review
    attention = sorted(port_rows, key=lambda x: x["opnl"])
    flagged   = [r for r in attention if r["opnl"] <= -8 or r["opnl"] >= 15]
    if flagged:
        msg += "\n  Review these positions:\n"
        for r in flagged[:5]:
            ico = "🟢" if r["opnl"] >= 0 else "🔴"
            msg += f"  {ico} {r['symbol']}: Rs{r['ltp']:.0f} | Today {r['dchg']:+.1f}% | Overall {r['opnl']:+.1f}%\n"

    # ── 3. WATCHLIST POSITIONS STATUS ──────────────
    wl = _load_watchlist()
    active_wl = [w for w in wl if w["status"] == "WATCHING"]
    if active_wl:
        msg += "\n📋 YOUR TRACKED BUYS:\n"
        for w in active_wl:
            try:
                d = yf.download(w["ticker"], period="1d", interval="1d", progress=False)
                if isinstance(d.columns, pd.MultiIndex):
                    d.columns = d.columns.get_level_values(0)
                if not d.empty:
                    ltp  = float(d["Close"].iloc[-1])
                    bp   = float(w["buy_price"])
                    chg  = round((ltp - bp) / bp * 100, 1)
                    ico  = "🟢" if chg >= 0 else "🔴"
                    msg += f"  {ico} {w['symbol']}: Bought Rs{bp:.0f} → Rs{ltp:.0f} ({chg:+.1f}%)"
                    if w.get("target"): msg += f" | T:Rs{w['target']:.0f}"
                    if w.get("sl"):     msg += f" | SL:Rs{w['sl']:.0f}"
                    msg += "\n"
            except: continue

    # ── 4. MARKET MOVERS TODAY ─────────────────────
    msg += "\n📈 TOP GAINERS TODAY:\n"
    movers = []
    for sym in ALL_STOCKS[:50]:
        try:
            d = yf.download(sym, period="2d", interval="1d", progress=False)
            if isinstance(d.columns, pd.MultiIndex):
                d.columns = d.columns.get_level_values(0)
            if len(d) >= 2:
                c = float(d["Close"].iloc[-1]); p = float(d["Close"].iloc[-2])
                movers.append({"symbol": sym.replace(".NS",""),
                               "change": round((c/p-1)*100,2), "price": round(c,0)})
        except: continue

    movers.sort(key=lambda x: x["change"], reverse=True)
    for m in movers[:4]:
        msg += f"  🟢 {m['symbol']} Rs{m['price']:.0f} ({m['change']:+.1f}%)\n"
    msg += "\n📉 TOP LOSERS TODAY:\n"
    for m in movers[-4:]:
        msg += f"  🔴 {m['symbol']} Rs{m['price']:.0f} ({m['change']:+.1f}%)\n"

    # ── 5. TOMORROW'S SWING PICKS ──────────────────
    msg += "\n\n🔍 SWING SETUPS FOR TOMORROW:\n"
    picks = []
    for sym in ALL_STOCKS[:40]:
        try:
            df = yf.download(sym, period="90d", interval="1d", progress=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            if df.empty or len(df) < 30: continue
            df = df.reset_index()
            df = compute_indicators(df)
            score, reasons = score_stock(df)
            if score >= 3:
                price = float(df["Close"].iloc[-1])
                atr   = _safe(df["ATR"].iloc[-1]) or price * 0.02
                picks.append({
                    "symbol": sym.replace(".NS",""), "price": round(price,0),
                    "score": score, "reasons": reasons[:2],
                    "t1": round(price + 3*atr, 0), "sl": round(price - 2*atr, 0),
                })
        except: continue

    picks.sort(key=lambda x: x["score"], reverse=True)
    for p in picks[:4]:
        msg += f"  📈 {p['symbol']} @ Rs{p['price']:.0f} | T:Rs{p['t1']:.0f} SL:Rs{p['sl']:.0f}\n"
        msg += f"     {', '.join(p['reasons'])}\n"

    msg += "\n📊 Full analysis: /analyze STOCKNAME"
    msg += "\n⏰ Market closed. Next brief tomorrow at 9:00 AM IST."
    send_telegram_plain(msg)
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

    # ── AI SYNTHESIS (Claude full analysis) ───────
    if ANTHROPIC_KEY and ANTHROPIC_KEY != "paste_your_sk-ant_key_here":
        ai_prompt = f"""You are the Chief Investment Officer of a ₹500 crore Indian equity fund with 25 years experience.
Your analyst team has completed a 6-layer analysis of {clean}. Synthesize this into a decisive recommendation.

PRICE: Rs{price:.2f}
COMPOSITE SCORE: {total_score}/30+
TECHNICAL SCORE: {tech_score} — Key signals: {', '.join(tech_reasons[:4])}
CHART PATTERNS: {', '.join(patterns[:3]) if patterns else 'None detected'}
FUNDAMENTAL SCORE: {f_score} — Key signals: {', '.join(f_signals[:4])}
PE: {pe}, Forward PE: {fpe}, ROE: {roe*100:.0f if roe else 0}%, D/E: {de}
Revenue Growth: {rg*100:.1f if rg else 0}%, Earnings Growth: {eg*100:.1f if eg else 0}%
Analyst Target: Rs{target:.0f if target else 0}, Consensus: {rec}
MOMENTUM: 5d {ret_5d:+.1f}%, 20d {ret_20d:+.1f}%, 60d {ret_60d:+.1f}%, vs Nifty: {rel_str:+.1f}%
NEWS SCORE: {news_score} ({pos_n} positive, {neg_n} negative articles)
RECENT NEWS: {'; '.join(n['title'][:60] for n in stock_news[:3])}
SENTIMENT SCORE: {sent_score}
52W POSITION: {pos_52:.0f}% from low
SUPPORT: Rs{sup:.0f} | RESISTANCE: Rs{res:.0f}

Provide an institutional-grade analysis in this exact format:

VERDICT: [STRONG BUY / BUY / HOLD / SELL / STRONG SELL]
CONVICTION: [1-10]/10
FAIR VALUE: Rs[based on fundamentals]
12-MONTH TARGET: Rs[based on technicals + fundamentals]
STOP LOSS: Rs[hard stop based on technical support]
RISK-REWARD: [X:Y]

BULL CASE (3 specific reasons to BUY):
1. [most important technical reason with price levels]
2. [most important fundamental reason with numbers]
3. [catalyst or news-based reason]

BEAR CASE (3 specific risks):
1. [biggest chart/technical risk]
2. [biggest fundamental risk]
3. [macro or sector risk]

TRADE PLAN:
- BTST: Entry Rs?, Target Rs?, SL Rs? (1-2 days)
- Swing: Entry Rs?, Target Rs?, SL Rs? (5-15 days)
- Positional: Entry Rs?, Target Rs?, SL Rs? (1-3 months)

ONE-LINE SUMMARY: [The single most important thing an investor must know about this stock right now]

Be specific with rupee numbers derived from the data. Do not be generic."""

        ai_out = ai_call(ai_prompt, max_tokens=1500)
        if ai_out:
            msg += f"\n\n🤖 AI INSTITUTIONAL ANALYSIS:\n{ai_out}\n"

    return msg


# ============================================
# TELEGRAM COMMAND HANDLERS
# ============================================

async def cmd_analyze(update, context):
    if str(update.effective_chat.id) != str(CHAT_ID):
        return
    if not context.args:
        await update.message.reply_text(
            "Usage: /analyze RELIANCE\n"
            "Or:    /analyze tata power\n"
            "Or:    /analyze SUZLON\n\n"
            "Works with full name, alias, or NSE ticker.\n"
            "Takes 60-90 seconds for full 6-layer analysis."
        )
        return
    symbol = " ".join(context.args)
    await update.message.reply_text(
        f"🔍 Analyzing {symbol.upper()}...\n"
        "Running 6-layer institutional analysis + AI synthesis.\n"
        "Ready in ~60-90 seconds."
    )
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, deep_analyze, symbol)
    for chunk in [result[i:i+4000] for i in range(0, len(result), 4000)]:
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
    """
    /wbuy SYMBOL PRICE [SL] [TARGET]
    Mark a stock as bought from a recommendation. Tracked every 15 min.
    Examples:
      /wbuy RELIANCE 1450
      /wbuy TATAPOWER 390 380 420
    """
    if str(update.effective_chat.id) != str(CHAT_ID):
        return
    args = context.args
    if not args or len(args) < 2:
        await update.message.reply_text(
            "Usage: /wbuy SYMBOL PRICE [SL] [TARGET]\n"
            "Example: /wbuy RELIANCE 1450 1420 1530\n"
            "         /wbuy TATAPOWER 390\n\n"
            "I'll track this and alert you when SL or target is hit."
        )
        return
    try:
        symbol = args[0].upper()
        price  = float(args[1])
        sl     = float(args[2]) if len(args) >= 3 else round(price * 0.97, 2)
        target = float(args[3]) if len(args) >= 4 else round(price * 1.05, 2)
        entry  = add_watchlist_buy(symbol, price, sl=sl, target=target)
        await update.message.reply_text(
            f"✅ TRACKING: {entry['symbol']}\n"
            f"  Buy Price: Rs{price:.0f}\n"
            f"  Stop Loss: Rs{sl:.0f} ({round((sl-price)/price*100,1):+.1f}%)\n"
            f"  Target:    Rs{target:.0f} ({round((target-price)/price*100,1):+.1f}%)\n"
            f"  Added: {entry['added_ist']}\n\n"
            f"I'll check this every 15 min during market hours.\n"
            f"You'll get alerts for: SL hit, target hit, +5% up, -3% down.\n"
            f"View all: /wpositions"
        )
    except Exception as e:
        await update.message.reply_text(f"Error: {e}\nUsage: /wbuy SYMBOL PRICE [SL] [TARGET]")


async def cmd_wpositions(update, context):
    """
    /wpositions — Show all tracked watchlist buy positions with live P&L.
    """
    if str(update.effective_chat.id) != str(CHAT_ID):
        return
    items = _load_watchlist()
    if not items:
        await update.message.reply_text(
            "No tracked positions.\n"
            "When the bot recommends a stock and you want to buy,\n"
            "use /wbuy SYMBOL PRICE to track it."
        )
        return

    msg = "📋 YOUR TRACKED POSITIONS:\n\n"
    active  = [i for i in items if i["status"] == "WATCHING"]
    closed  = [i for i in items if i["status"] != "WATCHING"]

    if active:
        msg += "OPEN:\n"
        for w in active:
            try:
                d = yf.download(w["ticker"], period="1d", interval="1m", progress=False)
                if isinstance(d.columns, pd.MultiIndex):
                    d.columns = d.columns.get_level_values(0)
                ltp = float(d["Close"].iloc[-1]) if not d.empty else float(w["buy_price"])
            except:
                ltp = float(w["buy_price"])
            bp   = float(w["buy_price"])
            chg  = round((ltp - bp) / bp * 100, 2)
            ico  = "🟢" if chg >= 0 else "🔴"
            msg += f"  {ico} {w['symbol']}: Rs{bp:.0f} → Rs{ltp:.0f} ({chg:+.1f}%)\n"
            if w.get("target"): msg += f"     T: Rs{w['target']:.0f}"
            if w.get("sl"):     msg += f" | SL: Rs{w['sl']:.0f}"
            msg += f"\n     Added: {w['added_ist']}\n"

    if closed:
        msg += "\nCLOSED:\n"
        for w in closed[-5:]:
            status_icon = "🎯" if w["status"] == "HIT_TARGET" else "🛑" if w["status"] == "HIT_SL" else "✅"
            msg += f"  {status_icon} {w['symbol']} @ Rs{w['buy_price']:.0f} — {w['status']}\n"

    msg += "\nTo add: /wbuy SYMBOL PRICE [SL] [TARGET]"
    await update.message.reply_text(msg)


async def cmd_wclear(update, context):
    """
    /wclear — Remove all closed watchlist positions (keep open ones).
    """
    if str(update.effective_chat.id) != str(CHAT_ID):
        return
    items = _load_watchlist()
    active = [i for i in items if i["status"] == "WATCHING"]
    _save_watchlist(active)
    await update.message.reply_text(
        f"Cleared closed positions. {len(active)} active positions remain.\n"
        f"View: /wpositions"
    )


# ============================================
# SCHEDULER  (Mon–Fri IST only, times in UTC)
# ============================================
#
#  IST 09:00 AM  →  UTC 03:30  — Pre-market brief
#  IST 09:30 AM  →  UTC 04:00  — Post-opening scan
#  IST 01:00 PM  →  UTC 07:30  — Mid-day alert
#  IST 03:30 PM  →  UTC 10:00  — EOD summary (market close)
#
#  Every 15 min during market hours (9:15–3:30 IST):
#    UTC 03:45, 04:00, 04:15 ... 10:00 — Watchlist position check
#
# GERMAN TIME REFERENCE (Railway always runs UTC):
#   CET  (winter, UTC+1): pre-market = 4:30 AM DE
#   CEST (summer, UTC+2): pre-market = 5:30 AM DE
# ============================================

def _run_if_trading(fn):
    if is_trading_day():
        fn()
    else:
        logger.info(f"⏭ Skipping {fn.__name__} — weekend (IST)")


def _watchlist_check_if_market_open():
    """Only run watchlist check during market hours (9:15–3:30 IST)."""
    if not is_trading_day():
        return
    now = now_ist()
    market_open  = now.replace(hour=9,  minute=15, second=0, microsecond=0)
    market_close = now.replace(hour=15, minute=30, second=0, microsecond=0)
    if market_open <= now <= market_close:
        check_watchlist_positions()


def run_scheduler():
    # ── Daily tasks ───────────────────────────────
    schedule.every().day.at("03:30").do(lambda: _run_if_trading(premarket_brief))
    schedule.every().day.at("04:00").do(lambda: _run_if_trading(post_opening_scan))
    schedule.every().day.at("07:30").do(lambda: _run_if_trading(midday_scan))
    schedule.every().day.at("10:00").do(lambda: _run_if_trading(eod_summary))

    # ── Watchlist position checker every 15 min ───
    # Covers 9:15 AM – 3:30 PM IST = 03:45–10:00 UTC
    for utc_h in range(3, 11):
        for utc_m in [0, 15, 30, 45]:
            # skip times before 03:45 and after 10:00
            total_min = utc_h * 60 + utc_m
            if total_min < 3*60+45 or total_min > 10*60:
                continue
            schedule.every().day.at(f"{utc_h:02d}:{utc_m:02d}").do(
                _watchlist_check_if_market_open
            )

    logger.info("⏰ Scheduler started (UTC, Mon–Fri IST only):")
    logger.info("   03:30 UTC (09:00 IST) — Pre-market brief")
    logger.info("   04:00 UTC (09:30 IST) — Post-opening scan")
    logger.info("   07:30 UTC (13:00 IST) — Mid-day alert")
    logger.info("   10:00 UTC (15:30 IST) — EOD summary")
    logger.info("   Every 15 min 03:45–10:00 UTC — Watchlist position check")

    while True:
        schedule.run_pending()
        time.sleep(30)


# ============================================
# MAIN
# ============================================

def main():
    t = now_ist()
    print()
    print("╔" + "═" * 50 + "╗")
    print("║" + " 🤖 Market Intelligence Bot v2 ".center(50) + "║")
    print("║" + f" {t.strftime('%I:%M %p, %d %b %Y')} IST ".center(50) + "║")
    print("║" + " Full 6-layer analysis | Mon–Fri IST ".center(50) + "║")
    print("╚" + "═" * 50 + "╝")
    print()

    # Start scheduler in background
    threading.Thread(target=run_scheduler, daemon=True).start()
    print("  ✅ Scheduler running (09:00 / 09:30 / 13:00 / 15:30 IST, Mon–Fri)")

    # Build Telegram app
    app = Application.builder().token(BOT_TOKEN).build()

    # Core commands (this file)
    app.add_handler(CommandHandler("analyze",    cmd_analyze))
    app.add_handler(CommandHandler("a",          cmd_analyze))
    app.add_handler(CommandHandler("brief",      cmd_brief))
    app.add_handler(CommandHandler("postscan",   cmd_postscan))
    app.add_handler(CommandHandler("wbuy",       cmd_wbuy))
    app.add_handler(CommandHandler("wpositions", cmd_wpositions))
    app.add_handler(CommandHandler("wp",         cmd_wpositions))  # short alias
    app.add_handler(CommandHandler("wclear",     cmd_wclear))

    # Import remaining commands from telegram_bot.py
    try:
        from telegram_bot import (
            cmd_start, cmd_help, cmd_price, cmd_scan, cmd_btst, cmd_swing,
            cmd_buy, cmd_sell, cmd_trades, cmd_history, cmd_stats,
            cmd_overview, cmd_macro, cmd_alert, cmd_alerts, cmd_clearalerts,
            check_alerts, check_open_trades, unknown,
        )
        app.add_handler(CommandHandler("start",       cmd_start))
        app.add_handler(CommandHandler("help",        cmd_help))
        app.add_handler(CommandHandler("price",       cmd_price))
        app.add_handler(CommandHandler("scan",        cmd_scan))
        app.add_handler(CommandHandler("btst",        cmd_btst))
        app.add_handler(CommandHandler("swing",       cmd_swing))
        app.add_handler(CommandHandler("buy",         cmd_buy))
        app.add_handler(CommandHandler("sell",        cmd_sell))
        app.add_handler(CommandHandler("trades",      cmd_trades))
        app.add_handler(CommandHandler("history",     cmd_history))
        app.add_handler(CommandHandler("stats",       cmd_stats))
        app.add_handler(CommandHandler("overview",    cmd_overview))
        app.add_handler(CommandHandler("macro",       cmd_macro))
        app.add_handler(CommandHandler("alert",       cmd_alert))
        app.add_handler(CommandHandler("alerts",      cmd_alerts))
        app.add_handler(CommandHandler("clearalerts", cmd_clearalerts))
        app.add_handler(MessageHandler(filters.COMMAND, unknown))

        jq = app.job_queue
        if jq:
            jq.run_repeating(check_alerts,       interval=300, first=60)
            jq.run_repeating(check_open_trades,  interval=600, first=120)

        print("  ✅ All telegram_bot.py commands loaded")
    except Exception as e:
        logger.warning(f"telegram_bot.py import failed: {e}")
        print("  ⚠️  Running with core commands only (analyze/brief/postscan)")

    print()
    print("  ✅ Bot is ONLINE!")
    print("  📱 /analyze RELIANCE | /brief | /postscan | /wbuy SYMBOL PRICE")
    print(f"  ⏰ Auto: 09:00 / 09:30 / 13:00 / 15:30 IST (Mon–Fri)")
    _de_now, _de_label = now_german()
    _de_sched = ("04:30/05:00/07:30/11:00" if _de_label == "CET" else "05:30/06:00/08:30/12:00")
    print(f"  🇩🇪 German ({_de_label}): {_de_sched} (pre/scan/mid/EOD)")
    print()

    send_telegram_plain(
        f"🤖 Market Intelligence Bot v2 ONLINE\n"
        f"⏰ {t.strftime('%I:%M %p, %d %b %Y')} IST\n\n"
        f"Automated schedule (Mon–Fri IST):\n"
        f"  09:00 AM — Pre-market brief (before market opens)\n"
        f"  09:30 AM — Post-opening scan + portfolio check\n"
        f"  01:00 PM — Mid-day alert (strong signals only)\n"
        f"  03:30 PM — EOD summary + full portfolio P&L\n"
        f"  Every 15 min — Watchlist position tracker\n\n"
        f"On-demand commands:\n"
        f"  /analyze RELIANCE — Full 6-layer + AI analysis\n"
        f"  /analyze tata power — Plain names work too\n"
        f"  /brief — Trigger pre-market brief now\n"
        f"  /postscan — Trigger opening scan now\n"
        f"  /wbuy SYMBOL PRICE [SL] [TARGET] — Track a buy\n"
        f"  /wpositions (or /wp) — See your tracked positions\n"
        f"  /wclear — Clear closed positions\n"
        f"  /price TCS — Live price\n"
        f"  /scan /btst /swing — Quick scans\n"
        f"  /buy /sell /trades — Paper trading\n\n"
        f"German times ({now_german()[1]}):\n"
        f"  {'4:30' if now_german()[1]=='CET' else '5:30'} AM pre-market | "
        f"{'5:00' if now_german()[1]=='CET' else '6:00'} AM scan | "
        f"{'11:00' if now_german()[1]=='CET' else '12:00'} PM EOD"
    )

    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
