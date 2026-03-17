# ============================================
# trade_scanner.py — BTST & Swing Trade Scanner
# 
# Scans 100+ NSE stocks and finds:
#   🔥 BTST trades (Buy Today, Sell Tomorrow)
#   📈 Swing Trades (Hold 3-15 days)
#   💎 Positional Trades (Hold 2-8 weeks)
#
# Generates: Entry price, Target, Stop-loss,
#            Risk-Reward ratio, Confidence score
#
# Run: python trade_scanner.py              (full scan)
# Run: python trade_scanner.py --btst       (BTST only)
# Run: python trade_scanner.py --swing      (Swing only)
# Run: python trade_scanner.py --ai         (AI-enhanced picks)
#
# Works WITHOUT AI credits for signals
# With AI credits: adds reasoning + trade plans
#
# Install: pip install yfinance ta numpy pandas
# ============================================

import yfinance as yf
import pandas as pd
import numpy as np
import json
import os
import requests
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()

try:
    import ta
    from ta.trend import MACD, EMAIndicator, SMAIndicator, ADXIndicator
    from ta.momentum import RSIIndicator, StochasticOscillator
    from ta.volatility import BollingerBands, AverageTrueRange
    from ta.volume import OnBalanceVolumeIndicator
    TA_OK = True
except ImportError:
    TA_OK = False
    print("⚠️ Run: pip install ta")
    print("   Some features will be limited.\n")


# ============================================
# NSE SCAN UNIVERSE — 120+ liquid stocks
# ============================================

SCAN_UNIVERSE = [
    # NIFTY 50
    "RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "ICICIBANK.NS",
    "HINDUNILVR.NS", "ITC.NS", "SBIN.NS", "BHARTIARTL.NS", "KOTAKBANK.NS",
    "LT.NS", "AXISBANK.NS", "ASIANPAINT.NS", "MARUTI.NS", "TITAN.NS",
    "SUNPHARMA.NS", "BAJFINANCE.NS", "WIPRO.NS", "HCLTECH.NS", "TATAMOTORS.NS",
    "ULTRACEMCO.NS", "NTPC.NS", "POWERGRID.NS", "ONGC.NS", "COALINDIA.NS",
    "JSWSTEEL.NS", "TATASTEEL.NS", "TECHM.NS", "INDUSINDBK.NS", "BAJAJ-AUTO.NS",
    "M&M.NS", "NESTLEIND.NS", "DRREDDY.NS", "CIPLA.NS", "DIVISLAB.NS",
    "APOLLOHOSP.NS", "EICHERMOT.NS", "HEROMOTOCO.NS", "BPCL.NS", "GRASIM.NS",
    "BRITANNIA.NS", "TATACONSUM.NS", "HINDALCO.NS", "ADANIENT.NS", "ADANIPORTS.NS",
    "BAJAJFINSV.NS", "SBILIFE.NS", "HDFCLIFE.NS",
    
    # NIFTY NEXT 50 / MIDCAP — High volume
    "TATAPOWER.NS", "IRFC.NS", "IREDA.NS", "SUZLON.NS", "ADANIPOWER.NS",
    "ADANIGREEN.NS", "JSWENERGY.NS", "PNB.NS", "BANKBARODA.NS", "CANBK.NS",
    "ZOMATO.NS", "PAYTM.NS", "SWIGGY.NS", "BSE.NS", "NSDL.NS",
    "HAL.NS", "BEL.NS", "BHEL.NS", "RVNL.NS", "IRCTC.NS",
    "TRENT.NS", "JIOFIN.NS", "DMART.NS", "POLYCAB.NS", "PERSISTENT.NS",
    "COFORGE.NS", "MPHASIS.NS", "LTIM.NS", "PIIND.NS", "SBICARD.NS",
    "MAXHEALTH.NS", "MANKIND.NS", "LODHA.NS", "PHOENIXLTD.NS", "NHPC.NS",
    "SJVN.NS", "RECLTD.NS", "PFC.NS", "IOC.NS", "GAIL.NS",
    "VEDL.NS", "JINDALSTEL.NS", "NMDC.NS", "SAIL.NS", "NATIONALUM.NS",
    "IDEA.NS", "FEDERALBNK.NS", "IDFCFIRSTB.NS", "BANDHANBNK.NS",
    "MUTHOOTFIN.NS", "CHOLAFIN.NS", "SHRIRAMFIN.NS",
    "TATATECH.NS", "WAAREE.NS", "KPIGREEN.NS",
    "DEEPAKNTR.NS", "ATUL.NS", "BIOCON.NS", "AUROPHARMA.NS", "LUPIN.NS",
    "DLF.NS", "GODREJPROP.NS", "OBEROIRLTY.NS", "PRESTIGE.NS",
    "INDIGO.NS", "TVSMOTOR.NS",
]


