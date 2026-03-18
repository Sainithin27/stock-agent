# ============================================
# auto_intelligence.py — Autonomous Market Intelligence
#
# Runs AUTOMATICALLY in the cloud. You wake up to:
#   8:30 AM — Pre-market brief on Telegram
#   9:45 AM — Post-opening scan with top trades
#   3:45 PM — End-of-day summary
#   On-demand — /analyze STOCKNAME for instant deep analysis
#
# This replaces ALL manual commands. Everything is automated.
# Just read your Telegram in the morning.
#
# Deploy to Railway alongside telegram_bot.py
# ============================================

import os
import sys
import json
import time
import asyncio
import logging
import threading
from datetime import datetime, timedelta
from dotenv import load_dotenv
import schedule
import requests
import numpy as np

load_dotenv()

import yfinance as yf
import pandas as pd

try:
    import ta
    from ta.trend import MACD, EMAIndicator, SMAIndicator, ADXIndicator
    from ta.momentum import RSIIndicator, StochasticOscillator, WilliamsRIndicator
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

# Try database
try:
    from db import db
    DB_OK = db.is_connected()
except:
    DB_OK = False

# ============================================
# CONFIG
# ============================================

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
ANTHROPIC_KEY = os.getenv("ANTHROPIC_API_KEY")

if not BOT_TOKEN or not CHAT_ID:
    print("❌ Need TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env")
    sys.exit(1)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger(__name__)

# Stock universe
NIFTY_50 = [
    "RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "ICICIBANK.NS",
    "HINDUNILVR.NS", "ITC.NS", "SBIN.NS", "BHARTIARTL.NS", "KOTAKBANK.NS",
    "LT.NS", "AXISBANK.NS", "ASIANPAINT.NS", "MARUTI.NS", "TITAN.NS",
    "SUNPHARMA.NS", "BAJFINANCE.NS", "WIPRO.NS", "HCLTECH.NS",
    "ULTRACEMCO.NS", "NTPC.NS", "POWERGRID.NS", "ONGC.NS", "COALINDIA.NS",
    "JSWSTEEL.NS", "TATASTEEL.NS", "TECHM.NS", "INDUSINDBK.NS",
    "M&M.NS", "NESTLEIND.NS", "DRREDDY.NS", "CIPLA.NS", "DIVISLAB.NS",
    "APOLLOHOSP.NS", "EICHERMOT.NS", "BPCL.NS", "GRASIM.NS",
    "BRITANNIA.NS", "TATACONSUM.NS", "HINDALCO.NS", "ADANIENT.NS", "ADANIPORTS.NS",
]

MIDCAP_ACTIVE = [
    "TATAPOWER.NS", "IRFC.NS", "IREDA.NS", "SUZLON.NS", "ADANIPOWER.NS",
    "JSWENERGY.NS", "PNB.NS", "BANKBARODA.NS", "ZOMATO.NS", "BSE.NS",
    "HAL.NS", "BEL.NS", "BHEL.NS", "RVNL.NS", "IRCTC.NS",
    "TRENT.NS", "DMART.NS", "POLYCAB.NS", "PERSISTENT.NS",
    "NHPC.NS", "SJVN.NS", "RECLTD.NS", "PFC.NS", "GAIL.NS",
    "VEDL.NS", "JINDALSTEL.NS", "DLF.NS", "TATATECH.NS",
    "TATAMOTOR.NS", "SWIGGY.NS", "MANKIND.NS", "CHOLAFIN.NS",
]

ALL_STOCKS = NIFTY_50 + MIDCAP_ACTIVE

NEWS_FEEDS = {
    "MoneyControl": "https://www.moneycontrol.com/rss/marketreports.xml",
    "ET Markets": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
    "LiveMint": "https://www.livemint.com/rss/markets",
}


# ============================================
# HELPER: Send message to Telegram
# ============================================

def send_telegram(text, parse_mode="Markdown"):
    """Send a message to Telegram chat."""
    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
        # Split long messages
        chunks = [text[i:i+4000] for i in range(0, len(text), 4000)]
        for chunk in chunks:
            requests.post(url, json={
                "chat_id": CHAT_ID,
                "text": chunk,
                "parse_mode": parse_mode,
            }, timeout=30)
            time.sleep(0.5)
    except Exception as e:
        logger.error(f"Telegram send error: {e}")


def send_telegram_plain(text):
    """Send without markdown (safer for special characters)."""
    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
        chunks = [text[i:i+4000] for i in range(0, len(text), 4000)]
        for chunk in chunks:
            requests.post(url, json={
                "chat_id": CHAT_ID,
                "text": chunk,
            }, timeout=30)
            time.sleep(0.5)
    except Exception as e:
        logger.error(f"Telegram send error: {e}")


# ============================================
# HELPER: Quick indicator calculation
# ============================================

def quick_indicators(df):
    """Add essential indicators to a dataframe."""
    close = df["Close"]
    high = df["High"]
    low = df["Low"]
    volume = df["Volume"]
    
    df["RSI"] = RSIIndicator(close, 14).rsi()
    df["EMA_9"] = EMAIndicator(close, 9).ema_indicator()
    df["EMA_21"] = EMAIndicator(close, 21).ema_indicator()
    df["SMA_50"] = SMAIndicator(close, 50).sma_indicator()
    
    macd = MACD(close)
    df["MACD_Hist"] = macd.macd_diff()
    
    bb = BollingerBands(close)
    df["BB_Lower"] = bb.bollinger_lband()
    df["BB_Upper"] = bb.bollinger_hband()
    
    df["ATR"] = AverageTrueRange(high, low, close).average_true_range()
    df["Vol_Avg"] = volume.rolling(20).mean()
    df["Vol_Ratio"] = volume / df["Vol_Avg"]
    
    if len(df) >= 20:
        df["MFI"] = MFIIndicator(high, low, close, volume, 14).money_flow_index()
    
    adx = ADXIndicator(high, low, close)
    df["ADX"] = adx.adx()
    
    return df


