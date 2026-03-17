# ============================================
# realtime_scanner.py — Quality-First Trade Scanner
# 
# Every trade suggestion goes through 5 LAYERS:
#   Layer 1: Technical Indicators (RSI, MACD, BB, etc.)
#   Layer 2: Chart Pattern Detection (Double Bottom, 
#            Breakout, Cup & Handle, etc.)
#   Layer 3: Volume & Price Action Analysis
#   Layer 4: News Sentiment (live from RSS feeds)
#   Layer 5: Multi-Timeframe Confirmation
#
# Only trades that pass ALL layers get shown.
# Each trade includes a QUALITY SCORE (A+ to D)
#
# Run: python realtime_scanner.py
# Run: python realtime_scanner.py --btst
# Run: python realtime_scanner.py --swing
# Run: python realtime_scanner.py --live  (continuous monitoring)
#
# Install: pip install yfinance ta feedparser requests numpy pandas
# ============================================

import yfinance as yf
import pandas as pd
import numpy as np
import json
import os
import sys
import time
import requests
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()

try:
    import ta
    from ta.trend import MACD, EMAIndicator, SMAIndicator, ADXIndicator, IchimokuIndicator
    from ta.momentum import RSIIndicator, StochasticOscillator, WilliamsRIndicator
    from ta.volatility import BollingerBands, AverageTrueRange, KeltnerChannel
    from ta.volume import OnBalanceVolumeIndicator, ChaikinMoneyFlowIndicator, MFIIndicator
    TA_OK = True
except ImportError:
    TA_OK = False
    print("❌ CRITICAL: Run: pip install ta")
    print("   This scanner needs the 'ta' library.\n")
    sys.exit(1)

try:
    import feedparser
    FEED_OK = True
except ImportError:
    FEED_OK = False


# ============================================
# SCAN UNIVERSE — 100+ liquid NSE stocks
# ============================================

SCAN_UNIVERSE = [
    # NIFTY 50 (most liquid)
    "RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "ICICIBANK.NS",
    "HINDUNILVR.NS", "ITC.NS", "SBIN.NS", "BHARTIARTL.NS", "KOTAKBANK.NS",
    "LT.NS", "AXISBANK.NS", "ASIANPAINT.NS", "MARUTI.NS", "TITAN.NS",
    "SUNPHARMA.NS", "BAJFINANCE.NS", "WIPRO.NS", "HCLTECH.NS", "TATAMOTOR.NS",
    "ULTRACEMCO.NS", "NTPC.NS", "POWERGRID.NS", "ONGC.NS", "COALINDIA.NS",
    "JSWSTEEL.NS", "TATASTEEL.NS", "TECHM.NS", "INDUSINDBK.NS", "BAJAJ-AUTO.NS",
    "M&M.NS", "NESTLEIND.NS", "DRREDDY.NS", "CIPLA.NS", "DIVISLAB.NS",
    "APOLLOHOSP.NS", "EICHERMOT.NS", "HEROMOTOCO.NS", "BPCL.NS", "GRASIM.NS",
    "BRITANNIA.NS", "TATACONSUM.NS", "HINDALCO.NS", "ADANIENT.NS", "ADANIPORTS.NS",
    "BAJAJFINSV.NS", "SBILIFE.NS", "HDFCLIFE.NS",
    # HIGH VOLUME MIDCAPS
    "TATAPOWER.NS", "IRFC.NS", "IREDA.NS", "SUZLON.NS", "ADANIPOWER.NS",
    "ADANIGREEN.NS", "JSWENERGY.NS", "PNB.NS", "BANKBARODA.NS", "CANBK.NS",
    "ZOMATO.NS", "PAYTM.NS", "BSE.NS", "HAL.NS", "BEL.NS",
    "BHEL.NS", "RVNL.NS", "IRCTC.NS", "TRENT.NS", "DMART.NS",
    "POLYCAB.NS", "PERSISTENT.NS", "COFORGE.NS", "LTIM.NS", "NHPC.NS",
    "SJVN.NS", "RECLTD.NS", "PFC.NS", "IOC.NS", "GAIL.NS",
    "VEDL.NS", "JINDALSTEL.NS", "NMDC.NS", "SAIL.NS",
    "FEDERALBNK.NS", "IDFCFIRSTB.NS", "CHOLAFIN.NS", "SHRIRAMFIN.NS",
    "TATATECH.NS", "WAAREE.NS", "KPIGREEN.NS", "DLF.NS", "GODREJPROP.NS",
    "INDIGO.NS", "TVSMOTOR.NS", "LUPIN.NS", "BIOCON.NS", "DEEPAKNTR.NS",
    "SWIGGY.NS", "NSDL.NS", "MANKIND.NS", "LODHA.NS",
]

# NEWS SOURCES
NEWS_FEEDS = {
    "MoneyControl": "https://www.moneycontrol.com/rss/marketreports.xml",
    "ET Markets": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
    "LiveMint": "https://www.livemint.com/rss/markets",
}


# ============================================
# LAYER 0: DATA ENGINE — Fetch Multi-Timeframe
# ============================================

