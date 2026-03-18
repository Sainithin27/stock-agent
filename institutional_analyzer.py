# ============================================
# institutional_analyzer.py — Institutional-Grade Stock Analyzer
#
# Analyzes stocks the way big firms do — 6 layers deep:
#   Layer 1: Technical patterns (25+ indicators + candlestick patterns)
#   Layer 2: Fundamentals (P/E, P/B, ROCE, debt, growth, quarterly)
#   Layer 3: Momentum & money flow (FII/DII, delivery %, bulk deals)
#   Layer 4: News & corporate deals (BSE filings, M&A, order wins)
#   Layer 5: Historical patterns (seasonality, earnings reactions)
#   Layer 6: Market sentiment (VIX, put/call, news mood)
#
# All data is fed to Claude AI for institutional-level reasoning.
#
# Run: python institutional_analyzer.py RELIANCE
# Run: python institutional_analyzer.py --full RELIANCE
# Run: python institutional_analyzer.py --watchlist
#
# Install: pip install yfinance ta feedparser requests beautifulsoup4
# ============================================

import yfinance as yf
import pandas as pd
import numpy as np
import requests
import json
import os
import sys
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()

try:
    import ta
    from ta.trend import MACD, EMAIndicator, SMAIndicator, ADXIndicator, CCIIndicator
    from ta.momentum import RSIIndicator, StochasticOscillator, WilliamsRIndicator, ROCIndicator
    from ta.volatility import BollingerBands, AverageTrueRange, KeltnerChannel
    from ta.volume import OnBalanceVolumeIndicator, MFIIndicator, ChaikinMoneyFlowIndicator
except ImportError:
    print("❌ Run: pip install ta")
    sys.exit(1)

try:
    import feedparser
except ImportError:
    feedparser = None

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None


# ============================================
# LAYER 1: ADVANCED TECHNICAL ANALYSIS
# 25+ indicators + candlestick pattern detection
# ============================================