# ============================================
# CORE: Fetch & Calculate Indicators
# ============================================

def get_stock_data(symbol, days=90):
    """Downloads price data + calculates all indicators."""
    try:
        end = datetime.now()
        start = end - timedelta(days=days)
        df = yf.download(symbol, start=start.strftime("%Y-%m-%d"), 
                         end=end.strftime("%Y-%m-%d"), progress=False)
        
        if df.empty or len(df) < 30:
            return None
        
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        
        df = df.reset_index()
        close = df["Close"]
        high = df["High"]
        low = df["Low"]
        volume = df["Volume"]
        
        if TA_OK:
            df["RSI"] = RSIIndicator(close, window=14).rsi()
            df["EMA_9"] = EMAIndicator(close, window=9).ema_indicator()
            df["EMA_21"] = EMAIndicator(close, window=21).ema_indicator()
            df["SMA_50"] = SMAIndicator(close, window=50).sma_indicator()
            
            macd = MACD(close)
            df["MACD"] = macd.macd()
            df["MACD_Signal"] = macd.macd_signal()
            df["MACD_Hist"] = macd.macd_diff()
            
            bb = BollingerBands(close)
            df["BB_Upper"] = bb.bollinger_hband()
            df["BB_Lower"] = bb.bollinger_lband()
            
            atr = AverageTrueRange(high, low, close)
            df["ATR"] = atr.average_true_range()
            
            adx = ADXIndicator(high, low, close)
            df["ADX"] = adx.adx()
            
            stoch = StochasticOscillator(high, low, close)
            df["Stoch_K"] = stoch.stoch()
            df["Stoch_D"] = stoch.stoch_signal()
            
            df["OBV"] = OnBalanceVolumeIndicator(close, volume).on_balance_volume()
        else:
            # Basic fallback
            df["RSI"] = _manual_rsi(close)
            df["EMA_9"] = close.ewm(span=9).mean()
            df["EMA_21"] = close.ewm(span=21).mean()
            df["SMA_50"] = close.rolling(50).mean()
            ema12 = close.ewm(span=12).mean()
            ema26 = close.ewm(span=26).mean()
            df["MACD"] = ema12 - ema26
            df["MACD_Signal"] = df["MACD"].ewm(span=9).mean()
            df["MACD_Hist"] = df["MACD"] - df["MACD_Signal"]
        
        # Volume analysis
        df["Vol_Avg_20"] = volume.rolling(20).mean()
        df["Vol_Ratio"] = volume / df["Vol_Avg_20"]
        
        return df
    except:
        return None


def _manual_rsi(close, period=14):
    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))


# ============================================
# BTST SCANNER — Buy Today Sell Tomorrow
# ============================================