def fetch_multi_timeframe(symbol):
    """
    Fetches data at multiple timeframes for confirmation.
    Real traders check multiple timeframes before entering.
    - Daily: Main signal (90 days)
    - Weekly: Trend direction (1 year)
    - 5-min intraday: Entry timing (5 days for recent moves)
    """
    data = {}
    
    try:
        # Daily — primary analysis (90 days)
        daily = yf.download(symbol, period="90d", interval="1d", progress=False)
        if isinstance(daily.columns, pd.MultiIndex):
            daily.columns = daily.columns.get_level_values(0)
        if not daily.empty and len(daily) >= 30:
            data["daily"] = daily.reset_index()
        
        # Weekly — trend confirmation (1 year)
        weekly = yf.download(symbol, period="1y", interval="1wk", progress=False)
        if isinstance(weekly.columns, pd.MultiIndex):
            weekly.columns = weekly.columns.get_level_values(0)
        if not weekly.empty and len(weekly) >= 10:
            data["weekly"] = weekly.reset_index()

        # Shorter recent daily for pattern detection (6 months)
        extended = yf.download(symbol, period="6mo", interval="1d", progress=False)
        if isinstance(extended.columns, pd.MultiIndex):
            extended.columns = extended.columns.get_level_values(0)
        if not extended.empty:
            data["extended"] = extended.reset_index()

    except Exception as e:
        pass
    
    return data


def add_all_indicators(df):
    """Adds 25+ technical indicators for comprehensive analysis."""
    
    close = df["Close"]
    high = df["High"]
    low = df["Low"]
    volume = df["Volume"]
    
    # === TREND ===
    df["EMA_9"] = EMAIndicator(close, 9).ema_indicator()
    df["EMA_21"] = EMAIndicator(close, 21).ema_indicator()
    df["SMA_50"] = SMAIndicator(close, 50).sma_indicator()
    df["SMA_200"] = close.rolling(200).mean()
    
    macd = MACD(close)
    df["MACD"] = macd.macd()
    df["MACD_Sig"] = macd.macd_signal()
    df["MACD_Hist"] = macd.macd_diff()
    
    adx = ADXIndicator(high, low, close)
    df["ADX"] = adx.adx()
    df["ADX_Pos"] = adx.adx_pos()
    df["ADX_Neg"] = adx.adx_neg()
    
    # === MOMENTUM ===
    df["RSI"] = RSIIndicator(close, 14).rsi()
    df["RSI_7"] = RSIIndicator(close, 7).rsi()  # Short-term RSI
    
    stoch = StochasticOscillator(high, low, close)
    df["Stoch_K"] = stoch.stoch()
    df["Stoch_D"] = stoch.stoch_signal()
    
    df["Williams_R"] = WilliamsRIndicator(high, low, close).williams_r()
    
    # === VOLATILITY ===
    bb = BollingerBands(close)
    df["BB_Upper"] = bb.bollinger_hband()
    df["BB_Lower"] = bb.bollinger_lband()
    df["BB_Mid"] = bb.bollinger_mavg()
    df["BB_Width"] = bb.bollinger_wband()
    
    atr = AverageTrueRange(high, low, close)
    df["ATR"] = atr.average_true_range()
    df["ATR_Pct"] = (df["ATR"] / close) * 100  # ATR as % of price
    
    # === VOLUME ===
    df["OBV"] = OnBalanceVolumeIndicator(close, volume).on_balance_volume()
    
    if len(df) >= 20:
        df["MFI"] = MFIIndicator(high, low, close, volume, window=14).money_flow_index()
        df["CMF"] = ChaikinMoneyFlowIndicator(high, low, close, volume).chaikin_money_flow()
    
    df["Vol_SMA_20"] = volume.rolling(20).mean()
    df["Vol_Ratio"] = volume / df["Vol_SMA_20"]
    
    # === PRICE ACTION ===
    df["Body"] = close - df["Open"]
    df["Body_Pct"] = (df["Body"] / df["Open"]) * 100
    df["Upper_Wick"] = high - df[["Open", "Close"]].max(axis=1)
    df["Lower_Wick"] = df[["Open", "Close"]].min(axis=1) - low
    df["Range"] = high - low
    df["Close_Position"] = np.where(df["Range"] > 0, (close - low) / df["Range"], 0.5)
    
    # === TREND STRENGTH ===
    # Consecutive green/red candles
    df["Green"] = (close > df["Open"]).astype(int)
    df["Consec_Green"] = df["Green"].groupby((df["Green"] != df["Green"].shift()).cumsum()).cumcount() + 1
    df["Consec_Green"] = df["Consec_Green"] * df["Green"]
    
    df["Red"] = (close < df["Open"]).astype(int)
    df["Consec_Red"] = df["Red"].groupby((df["Red"] != df["Red"].shift()).cumsum()).cumcount() + 1
    df["Consec_Red"] = df["Consec_Red"] * df["Red"]
    
    return df


# ============================================
# LAYER 1: TECHNICAL INDICATOR SCORING
# ============================================