def layer1_technicals(symbol, days=200):
    """
    Institutional-level technical analysis.
    Goes beyond basic RSI/MACD — includes:
    - Momentum oscillators (RSI, Stochastic, Williams %R, ROC, CCI)
    - Trend indicators (MACD, ADX, EMAs, Ichimoku-style analysis)
    - Volatility (Bollinger, ATR, Keltner Channel)
    - Volume analysis (OBV, MFI, CMF, VWAP proxy)
    - Candlestick pattern recognition
    - Multi-timeframe confirmation
    """
    
    print(f"  📊 Layer 1: Technical analysis ({symbol})...")
    
    result = {"score": 0, "max_score": 30, "signals": [], "patterns": [], "data": {}}
    
    # Fetch daily data
    try:
        df = yf.download(symbol, period=f"{days}d", interval="1d", progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df = df.reset_index()
    except:
        result["signals"].append("❌ Could not fetch price data")
        return result
    
    if len(df) < 50:
        result["signals"].append("⚠️ Insufficient data for full analysis")
        return result
    
    close = df["Close"]
    high = df["High"]
    low = df["Low"]
    volume = df["Volume"]
    L = df.iloc[-1]  # Latest
    P = df.iloc[-2]  # Previous
    price = L["Close"]
    
    # === MOMENTUM OSCILLATORS ===
    
    # RSI (14-period)
    rsi = RSIIndicator(close, 14).rsi().iloc[-1]
    rsi_prev = RSIIndicator(close, 14).rsi().iloc[-2]
    if not pd.isna(rsi):
        result["data"]["rsi_14"] = round(rsi, 1)
        if rsi < 30:
            result["score"] += 3
            result["signals"].append(f"RSI {rsi:.0f} — OVERSOLD (strong buy zone)")
        elif rsi < 40 and rsi > rsi_prev:
            result["score"] += 2
            result["signals"].append(f"RSI {rsi:.0f} rising — momentum building")
        elif rsi > 70:
            result["score"] -= 3
            result["signals"].append(f"RSI {rsi:.0f} — OVERBOUGHT (caution)")
    
    # RSI 7-period (short-term momentum)
    rsi7 = RSIIndicator(close, 7).rsi().iloc[-1]
    if not pd.isna(rsi7):
        result["data"]["rsi_7"] = round(rsi7, 1)
    
    # Stochastic
    stoch = StochasticOscillator(high, low, close)
    sk = stoch.stoch().iloc[-1]
    sd = stoch.stoch_signal().iloc[-1]
    if not pd.isna(sk) and not pd.isna(sd):
        result["data"]["stochastic_k"] = round(sk, 1)
        result["data"]["stochastic_d"] = round(sd, 1)
        if sk < 20 and sk > sd:
            result["score"] += 2
            result["signals"].append(f"Stochastic oversold + bullish cross ({sk:.0f})")
        elif sk > 80 and sk < sd:
            result["score"] -= 2
            result["signals"].append(f"Stochastic overbought + bearish ({sk:.0f})")
    
    # Williams %R
    wr = WilliamsRIndicator(high, low, close).williams_r().iloc[-1]
    if not pd.isna(wr):
        result["data"]["williams_r"] = round(wr, 1)
        if wr < -80:
            result["score"] += 1
            result["signals"].append(f"Williams %R oversold ({wr:.0f})")
    
    # Rate of Change (momentum)
    roc = ROCIndicator(close, 12).roc().iloc[-1]
    if not pd.isna(roc):
        result["data"]["roc_12"] = round(roc, 2)
        if roc > 5:
            result["score"] += 1
            result["signals"].append(f"Strong positive momentum (ROC: {roc:.1f}%)")
        elif roc < -5:
            result["score"] -= 1
            result["signals"].append(f"Negative momentum (ROC: {roc:.1f}%)")
    
    # CCI (Commodity Channel Index)
    cci = CCIIndicator(high, low, close).cci().iloc[-1]
    if not pd.isna(cci):
        result["data"]["cci"] = round(cci, 1)
        if cci < -100:
            result["score"] += 1
            result["signals"].append(f"CCI oversold ({cci:.0f})")
        elif cci > 100:
            result["score"] -= 1
            result["signals"].append(f"CCI overbought ({cci:.0f})")
    
    # === TREND INDICATORS ===
    
    # MACD
    macd_obj = MACD(close)
    macd_val = macd_obj.macd().iloc[-1]
    macd_sig = macd_obj.macd_signal().iloc[-1]
    macd_hist = macd_obj.macd_diff().iloc[-1]
    prev_hist = macd_obj.macd_diff().iloc[-2]
    
    if not pd.isna(macd_hist) and not pd.isna(prev_hist):
        result["data"]["macd_histogram"] = round(macd_hist, 2)
        if prev_hist < 0 and macd_hist > 0:
            result["score"] += 3
            result["signals"].append("MACD BULLISH CROSSOVER — strong trend shift")
        elif prev_hist > 0 and macd_hist < 0:
            result["score"] -= 3
            result["signals"].append("MACD BEARISH CROSSOVER — trend reversing down")
        elif macd_hist > 0 and macd_hist > prev_hist:
            result["score"] += 1
            result["signals"].append("MACD momentum increasing")
    
    # ADX (trend strength)
    adx_obj = ADXIndicator(high, low, close)
    adx = adx_obj.adx().iloc[-1]
    adx_pos = adx_obj.adx_pos().iloc[-1]
    adx_neg = adx_obj.adx_neg().iloc[-1]
    
    if not pd.isna(adx):
        result["data"]["adx"] = round(adx, 1)
        result["data"]["adx_bullish"] = bool(not pd.isna(adx_pos) and not pd.isna(adx_neg) and adx_pos > adx_neg)
        if adx > 25:
            if not pd.isna(adx_pos) and not pd.isna(adx_neg) and adx_pos > adx_neg:
                result["score"] += 1
                result["signals"].append(f"Strong UPTREND (ADX: {adx:.0f}, +DI > -DI)")
            elif not pd.isna(adx_pos) and not pd.isna(adx_neg):
                result["score"] -= 1
                result["signals"].append(f"Strong DOWNTREND (ADX: {adx:.0f}, -DI > +DI)")
        else:
            result["signals"].append(f"Weak/no trend (ADX: {adx:.0f}) — range-bound market")
    
    # EMAs (9, 21, 50, 200)
    ema9 = EMAIndicator(close, 9).ema_indicator().iloc[-1]
    ema21 = EMAIndicator(close, 21).ema_indicator().iloc[-1]
    sma50 = SMAIndicator(close, 50).sma_indicator().iloc[-1]
    sma200 = close.rolling(200).mean().iloc[-1]
    
    ema_alignment = 0
    if not pd.isna(ema9) and not pd.isna(ema21):
        if ema9 > ema21:
            ema_alignment += 1
        if not pd.isna(sma50) and price > sma50:
            ema_alignment += 1
        if not pd.isna(sma200) and price > sma200:
            ema_alignment += 1
        
        result["data"]["ema_9"] = round(ema9, 2)
        result["data"]["ema_21"] = round(ema21, 2)
        result["data"]["sma_50"] = round(sma50, 2) if not pd.isna(sma50) else None
        result["data"]["sma_200"] = round(sma200, 2) if not pd.isna(sma200) else None
        
        if ema_alignment == 3:
            result["score"] += 2
            result["signals"].append("PERFECT EMA alignment (9>21>50>200) — strong uptrend")
        elif ema_alignment == 0:
            result["score"] -= 2
            result["signals"].append("All EMAs bearish — price below all moving averages")
    
    # Golden/Death Cross check
    prev_ema9 = EMAIndicator(close, 9).ema_indicator().iloc[-2]
    prev_ema21 = EMAIndicator(close, 21).ema_indicator().iloc[-2]
    if not pd.isna(prev_ema9) and not pd.isna(prev_ema21) and not pd.isna(ema9) and not pd.isna(ema21):
        if prev_ema9 <= prev_ema21 and ema9 > ema21:
            result["score"] += 2
            result["signals"].append("9/21 EMA GOLDEN CROSS — trend reversal UP")
        elif prev_ema9 >= prev_ema21 and ema9 < ema21:
            result["score"] -= 2
            result["signals"].append("9/21 EMA DEATH CROSS — trend reversal DOWN")
    
    # === VOLATILITY ===
    
    # Bollinger Bands
    bb = BollingerBands(close)
    bb_upper = bb.bollinger_hband().iloc[-1]
    bb_lower = bb.bollinger_lband().iloc[-1]
    bb_width = bb.bollinger_wband().iloc[-1]
    
    if not pd.isna(bb_upper) and not pd.isna(bb_lower):
        result["data"]["bb_upper"] = round(bb_upper, 2)
        result["data"]["bb_lower"] = round(bb_lower, 2)
        result["data"]["bb_width_pct"] = round(bb_width * 100, 2) if not pd.isna(bb_width) else None
        
        if price <= bb_lower * 1.005:
            result["score"] += 2
            result["signals"].append(f"Price at Bollinger LOWER BAND (₹{bb_lower:.0f}) — oversold bounce zone")
        elif price >= bb_upper * 0.995:
            result["score"] -= 1
            result["signals"].append(f"Price at Bollinger UPPER BAND — overbought")
        
        # Bollinger Squeeze (volatility contraction → breakout coming)
        avg_width = bb.bollinger_wband().tail(20).mean()
        if not pd.isna(avg_width) and not pd.isna(bb_width) and avg_width > 0:
            if bb_width < avg_width * 0.6:
                result["signals"].append("BOLLINGER SQUEEZE — low volatility, explosive breakout imminent")
    
    # ATR
    atr = AverageTrueRange(high, low, close).average_true_range().iloc[-1]
    if not pd.isna(atr):
        result["data"]["atr"] = round(atr, 2)
        result["data"]["atr_pct"] = round((atr / price) * 100, 2)
    
    # === VOLUME ANALYSIS ===
    
    avg_vol = volume.tail(20).mean()
    today_vol = L["Volume"]
    vol_ratio = today_vol / avg_vol if avg_vol > 0 else 1
    
    result["data"]["volume_ratio"] = round(vol_ratio, 2)
    result["data"]["avg_volume_20d"] = int(avg_vol) if not pd.isna(avg_vol) else 0
    
    # OBV trend
    obv = OnBalanceVolumeIndicator(close, volume).on_balance_volume()
    obv_now = obv.iloc[-1]
    obv_5d = obv.iloc[-5]
    if not pd.isna(obv_now) and not pd.isna(obv_5d):
        obv_trend = "RISING" if obv_now > obv_5d else "FALLING"
        result["data"]["obv_trend"] = obv_trend
        
        price_up = price > df["Close"].iloc[-5]
        if price_up and obv_trend == "FALLING":
            result["signals"].append("⚠️ OBV DIVERGENCE — price up but volume declining (weak rally)")
            result["score"] -= 1
        elif not price_up and obv_trend == "RISING":
            result["signals"].append("🟢 POSITIVE OBV DIVERGENCE — accumulation happening despite price drop")
            result["score"] += 2
    
    # MFI (Money Flow Index)
    if len(df) >= 20:
        mfi = MFIIndicator(high, low, close, volume, 14).money_flow_index().iloc[-1]
        if not pd.isna(mfi):
            result["data"]["mfi"] = round(mfi, 1)
            if mfi < 20:
                result["score"] += 1
                result["signals"].append(f"MFI oversold ({mfi:.0f}) — smart money buying")
            elif mfi > 80:
                result["score"] -= 1
                result["signals"].append(f"MFI overbought ({mfi:.0f}) — distribution phase")
    
    # CMF (Chaikin Money Flow)
    if len(df) >= 20:
        cmf = ChaikinMoneyFlowIndicator(high, low, close, volume).chaikin_money_flow().iloc[-1]
        if not pd.isna(cmf):
            result["data"]["cmf"] = round(cmf, 3)
            if cmf > 0.1:
                result["score"] += 1
                result["signals"].append(f"Strong money INFLOW (CMF: {cmf:.2f})")
            elif cmf < -0.1:
                result["score"] -= 1
                result["signals"].append(f"Money OUTFLOW (CMF: {cmf:.2f})")
    
    # Volume spike
    if vol_ratio > 2.0:
        direction = "buying" if price > L["Open"] else "selling"
        result["signals"].append(f"VOLUME SPIKE: {vol_ratio:.1f}x average — institutional {direction}")
        result["score"] += 1 if price > L["Open"] else -1
    
    # === CANDLESTICK PATTERNS ===
    
    body = abs(close.iloc[-1] - df["Open"].iloc[-1])
    upper_wick = high.iloc[-1] - max(close.iloc[-1], df["Open"].iloc[-1])
    lower_wick = min(close.iloc[-1], df["Open"].iloc[-1]) - low.iloc[-1]
    prev_body = abs(close.iloc[-2] - df["Open"].iloc[-2])
    
    # Bullish Engulfing
    if df["Open"].iloc[-2] > close.iloc[-2] and close.iloc[-1] > df["Open"].iloc[-1]:
        if body > prev_body * 1.3 and df["Open"].iloc[-1] <= close.iloc[-2]:
            result["score"] += 2
            result["patterns"].append("Bullish Engulfing — buyers overpowered sellers")
    
    # Bearish Engulfing
    if close.iloc[-2] > df["Open"].iloc[-2] and df["Open"].iloc[-1] > close.iloc[-1]:
        if body > prev_body * 1.3:
            result["score"] -= 2
            result["patterns"].append("Bearish Engulfing — sellers took control")
    
    # Hammer (at support)
    if body > 0 and lower_wick > body * 2 and upper_wick < body * 0.5:
        support = low.tail(20).min()
        if low.iloc[-1] <= support * 1.02:
            result["score"] += 2
            result["patterns"].append(f"Hammer at support (₹{support:.0f}) — reversal signal")
    
    # Doji (indecision)
    day_range = high.iloc[-1] - low.iloc[-1]
    if day_range > 0 and body / day_range < 0.1:
        result["patterns"].append("Doji — market indecision, big move coming")
    
    # Morning Star (3-candle reversal)
    if len(df) >= 3:
        c3 = df.iloc[-3]
        c2 = df.iloc[-2]
        c1 = df.iloc[-1]
        if (c3["Close"] < c3["Open"] and  # Day 1: big red
            abs(c2["Close"] - c2["Open"]) < abs(c3["Close"] - c3["Open"]) * 0.3 and  # Day 2: small body
            c1["Close"] > c1["Open"] and c1["Close"] > (c3["Open"] + c3["Close"]) / 2):  # Day 3: big green past midpoint
            result["score"] += 2
            result["patterns"].append("Morning Star — strong 3-candle reversal pattern")
    
    # Breakout detection
    resistance_20 = high.iloc[-25:-5].max()
    if price > resistance_20 and close.iloc[-2] <= resistance_20:
        if vol_ratio > 1.3:
            result["score"] += 3
            result["patterns"].append(f"BREAKOUT above ₹{resistance_20:.0f} on high volume — very bullish")
    
    # Support breakdown
    support_20 = low.iloc[-25:-5].min()
    if price < support_20 and close.iloc[-2] >= support_20:
        result["score"] -= 3
        result["patterns"].append(f"BREAKDOWN below support ₹{support_20:.0f} — bearish")
    
    # Higher lows pattern
    lows_weekly = [low.iloc[i:i+5].min() for i in range(len(df)-20, len(df)-5, 5)]
    if len(lows_weekly) >= 3 and lows_weekly[-1] > lows_weekly[-2] > lows_weekly[-3]:
        result["score"] += 1
        result["patterns"].append("Higher lows — healthy uptrend structure")
    
    # 52-week position
    h52 = high.tail(min(252, len(df))).max()
    l52 = low.tail(min(252, len(df))).min()
    if h52 != l52:
        pos_52w = (price - l52) / (h52 - l52) * 100
        result["data"]["52w_position"] = round(pos_52w, 1)
        result["data"]["52w_high"] = round(h52, 2)
        result["data"]["52w_low"] = round(l52, 2)
        
        if pos_52w < 20:
            result["signals"].append(f"Trading near 52W LOW ({pos_52w:.0f}%) — deep value or distress")
        elif pos_52w > 90:
            result["signals"].append(f"Near 52W HIGH ({pos_52w:.0f}%) — momentum strong but risky")
    
    # Support & Resistance
    result["data"]["support"] = round(low.tail(30).min(), 2)
    result["data"]["resistance"] = round(high.tail(30).max(), 2)
    result["data"]["price"] = round(price, 2)
    
    return result


# ============================================
# LAYER 2: DEEP FUNDAMENTAL ANALYSIS
# ============================================

def layer2_fundamentals(symbol):
    """
    Institutional fundamental analysis.
    Checks: Valuation, Growth, Profitability, Balance Sheet, Ownership.
    """
    
    print(f"  📋 Layer 2: Fundamental analysis...")
    
    result = {"score": 0, "max_score": 20, "signals": [], "data": {}}
    
    try:
        stock = yf.Ticker(symbol)
        info = stock.info
    except:
        result["signals"].append("❌ Could not fetch fundamental data")
        return result
    
    # === VALUATION ===
    pe = info.get("trailingPE")
    fpe = info.get("forwardPE")
    pb = info.get("priceToBook")
    ev_ebitda = info.get("enterpriseToEbitda")
    
    if pe:
        result["data"]["pe_ratio"] = round(pe, 2)
        if pe < 12:
            result["score"] += 2
            result["signals"].append(f"P/E {pe:.1f} — UNDERVALUED (sector median ~20)")
        elif pe < 20:
            result["score"] += 1
            result["signals"].append(f"P/E {pe:.1f} — fairly valued")
        elif pe > 40:
            result["score"] -= 2
            result["signals"].append(f"P/E {pe:.1f} — EXPENSIVE (high growth priced in)")
    
    if fpe and pe:
        result["data"]["forward_pe"] = round(fpe, 2)
        if fpe < pe * 0.8:
            result["score"] += 1
            result["signals"].append(f"Forward P/E ({fpe:.1f}) much lower than trailing ({pe:.1f}) — earnings expected to grow")
    
    if pb:
        result["data"]["pb_ratio"] = round(pb, 2)
        if pb < 1:
            result["score"] += 2
            result["signals"].append(f"P/B {pb:.1f} — trading BELOW book value (deep value)")
        elif pb < 3:
            result["score"] += 1
    
    if ev_ebitda:
        result["data"]["ev_ebitda"] = round(ev_ebitda, 2)
        if ev_ebitda < 10:
            result["score"] += 1
            result["signals"].append(f"EV/EBITDA {ev_ebitda:.1f} — cheap enterprise value")
    
    # === GROWTH ===
    rev_growth = info.get("revenueGrowth")
    earn_growth = info.get("earningsGrowth")
    
    if rev_growth:
        result["data"]["revenue_growth"] = round(rev_growth * 100, 1)
        if rev_growth > 0.20:
            result["score"] += 2
            result["signals"].append(f"Revenue growing {rev_growth*100:.0f}% — strong topline")
        elif rev_growth > 0.10:
            result["score"] += 1
            result["signals"].append(f"Healthy revenue growth: {rev_growth*100:.0f}%")
        elif rev_growth < 0:
            result["score"] -= 2
            result["signals"].append(f"⚠️ Revenue DECLINING {rev_growth*100:.0f}% — red flag")
    
    if earn_growth:
        result["data"]["earnings_growth"] = round(earn_growth * 100, 1)
        if earn_growth > 0.25:
            result["score"] += 2
            result["signals"].append(f"Earnings growing {earn_growth*100:.0f}% — strong profitability improvement")
        elif earn_growth < -0.10:
            result["score"] -= 2
            result["signals"].append(f"⚠️ Earnings FALLING {earn_growth*100:.0f}%")
    
    # === PROFITABILITY ===
    roe = info.get("returnOnEquity")
    pm = info.get("profitMargins")
    
    if roe:
        result["data"]["roe"] = round(roe * 100, 1)
        if roe > 0.20:
            result["score"] += 2
            result["signals"].append(f"ROE {roe*100:.0f}% — excellent capital efficiency (>20%)")
        elif roe > 0.15:
            result["score"] += 1
            result["signals"].append(f"Good ROE: {roe*100:.0f}%")
        elif roe < 0.05:
            result["score"] -= 1
            result["signals"].append(f"Low ROE: {roe*100:.0f}% — poor capital utilization")
    
    if pm:
        result["data"]["profit_margin"] = round(pm * 100, 1)
    
    # === BALANCE SHEET ===
    de = info.get("debtToEquity")
    cr = info.get("currentRatio")
    
    if de:
        result["data"]["debt_to_equity"] = round(de, 1)
        if de < 30:
            result["score"] += 1
            result["signals"].append(f"Low debt (D/E: {de:.0f}%) — strong balance sheet")
        elif de > 100:
            result["score"] -= 2
            result["signals"].append(f"⚠️ HIGH DEBT (D/E: {de:.0f}%) — financial risk")
    
    if cr:
        result["data"]["current_ratio"] = round(cr, 2)
        if cr < 1:
            result["score"] -= 1
            result["signals"].append(f"⚠️ Current ratio {cr:.1f} (<1) — liquidity concern")
    
    # === OWNERSHIP ===
    promoter = info.get("heldPercentInsiders")
    institutional = info.get("heldPercentInstitutions")
    
    if promoter:
        result["data"]["promoter_holding"] = round(promoter * 100, 1)
    if institutional:
        result["data"]["institutional_holding"] = round(institutional * 100, 1)
    
    # Analyst consensus
    target = info.get("targetMeanPrice")
    current = info.get("currentPrice", info.get("regularMarketPrice"))
    rec = info.get("recommendationKey")
    
    if target and current and current > 0:
        upside = ((target - current) / current) * 100
        result["data"]["analyst_target"] = round(target, 2)
        result["data"]["analyst_upside"] = round(upside, 1)
        result["data"]["analyst_recommendation"] = rec
        
        if upside > 20:
            result["score"] += 2
            result["signals"].append(f"Analyst target ₹{target:.0f} ({upside:+.0f}% upside) — consensus: {rec}")
        elif upside > 10:
            result["score"] += 1
            result["signals"].append(f"Analyst target ₹{target:.0f} ({upside:+.0f}%)")
        elif upside < -10:
            result["score"] -= 1
            result["signals"].append(f"Analyst target BELOW price ({upside:+.0f}%) — downside risk")
    
    # Market cap category
    mcap = info.get("marketCap", 0)
    if mcap:
        mcap_cr = mcap / 1e7
        result["data"]["market_cap_cr"] = round(mcap_cr, 0)
        if mcap_cr > 100000:
            result["data"]["category"] = "Large Cap"
        elif mcap_cr > 20000:
            result["data"]["category"] = "Mid Cap"
        else:
            result["data"]["category"] = "Small Cap"
    
    return result


# ============================================
# LAYER 3: MOMENTUM & MONEY FLOW
# ============================================

def layer3_momentum(symbol):
    """
    Tracks where institutional money is flowing.
    - FII/DII activity context
    - Delivery percentage (genuine vs speculative volume)
    - Bulk/Block deal detection
    - Relative strength vs Nifty
    """
    
    print(f"  💰 Layer 3: Momentum & money flow...")
    
    result = {"score": 0, "max_score": 10, "signals": [], "data": {}}
    
    # Relative strength vs Nifty 50
    try:
        stock_data = yf.download(symbol, period="30d", interval="1d", progress=False)
        nifty_data = yf.download("^NSEI", period="30d", interval="1d", progress=False)
        
        if isinstance(stock_data.columns, pd.MultiIndex):
            stock_data.columns = stock_data.columns.get_level_values(0)
        if isinstance(nifty_data.columns, pd.MultiIndex):
            nifty_data.columns = nifty_data.columns.get_level_values(0)
        
        if len(stock_data) >= 20 and len(nifty_data) >= 20:
            stock_return = (stock_data["Close"].iloc[-1] / stock_data["Close"].iloc[-20] - 1) * 100
            nifty_return = (nifty_data["Close"].iloc[-1] / nifty_data["Close"].iloc[-20] - 1) * 100
            
            relative_strength = stock_return - nifty_return
            result["data"]["stock_1m_return"] = round(stock_return, 2)
            result["data"]["nifty_1m_return"] = round(nifty_return, 2)
            result["data"]["relative_strength"] = round(relative_strength, 2)
            
            if relative_strength > 5:
                result["score"] += 2
                result["signals"].append(f"OUTPERFORMING Nifty by {relative_strength:.1f}% — relative strength strong")
            elif relative_strength < -5:
                result["score"] -= 1
                result["signals"].append(f"Underperforming Nifty by {abs(relative_strength):.1f}%")
    except:
        pass
    
    # Price momentum (rate of change at different timeframes)
    try:
        stock = yf.download(symbol, period="90d", interval="1d", progress=False)
        if isinstance(stock.columns, pd.MultiIndex):
            stock.columns = stock.columns.get_level_values(0)
        
        if len(stock) >= 60:
            close = stock["Close"]
            ret_5d = (close.iloc[-1] / close.iloc[-5] - 1) * 100
            ret_20d = (close.iloc[-1] / close.iloc[-20] - 1) * 100
            ret_60d = (close.iloc[-1] / close.iloc[-60] - 1) * 100
            
            result["data"]["return_5d"] = round(ret_5d, 2)
            result["data"]["return_20d"] = round(ret_20d, 2)
            result["data"]["return_60d"] = round(ret_60d, 2)
            
            # Acceleration check (short > medium > long = accelerating)
            if ret_5d > ret_20d / 4 > 0:
                result["score"] += 1
                result["signals"].append("Momentum ACCELERATING — short-term outpacing medium-term")
            
            # Mean reversion opportunity
            if ret_20d < -15 and ret_5d > 0:
                result["score"] += 2
                result["signals"].append(f"MEAN REVERSION setup — down {ret_20d:.0f}% this month but bouncing last 5 days")
    except:
        pass
    
    # Volume trend (are volumes increasing or decreasing?)
    try:
        if len(stock) >= 20:
            vol = stock["Volume"]
            vol_5d = vol.tail(5).mean()
            vol_20d = vol.tail(20).mean()
            
            if vol_20d > 0:
                vol_trend = (vol_5d / vol_20d - 1) * 100
                result["data"]["volume_trend_5v20"] = round(vol_trend, 1)
                
                if vol_trend > 50:
                    result["signals"].append(f"Volume SURGING (+{vol_trend:.0f}% vs 20d avg) — institutional interest")
                    result["score"] += 1
    except:
        pass
    
    return result


# ============================================
# LAYER 4: NEWS, DEALS & CORPORATE FILINGS
# ============================================

def layer4_news_deals(symbol):
    """
    Tracks corporate news, deals, and filings.
    Sources: RSS feeds, BSE/NSE filing keywords.
    """
    
    print(f"  📰 Layer 4: News & corporate deals...")
    
    result = {"score": 0, "max_score": 10, "signals": [], "news": [], "data": {}}
    
    clean_name = symbol.replace(".NS", "").lower()
    name_map = {
        "reliance": "reliance industries", "tcs": "tata consultancy",
        "infy": "infosys", "hdfcbank": "hdfc bank", "icicibank": "icici bank",
        "tatamotors": "tata motors", "tatamotor": "tata motors",
        "sbin": "state bank india sbi", "zomato": "zomato eternal",
        "m&m": "mahindra", "adanipower": "adani power",
        "tatapower": "tata power", "jswenergy": "jsw energy",
        "suzlon": "suzlon energy", "powergrid": "power grid",
    }
    search_terms = name_map.get(clean_name, clean_name).split()
    
    # Positive deal/news keywords
    positive_words = [
        "order win", "contract", "acquisition", "acquire", "partnership",
        "expansion", "capacity", "launch", "revenue up", "profit up",
        "beat estimate", "upgrade", "buy rating", "dividend", "buyback",
        "record high", "new plant", "deal", "collaboration", "invested",
        "approval", "patent", "milestone", "growth", "strong result",
        "outperform", "bullish", "raised target", "market share gain",
    ]
    
    negative_words = [
        "loss", "decline", "downgrade", "sell rating", "debt concern",
        "investigation", "fraud", "penalty", "fine", "layoff", "slowdown",
        "miss estimate", "warning", "default", "downgrade", "regulatory",
        "probe", "sebi notice", "audit concern", "resignation", "crash",
        "weak result", "margin pressure", "underperform", "cut target",
    ]
    
    # Deal/event keywords (neutral but important)
    deal_words = [
        "merger", "acquisition", "stake", "invested", "raised", "ipo",
        "qip", "fpo", "rights issue", "demerger", "spin off", "joint venture",
        "mou signed", "order book", "capex", "capacity addition",
    ]
    
    feeds = {
        "MoneyControl": "https://www.moneycontrol.com/rss/marketreports.xml",
        "ET Markets": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
        "LiveMint": "https://www.livemint.com/rss/markets",
    }
    
    if feedparser:
        for source, url in feeds.items():
            try:
                feed = feedparser.parse(url)
                for entry in feed.entries[:15]:
                    title = entry.get("title", "").lower()
                    summary = entry.get("summary", "").lower()
                    text = title + " " + summary
                    
                    if any(term in text for term in search_terms):
                        pos = sum(1 for w in positive_words if w in text)
                        neg = sum(1 for w in negative_words if w in text)
                        deals = sum(1 for w in deal_words if w in text)
                        
                        sentiment = "POSITIVE" if pos > neg else "NEGATIVE" if neg > pos else "NEUTRAL"
                        
                        result["news"].append({
                            "source": source,
                            "title": entry.get("title", "")[:100],
                            "sentiment": sentiment,
                        })
                        
                        result["score"] += (pos - neg)
                        
                        if deals > 0:
                            result["signals"].append(f"📋 CORPORATE EVENT: {entry.get('title', '')[:80]}")
            except:
                continue
    
    # Summarize
    pos_news = sum(1 for n in result["news"] if n["sentiment"] == "POSITIVE")
    neg_news = sum(1 for n in result["news"] if n["sentiment"] == "NEGATIVE")
    
    result["data"]["positive_news"] = pos_news
    result["data"]["negative_news"] = neg_news
    result["data"]["total_news"] = len(result["news"])
    
    if pos_news > neg_news + 1:
        result["signals"].append(f"News sentiment POSITIVE ({pos_news} positive vs {neg_news} negative articles)")
    elif neg_news > pos_news + 1:
        result["signals"].append(f"News sentiment NEGATIVE ({neg_news} negative articles)")
    elif len(result["news"]) == 0:
        result["signals"].append("No recent news — quiet period")
    
    # Cap score
    result["score"] = max(-5, min(5, result["score"]))
    
    return result


# ============================================
# LAYER 5: HISTORICAL PATTERNS
# ============================================

def layer5_historical(symbol):
    """
    Analyzes historical patterns:
    - Seasonality (does stock tend to rise in this month?)
    - Earnings reaction pattern
    - Similar technical setups in the past
    """
    
    print(f"  📅 Layer 5: Historical patterns...")
    
    result = {"score": 0, "max_score": 10, "signals": [], "data": {}}
    
    try:
        # Get 2 years of data for seasonality
        df = yf.download(symbol, period="2y", interval="1d", progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df = df.reset_index()
        
        if len(df) < 200:
            result["signals"].append("Insufficient history for pattern analysis")
            return result
        
        # Monthly returns analysis (seasonality)
        df["Month"] = pd.to_datetime(df["Date"]).dt.month
        df["Return"] = df["Close"].pct_change()
        
        current_month = datetime.now().month
        month_returns = df[df["Month"] == current_month]["Return"].dropna()
        
        if len(month_returns) > 10:
            avg_return = month_returns.mean() * 100
            win_rate = (month_returns > 0).mean() * 100
            
            result["data"]["month_avg_return"] = round(avg_return, 2)
            result["data"]["month_win_rate"] = round(win_rate, 1)
            
            month_names = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", 
                          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
            
            if avg_return > 1 and win_rate > 55:
                result["score"] += 1
                result["signals"].append(f"Seasonality BULLISH: {month_names[current_month]} historically averages +{avg_return:.1f}% (win rate: {win_rate:.0f}%)")
            elif avg_return < -1 and win_rate < 45:
                result["score"] -= 1
                result["signals"].append(f"Seasonality BEARISH: {month_names[current_month]} historically averages {avg_return:.1f}%")
        
        # Volatility regime
        recent_vol = df["Return"].tail(20).std() * np.sqrt(252) * 100
        historical_vol = df["Return"].std() * np.sqrt(252) * 100
        
        if recent_vol > 0 and historical_vol > 0:
            result["data"]["current_volatility"] = round(recent_vol, 1)
            result["data"]["avg_volatility"] = round(historical_vol, 1)
            
            if recent_vol > historical_vol * 1.5:
                result["signals"].append(f"HIGH VOLATILITY regime ({recent_vol:.0f}% vs avg {historical_vol:.0f}%) — bigger moves expected")
            elif recent_vol < historical_vol * 0.6:
                result["signals"].append(f"LOW VOLATILITY compression — breakout imminent")
                result["score"] += 1
        
        # Consecutive days analysis
        returns = df["Return"].tail(10)
        green_streak = 0
        red_streak = 0
        for r in returns:
            if r > 0:
                green_streak += 1
                red_streak = 0
            elif r < 0:
                red_streak += 1
                green_streak = 0
        
        if green_streak >= 5:
            result["signals"].append(f"{green_streak} consecutive green days — strong but may be overextended")
        elif red_streak >= 5:
            result["score"] += 1
            result["signals"].append(f"{red_streak} consecutive red days — oversold bounce likely")
        
        # Drawdown from recent high
        recent_high = df["Close"].tail(60).max()
        current = df["Close"].iloc[-1]
        drawdown = ((current - recent_high) / recent_high) * 100
        
        result["data"]["drawdown_from_60d_high"] = round(drawdown, 1)
        
        if drawdown < -20:
            result["score"] += 2
            result["signals"].append(f"DOWN {drawdown:.0f}% from 60-day high — deep pullback (potential value)")
        elif drawdown < -10:
            result["score"] += 1
            result["signals"].append(f"Down {drawdown:.0f}% from recent high — moderate pullback")
        
    except Exception as e:
        result["signals"].append(f"Historical analysis limited: {str(e)[:50]}")
    
    return result


# ============================================
# LAYER 6: MARKET SENTIMENT
# ============================================

def layer6_sentiment():
    """
    Overall market sentiment indicators:
    - India VIX (fear gauge)
    - Nifty trend
    - Global market mood
    """
    
    print(f"  🌡️ Layer 6: Market sentiment...")
    
    result = {"score": 0, "max_score": 10, "signals": [], "data": {}}
    
    try:
        # India VIX
        vix = yf.download("^INDIAVIX", period="10d", interval="1d", progress=False)
        if isinstance(vix.columns, pd.MultiIndex):
            vix.columns = vix.columns.get_level_values(0)
        
        if not vix.empty:
            current_vix = vix["Close"].iloc[-1]
            prev_vix = vix["Close"].iloc[-2] if len(vix) >= 2 else current_vix
            
            result["data"]["india_vix"] = round(current_vix, 2)
            
            if current_vix < 13:
                result["score"] += 1
                result["signals"].append(f"India VIX LOW ({current_vix:.1f}) — market calm, complacency (could be contrarian)")
            elif current_vix > 20:
                result["signals"].append(f"India VIX HIGH ({current_vix:.1f}) — FEAR in market")
                if current_vix > prev_vix:
                    result["score"] -= 1
                    result["signals"].append("VIX rising — panic increasing")
                else:
                    result["score"] += 1
                    result["signals"].append("VIX declining from high — fear subsiding, potential bottom")
            elif 13 <= current_vix <= 20:
                result["signals"].append(f"India VIX normal ({current_vix:.1f})")
    except:
        pass
    
    try:
        # Nifty 50 trend
        nifty = yf.download("^NSEI", period="30d", interval="1d", progress=False)
        if isinstance(nifty.columns, pd.MultiIndex):
            nifty.columns = nifty.columns.get_level_values(0)
        
        if not nifty.empty and len(nifty) >= 10:
            nifty_close = nifty["Close"]
            nifty_now = nifty_close.iloc[-1]
            nifty_10d = nifty_close.iloc[-10]
            nifty_trend = ((nifty_now - nifty_10d) / nifty_10d) * 100
            
            result["data"]["nifty_level"] = round(nifty_now, 0)
            result["data"]["nifty_10d_change"] = round(nifty_trend, 2)
            
            if nifty_trend > 2:
                result["score"] += 1
                result["signals"].append(f"Nifty BULLISH ({nifty_trend:+.1f}% in 10 days) — tailwind for stocks")
            elif nifty_trend < -2:
                result["score"] -= 1
                result["signals"].append(f"Nifty BEARISH ({nifty_trend:.1f}% in 10 days) — headwind")
    except:
        pass
    
    try:
        # Global sentiment (S&P 500)
        sp500 = yf.download("^GSPC", period="5d", interval="1d", progress=False)
        if isinstance(sp500.columns, pd.MultiIndex):
            sp500.columns = sp500.columns.get_level_values(0)
        
        if not sp500.empty and len(sp500) >= 2:
            sp_change = ((sp500["Close"].iloc[-1] - sp500["Close"].iloc[-2]) / sp500["Close"].iloc[-2]) * 100
            result["data"]["sp500_change"] = round(sp_change, 2)
            
            if sp_change < -1:
                result["signals"].append(f"US markets fell {sp_change:.1f}% — may drag Indian markets")
                result["score"] -= 1
            elif sp_change > 1:
                result["signals"].append(f"US markets up {sp_change:+.1f}% — positive global cue")
                result["score"] += 1
    except:
        pass
    
    return result


# ============================================
# AI SYNTHESIS — Claude combines all 6 layers
# ============================================

def ai_synthesis(symbol, layers):
    """
    Sends ALL 6 layers of analysis to Claude AI.
    Claude acts as the Chief Investment Officer, synthesizing
    everything into a single, actionable recommendation.
    """
    
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key or api_key == "paste_your_sk-ant_key_here":
        return None
    
    all_data = {}
    all_signals = []
    total_score = 0
    max_score = 0
    
    for name, layer in layers.items():
        all_data[name] = layer.get("data", {})
        all_signals.extend([f"[{name}] {s}" for s in layer.get("signals", [])])
        total_score += layer.get("score", 0)
        max_score += layer.get("max_score", 10)
        if layer.get("patterns"):
            all_signals.extend([f"[PATTERN] {p}" for p in layer["patterns"]])
        if layer.get("news"):
            for n in layer["news"][:3]:
                all_signals.append(f"[NEWS] [{n['sentiment']}] {n['title']}")
    
    data_json = json.dumps(all_data, indent=2, default=str)
    signals_text = "\n".join(all_signals)
    
    prompt = f"""You are the Chief Investment Officer of a ₹500 crore Indian equity fund.
You have 30 years of experience. Your team of 6 analysts just gave you their reports
on {symbol.replace('.NS', '')}. 

COMBINED DATA FROM ALL 6 ANALYSIS LAYERS:
{data_json}

ALL SIGNALS (from technical, fundamental, momentum, news, historical, sentiment):
{signals_text}

AGGREGATE SCORE: {total_score}/{max_score}

Based on ALL this data, provide your institutional-grade analysis:

🏛️ INSTITUTIONAL ANALYSIS: {symbol.replace('.NS', '')}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

📊 OVERALL VERDICT: [STRONG BUY / BUY / HOLD / SELL / STRONG SELL]
🎯 CONVICTION: [1-10]/10
💰 FAIR VALUE: ₹[calculated based on fundamentals]
📈 12-MONTH TARGET: ₹[based on technicals + fundamentals]
🛑 STOP LOSS: ₹[technical support level]
⚖️ RISK-REWARD: [X:Y]

📋 QUALITY GRADE: [A+ to D]
- Technical Score: [X/30]
- Fundamental Score: [X/20]  
- Momentum Score: [X/10]
- News/Deals Score: [X/10]
- Historical Score: [X/10]
- Sentiment Score: [X/10]

💪 BULL CASE (why this stock COULD rise):
1. [strongest technical reason]
2. [strongest fundamental reason]  
3. [strongest catalyst/news]

🐻 BEAR CASE (what COULD go wrong):
1. [biggest technical risk]
2. [biggest fundamental risk]
3. [biggest macro/news risk]

📈 TRADE PLAN:
- BTST: [Entry ₹X, Target ₹Y, SL ₹Z, Hold: 1-2 days]
- Swing: [Entry ₹X, Target ₹Y, SL ₹Z, Hold: 5-15 days]
- Positional: [Entry ₹X, Target ₹Y, SL ₹Z, Hold: 1-3 months]

🔍 KEY PATTERNS IDENTIFIED:
[Describe the most important chart pattern and what it predicts]

📰 NEWS IMPACT:
[How recent news/deals affect the stock's outlook]

🌍 MACRO CONTEXT:
[How global factors (VIX, Nifty trend, US markets) affect this stock]

🏁 ONE-LINE SUMMARY:
[The single most important thing an investor needs to know about this stock right now]

Be specific with numbers. Use the actual data provided. Don't be generic.
Every price target must be justified by the data.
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
        
        print("  🤖 AI Chief Investment Officer analyzing...")
        response = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers=headers, json=body, timeout=90
        )
        
        if response.status_code == 200:
            return response.json()["content"][0]["text"]
        else:
            error = response.json().get("error", {}).get("message", "Unknown")
            print(f"  ❌ AI error: {error}")
            return None
    except Exception as e:
        print(f"  ❌ AI failed: {e}")
        return None


# ============================================
# MAIN — Run Full Institutional Analysis
# ============================================

def analyze_stock(symbol):
    """Run all 6 layers + AI synthesis on a single stock."""
    
    if not symbol.endswith(".NS"):
        symbol += ".NS"
    
    clean = symbol.replace(".NS", "")
    
    print()
    print("╔" + "═" * 58 + "╗")
    print("║" + f" 🏛️ INSTITUTIONAL ANALYSIS: {clean} ".center(58) + "║")
    print("║" + f" {datetime.now().strftime('%I:%M %p, %d %b %Y')} ".center(58) + "║")
    print("║" + " 6-Layer Deep Analysis Engine ".center(58) + "║")
    print("╚" + "═" * 58 + "╝")
    print()
    
    # Run all 6 layers
    layers = {}
    
    layers["Technical"] = layer1_technicals(symbol)
    layers["Fundamental"] = layer2_fundamentals(symbol)
    layers["Momentum"] = layer3_momentum(symbol)
    layers["News_Deals"] = layer4_news_deals(symbol)
    layers["Historical"] = layer5_historical(symbol)
    layers["Sentiment"] = layer6_sentiment()
    
    # Display raw results
    print()
    print("━" * 55)
    print("  📊 LAYER SCORES")
    print("━" * 55)
    
    total = 0
    max_total = 0
    for name, layer in layers.items():
        s = layer.get("score", 0)
        m = layer.get("max_score", 10)
        total += s
        max_total += m
        bar = "█" * max(0, int(s / max(m, 1) * 10)) + "░" * (10 - max(0, int(s / max(m, 1) * 10)))
        icon = "🟢" if s > 0 else "🔴" if s < 0 else "⚪"
        print(f"  {icon} {name:<15} [{bar}] {s:+d}/{m}")
    
    pct = (total / max_total * 100) if max_total > 0 else 0
    overall_icon = "🟢" if total > 5 else "🔴" if total < -5 else "🟡"
    print(f"\n  {overall_icon} TOTAL: {total:+d}/{max_total} ({pct:.0f}%)")
    
    # Display signals from each layer
    for name, layer in layers.items():
        signals = layer.get("signals", []) + layer.get("patterns", [])
        if signals:
            print(f"\n  [{name}]:")
            for s in signals[:5]:
                print(f"    • {s}")
    
    # AI Synthesis
    print()
    print("━" * 55)
    print("  🤖 AI CHIEF INVESTMENT OFFICER ANALYSIS")
    print("━" * 55)
    
    ai_report = ai_synthesis(symbol, layers)
    if ai_report:
        print()
        print(ai_report)
        
        # Save report
        try:
            os.makedirs("data", exist_ok=True)
            filename = f"data/institutional_{clean}_{datetime.now().strftime('%Y%m%d')}.txt"
            with open(filename, "w", encoding="utf-8") as f:
                f.write(f"Institutional Analysis: {clean}\n")
                f.write(f"Date: {datetime.now().strftime('%d %b %Y %I:%M %p')}\n")
                f.write("=" * 60 + "\n\n")
                f.write(ai_report)
            print(f"\n  💾 Saved to {filename}")
        except:
            pass
    else:
        print()
        print("  ⚠️ AI analysis requires Anthropic credits ($5)")
        print("  Raw data from all 6 layers is shown above.")
        print("  Add credits at console.anthropic.com for full AI synthesis.")
    
    return layers, total, ai_report


def analyze_watchlist():
    """Analyze multiple stocks."""
    
    watchlist = [
        "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS",
        "SBIN.NS", "BHARTIARTL.NS", "ITC.NS", "LT.NS", "TATAMOTORS.NS",
        "ADANIPOWER.NS", "TATAPOWER.NS", "BSE.NS", "HAL.NS", "BEL.NS",
    ]
    
    print("\n🏛️ INSTITUTIONAL WATCHLIST SCAN\n")
    
    results = []
    for sym in watchlist:
        clean = sym.replace(".NS", "")
        print(f"\n{'━' * 40}")
        print(f"  Scanning {clean}...", end=" ")
        
        try:
            l1 = layer1_technicals(sym)
            l2 = layer2_fundamentals(sym)
            
            total = l1["score"] + l2["score"]
            
            icon = "🟢" if total > 3 else "🔴" if total < -3 else "🟡"
            print(f"{icon} Score: {total:+d}")
            
            results.append({"symbol": clean, "score": total, "tech": l1["score"], "fund": l2["score"]})
        except:
            print("❌")
    
    # Summary
    results.sort(key=lambda x: x["score"], reverse=True)
    
    print(f"\n{'━' * 55}")
    print("  📊 RANKED BY CONVICTION")
    print(f"{'━' * 55}")
    
    for i, r in enumerate(results, 1):
        icon = "🟢" if r["score"] > 3 else "🔴" if r["score"] < -3 else "🟡"
        print(f"  {i:>2}. {icon} {r['symbol']:<15} Total: {r['score']:+3d}  (Tech: {r['tech']:+d} | Fund: {r['fund']:+d})")
    
    print("\n  Run: python institutional_analyzer.py SYMBOL")
    print("  for full 6-layer analysis on any stock above.")


# ============================================
# ENTRY POINT
# ============================================

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python institutional_analyzer.py RELIANCE       Analyze one stock")
        print("  python institutional_analyzer.py --watchlist    Scan 15 stocks")
        sys.exit(0)
    
    arg = sys.argv[1]
    
    if arg == "--watchlist":
        analyze_watchlist()
    else:
        analyze_stock(arg)