def scan_btst(df, symbol):
    """
    BTST Strategy:
    - RSI between 40-60 AND crossing above 50 (momentum building)
    - MACD histogram turning positive (momentum shift)
    - Price above EMA 9 (short-term bullish)
    - Volume spike >1.3x average (institutional interest)
    - ADX > 20 (trend exists)
    - Close near day's high (buyers in control)
    
    Target: 1-2% gain next day
    Stop-loss: 1% below entry
    """
    
    if len(df) < 30:
        return None
    
    latest = df.iloc[-1]
    prev = df.iloc[-2]
    prev2 = df.iloc[-3] if len(df) > 3 else prev
    
    price = latest["Close"]
    score = 0
    reasons = []
    
    # RSI momentum
    rsi = latest.get("RSI")
    prev_rsi = prev.get("RSI")
    if rsi and prev_rsi and not pd.isna(rsi):
        if 40 <= rsi <= 65 and rsi > prev_rsi:
            score += 2
            reasons.append(f"RSI rising: {prev_rsi:.0f}→{rsi:.0f} (momentum building)")
        if prev_rsi < 50 and rsi > 50:
            score += 2
            reasons.append(f"RSI crossed above 50 — bullish flip")
        if rsi < 30:
            score += 1
            reasons.append(f"RSI oversold ({rsi:.0f}) — bounce expected")
        if rsi > 75:
            score -= 3
            reasons.append(f"RSI overbought ({rsi:.0f}) — AVOID")
    
    # MACD momentum shift
    macd_hist = latest.get("MACD_Hist")
    prev_hist = prev.get("MACD_Hist")
    if macd_hist is not None and prev_hist is not None:
        if not pd.isna(macd_hist) and not pd.isna(prev_hist):
            if prev_hist < 0 and macd_hist > 0:
                score += 3
                reasons.append("MACD histogram turned POSITIVE — strong buy signal")
            elif macd_hist > prev_hist and macd_hist > 0:
                score += 1
                reasons.append("MACD momentum increasing")
    
    # Price above short-term EMA
    ema9 = latest.get("EMA_9")
    if ema9 and not pd.isna(ema9):
        if price > ema9:
            score += 1
            reasons.append(f"Price above 9-EMA (₹{ema9:.0f}) — short-term bullish")
        else:
            score -= 1
    
    # Volume spike
    vol_ratio = latest.get("Vol_Ratio")
    if vol_ratio and not pd.isna(vol_ratio):
        if vol_ratio > 1.5:
            score += 2
            reasons.append(f"Volume SPIKE: {vol_ratio:.1f}x average — strong interest")
        elif vol_ratio > 1.2:
            score += 1
            reasons.append(f"Volume above average: {vol_ratio:.1f}x")
    
    # Close near high (buyers dominating)
    day_range = latest["High"] - latest["Low"]
    if day_range > 0:
        close_position = (price - latest["Low"]) / day_range
        if close_position > 0.7:
            score += 1
            reasons.append(f"Closed near day's high ({close_position*100:.0f}%) — buyers strong")
    
    # ADX trend strength
    adx = latest.get("ADX")
    if adx and not pd.isna(adx):
        if adx > 25:
            score += 1
            reasons.append(f"ADX {adx:.0f} — strong trend in place")
    
    # Bollinger Band bounce
    bb_lower = latest.get("BB_Lower")
    if bb_lower and not pd.isna(bb_lower):
        if price <= bb_lower * 1.01:
            score += 2
            reasons.append(f"Price at Bollinger LOWER band — bounce zone")
    
    if score < 4:
        return None
    
    # Calculate targets
    atr = latest.get("ATR", price * 0.015)
    if pd.isna(atr):
        atr = price * 0.015
    
    entry = round(price, 2)
    stop_loss = round(price - (1.0 * atr), 2)
    target1 = round(price + (1.5 * atr), 2)
    target2 = round(price + (2.5 * atr), 2)
    risk = round(((price - stop_loss) / price) * 100, 2)
    reward = round(((target1 - price) / price) * 100, 2)
    rr_ratio = round(reward / risk, 1) if risk > 0 else 0
    
    return {
        "type": "BTST",
        "symbol": symbol.replace(".NS", ""),
        "price": entry,
        "score": score,
        "rsi": round(rsi, 1) if rsi and not pd.isna(rsi) else None,
        "entry": entry,
        "stop_loss": stop_loss,
        "target1": target1,
        "target2": target2,
        "risk_pct": risk,
        "reward_pct": reward,
        "rr_ratio": rr_ratio,
        "vol_ratio": round(vol_ratio, 1) if vol_ratio and not pd.isna(vol_ratio) else None,
        "reasons": reasons,
        "hold_period": "1-2 days",
    }