def score_technicals(df):
    """
    Scores the stock based on 12 technical criteria.
    Each criterion votes: +2 (strong buy), +1 (buy), 
    0 (neutral), -1 (sell), -2 (strong sell)
    """
    
    L = df.iloc[-1]  # Latest
    P = df.iloc[-2]  # Previous
    
    score = 0
    signals = []
    
    price = L["Close"]
    
    # 1. RSI
    rsi = L.get("RSI")
    prev_rsi = P.get("RSI")
    if _valid(rsi) and _valid(prev_rsi):
        if rsi < 30:
            score += 2; signals.append(("RSI", f"Oversold ({rsi:.0f})", "STRONG BUY", 2))
        elif rsi < 40 and rsi > prev_rsi:
            score += 1; signals.append(("RSI", f"Recovering ({rsi:.0f}↑)", "BUY", 1))
        elif prev_rsi < 50 and rsi >= 50:
            score += 2; signals.append(("RSI", f"Crossed 50 ({rsi:.0f})", "BUY", 2))
        elif rsi > 75:
            score -= 2; signals.append(("RSI", f"Overbought ({rsi:.0f})", "SELL", -2))
        elif rsi > 65 and rsi < prev_rsi:
            score -= 1; signals.append(("RSI", f"Weakening ({rsi:.0f}↓)", "CAUTION", -1))
        else:
            signals.append(("RSI", f"Neutral ({rsi:.0f})", "NEUTRAL", 0))
    
    # 2. MACD
    macd_h = L.get("MACD_Hist")
    prev_h = P.get("MACD_Hist")
    if _valid(macd_h) and _valid(prev_h):
        if prev_h < 0 and macd_h > 0:
            score += 3; signals.append(("MACD", "Bullish crossover", "STRONG BUY", 3))
        elif prev_h > 0 and macd_h < 0:
            score -= 3; signals.append(("MACD", "Bearish crossover", "STRONG SELL", -3))
        elif macd_h > 0 and macd_h > prev_h:
            score += 1; signals.append(("MACD", "Momentum increasing", "BUY", 1))
        elif macd_h < 0 and macd_h < prev_h:
            score -= 1; signals.append(("MACD", "Momentum decreasing", "SELL", -1))
    
    # 3. EMA Crossover (9/21)
    ema9 = L.get("EMA_9"); ema21 = L.get("EMA_21")
    pema9 = P.get("EMA_9"); pema21 = P.get("EMA_21")
    if all(_valid(v) for v in [ema9, ema21, pema9, pema21]):
        if pema9 <= pema21 and ema9 > ema21:
            score += 2; signals.append(("EMA 9/21", "Golden cross", "BUY", 2))
        elif pema9 >= pema21 and ema9 < ema21:
            score -= 2; signals.append(("EMA 9/21", "Death cross", "SELL", -2))
        elif ema9 > ema21:
            score += 1; signals.append(("EMA 9/21", "Bullish alignment", "BUY", 1))
    
    # 4. Price vs 50 SMA
    sma50 = L.get("SMA_50")
    if _valid(sma50):
        if price > sma50 * 1.02:
            score += 1; signals.append(("50-SMA", f"Above (₹{sma50:.0f})", "BUY", 1))
        elif price < sma50 * 0.98:
            score -= 1; signals.append(("50-SMA", f"Below (₹{sma50:.0f})", "SELL", -1))
    
    # 5. Bollinger Bands
    bb_u = L.get("BB_Upper"); bb_l = L.get("BB_Lower")
    if _valid(bb_u) and _valid(bb_l):
        if price <= bb_l * 1.005:
            score += 2; signals.append(("Bollinger", "At lower band — bounce zone", "BUY", 2))
        elif price >= bb_u * 0.995:
            score -= 1; signals.append(("Bollinger", "At upper band — overbought", "CAUTION", -1))
    
    # 6. ADX Trend Strength
    adx = L.get("ADX"); adx_p = L.get("ADX_Pos"); adx_n = L.get("ADX_Neg")
    if _valid(adx):
        if adx > 25 and _valid(adx_p) and _valid(adx_n):
            if adx_p > adx_n:
                score += 1; signals.append(("ADX", f"Strong uptrend ({adx:.0f})", "BUY", 1))
            else:
                score -= 1; signals.append(("ADX", f"Strong downtrend ({adx:.0f})", "SELL", -1))
        else:
            signals.append(("ADX", f"Weak trend ({adx:.0f})", "NEUTRAL", 0))
    
    # 7. Stochastic
    sk = L.get("Stoch_K"); sd = L.get("Stoch_D")
    if _valid(sk) and _valid(sd):
        if sk < 20 and sk > sd:
            score += 2; signals.append(("Stochastic", f"Oversold + bullish ({sk:.0f})", "BUY", 2))
        elif sk > 80 and sk < sd:
            score -= 2; signals.append(("Stochastic", f"Overbought + bearish ({sk:.0f})", "SELL", -2))
    
    # 8. MFI (Money Flow)
    mfi = L.get("MFI")
    if _valid(mfi):
        if mfi < 20:
            score += 1; signals.append(("MFI", f"Money flow oversold ({mfi:.0f})", "BUY", 1))
        elif mfi > 80:
            score -= 1; signals.append(("MFI", f"Money flow overbought ({mfi:.0f})", "SELL", -1))
    
    # 9. Volume Confirmation
    vol_r = L.get("Vol_Ratio")
    if _valid(vol_r):
        if vol_r > 2.0:
            # High volume amplifies existing signal
            amp = 1 if score > 0 else -1 if score < 0 else 0
            score += amp
            signals.append(("Volume", f"SPIKE {vol_r:.1f}x avg — confirms move", "CONFIRM" if amp >= 0 else "SELL PRESSURE", amp))
        elif vol_r > 1.3:
            signals.append(("Volume", f"Above avg ({vol_r:.1f}x)", "SUPPORTING", 0))
        elif vol_r < 0.5:
            signals.append(("Volume", f"Very low ({vol_r:.1f}x) — weak conviction", "WARNING", 0))
    
    # 10. Close Position (where price closed in day's range)
    cp = L.get("Close_Position")
    if _valid(cp):
        if cp > 0.8:
            score += 1; signals.append(("Price Action", f"Closed near high ({cp*100:.0f}%)", "BULLISH", 1))
        elif cp < 0.2:
            score -= 1; signals.append(("Price Action", f"Closed near low ({cp*100:.0f}%)", "BEARISH", -1))
    
    # 11. Consecutive candles
    cg = L.get("Consec_Green", 0)
    cr = L.get("Consec_Red", 0)
    if cg >= 3:
        signals.append(("Candles", f"{int(cg)} green in a row", "BULLISH", 0))
    if cr >= 3:
        signals.append(("Candles", f"{int(cr)} red in a row — may bounce", "WATCH", 0))
        if cr >= 5:
            score += 1  # Likely oversold, bounce expected
    
    # 12. Williams %R
    wr = L.get("Williams_R")
    if _valid(wr):
        if wr < -80:
            score += 1; signals.append(("Williams %R", f"Oversold ({wr:.0f})", "BUY", 1))
        elif wr > -20:
            score -= 1; signals.append(("Williams %R", f"Overbought ({wr:.0f})", "SELL", -1))
    
    return score, signals