def score_stock(df):
    """Quick scoring for a stock. Returns score and key reasons."""
    if len(df) < 30:
        return 0, []
    
    L = df.iloc[-1]
    P = df.iloc[-2]
    score = 0
    reasons = []
    
    # RSI
    rsi = L.get("RSI")
    prev_rsi = P.get("RSI")
    if not pd.isna(rsi) if rsi is not None else False:
        if rsi < 30:
            score += 3; reasons.append(f"RSI oversold ({rsi:.0f})")
        elif rsi < 40 and prev_rsi and rsi > prev_rsi:
            score += 2; reasons.append(f"RSI recovering ({rsi:.0f})")
        elif prev_rsi and prev_rsi < 50 and rsi >= 50:
            score += 2; reasons.append(f"RSI crossed 50")
        elif rsi > 70:
            score -= 2; reasons.append(f"RSI overbought ({rsi:.0f})")
    
    # MACD
    mh = L.get("MACD_Hist")
    ph = P.get("MACD_Hist")
    if mh is not None and ph is not None and not pd.isna(mh) and not pd.isna(ph):
        if ph < 0 and mh > 0:
            score += 3; reasons.append("MACD bullish crossover")
        elif ph > 0 and mh < 0:
            score -= 3; reasons.append("MACD bearish crossover")
    
    # EMA
    e9 = L.get("EMA_9")
    e21 = L.get("EMA_21")
    if e9 is not None and e21 is not None and not pd.isna(e9) and not pd.isna(e21):
        if e9 > e21: score += 1; reasons.append("EMA 9 > 21 (uptrend)")
        else: score -= 1
    
    # Bollinger
    bbl = L.get("BB_Lower")
    price = L["Close"]
    if bbl is not None and not pd.isna(bbl):
        if price <= bbl * 1.01:
            score += 2; reasons.append("At Bollinger lower band")
    
    # Volume
    vr = L.get("Vol_Ratio")
    if vr is not None and not pd.isna(vr) and vr > 1.5:
        reasons.append(f"Volume spike {vr:.1f}x")
        score += 1 if score > 0 else -1
    
    # ADX
    adx = L.get("ADX")
    if adx is not None and not pd.isna(adx) and adx > 25:
        reasons.append(f"Strong trend (ADX {adx:.0f})")
    
    return score, reasons


# ============================================
# TASK 1: PRE-MARKET BRIEF (8:30 AM)
# ============================================