# ============================================
# SWING TRADE SCANNER (3-15 days)
# ============================================

def scan_swing(df, symbol):
    """
    Swing Strategy:
    - RSI oversold (<35) bouncing OR RSI crossing 50
    - MACD bullish crossover (MACD > Signal)
    - Price above 21 EMA (medium-term trend)
    - Golden cross (9 EMA > 21 EMA)
    - Volume confirmation
    - Support level bounce
    
    Target: 5-15% in 1-3 weeks
    Stop-loss: Below recent swing low or 2x ATR
    """
    
    if len(df) < 50:
        return None
    
    latest = df.iloc[-1]
    prev = df.iloc[-2]
    price = latest["Close"]
    
    score = 0
    reasons = []
    
    # RSI
    rsi = latest.get("RSI")
    prev_rsi = prev.get("RSI")
    if rsi and not pd.isna(rsi):
        if rsi < 35:
            score += 2
            reasons.append(f"RSI oversold ({rsi:.0f}) — reversal zone")
        elif 35 <= rsi <= 50 and prev_rsi and rsi > prev_rsi:
            score += 2
            reasons.append(f"RSI recovering from oversold ({rsi:.0f}) — early momentum")
        elif prev_rsi and prev_rsi < 50 and rsi > 50:
            score += 2
            reasons.append(f"RSI crossed 50 — bullish momentum confirmed")
        elif rsi > 70:
            score -= 2
    
    # MACD crossover
    macd = latest.get("MACD")
    signal = latest.get("MACD_Signal")
    prev_macd = prev.get("MACD")
    prev_signal = prev.get("MACD_Signal")
    
    if all(v is not None and not pd.isna(v) for v in [macd, signal, prev_macd, prev_signal]):
        if prev_macd <= prev_signal and macd > signal:
            score += 3
            reasons.append("MACD BULLISH CROSSOVER — strong swing buy")
        elif macd > signal:
            score += 1
            reasons.append("MACD above signal — bullish")
        elif prev_macd >= prev_signal and macd < signal:
            score -= 3
    
    # EMA crossover
    ema9 = latest.get("EMA_9")
    ema21 = latest.get("EMA_21")
    prev_ema9 = prev.get("EMA_9")
    prev_ema21 = prev.get("EMA_21")
    
    if all(v is not None and not pd.isna(v) for v in [ema9, ema21]):
        if ema9 > ema21:
            score += 1
            reasons.append(f"9-EMA (₹{ema9:.0f}) above 21-EMA (₹{ema21:.0f}) — uptrend")
            if prev_ema9 and prev_ema21:
                if not pd.isna(prev_ema9) and not pd.isna(prev_ema21):
                    if prev_ema9 <= prev_ema21:
                        score += 2
                        reasons.append("EMA GOLDEN CROSSOVER — trend reversal!")
        else:
            score -= 1
    
    # Price vs 50 SMA
    sma50 = latest.get("SMA_50")
    if sma50 and not pd.isna(sma50):
        if price > sma50:
            score += 1
            reasons.append(f"Above 50-SMA (₹{sma50:.0f}) — medium-term bullish")
        elif price < sma50 * 0.95:
            # Price significantly below 50 SMA — could be value
            pct_below = ((sma50 - price) / sma50) * 100
            if pct_below > 10:
                score += 1
                reasons.append(f"Trading {pct_below:.0f}% below 50-SMA — potential mean reversion")
    
    # Support level (recent swing low)
    recent_low = df["Low"].tail(20).min()
    if price <= recent_low * 1.03:
        score += 2
        reasons.append(f"Near support zone (₹{recent_low:.0f}) — bounce likely")
    
    # Volume
    vol_ratio = latest.get("Vol_Ratio")
    if vol_ratio and not pd.isna(vol_ratio):
        if vol_ratio > 1.5:
            score += 1
            reasons.append(f"High volume ({vol_ratio:.1f}x avg) — confirms move")
    
    # Stochastic oversold
    stoch_k = latest.get("Stoch_K")
    stoch_d = latest.get("Stoch_D")
    if stoch_k and stoch_d and not pd.isna(stoch_k):
        if stoch_k < 20 and stoch_d and stoch_k > stoch_d:
            score += 2
            reasons.append(f"Stochastic oversold + bullish cross — strong reversal signal")
    
    # Bollinger squeeze (low volatility → breakout coming)
    bb_upper = latest.get("BB_Upper")
    bb_lower = latest.get("BB_Lower")
    if bb_upper and bb_lower and not pd.isna(bb_upper):
        bb_width = (bb_upper - bb_lower) / price * 100
        if bb_width < 5:
            score += 1
            reasons.append(f"Bollinger SQUEEZE ({bb_width:.1f}%) — breakout imminent")
    
    if score < 4:
        return None
    
    # Calculate targets
    atr = latest.get("ATR", price * 0.02)
    if pd.isna(atr):
        atr = price * 0.02
    
    # Support & Resistance for targets
    support = df["Low"].tail(30).min()
    resistance = df["High"].tail(30).max()
    
    entry = round(price, 2)
    stop_loss = round(max(price - (2 * atr), support * 0.98), 2)
    target1 = round(price + (3 * atr), 2)
    target2 = round(min(price + (5 * atr), resistance), 2)
    risk = round(((price - stop_loss) / price) * 100, 2)
    reward = round(((target1 - price) / price) * 100, 2)
    rr_ratio = round(reward / risk, 1) if risk > 0 else 0
    
    return {
        "type": "SWING",
        "symbol": symbol.replace(".NS", ""),
        "price": entry,
        "score": score,
        "rsi": round(rsi, 1) if rsi and not pd.isna(rsi) else None,
        "entry": entry,
        "stop_loss": stop_loss,
        "target1": target1,
        "target2": target2,
        "risk_pct": risk,
        "reward_pct": reward,
        "rr_ratio": rr_ratio,
        "support": round(support, 2),
        "resistance": round(resistance, 2),
        "vol_ratio": round(vol_ratio, 1) if vol_ratio and not pd.isna(vol_ratio) else None,
        "reasons": reasons,
        "hold_period": "5-15 days",
    }