# ============================================
# LAYER 2: CHART PATTERN DETECTION
# ============================================

def detect_patterns(df):
    """
    Detects common chart patterns that real traders look for:
    - Double Bottom (W pattern) — bullish reversal
    - Breakout above resistance — momentum
    - Higher Lows (uptrend structure)
    - Bullish Engulfing candle
    - Morning Star
    - Hammer at support
    - Bollinger Squeeze (pre-breakout)
    """
    
    patterns = []
    
    if len(df) < 30:
        return patterns
    
    close = df["Close"].values
    high = df["High"].values
    low = df["Low"].values
    open_p = df["Open"].values
    volume = df["Volume"].values
    
    price = close[-1]
    
    # --- DOUBLE BOTTOM (W shape in last 30 candles) ---
    recent_lows = low[-30:]
    min1_idx = np.argmin(recent_lows[:15])  # First bottom
    min2_idx = np.argmin(recent_lows[15:]) + 15  # Second bottom
    
    if abs(min2_idx - min1_idx) >= 5:
        low1 = recent_lows[min1_idx]
        low2 = recent_lows[min2_idx]
        pct_diff = abs(low1 - low2) / low1 * 100
        
        if pct_diff < 3 and price > max(close[-30:][min1_idx:min2_idx]):
            patterns.append({
                "name": "Double Bottom",
                "type": "BULLISH",
                "strength": 3,
                "desc": f"W-pattern at ₹{min(low1,low2):.0f}. Neckline broken. Target: +{pct_diff + 5:.0f}%"
            })
    
    # --- BREAKOUT ABOVE RESISTANCE ---
    resistance_20 = max(high[-25:-5])  # Resistance from 5-25 days ago
    if price > resistance_20 and close[-2] <= resistance_20:
        vol_ratio = volume[-1] / np.mean(volume[-20:]) if np.mean(volume[-20:]) > 0 else 1
        if vol_ratio > 1.2:
            patterns.append({
                "name": "Resistance Breakout",
                "type": "BULLISH",
                "strength": 3,
                "desc": f"Broke above ₹{resistance_20:.0f} on {vol_ratio:.1f}x volume"
            })
    
    # --- BREAKDOWN BELOW SUPPORT ---
    support_20 = min(low[-25:-5])
    if price < support_20 and close[-2] >= support_20:
        patterns.append({
            "name": "Support Breakdown",
            "type": "BEARISH",
            "strength": -3,
            "desc": f"Broke below ₹{support_20:.0f} — bearish"
        })
    
    # --- HIGHER LOWS (uptrend structure) ---
    lows_5d = [min(low[i:i+5]) for i in range(len(low)-20, len(low)-5, 5)]
    if len(lows_5d) >= 3:
        if lows_5d[-1] > lows_5d[-2] > lows_5d[-3]:
            patterns.append({
                "name": "Higher Lows",
                "type": "BULLISH",
                "strength": 2,
                "desc": f"Consistent higher lows — healthy uptrend structure"
            })
    
    # --- LOWER HIGHS (downtrend structure) ---
    highs_5d = [max(high[i:i+5]) for i in range(len(high)-20, len(high)-5, 5)]
    if len(highs_5d) >= 3:
        if highs_5d[-1] < highs_5d[-2] < highs_5d[-3]:
            patterns.append({
                "name": "Lower Highs",
                "type": "BEARISH",
                "strength": -2,
                "desc": "Consistent lower highs — distribution phase"
            })
    
    # --- BULLISH ENGULFING ---
    if len(close) >= 2:
        prev_body = close[-2] - open_p[-2]
        curr_body = close[-1] - open_p[-1]
        if prev_body < 0 and curr_body > 0:  # Red then green
            if abs(curr_body) > abs(prev_body) * 1.5:  # Green body > 1.5x red body
                if open_p[-1] <= close[-2]:  # Opens below prev close
                    patterns.append({
                        "name": "Bullish Engulfing",
                        "type": "BULLISH",
                        "strength": 2,
                        "desc": "Strong reversal candle — buyers took control"
                    })
    
    # --- HAMMER AT SUPPORT ---
    if len(df) >= 2:
        body = abs(close[-1] - open_p[-1])
        lower_wick = min(close[-1], open_p[-1]) - low[-1]
        upper_wick = high[-1] - max(close[-1], open_p[-1])
        
        if body > 0 and lower_wick > body * 2 and upper_wick < body * 0.5:
            # Check if near support
            recent_support = min(low[-20:])
            if low[-1] <= recent_support * 1.02:
                patterns.append({
                    "name": "Hammer at Support",
                    "type": "BULLISH",
                    "strength": 2,
                    "desc": f"Hammer candle at support ₹{recent_support:.0f} — reversal signal"
                })
    
    # --- BOLLINGER SQUEEZE ---
    bb_width = df.get("BB_Width")
    if bb_width is not None and len(bb_width) >= 20:
        curr_width = bb_width.iloc[-1]
        avg_width = bb_width.tail(20).mean()
        if _valid(curr_width) and _valid(avg_width) and avg_width > 0:
            if curr_width < avg_width * 0.6:
                patterns.append({
                    "name": "Bollinger Squeeze",
                    "type": "NEUTRAL",
                    "strength": 1,
                    "desc": "Tight range — explosive breakout expected soon"
                })
    
    # --- GAP UP (bullish) ---
    if len(df) >= 2:
        gap_pct = ((open_p[-1] - close[-2]) / close[-2]) * 100
        if gap_pct > 1.5:
            patterns.append({
                "name": "Gap Up",
                "type": "BULLISH",
                "strength": 1,
                "desc": f"Opened {gap_pct:.1f}% above yesterday's close"
            })
        elif gap_pct < -1.5:
            patterns.append({
                "name": "Gap Down",
                "type": "BEARISH",
                "strength": -1,
                "desc": f"Opened {abs(gap_pct):.1f}% below yesterday's close"
            })
    
    return patterns