def premarket_brief():
    """
    Runs at 8:30 AM IST every day before market opens.
    Analyzes: Global markets, news, overnight moves, what to expect today.
    """
    
    logger.info("Running pre-market brief...")
    
    msg = "☀ *PRE-MARKET BRIEF*\n"
    msg += f"📅 {datetime.now().strftime('%d %b %Y, %I:%M %p')}\n"
    msg += "━━━━━━━━━━━━━━━━━━━━━━━\n\n"
    
    # 1. Global markets (closed overnight — tells us Indian market direction)
    msg += "🌍 *GLOBAL CUES:*\n"
    
    global_indices = {
        "S&P 500": "^GSPC", "NASDAQ": "^IXIC", "DOW": "^DJI",
        "NIKKEI": "^N225", "HANG SENG": "^HSI",
        "FTSE 100": "^FTSE",
        "Gold": "GC=F", "Crude Oil": "CL=F", "USD/INR": "USDINR=X",
    }
    
    bullish_cues = 0
    bearish_cues = 0
    
    for name, ticker in global_indices.items():
        try:
            data = yf.download(ticker, period="3d", interval="1d", progress=False)
            if isinstance(data.columns, pd.MultiIndex):
                data.columns = data.columns.get_level_values(0)
            if not data.empty and len(data) >= 2:
                price = data["Close"].iloc[-1]
                prev = data["Close"].iloc[-2]
                chg = round((price / prev - 1) * 100, 2)
                icon = "🟢" if chg >= 0 else "🔴"
                msg += f"  {icon} {name}: {price:,.2f} ({chg:+.2f}%)\n"
                if chg > 0.3: bullish_cues += 1
                elif chg < -0.3: bearish_cues += 1
        except:
            pass
    
    # Global verdict
    if bullish_cues > bearish_cues + 2:
        msg += "\n  ✅ *Global mood: BULLISH* — expect positive opening\n"
    elif bearish_cues > bullish_cues + 2:
        msg += "\n  ⚠️ *Global mood: BEARISH* — expect weak opening\n"
    else:
        msg += "\n  ⚪ *Global mood: MIXED* — wait for direction\n"
    
    # 2. India VIX
    try:
        vix = yf.download("^INDIAVIX", period="3d", interval="1d", progress=False)
        if isinstance(vix.columns, pd.MultiIndex):
            vix.columns = vix.columns.get_level_values(0)
        if not vix.empty:
            v = vix["Close"].iloc[-1]
            msg += f"\n🌡️ *India VIX:* {v:.1f}"
            if v < 13: msg += " (Low — calm market)\n"
            elif v < 18: msg += " (Normal)\n"
            elif v < 22: msg += " (Elevated — caution)\n"
            else: msg += " (HIGH — fear in market)\n"
    except:
        pass
    
    # 3. Nifty 50 previous close and key levels
    try:
        nifty = yf.download("^NSEI", period="5d", interval="1d", progress=False)
        if isinstance(nifty.columns, pd.MultiIndex):
            nifty.columns = nifty.columns.get_level_values(0)
        if not nifty.empty and len(nifty) >= 2:
            close = nifty["Close"].iloc[-1]
            prev = nifty["Close"].iloc[-2]
            high = nifty["High"].tail(5).max()
            low = nifty["Low"].tail(5).min()
            msg += f"\n📊 *NIFTY 50:* {close:,.0f}\n"
            msg += f"  Support: {low:,.0f} | Resistance: {high:,.0f}\n"
    except:
        pass
    
    # 4. Latest news headlines
    msg += "\n📰 *TOP NEWS:*\n"
    
    if feedparser:
        news_items = []
        for source, url in NEWS_FEEDS.items():
            try:
                feed = feedparser.parse(url)
                for entry in feed.entries[:3]:
                    news_items.append(f"  [{source}] {entry.get('title', '')[:70]}")
            except:
                pass
        
        for n in news_items[:6]:
            msg += f"{n}\n"
    
    # 5. Stocks to watch (pre-calculated from yesterday's data)
    msg += "\n🔍 *STOCKS TO WATCH TODAY:*\n"
    
    watch_stocks = []
    
    for sym in ALL_STOCKS[:30]:  # Top 30 for speed
        try:
            df = yf.download(sym, period="60d", interval="1d", progress=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            if df.empty or len(df) < 30:
                continue
            
            df = df.reset_index()
            df = quick_indicators(df)
            score, reasons = score_stock(df)
            
            if score >= 3:
                clean = sym.replace(".NS", "")
                price = df["Close"].iloc[-1]
                rsi = df["RSI"].iloc[-1]
                rsi_str = f"{rsi:.0f}" if not pd.isna(rsi) else "?"
                
                atr = df["ATR"].iloc[-1]
                if not pd.isna(atr):
                    target = round(price + 2 * atr, 0)
                    sl = round(price - 1.5 * atr, 0)
                else:
                    target = round(price * 1.03, 0)
                    sl = round(price * 0.98, 0)
                
                trade_type = "BTST" if score >= 5 else "SWING"
                
                watch_stocks.append({
                    "symbol": clean, "price": round(price, 0),
                    "score": score, "rsi": rsi_str,
                    "target": target, "sl": sl,
                    "type": trade_type, "reasons": reasons[:3],
                })
        except:
            continue
    
    watch_stocks.sort(key=lambda x: x["score"], reverse=True)
    
    if watch_stocks:
        for i, s in enumerate(watch_stocks[:5], 1):
            type_icon = "🔥" if s["type"] == "BTST" else "📈"
            msg += f"\n  {type_icon} *#{i} {s['symbol']}* @ Rs{s['price']:.0f}\n"
            msg += f"     Score: {s['score']} | RSI: {s['rsi']} | {s['type']}\n"
            msg += f"     Target: Rs{s['target']:.0f} | SL: Rs{s['sl']:.0f}\n"
            msg += f"     Why: {', '.join(s['reasons'][:2])}\n"
    else:
        msg += "  No strong setups found. Cash is a position.\n"
    
    # 6. Strategy for the day
    msg += "\n📋 *TODAY'S STRATEGY:*\n"
    if bullish_cues > bearish_cues:
        msg += "  Buy-on-dips day. Look for pullbacks to support.\n"
        msg += "  Focus on sectors aligned with global positive cues.\n"
    elif bearish_cues > bullish_cues:
        msg += "  Cautious day. Avoid aggressive entries.\n"
        msg += "  Wait for 9:45 AM scan for confirmed setups.\n"
    else:
        msg += "  Wait-and-watch. Let market show direction first.\n"
        msg += "  Post-opening scan at 9:45 AM will confirm.\n"
    
    msg += "\n⏰ Next: Post-opening scan at 9:45 AM"
    
    # Send to Telegram
    send_telegram_plain(msg)
    
    # Save to database
    if DB_OK:
        try:
            db.save_macro_report({}, msg[:5000])
        except:
            pass
    
    logger.info("Pre-market brief sent!")


# ============================================
# TASK 2: POST-OPENING SCAN (9:45 AM)
# ============================================

def post_opening_scan():
    """
    Runs at 9:45 AM — 30 minutes after market opens.
    By now, the opening volatility has settled.
    Scans for confirmed trades with real intraday data.
    """
    
    logger.info("Running post-opening scan...")
    
    msg = "🔔 *POST-OPENING SCAN*\n"
    msg += f"📅 {datetime.now().strftime('%d %b %Y, %I:%M %p')}\n"
    msg += "━━━━━━━━━━━━━━━━━━━━━━━\n"
    msg += "Market has been open 30 min. Here are confirmed setups:\n\n"
    
    confirmed_trades = []
    
    for sym in ALL_STOCKS:
        try:
            df = yf.download(sym, period="90d", interval="1d", progress=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            if df.empty or len(df) < 30:
                continue
            
            df = df.reset_index()
            df = quick_indicators(df)
            score, reasons = score_stock(df)
            
            if score < 3:
                continue
            
            L = df.iloc[-1]
            price = L["Close"]
            
            # Smart filters
            # Liquidity check
            avg_vol = df["Vol_Avg"].iloc[-1]
            if pd.isna(avg_vol) or avg_vol < 500000:
                continue
            
            # Not a penny stock
            if price < 30:
                continue
            
            # Excessive volatility check
            daily_ret = df["Close"].pct_change().tail(5).abs()
            if daily_ret.max() > 0.15:
                continue
            
            # Multi-timeframe: check weekly
            weekly_ok = True
            try:
                wk = yf.download(sym, period="6mo", interval="1wk", progress=False)
                if isinstance(wk.columns, pd.MultiIndex):
                    wk.columns = wk.columns.get_level_values(0)
                if not wk.empty and len(wk) >= 5:
                    wk_ema8 = wk["Close"].ewm(span=8).mean().iloc[-1]
                    wk_ema21 = wk["Close"].ewm(span=21).mean().iloc[-1]
                    if wk_ema8 < wk_ema21 and score < 5:
                        weekly_ok = False
            except:
                pass
            
            if not weekly_ok:
                continue
            
            # Calculate trade levels
            atr = L.get("ATR")
            if pd.isna(atr) if atr is not None else True:
                atr = price * 0.02
            
            rsi = L.get("RSI")
            rsi_str = f"{rsi:.0f}" if rsi is not None and not pd.isna(rsi) else "?"
            
            # Determine trade type
            if score >= 5:
                trade_type = "BTST"
                target1 = round(price + 1.5 * atr, 2)
                target2 = round(price + 2.5 * atr, 2)
                sl = round(price - 1.2 * atr, 2)
                hold = "1-2 days"
            elif score >= 3:
                trade_type = "SWING"
                target1 = round(price + 3 * atr, 2)
                target2 = round(price + 5 * atr, 2)
                sl = round(price - 2 * atr, 2)
                hold = "5-15 days"
            
            risk = round(abs(price - sl) / price * 100, 1)
            reward = round(abs(target1 - price) / price * 100, 1)
            rr = round(reward / risk, 1) if risk > 0 else 0
            
            # Only keep good R:R
            if rr < 1.2:
                continue
            
            clean = sym.replace(".NS", "")
            
            confirmed_trades.append({
                "symbol": clean,
                "price": round(price, 2),
                "score": score,
                "rsi": rsi_str,
                "type": trade_type,
                "target1": target1,
                "target2": target2,
                "sl": sl,
                "risk": risk,
                "reward": reward,
                "rr": rr,
                "hold": hold,
                "reasons": reasons[:3],
            })
            
        except Exception as e:
            continue
    
    confirmed_trades.sort(key=lambda x: x["score"], reverse=True)
    
    if confirmed_trades:
        for i, t in enumerate(confirmed_trades[:6], 1):
            type_icon = "🔥" if t["type"] == "BTST" else "📈"
            msg += f"{type_icon} *#{i} {t['type']}: {t['symbol']}* @ Rs{t['price']}\n"
            msg += f"  Score: {t['score']} | RSI: {t['rsi']} | R:R 1:{t['rr']}\n"
            msg += f"  Target: Rs{t['target1']} (+{t['reward']}%)\n"
            msg += f"  Stop Loss: Rs{t['sl']} (-{t['risk']}%)\n"
            msg += f"  Hold: {t['hold']}\n"
            msg += f"  Why: {', '.join(t['reasons'][:2])}\n"
            msg += f"  Buy: /buy {t['symbol']} {t['price']} 10 {t['sl']} {t['target1']}\n\n"
        
        msg += f"📊 Scanned {len(ALL_STOCKS)} stocks. {len(confirmed_trades)} passed all filters."
    else:
        msg += "🔍 No confirmed setups after opening scan.\n"
        msg += "Market may be range-bound. Will scan again at 1:00 PM."
    
    # Save signals to database
    if DB_OK:
        for t in confirmed_trades[:6]:
            try:
                db.save_signal(t)
            except:
                pass
    
    send_telegram_plain(msg)
    logger.info(f"Post-opening scan sent. {len(confirmed_trades)} trades found.")


# ============================================
# TASK 3: MID-DAY SCAN (1:00 PM)
# ============================================

def midday_scan():
    """Quick scan at 1 PM for any new setups or alerts."""
    
    logger.info("Running mid-day scan...")
    
    # Only send if there are strong signals (score >= 5)
    strong_signals = []
    
    for sym in ALL_STOCKS[:40]:
        try:
            df = yf.download(sym, period="60d", interval="1d", progress=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            if df.empty or len(df) < 30:
                continue
            df = df.reset_index()
            df = quick_indicators(df)
            score, reasons = score_stock(df)
            
            if score >= 5:
                clean = sym.replace(".NS", "")
                price = df["Close"].iloc[-1]
                strong_signals.append(f"🔥 {clean} @ Rs{price:.0f} (Score: {score}) — {', '.join(reasons[:2])}")
        except:
            continue
    
    if strong_signals:
        msg = "⚡ *MID-DAY ALERT*\n"
        msg += f"{datetime.now().strftime('%I:%M %p')}\n\n"
        msg += "Strong signals detected:\n\n"
        for s in strong_signals[:3]:
            msg += f"{s}\n\n"
        send_telegram_plain(msg)
    
    logger.info(f"Mid-day scan done. {len(strong_signals)} strong signals.")


# ============================================
# TASK 4: END-OF-DAY SUMMARY (3:45 PM)
# ============================================

def eod_summary():
    """End-of-day market summary and portfolio P&L."""
    
    logger.info("Running EOD summary...")
    
    msg = "🌙 *END OF DAY SUMMARY*\n"
    msg += f"📅 {datetime.now().strftime('%d %b %Y')}\n"
    msg += "━━━━━━━━━━━━━━━━━━━━━━━\n\n"
    
    # Nifty EOD
    try:
        nifty = yf.download("^NSEI", period="2d", interval="1d", progress=False)
        if isinstance(nifty.columns, pd.MultiIndex):
            nifty.columns = nifty.columns.get_level_values(0)
        if not nifty.empty and len(nifty) >= 2:
            close = nifty["Close"].iloc[-1]
            prev = nifty["Close"].iloc[-2]
            chg = round((close / prev - 1) * 100, 2)
            icon = "🟢" if chg >= 0 else "🔴"
            msg += f"{icon} *Nifty 50:* {close:,.0f} ({chg:+.2f}%)\n\n"
    except:
        pass
    
    # Top gainers and losers from our watchlist
    movers = []
    for sym in ALL_STOCKS[:40]:
        try:
            data = yf.download(sym, period="2d", interval="1d", progress=False)
            if isinstance(data.columns, pd.MultiIndex):
                data.columns = data.columns.get_level_values(0)
            if not data.empty and len(data) >= 2:
                close = data["Close"].iloc[-1]
                prev = data["Close"].iloc[-2]
                chg = round((close / prev - 1) * 100, 2)
                movers.append({"symbol": sym.replace(".NS", ""), "change": chg, "price": round(close, 0)})
        except:
            continue
    
    movers.sort(key=lambda x: x["change"], reverse=True)
    
    if movers:
        msg += "📈 *TOP GAINERS:*\n"
        for m in movers[:5]:
            msg += f"  🟢 {m['symbol']} Rs{m['price']:.0f} ({m['change']:+.1f}%)\n"
        
        msg += "\n📉 *TOP LOSERS:*\n"
        for m in movers[-5:]:
            msg += f"  🔴 {m['symbol']} Rs{m['price']:.0f} ({m['change']:+.1f}%)\n"
    
    # Swing setups for tomorrow
    msg += "\n\n🔍 *SWING SETUPS FOR TOMORROW:*\n"
    
    swing_picks = []
    for sym in ALL_STOCKS[:30]:
        try:
            df = yf.download(sym, period="60d", interval="1d", progress=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            if df.empty or len(df) < 30:
                continue
            df = df.reset_index()
            df = quick_indicators(df)
            score, reasons = score_stock(df)
            
            if score >= 3:
                clean = sym.replace(".NS", "")
                price = df["Close"].iloc[-1]
                swing_picks.append({"symbol": clean, "price": round(price, 0), "score": score, "reasons": reasons[:2]})
        except:
            continue
    
    swing_picks.sort(key=lambda x: x["score"], reverse=True)
    
    if swing_picks:
        for s in swing_picks[:3]:
            msg += f"  📈 {s['symbol']} @ Rs{s['price']:.0f} (Score: {s['score']})\n"
            msg += f"     {', '.join(s['reasons'])}\n"
    else:
        msg += "  No setups. Market may need more time.\n"
    
    msg += "\n📊 Full analysis: /analyze STOCKNAME"
    msg += "\n⏰ Next: Pre-market brief tomorrow at 8:30 AM"
    
    send_telegram_plain(msg)
    logger.info("EOD summary sent.")


# ============================================
# TASK 5: ON-DEMAND DEEP ANALYSIS
# ============================================

def deep_analyze(symbol_input):
    """
    Full 6-layer institutional analysis of any stock.
    Called via /analyze command on Telegram.
    Accepts stock name OR ticker: "Reliance" or "RELIANCE"
    """
    
    # Normalize input
    sym = symbol_input.strip().upper().replace(" ", "")
    
    # Common name mappings
    name_to_ticker = {
        "RELIANCE": "RELIANCE.NS", "TCS": "TCS.NS", "INFOSYS": "INFY.NS",
        "INFY": "INFY.NS", "HDFC": "HDFCBANK.NS", "HDFCBANK": "HDFCBANK.NS",
        "ICICI": "ICICIBANK.NS", "ICICIBANK": "ICICIBANK.NS",
        "SBI": "SBIN.NS", "SBIN": "SBIN.NS",
        "TATAMOTORS": "TATAMOTOR.NS", "TATAMOTOR": "TATAMOTOR.NS",
        "TATAPOWER": "TATAPOWER.NS", "ADANIPOWER": "ADANIPOWER.NS",
        "ADANIGREEN": "ADANIGREEN.NS", "WIPRO": "WIPRO.NS",
        "BHARTIAIRTEL": "BHARTIARTL.NS", "AIRTEL": "BHARTIARTL.NS",
        "MAHINDRA": "M&M.NS", "M&M": "M&M.NS",
        "SUZLON": "SUZLON.NS", "BSE": "BSE.NS",
        "ZOMATO": "ZOMATO.NS", "SWIGGY": "SWIGGY.NS",
        "PAYTM": "PAYTM.NS", "POWERGRID": "POWERGRID.NS",
        "HAL": "HAL.NS", "BEL": "BEL.NS",
        "BAJAJFINANCE": "BAJFINANCE.NS", "BAJFINANCE": "BAJFINANCE.NS",
        "SUNPHARMA": "SUNPHARMA.NS", "MARUTI": "MARUTI.NS",
        "TITAN": "TITAN.NS", "ITC": "ITC.NS",
        "RVNL": "RVNL.NS", "IRFC": "IRFC.NS", "IREDA": "IREDA.NS",
    }
    
    ticker = name_to_ticker.get(sym, f"{sym}.NS")
    clean = ticker.replace(".NS", "")
    
    msg = f"🔍 *DEEP ANALYSIS: {clean}*\n"
    msg += f"⏰ {datetime.now().strftime('%I:%M %p, %d %b %Y')}\n"
    msg += "━━━━━━━━━━━━━━━━━━━━━━━\n\n"
    
    # Fetch data
    try:
        df = yf.download(ticker, period="200d", interval="1d", progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df = df.reset_index()
    except:
        return f"❌ Could not fetch data for {clean}. Check the symbol."
    
    if len(df) < 30:
        return f"❌ Not enough data for {clean}."
    
    df = quick_indicators(df)
    L = df.iloc[-1]
    price = L["Close"]
    
    # Layer 1: Technical
    score, reasons = score_stock(df)
    
    rsi = L.get("RSI")
    ema9 = L.get("EMA_9")
    ema21 = L.get("EMA_21")
    sma50 = L.get("SMA_50")
    atr = L.get("ATR")
    mfi = L.get("MFI")
    adx = L.get("ADX")
    
    msg += "📊 *LAYER 1: TECHNICALS*\n"
    msg += f"  Price: Rs{price:.2f}\n"
    if rsi is not None and not pd.isna(rsi): msg += f"  RSI(14): {rsi:.1f}"
    if rsi and rsi < 30: msg += " [OVERSOLD]\n"
    elif rsi and rsi > 70: msg += " [OVERBOUGHT]\n"
    else: msg += "\n"
    if ema9 is not None and ema21 is not None and not pd.isna(ema9) and not pd.isna(ema21):
        trend = "BULLISH" if ema9 > ema21 else "BEARISH"
        msg += f"  EMA 9/21: {trend}\n"
    if sma50 is not None and not pd.isna(sma50):
        above = "ABOVE" if price > sma50 else "BELOW"
        msg += f"  50-SMA: Rs{sma50:.0f} (price {above})\n"
    if adx is not None and not pd.isna(adx):
        msg += f"  ADX: {adx:.0f} ({'Strong trend' if adx > 25 else 'Weak trend'})\n"
    if mfi is not None and not pd.isna(mfi):
        msg += f"  MFI: {mfi:.0f}\n"
    msg += f"  Technical Score: {score:+d}\n"
    for r in reasons[:4]:
        msg += f"  > {r}\n"
    
    # Layer 2: Fundamentals
    msg += "\n📋 *LAYER 2: FUNDAMENTALS*\n"
    try:
        stock = yf.Ticker(ticker)
        info = stock.info
        pe = info.get("trailingPE")
        fpe = info.get("forwardPE")
        pb = info.get("priceToBook")
        roe = info.get("returnOnEquity")
        de = info.get("debtToEquity")
        rg = info.get("revenueGrowth")
        eg = info.get("earningsGrowth")
        target = info.get("targetMeanPrice")
        rec = info.get("recommendationKey")
        mcap = info.get("marketCap", 0) / 1e7
        
        if pe: msg += f"  P/E: {pe:.1f}"
        if pe and pe < 15: msg += " [CHEAP]\n"
        elif pe and pe > 40: msg += " [EXPENSIVE]\n"
        elif pe: msg += "\n"
        if fpe: msg += f"  Forward P/E: {fpe:.1f}\n"
        if pb: msg += f"  P/B: {pb:.1f}\n"
        if roe: msg += f"  ROE: {roe*100:.1f}%\n"
        if de: msg += f"  Debt/Equity: {de:.0f}%\n"
        if rg: msg += f"  Revenue Growth: {rg*100:.1f}%\n"
        if eg: msg += f"  Earnings Growth: {eg*100:.1f}%\n"
        if mcap: msg += f"  Market Cap: Rs{mcap:,.0f} Cr\n"
        if target and price:
            upside = ((target - price) / price) * 100
            msg += f"  Analyst Target: Rs{target:.0f} ({upside:+.1f}%)\n"
        if rec: msg += f"  Consensus: {rec.upper()}\n"
    except:
        msg += "  Could not fetch fundamentals\n"
    
    # Layer 3: Momentum
    msg += "\n💰 *LAYER 3: MOMENTUM*\n"
    try:
        close = df["Close"]
        if len(close) >= 60:
            ret_5d = round((close.iloc[-1] / close.iloc[-5] - 1) * 100, 1)
            ret_20d = round((close.iloc[-1] / close.iloc[-20] - 1) * 100, 1)
            ret_60d = round((close.iloc[-1] / close.iloc[-60] - 1) * 100, 1) if len(close) >= 60 else 0
            msg += f"  5-day return: {ret_5d:+.1f}%\n"
            msg += f"  20-day return: {ret_20d:+.1f}%\n"
            msg += f"  60-day return: {ret_60d:+.1f}%\n"
        
        # vs Nifty
        nifty = yf.download("^NSEI", period="30d", interval="1d", progress=False)
        if isinstance(nifty.columns, pd.MultiIndex):
            nifty.columns = nifty.columns.get_level_values(0)
        if not nifty.empty and len(nifty) >= 20:
            n_ret = round((nifty["Close"].iloc[-1] / nifty["Close"].iloc[-20] - 1) * 100, 1)
            rs = round(ret_20d - n_ret, 1)
            msg += f"  Relative Strength vs Nifty: {rs:+.1f}%\n"
            if rs > 3: msg += "  >> OUTPERFORMING market\n"
            elif rs < -3: msg += "  >> UNDERPERFORMING market\n"
    except:
        pass
    
    # Layer 4: News
    msg += "\n📰 *LAYER 4: NEWS*\n"
    if feedparser:
        search = clean.lower()
        found = []
        for source, url in NEWS_FEEDS.items():
            try:
                feed = feedparser.parse(url)
                for entry in feed.entries[:10]:
                    if search in entry.get("title", "").lower():
                        found.append(f"  [{source}] {entry['title'][:65]}")
            except:
                pass
        if found:
            for f in found[:3]:
                msg += f"{f}\n"
        else:
            msg += "  No recent news — quiet period\n"
    
    # Layer 5: Support/Resistance
    msg += "\n📍 *KEY LEVELS:*\n"
    h52 = df["High"].max()
    l52 = df["Low"].min()
    support = df["Low"].tail(20).min()
    resistance = df["High"].tail(20).max()
    msg += f"  52W High: Rs{h52:.0f}\n"
    msg += f"  52W Low: Rs{l52:.0f}\n"
    msg += f"  Support (20d): Rs{support:.0f}\n"
    msg += f"  Resistance (20d): Rs{resistance:.0f}\n"
    
    if h52 != l52:
        pos = (price - l52) / (h52 - l52) * 100
        msg += f"  52W Position: {pos:.0f}%\n"
    
    # VERDICT
    msg += "\n" + "━" * 30 + "\n"
    
    if score >= 5:
        verdict = "STRONG BUY"
        icon = "🟢🟢"
    elif score >= 3:
        verdict = "BUY"
        icon = "🟢"
    elif score >= 1:
        verdict = "WEAK BUY"
        icon = "🟡"
    elif score <= -5:
        verdict = "STRONG SELL"
        icon = "🔴🔴"
    elif score <= -3:
        verdict = "SELL"
        icon = "🔴"
    else:
        verdict = "HOLD / NEUTRAL"
        icon = "⚪"
    
    msg += f"\n{icon} *VERDICT: {verdict}*\n"
    msg += f"Score: {score:+d}\n\n"
    
    # Trade plan
    if score >= 3:
        if atr is None or pd.isna(atr):
            atr = price * 0.02
        
        msg += "💰 *TRADE PLAN:*\n"
        if score >= 5:
            msg += f"  BTST: Entry Rs{price:.0f}, Target Rs{price+1.5*atr:.0f}, SL Rs{price-1.2*atr:.0f}\n"
        msg += f"  Swing: Entry Rs{price:.0f}, Target Rs{price+3*atr:.0f}, SL Rs{price-2*atr:.0f}\n"
        msg += f"  Positional: Target Rs{price+5*atr:.0f}, SL Rs{price-2.5*atr:.0f}\n"
        msg += f"\n  Quick buy: /buy {clean} {price:.0f} 10 {price-2*atr:.0f} {price+3*atr:.0f}"
    elif score <= -3:
        msg += "⚠️ AVOID buying. Wait for reversal signals.\n"
        msg += f"  Watch level: Rs{support:.0f} (if it holds, may bounce)\n"
    else:
        msg += "⏸️ No clear trade. Wait for stronger signal.\n"
    
    # AI Enhancement (if credits available)
    if ANTHROPIC_KEY and ANTHROPIC_KEY != "paste_your_sk-ant_key_here":
        try:
            ai_prompt = f"""You are a SEBI research analyst. Give a 3-line verdict on {clean}:
Price: Rs{price:.0f}, PE: {pe or 'N/A'}, RSI: {rsi:.0f if rsi and not pd.isna(rsi) else 'N/A'}, 
Score: {score}, 20d return: {ret_20d if 'ret_20d' in dir() else 'N/A'}%.
Should a retail investor buy this? One specific reason to buy, one risk. Keep it brief."""
            
            headers = {"x-api-key": ANTHROPIC_KEY, "content-type": "application/json", "anthropic-version": "2023-06-01"}
            body = {"model": "claude-sonnet-4-20250514", "max_tokens": 300,
                    "messages": [{"role": "user", "content": ai_prompt}]}
            resp = requests.post("https://api.anthropic.com/v1/messages", headers=headers, json=body, timeout=30)
            if resp.status_code == 200:
                ai_text = resp.json()["content"][0]["text"]
                msg += f"\n\n🤖 *AI INSIGHT:*\n{ai_text}"
        except:
            pass
    
    return msg


# ============================================
# TELEGRAM COMMAND HANDLERS
# ============================================

async def cmd_analyze(update, context):
    """Handle /analyze command."""
    if str(update.effective_chat.id) != str(CHAT_ID):
        return
    
    if not context.args:
        await update.message.reply_text(
            "Usage: /analyze RELIANCE\n"
            "Or: /analyze TCS\n"
            "Or: /analyze TATAMOTORS\n\n"
            "Accepts stock name or ticker symbol."
        )
        return
    
    symbol = " ".join(context.args)
    await update.message.reply_text(f"🔍 Analyzing {symbol.upper()}...\nThis takes 30-60 seconds.")
    
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, deep_analyze, symbol)
    
    # Send in chunks if too long
    chunks = [result[i:i+4000] for i in range(0, len(result), 4000)]
    for chunk in chunks:
        await update.message.reply_text(chunk)


async def cmd_brief(update, context):
    """Manually trigger pre-market brief."""
    if str(update.effective_chat.id) != str(CHAT_ID):
        return
    await update.message.reply_text("📊 Generating brief... (2-3 min)")
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, premarket_brief)


async def cmd_postscan(update, context):
    """Manually trigger post-opening scan."""
    if str(update.effective_chat.id) != str(CHAT_ID):
        return
    await update.message.reply_text("🔍 Running post-opening scan... (3-5 min)")
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, post_opening_scan)


# ============================================
# SCHEDULER — Runs everything automatically
# ============================================

def run_scheduler():
    """Background scheduler that runs tasks at specific times."""
    
    # IST schedule (Railway server may be in different timezone)
    # Adjust if Railway is not IST
    
    schedule.every().day.at("08:30").do(premarket_brief)
    schedule.every().day.at("09:45").do(post_opening_scan)
    schedule.every().day.at("13:00").do(midday_scan)
    schedule.every().day.at("15:45").do(eod_summary)
    
    logger.info("⏰ Scheduler started:")
    logger.info("   08:30 AM — Pre-market brief")
    logger.info("   09:45 AM — Post-opening scan")
    logger.info("   01:00 PM — Mid-day scan")
    logger.info("   03:45 PM — End-of-day summary")
    
    while True:
        schedule.run_pending()
        time.sleep(30)


# ============================================
# MAIN — Start everything
# ============================================

def main():
    print()
    print("╔" + "═" * 48 + "╗")
    print("║" + " 🤖 Autonomous Market Intelligence ".center(48) + "║")
    print("║" + f" {datetime.now().strftime('%I:%M %p, %d %b %Y')} ".center(48) + "║")
    print("╚" + "═" * 48 + "╝")
    print()
    
    # Start scheduler in background thread
    scheduler_thread = threading.Thread(target=run_scheduler, daemon=True)
    scheduler_thread.start()
    print("  ✅ Scheduler running (8:30 AM / 9:45 AM / 1:00 PM / 3:45 PM)")
    
    # Start Telegram bot
    app = Application.builder().token(BOT_TOKEN).build()
    
    # Add command handlers
    app.add_handler(CommandHandler("analyze", cmd_analyze))
    app.add_handler(CommandHandler("a", cmd_analyze))  # Short alias
    app.add_handler(CommandHandler("brief", cmd_brief))
    app.add_handler(CommandHandler("postscan", cmd_postscan))
    
    # Import existing handlers from telegram_bot if available
    try:
        from telegram_bot import (
            cmd_start, cmd_help, cmd_price, cmd_scan, cmd_btst, cmd_swing,
            cmd_buy, cmd_sell, cmd_trades, cmd_history, cmd_stats,
            cmd_overview, cmd_macro, cmd_alert, cmd_alerts, cmd_clearalerts,
            check_alerts, check_open_trades, unknown
        )
        
        app.add_handler(CommandHandler("start", cmd_start))
        app.add_handler(CommandHandler("help", cmd_help))
        app.add_handler(CommandHandler("price", cmd_price))
        app.add_handler(CommandHandler("scan", cmd_scan))
        app.add_handler(CommandHandler("btst", cmd_btst))
        app.add_handler(CommandHandler("swing", cmd_swing))
        app.add_handler(CommandHandler("buy", cmd_buy))
        app.add_handler(CommandHandler("sell", cmd_sell))
        app.add_handler(CommandHandler("trades", cmd_trades))
        app.add_handler(CommandHandler("history", cmd_history))
        app.add_handler(CommandHandler("stats", cmd_stats))
        app.add_handler(CommandHandler("overview", cmd_overview))
        app.add_handler(CommandHandler("macro", cmd_macro))
        app.add_handler(CommandHandler("alert", cmd_alert))
        app.add_handler(CommandHandler("alerts", cmd_alerts))
        app.add_handler(CommandHandler("clearalerts", cmd_clearalerts))
        app.add_handler(MessageHandler(filters.COMMAND, unknown))
        
        # Background jobs
        job_queue = app.job_queue
        if job_queue:
            job_queue.run_repeating(check_alerts, interval=300, first=60)
            job_queue.run_repeating(check_open_trades, interval=600, first=120)
        
        print("  ✅ All telegram_bot.py commands loaded")
    except Exception as e:
        logger.warning(f"Could not import telegram_bot handlers: {e}")
        print("  ⚠️ Running with analyze/brief/postscan commands only")
    
    print()
    print("  ✅ Bot is ONLINE!")
    print("  📱 Commands: /analyze RELIANCE, /brief, /postscan")
    print("  ⏰ Auto: 8:30/9:45/13:00/15:45 IST")
    print()
    
    # Send startup notification
    send_telegram_plain(
        f"🤖 Market Intelligence Bot is ONLINE\n"
        f"⏰ {datetime.now().strftime('%I:%M %p, %d %b %Y')}\n\n"
        f"Scheduled tasks:\n"
        f"  08:30 AM — Pre-market brief\n"
        f"  09:45 AM — Post-opening scan\n"
        f"  01:00 PM — Mid-day alert\n"
        f"  03:45 PM — EOD summary\n\n"
        f"Commands:\n"
        f"  /analyze RELIANCE — Deep analysis\n"
        f"  /brief — Manual pre-market brief\n"
        f"  /postscan — Manual post-opening scan\n"
        f"  /scan — Full scanner\n"
        f"  /price TCS — Live price"
    )
    
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        cmd = sys.argv[1]
        if cmd == "--brief":
            premarket_brief()
        elif cmd == "--postscan":
            post_opening_scan()
        elif cmd == "--eod":
            eod_summary()
        elif cmd == "--analyze":
            symbol = sys.argv[2] if len(sys.argv) > 2 else "RELIANCE"
            print(deep_analyze(symbol))
        else:
            print("Usage: python auto_intelligence.py [--brief|--postscan|--eod|--analyze SYMBOL]")
    else:
        main()