# ============================================
# SELL SCANNER — Find stocks to SHORT/EXIT
# ============================================

def scan_sell(df, symbol):
    """
    Sell/Short signals:
    - RSI overbought (>70) and turning down
    - MACD bearish crossover
    - Price broke below key EMA
    - Death cross (9 EMA < 21 EMA)
    - Rising volume on red candle
    """
    
    if len(df) < 30:
        return None
    
    latest = df.iloc[-1]
    prev = df.iloc[-2]
    price = latest["Close"]
    
    score = 0  # Negative = bearish
    reasons = []
    
    rsi = latest.get("RSI")
    prev_rsi = prev.get("RSI")
    if rsi and not pd.isna(rsi):
        if rsi > 75:
            score -= 2
            reasons.append(f"RSI OVERBOUGHT ({rsi:.0f}) — correction likely")
        if prev_rsi and prev_rsi > 70 and rsi < prev_rsi:
            score -= 2
            reasons.append(f"RSI turning down from overbought — sell signal")
    
    # MACD bearish crossover
    macd = latest.get("MACD")
    signal = latest.get("MACD_Signal")
    prev_macd = prev.get("MACD")
    prev_signal = prev.get("MACD_Signal")
    if all(v is not None and not pd.isna(v) for v in [macd, signal, prev_macd, prev_signal]):
        if prev_macd >= prev_signal and macd < signal:
            score -= 3
            reasons.append("MACD BEARISH CROSSOVER — strong sell")
    
    # Death cross
    ema9 = latest.get("EMA_9")
    ema21 = latest.get("EMA_21")
    prev_ema9 = prev.get("EMA_9")
    prev_ema21 = prev.get("EMA_21")
    if all(v is not None and not pd.isna(v) for v in [ema9, ema21, prev_ema9, prev_ema21]):
        if prev_ema9 >= prev_ema21 and ema9 < ema21:
            score -= 2
            reasons.append("EMA DEATH CROSS — trend reversal down")
    
    # Price broke below 50 SMA
    sma50 = latest.get("SMA_50")
    prev_close = prev["Close"]
    if sma50 and not pd.isna(sma50):
        if prev_close > sma50 and price < sma50:
            score -= 2
            reasons.append(f"BROKE below 50-SMA (₹{sma50:.0f}) — bearish breakdown")
    
    # Bollinger upper band rejection
    bb_upper = latest.get("BB_Upper")
    if bb_upper and not pd.isna(bb_upper):
        if latest["High"] >= bb_upper and price < bb_upper:
            score -= 1
            reasons.append("Rejected at Bollinger upper band")
    
    # Bearish candle on high volume
    if price < latest["Open"]:  # Red candle
        vol_ratio = latest.get("Vol_Ratio")
        if vol_ratio and not pd.isna(vol_ratio) and vol_ratio > 1.5:
            score -= 2
            reasons.append(f"Heavy selling: red candle on {vol_ratio:.1f}x volume")
    
    if score > -4:
        return None
    
    atr = latest.get("ATR", price * 0.02)
    if pd.isna(atr):
        atr = price * 0.02
    
    return {
        "type": "SELL",
        "symbol": symbol.replace(".NS", ""),
        "price": round(price, 2),
        "score": score,
        "rsi": round(rsi, 1) if rsi and not pd.isna(rsi) else None,
        "target_down": round(price - (3 * atr), 2),
        "stop_loss": round(price + (1.5 * atr), 2),  # SL above for short
        "risk_pct": round((1.5 * atr / price) * 100, 2),
        "reward_pct": round((3 * atr / price) * 100, 2),
        "reasons": reasons,
    }