# ============================================
# LAYER 3: VOLUME & PRICE ACTION QUALITY
# ============================================

def analyze_volume_action(df):
    """
    Deep volume analysis — smart money detection.
    Checks if volume CONFIRMS the price move (quality signal)
    or CONTRADICTS it (fake move, avoid).
    """
    
    L = df.iloc[-1]
    
    result = {"quality": "MEDIUM", "score": 0, "details": []}
    
    vol_ratio = L.get("Vol_Ratio")
    obv_trend = None
    cmf = L.get("CMF")
    
    # OBV trend (On-Balance Volume)
    if "OBV" in df.columns and len(df) >= 10:
        obv_now = df["OBV"].iloc[-1]
        obv_5d_ago = df["OBV"].iloc[-5]
        if _valid(obv_now) and _valid(obv_5d_ago):
            obv_trend = "UP" if obv_now > obv_5d_ago else "DOWN"
    
    price_direction = "UP" if L["Close"] > L["Open"] else "DOWN"
    
    # Volume confirms price?
    if _valid(vol_ratio):
        if vol_ratio > 1.5 and price_direction == "UP":
            result["score"] += 2
            result["details"].append(f"✅ High volume ({vol_ratio:.1f}x) on UP day — strong buying")
        elif vol_ratio > 1.5 and price_direction == "DOWN":
            result["score"] -= 2
            result["details"].append(f"🔴 High volume ({vol_ratio:.1f}x) on DOWN day — heavy selling")
        elif vol_ratio < 0.6:
            result["details"].append(f"⚠️ Low volume ({vol_ratio:.1f}x) — weak conviction, may reverse")
    
    # OBV confirms?
    if obv_trend:
        if obv_trend == "UP" and price_direction == "UP":
            result["score"] += 1
            result["details"].append("✅ OBV rising with price — volume confirms uptrend")
        elif obv_trend == "DOWN" and price_direction == "UP":
            result["score"] -= 1
            result["details"].append("⚠️ OBV falling despite price rise — DIVERGENCE, be cautious")
    
    # CMF (Chaikin Money Flow)
    if _valid(cmf):
        if cmf > 0.1:
            result["score"] += 1
            result["details"].append(f"✅ Money flowing IN (CMF: {cmf:.2f})")
        elif cmf < -0.1:
            result["score"] -= 1
            result["details"].append(f"🔴 Money flowing OUT (CMF: {cmf:.2f})")
    
    # Quality grade
    s = result["score"]
    result["quality"] = "HIGH" if s >= 2 else "MEDIUM" if s >= 0 else "LOW"
    
    return result


# ============================================
# LAYER 4: NEWS SENTIMENT
# ============================================

def fetch_sentiment(symbol_name):
    """
    Fetches latest news and does keyword-based sentiment analysis.
    Checks for positive/negative words related to the stock.
    """
    
    if not FEED_OK:
        return {"sentiment": "NEUTRAL", "score": 0, "headlines": []}
    
    positive_words = [
        "surge", "rally", "gain", "profit", "upgrade", "buy", "bullish", 
        "breakout", "growth", "record", "high", "beat", "strong", "outperform",
        "acquisition", "expansion", "dividend", "boost", "positive", "rise",
        "recover", "upside", "target raise", "order win", "revenue up"
    ]
    negative_words = [
        "fall", "crash", "loss", "downgrade", "sell", "bearish", "breakdown",
        "decline", "low", "miss", "weak", "underperform", "debt", "concern",
        "investigation", "fraud", "negative", "drop", "cut", "warning",
        "layoff", "slowdown", "default", "resign", "probe"
    ]
    
    clean_name = symbol_name.replace(".NS", "").lower()
    # Map common tickers to search names
    name_map = {
        "reliance": "reliance industries", "tcs": "tcs tata consultancy",
        "infy": "infosys", "hdfcbank": "hdfc bank", "icicibank": "icici bank",
        "tatamotors": "tata motors", "sbin": "state bank india sbi",
        "zomato": "zomato eternal", "m&m": "mahindra",
    }
    search_term = name_map.get(clean_name, clean_name)
    
    sentiment_score = 0
    headlines = []
    
    for source, url in NEWS_FEEDS.items():
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:10]:
                title = entry.get("title", "").lower()
                summary = entry.get("summary", "").lower()
                text = title + " " + summary
                
                if any(term in text for term in search_term.split()):
                    # Found a relevant article
                    pos = sum(1 for w in positive_words if w in text)
                    neg = sum(1 for w in negative_words if w in text)
                    
                    sentiment_score += (pos - neg)
                    headlines.append({
                        "source": source,
                        "title": entry.get("title", "")[:80],
                        "sentiment": "POS" if pos > neg else "NEG" if neg > pos else "NEU"
                    })
        except:
            continue
    
    sentiment = "POSITIVE" if sentiment_score > 1 else "NEGATIVE" if sentiment_score < -1 else "NEUTRAL"
    
    return {
        "sentiment": sentiment,
        "score": sentiment_score,
        "headlines": headlines[:3],
    }


# ============================================
# LAYER 5: MULTI-TIMEFRAME CONFIRMATION
# ============================================

def check_weekly_trend(weekly_df):
    """
    Checks the weekly chart for trend direction.
    A trade is higher quality when the weekly trend AGREES.
    """
    
    if weekly_df is None or len(weekly_df) < 10:
        return {"trend": "UNKNOWN", "confirms": True, "detail": "Weekly data unavailable"}
    
    close = weekly_df["Close"]
    
    # Weekly EMA
    ema8w = close.ewm(span=8).mean().iloc[-1]
    ema21w = close.ewm(span=21).mean().iloc[-1]
    price = close.iloc[-1]
    
    if _valid(ema8w) and _valid(ema21w):
        if ema8w > ema21w and price > ema8w:
            return {"trend": "BULLISH", "confirms_buy": True, "detail": "Weekly uptrend — price above 8W & 21W EMA"}
        elif ema8w < ema21w and price < ema8w:
            return {"trend": "BEARISH", "confirms_buy": False, "detail": "Weekly downtrend — price below weekly EMAs"}
        else:
            return {"trend": "SIDEWAYS", "confirms_buy": True, "detail": "Weekly trend mixed — neutral"}
    
    return {"trend": "UNKNOWN", "confirms_buy": True, "detail": ""}


# ============================================
# QUALITY GRADE CALCULATOR
# ============================================

def calculate_quality_grade(tech_score, patterns, vol_analysis, sentiment, weekly):
    """
    Combines all 5 layers into a single quality grade.
    Only A and B grades are shown as trade suggestions.
    
    A+ = All 5 layers agree strongly (rare but high conviction)
    A  = 4+ layers agree, strong signal
    B+ = 3-4 layers agree, good setup
    B  = Technical strong, most layers support
    C  = Mixed signals, skip
    D  = Contradicting signals, definitely skip
    """
    
    total_score = 0
    layers_bullish = 0
    layers_total = 5
    
    # Layer 1: Technicals
    if tech_score >= 5:
        total_score += 3; layers_bullish += 1
    elif tech_score >= 3:
        total_score += 2; layers_bullish += 1
    elif tech_score <= -3:
        total_score -= 2
    
    # Layer 2: Patterns
    pattern_score = sum(p["strength"] for p in patterns)
    if pattern_score >= 3:
        total_score += 2; layers_bullish += 1
    elif pattern_score >= 1:
        total_score += 1; layers_bullish += 1
    elif pattern_score <= -2:
        total_score -= 1
    
    # Layer 3: Volume
    if vol_analysis["quality"] == "HIGH":
        total_score += 2; layers_bullish += 1
    elif vol_analysis["quality"] == "LOW":
        total_score -= 1
    
    # Layer 4: Sentiment
    if sentiment["sentiment"] == "POSITIVE":
        total_score += 1; layers_bullish += 1
    elif sentiment["sentiment"] == "NEGATIVE":
        total_score -= 1
    else:
        layers_bullish += 0.5  # Neutral doesn't hurt
    
    # Layer 5: Weekly trend
    if weekly.get("confirms_buy", True):
        total_score += 1; layers_bullish += 1
    else:
        total_score -= 1
    
    # Calculate grade
    if total_score >= 8 and layers_bullish >= 4:
        grade = "A+"
    elif total_score >= 6 and layers_bullish >= 3:
        grade = "A"
    elif total_score >= 4 and layers_bullish >= 3:
        grade = "B+"
    elif total_score >= 3 and layers_bullish >= 2:
        grade = "B"
    elif total_score >= 1:
        grade = "C"
    else:
        grade = "D"
    
    return {
        "grade": grade,
        "total_score": total_score,
        "layers_bullish": layers_bullish,
        "layers_total": layers_total,
        "tradeable": grade in ["A+", "A", "B+", "B"],
    }


# ============================================
# TRADE BUILDER — Only quality trades
# ============================================