# ============================================
# AI ENHANCED ANALYSIS
# ============================================

def ai_trade_analysis(trades):
    """Sends top trades to AI for enhanced analysis."""
    
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key or api_key == "paste_your_sk-ant_key_here":
        return None
    
    trades_json = json.dumps(trades[:8], indent=2, default=str)
    
    prompt = f"""You are an expert NSE swing trader with 15 years experience. 
You specialize in BTST and swing trades on Indian stocks.

Here are today's top trading signals from technical analysis:

{trades_json}

For each trade, provide:
1. Your CONVICTION level (HIGH / MEDIUM / LOW)
2. Is this a good risk-reward? (Yes/No + why)
3. Any sector/macro factor supporting or against this trade
4. Specific entry strategy (market order? limit? scale in?)
5. Position sizing advice (% of capital to risk)

Then give your TOP 3 PICKS ranked by conviction.

End with:
⚠️ AVOID: Any stock from the list you'd skip and why.

Be specific. Use actual numbers. Think like a real trader risking real money."""

    try:
        headers = {"x-api-key": api_key, "content-type": "application/json", "anthropic-version": "2023-06-01"}
        body = {"model": "claude-sonnet-4-20250514", "max_tokens": 2500, 
                "messages": [{"role": "user", "content": prompt}]}
        resp = requests.post("https://api.anthropic.com/v1/messages", headers=headers, json=body, timeout=90)
        if resp.status_code == 200:
            return resp.json()["content"][0]["text"]
    except:
        pass
    return None


# ============================================
# DISPLAY FUNCTIONS
# ============================================