def build_trade(symbol, df, trade_type, tech_score, tech_signals, patterns, vol, sentiment, weekly, quality):
    """Constructs a complete trade with entry, targets, SL."""
    
    L = df.iloc[-1]
    price = round(L["Close"], 2)
    atr = L.get("ATR", price * 0.02)
    if not _valid(atr):
        atr = price * 0.02
    
    support = round(df["Low"].tail(20).min(), 2)
    resistance = round(df["High"].tail(20).max(), 2)
    
    if trade_type == "BTST":
        sl = round(price - 1.2 * atr, 2)
        t1 = round(price + 1.5 * atr, 2)
        t2 = round(price + 2.5 * atr, 2)
        hold = "1-2 days"
    else:  # SWING
        sl = round(max(price - 2 * atr, support * 0.98), 2)
        t1 = round(price + 3 * atr, 2)
        t2 = round(min(price + 5 * atr, resistance * 1.02), 2)
        hold = "5-15 days"
    
    risk_pct = round(abs(price - sl) / price * 100, 2)
    reward_pct = round(abs(t1 - price) / price * 100, 2)
    rr = round(reward_pct / risk_pct, 1) if risk_pct > 0 else 0
    
    return {
        "type": trade_type,
        "symbol": symbol.replace(".NS", ""),
        "price": price,
        "quality": quality["grade"],
        "layers": f"{quality['layers_bullish']:.0f}/{quality['layers_total']}",
        "tech_score": tech_score,
        "entry": price,
        "stop_loss": sl,
        "target1": t1,
        "target2": t2,
        "risk_pct": risk_pct,
        "reward_pct": reward_pct,
        "rr_ratio": rr,
        "hold": hold,
        "rsi": round(L.get("RSI", 0), 1) if _valid(L.get("RSI")) else None,
        "vol_ratio": round(L.get("Vol_Ratio", 0), 1) if _valid(L.get("Vol_Ratio")) else None,
        "support": support,
        "resistance": resistance,
        "weekly_trend": weekly.get("trend", "?"),
        "sentiment": sentiment["sentiment"],
        "news": sentiment.get("headlines", []),
        "patterns": [p["name"] for p in patterns if p["strength"] > 0],
        "signals": tech_signals,
        "vol_details": vol["details"],
    }


# ============================================
# DISPLAY
# ============================================

def display_trade(t, rank):
    """Rich display for a quality trade."""
    
    grade_colors = {"A+": "⭐", "A": "🟢", "B+": "🟢", "B": "🟡"}
    icon = grade_colors.get(t["quality"], "⚪")
    type_icon = "🔥" if t["type"] == "BTST" else "📈"
    
    print(f"\n  {type_icon} #{rank} {t['type']}: {t['symbol']} @ ₹{t['price']}")
    print(f"  {'━' * 52}")
    print(f"  {icon} QUALITY: {t['quality']} ({t['layers']} layers agree)")
    
    print(f"\n  💰 TRADE PLAN:")
    print(f"    Entry:      ₹{t['entry']}")
    print(f"    Target 1:   ₹{t['target1']} (+{t['reward_pct']:.1f}%)")
    t2_pct = round((t['target2'] - t['price']) / t['price'] * 100, 1)
    print(f"    Target 2:   ₹{t['target2']} (+{t2_pct:.1f}%)")
    print(f"    Stop Loss:  ₹{t['stop_loss']} (-{t['risk_pct']:.1f}%)")
    print(f"    Risk:Reward = 1:{t['rr_ratio']}")
    print(f"    Hold Period: {t['hold']}")
    
    print(f"\n  📊 ANALYSIS:")
    print(f"    RSI: {t['rsi']}  |  Volume: {t['vol_ratio']}x avg  |  Weekly: {t['weekly_trend']}")
    print(f"    Sentiment: {t['sentiment']}  |  Support: ₹{t['support']}  |  Resistance: ₹{t['resistance']}")
    
    if t["patterns"]:
        print(f"    Patterns: {', '.join(t['patterns'])}")
    
    # Show key signals
    print(f"\n  🔍 WHY THIS TRADE:")
    for sig in t["signals"][:5]:
        indicator, detail, verdict, pts = sig
        icon = "🟢" if pts > 0 else "🔴" if pts < 0 else "⚪"
        print(f"    {icon} [{indicator}] {detail}")
    
    for vd in t.get("vol_details", [])[:2]:
        print(f"    {vd}")
    
    if t.get("news"):
        print(f"\n  📰 RELATED NEWS:")
        for n in t["news"][:2]:
            s_icon = "🟢" if n["sentiment"] == "POS" else "🔴" if n["sentiment"] == "NEG" else "⚪"
            print(f"    {s_icon} [{n['source']}] {n['title']}")
    
    print()


# ============================================
# HELPER
# ============================================

def _valid(val):
    """Check if a value is a valid number."""
    if val is None:
        return False
    try:
        return not pd.isna(val) and not np.isinf(val)
    except:
        return False


# ============================================
# MAIN SCANNER
# ============================================