def display_trade(t, rank=None):
    """Pretty-print a single trade signal."""
    
    type_icons = {"BTST": "🔥", "SWING": "📈", "SELL": "🔴"}
    icon = type_icons.get(t["type"], "📊")
    
    rank_str = f"#{rank} " if rank else ""
    
    print(f"\n  {icon} {rank_str}{t['type']}: {t['symbol']} @ ₹{t['price']}")
    print(f"  {'─' * 48}")
    
    if t["type"] != "SELL":
        print(f"  🟢 Entry:     ₹{t['entry']}")
        print(f"  🎯 Target 1:  ₹{t['target1']} (+{t['reward_pct']:.1f}%)")
        if t.get("target2"):
            t2_pct = ((t['target2'] - t['price']) / t['price']) * 100
            print(f"  🎯 Target 2:  ₹{t['target2']} (+{t2_pct:.1f}%)")
        print(f"  🛑 Stop Loss: ₹{t['stop_loss']} (-{t['risk_pct']:.1f}%)")
        print(f"  ⚖️  Risk:Reward = 1:{t['rr_ratio']}")
        print(f"  ⏱️  Hold: {t['hold_period']}")
    else:
        print(f"  🔴 Sell/Short @ ₹{t['price']}")
        print(f"  🎯 Target:    ₹{t['target_down']} (-{t['reward_pct']:.1f}%)")
        print(f"  🛑 Stop Loss: ₹{t['stop_loss']} (risk: {t['risk_pct']:.1f}%)")
    
    rsi_str = f"RSI: {t['rsi']}" if t.get('rsi') else ""
    vol_str = f"Vol: {t['vol_ratio']}x" if t.get('vol_ratio') else ""
    score_str = f"Score: {abs(t['score'])}/10"
    print(f"  📊 {score_str} | {rsi_str} | {vol_str}")
    
    print(f"  💡 Why:")
    for r in t["reasons"][:4]:
        print(f"     • {r}")


# ============================================
# MAIN SCANNER
# ============================================

def run_scan(mode="all"):
    """Main scanner function."""
    
    print()
    print("╔" + "═" * 58 + "╗")
    print("║" + " 🔥 BTST & SWING TRADE SCANNER ".center(58) + "║")
    print("║" + f" {datetime.now().strftime('%I:%M %p, %d %b %Y')} ".center(58) + "║")
    print("║" + f" Scanning {len(SCAN_UNIVERSE)} NSE stocks... ".center(58) + "║")
    print("╚" + "═" * 58 + "╝")
    print()
    
    btst_trades = []
    swing_trades = []
    sell_signals = []
    scanned = 0
    errors = 0
    
    total = len(SCAN_UNIVERSE)
    
    for i, symbol in enumerate(SCAN_UNIVERSE):
        clean = symbol.replace(".NS", "")
        
        # Progress bar
        pct = int((i + 1) / total * 30)
        bar = "█" * pct + "░" * (30 - pct)
        print(f"\r  [{bar}] {i+1}/{total} Scanning {clean:<15}", end="", flush=True)
        
        df = get_stock_data(symbol)
        if df is None:
            errors += 1
            continue
        
        scanned += 1
        
        if mode in ["all", "btst"]:
            btst = scan_btst(df, symbol)
            if btst:
                btst_trades.append(btst)
        
        if mode in ["all", "swing"]:
            swing = scan_swing(df, symbol)
            if swing:
                swing_trades.append(swing)
        
        if mode in ["all", "sell"]:
            sell = scan_sell(df, symbol)
            if sell:
                sell_signals.append(sell)
    
    print(f"\r  {'✅ Scan complete!':<60}")
    print(f"  Scanned: {scanned} | Errors: {errors}")
    print()
    
    # Sort by score
    btst_trades.sort(key=lambda x: x["score"], reverse=True)
    swing_trades.sort(key=lambda x: x["score"], reverse=True)
    sell_signals.sort(key=lambda x: x["score"])
    
    # ---- BTST RESULTS ----
    if mode in ["all", "btst"]:
        print("━" * 55)
        print(f"  🔥 BTST TRADES (Buy Today Sell Tomorrow): {len(btst_trades)} found")
        print("━" * 55)
        
        if btst_trades:
            for i, t in enumerate(btst_trades[:5], 1):
                display_trade(t, rank=i)
        else:
            print("  No BTST signals today. Market may be range-bound.")
    
    # ---- SWING RESULTS ----
    if mode in ["all", "swing"]:
        print()
        print("━" * 55)
        print(f"  📈 SWING TRADES (5-15 days): {len(swing_trades)} found")
        print("━" * 55)
        
        if swing_trades:
            for i, t in enumerate(swing_trades[:5], 1):
                display_trade(t, rank=i)
        else:
            print("  No swing signals today.")
    
    # ---- SELL RESULTS ----
    if mode in ["all", "sell"]:
        print()
        print("━" * 55)
        print(f"  🔴 SELL / AVOID SIGNALS: {len(sell_signals)} found")
        print("━" * 55)
        
        if sell_signals:
            for i, t in enumerate(sell_signals[:5], 1):
                display_trade(t, rank=i)
        else:
            print("  No strong sell signals today.")
    
    # ---- SUMMARY TABLE ----
    all_trades = btst_trades[:5] + swing_trades[:5]
    if all_trades:
        print()
        print("━" * 55)
        print("  📋 QUICK SUMMARY — TOP TRADES")
        print("━" * 55)
        print(f"  {'Type':<6} {'Stock':<15} {'Price':>8} {'Target':>8} {'SL':>8} {'R:R':>5}")
        print(f"  {'─'*6} {'─'*15} {'─'*8} {'─'*8} {'─'*8} {'─'*5}")
        for t in sorted(all_trades, key=lambda x: x["score"], reverse=True):
            t1 = t.get("target1", "—")
            print(f"  {t['type']:<6} {t['symbol']:<15} ₹{t['price']:>6} ₹{t1:>6} "
                  f"₹{t['stop_loss']:>6} 1:{t.get('rr_ratio', '?')}")
    
    # ---- AI ENHANCEMENT ----
    if mode == "ai" or (len(sys.argv) > 1 and "--ai" in sys.argv):
        all_top = btst_trades[:3] + swing_trades[:3]
        if all_top:
            print()
            print("━" * 55)
            print("  🤖 AI TRADING EXPERT ANALYSIS")
            print("━" * 55)
            
            ai_result = ai_trade_analysis(all_top)
            if ai_result:
                print()
                print(ai_result)
            else:
                print("  Add $5 Anthropic credits for AI trade analysis")
    
    # Save results
    try:
        all_results = btst_trades + swing_trades + sell_signals
        if all_results:
            save_data = [{
                "type": t["type"], "symbol": t["symbol"], "price": t["price"],
                "score": t["score"], "rsi": t.get("rsi"),
                "entry": t.get("entry"), "target": t.get("target1"),
                "stop_loss": t["stop_loss"], "rr_ratio": t.get("rr_ratio"),
                "hold": t.get("hold_period", ""),
            } for t in all_results]
            
            df_save = pd.DataFrame(save_data)
            filename = f"data/trades_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
            df_save.to_csv(filename, index=False)
            print(f"\n  💾 Saved {len(all_results)} signals to {filename}")
    except Exception as e:
        print(f"\n  ⚠️ Save error: {e}")
    
    print()
    print("  ⚠️ IMPORTANT: Paper trade first! Verify signals before")
    print("     risking real money. No system is 100% accurate.")
    print()
    
    return btst_trades, swing_trades, sell_signals


if __name__ == "__main__":
    import sys
    
    mode = "all"
    if len(sys.argv) > 1:
        arg = sys.argv[1].replace("--", "")
        if arg in ["btst", "swing", "sell", "ai"]:
            mode = arg
    
    print(f"\n  Mode: {mode.upper()}")
    run_scan(mode)