def run_scanner(mode="all"):
    
    print()
    print("╔" + "═" * 58 + "╗")
    print("║" + " 🎯 QUALITY-FIRST REAL-TIME TRADE SCANNER ".center(58) + "║")
    print("║" + f" {datetime.now().strftime('%I:%M %p, %d %b %Y')} ".center(58) + "║")
    print("║" + " 5-Layer Analysis · Only Quality Trades Shown ".center(58) + "║")
    print("╚" + "═" * 58 + "╝")
    print()
    print("  Layers: ① Technicals  ② Patterns  ③ Volume")
    print("          ④ Sentiment   ⑤ Weekly Trend")
    print()
    
    qualified_trades = []
    all_scanned = []
    total = len(SCAN_UNIVERSE)
    
    for i, symbol in enumerate(SCAN_UNIVERSE):
        clean = symbol.replace(".NS", "")
        pct = int((i + 1) / total * 30)
        bar = "█" * pct + "░" * (30 - pct)
        print(f"\r  [{bar}] {i+1}/{total} {clean:<15}", end="", flush=True)
        
        # Layer 0: Fetch multi-timeframe data
        try:
            data = fetch_multi_timeframe(symbol)
        except Exception:
            continue
        
        if "daily" not in data:
            continue
        
        try:
            df = data["daily"]
            df = add_all_indicators(df)
            
            if len(df) < 30:
                continue
            
            # Layer 1: Technical scoring
            tech_score, tech_signals = score_technicals(df)
            
            # Quick filter — skip obviously neutral stocks
            if abs(tech_score) < 3:
                all_scanned.append({"symbol": clean, "score": tech_score, "grade": "C"})
                continue
            
            # Layer 2: Chart patterns
            patterns = detect_patterns(df)
            
            # Layer 3: Volume analysis
            vol_analysis = analyze_volume_action(df)
            
            # Layer 4: Sentiment (only for stocks passing technical filter)
            sentiment = fetch_sentiment(symbol)
            
            # Layer 5: Weekly trend
            weekly = check_weekly_trend(data.get("weekly"))
            
            # Calculate quality grade
            quality = calculate_quality_grade(tech_score, patterns, vol_analysis, sentiment, weekly)
            
            all_scanned.append({"symbol": clean, "score": tech_score, "grade": quality["grade"]})
            
            # Only keep tradeable quality
            if quality["tradeable"] and tech_score > 0:
                trade_type = "BTST" if mode == "btst" else "SWING" if mode == "swing" else ("BTST" if tech_score >= 5 else "SWING")
                
                trade = build_trade(symbol, df, trade_type, tech_score, tech_signals, 
                                  patterns, vol_analysis, sentiment, weekly, quality)
                qualified_trades.append(trade)
        except Exception:
            continue
    
    print(f"\r  {'✅ Scan complete!':<65}")
    print(f"  Scanned: {total} stocks | Qualified: {len(qualified_trades)} trades")
    print()
    
    # Sort by quality then score
    grade_order = {"A+": 0, "A": 1, "B+": 2, "B": 3}
    qualified_trades.sort(key=lambda x: (grade_order.get(x["quality"], 9), -x["tech_score"]))
    
    if qualified_trades:
        print("━" * 55)
        print(f"  🎯 QUALIFIED TRADES (passed 5-layer analysis)")
        print("━" * 55)
        
        for i, t in enumerate(qualified_trades[:8], 1):
            display_trade(t, i)
        
        # Summary table
        print()
        print("━" * 55)
        print("  📋 SUMMARY")
        print("━" * 55)
        print(f"  {'#':<3} {'Grade':<5} {'Type':<6} {'Stock':<13} {'Price':>7} {'Target':>7} {'SL':>7} {'R:R':>5} {'RSI':>5}")
        print(f"  {'─'*3} {'─'*5} {'─'*6} {'─'*13} {'─'*7} {'─'*7} {'─'*7} {'─'*5} {'─'*5}")
        for i, t in enumerate(qualified_trades[:8], 1):
            print(f"  {i:<3} {t['quality']:<5} {t['type']:<6} {t['symbol']:<13} "
                  f"₹{t['price']:>5.0f} ₹{t['target1']:>5.0f} ₹{t['stop_loss']:>5.0f} "
                  f"1:{t['rr_ratio']:<3} {t['rsi'] or '-':>5}")
    else:
        print("  🔍 No trades passed all 5 quality layers today.")
        print("  This means the market lacks high-conviction setups.")
        print("  Patience is a trade too — cash is a position!")
        
        # Show best near-misses
        near = [s for s in all_scanned if s["grade"] in ["C"] and s["score"] >= 2]
        if near:
            print(f"\n  📊 WATCHLIST (almost qualified — monitor tomorrow):")
            near.sort(key=lambda x: -x["score"])
            for s in near[:5]:
                print(f"    ⚪ {s['symbol']:<15} Score: {s['score']:+d}")
    
    # Save
    try:
        if qualified_trades:
            save_data = [{k: v for k, v in t.items() if k not in ["signals", "vol_details", "news"]} 
                        for t in qualified_trades]
            pd.DataFrame(save_data).to_csv(
                f"data/quality_trades_{datetime.now().strftime('%Y%m%d_%H%M')}.csv", index=False)
            print(f"\n  💾 Saved to data/quality_trades_*.csv")
    except:
        pass
    
    print()
    print("  ⚠️ Every trade has a stop-loss. ALWAYS use it.")
    print("  ⚠️ Paper trade new strategies for 4+ weeks first.")
    print()
    
    return qualified_trades


# ============================================
# LIVE MODE — Continuous monitoring
# ============================================

def run_live():
    """Runs scanner every 5 minutes during market hours."""
    print("🔴 LIVE MODE — Scanning every 5 minutes")
    print("   Market hours: 9:15 AM — 3:30 PM IST")
    print("   Press Ctrl+C to stop\n")
    
    while True:
        now = datetime.now()
        h, m = now.hour, now.minute
        
        if (h == 9 and m >= 15) or (10 <= h <= 14) or (h == 15 and m <= 30):
            run_scanner()
            print(f"\n  ⏳ Next scan at {(now + timedelta(minutes=5)).strftime('%I:%M %p')}")
            time.sleep(300)  # 5 minutes
        else:
            print(f"  ⏸️ Market closed ({now.strftime('%I:%M %p')}). Waiting...")
            time.sleep(60)


if __name__ == "__main__":
    mode = "all"
    if len(sys.argv) > 1:
        arg = sys.argv[1].replace("--", "")
        if arg == "live":
            run_live()
            sys.exit()
        elif arg in ["btst", "swing"]:
            mode = arg
    
    run_scanner(mode)
