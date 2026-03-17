# ============================================
# phase4_trading_strategist.py — Swing Trading Strategist
# Phase 4 of your Portfolio AI Agent
#
# What it does:
#   1. Fetches historical price data
#   2. Calculates 15+ technical indicators
#   3. Identifies chart patterns
#   4. Generates BUY/SELL signals
#   5. AI provides trade plan with entry/exit/SL
#   6. Backtests signals on historical data
#
# Install: pip install ta yfinance plotly
# ============================================

import yfinance as yf
import pandas as pd
import numpy as np
import json
import os
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()

# ============================================
# Try to import 'ta' library for indicators
# ============================================
try:
    import ta
    from ta.trend import MACD, EMAIndicator, SMAIndicator, ADXIndicator
    from ta.momentum import RSIIndicator, StochasticOscillator
    from ta.volatility import BollingerBands, AverageTrueRange
    from ta.volume import OnBalanceVolumeIndicator, VolumeWeightedAveragePrice
    TA_AVAILABLE = True
except ImportError:
    TA_AVAILABLE = False
    print("⚠️ 'ta' library not installed. Run: pip install ta")
    print("   Some indicators will use manual calculations.\n")


# ============================================
# CONFIGURATION
# ============================================

# Stocks to analyze (NSE symbols with .NS suffix)
WATCHLIST = [
    # Your current holdings
    "ADANIPOWER.NS", "TATAPOWER.NS", "TATAMOTORS.NS",
    "BSE.NS", "ADANIPORTS.NS", "POWERGRID.NS",
    "ZOMATO.NS", "SWIGGY.NS", "M&M.NS",
    "SUZLON.NS", "KPIGREEN.NS", "RVNL.NS",
    # Nifty 50 stocks for comparison
    "RELIANCE.NS", "TCS.NS", "INFY.NS",
    "HDFCBANK.NS", "ICICIBANK.NS", "ITC.NS",
    "SBIN.NS", "BHARTIARTL.NS", "LT.NS",
    "BAJFINANCE.NS", "SUNPHARMA.NS", "MARUTI.NS",
]

# Lookback period for analysis
LOOKBACK_DAYS = 180  # 6 months of data


# ============================================
# STEP 1: Fetch Historical Price Data
# ============================================

def fetch_price_history(symbol, days=LOOKBACK_DAYS):
    """
    Downloads historical daily price data from Yahoo Finance.
    Returns: Date, Open, High, Low, Close, Volume
    """
    try:
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        
        df = yf.download(
            symbol,
            start=start_date.strftime("%Y-%m-%d"),
            end=end_date.strftime("%Y-%m-%d"),
            progress=False
        )
        
        if df.empty:
            return None
        
        # Flatten multi-index columns if present
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        
        df = df.reset_index()
        return df
        
    except Exception as e:
        print(f"   ❌ Error fetching {symbol}: {e}")
        return None


# ============================================
# STEP 2: Calculate Technical Indicators
# ============================================

def calculate_indicators(df):
    """
    Calculates 15+ technical indicators on the price data.
    These are the same indicators professional traders use.
    
    Indicators explained:
    - RSI: Shows if stock is overbought (>70) or oversold (<30)
    - MACD: Shows trend direction and momentum
    - Bollinger Bands: Shows if price is at upper/lower extreme
    - Moving Averages: Shows trend (50-day and 200-day)
    - ADX: Shows trend strength (>25 = strong trend)
    - Stochastic: Another overbought/oversold indicator
    - ATR: Shows how volatile the stock is (used for stop-loss)
    - OBV: Shows if volume confirms the price move
    """
    
    close = df["Close"]
    high = df["High"]
    low = df["Low"]
    volume = df["Volume"]
    
    if TA_AVAILABLE:
        # ---- Trend Indicators ----
        df["SMA_20"] = SMAIndicator(close, window=20).sma_indicator()
        df["SMA_50"] = SMAIndicator(close, window=50).sma_indicator()
        df["SMA_200"] = SMAIndicator(close, window=200).sma_indicator()
        df["EMA_12"] = EMAIndicator(close, window=12).ema_indicator()
        df["EMA_26"] = EMAIndicator(close, window=26).ema_indicator()
        
        # MACD
        macd = MACD(close)
        df["MACD"] = macd.macd()
        df["MACD_Signal"] = macd.macd_signal()
        df["MACD_Hist"] = macd.macd_diff()
        
        # ADX (Trend Strength)
        adx = ADXIndicator(high, low, close)
        df["ADX"] = adx.adx()
        
        # ---- Momentum Indicators ----
        df["RSI"] = RSIIndicator(close, window=14).rsi()
        
        stoch = StochasticOscillator(high, low, close)
        df["Stoch_K"] = stoch.stoch()
        df["Stoch_D"] = stoch.stoch_signal()
        
        # ---- Volatility Indicators ----
        bb = BollingerBands(close)
        df["BB_Upper"] = bb.bollinger_hband()
        df["BB_Middle"] = bb.bollinger_mavg()
        df["BB_Lower"] = bb.bollinger_lband()
        df["BB_Width"] = bb.bollinger_wband()
        
        atr = AverageTrueRange(high, low, close)
        df["ATR"] = atr.average_true_range()
        
        # ---- Volume Indicators ----
        df["OBV"] = OnBalanceVolumeIndicator(close, volume).on_balance_volume()
        
    else:
        # Manual calculations (fallback)
        df["SMA_20"] = close.rolling(window=20).mean()
        df["SMA_50"] = close.rolling(window=50).mean()
        df["SMA_200"] = close.rolling(window=200).mean()
        
        # Manual RSI
        delta = close.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        df["RSI"] = 100 - (100 / (1 + rs))
        
        # Manual MACD
        ema12 = close.ewm(span=12).mean()
        ema26 = close.ewm(span=26).mean()
        df["MACD"] = ema12 - ema26
        df["MACD_Signal"] = df["MACD"].ewm(span=9).mean()
        df["MACD_Hist"] = df["MACD"] - df["MACD_Signal"]
    
    return df


# ============================================
# STEP 3: Generate Trading Signals
# ============================================

def generate_signals(df, symbol):
    """
    Analyzes all indicators and generates a trading signal.
    Uses a scoring system — each indicator votes BUY, SELL, or NEUTRAL.
    Final signal is based on majority vote.
    """
    
    if len(df) < 50:
        return {"signal": "INSUFFICIENT DATA", "score": 0}
    
    latest = df.iloc[-1]
    prev = df.iloc[-2]
    
    score = 0  # Positive = bullish, Negative = bearish
    signals = []
    
    price = latest["Close"]
    
    # ---- RSI Signal ----
    if "RSI" in df.columns and not pd.isna(latest.get("RSI")):
        rsi = latest["RSI"]
        if rsi < 30:
            score += 2
            signals.append(f"RSI ({rsi:.1f}): OVERSOLD — Strong buy signal")
        elif rsi < 40:
            score += 1
            signals.append(f"RSI ({rsi:.1f}): Near oversold — Moderate buy")
        elif rsi > 70:
            score -= 2
            signals.append(f"RSI ({rsi:.1f}): OVERBOUGHT — Sell signal")
        elif rsi > 60:
            score -= 1
            signals.append(f"RSI ({rsi:.1f}): Near overbought — Caution")
        else:
            signals.append(f"RSI ({rsi:.1f}): Neutral zone")
    
    # ---- MACD Signal ----
    if "MACD" in df.columns and "MACD_Signal" in df.columns:
        macd_val = latest.get("MACD", 0)
        macd_sig = latest.get("MACD_Signal", 0)
        prev_macd = prev.get("MACD", 0)
        prev_sig = prev.get("MACD_Signal", 0)
        
        if not pd.isna(macd_val) and not pd.isna(macd_sig):
            if prev_macd <= prev_sig and macd_val > macd_sig:
                score += 2
                signals.append("MACD: Bullish crossover — BUY signal")
            elif prev_macd >= prev_sig and macd_val < macd_sig:
                score -= 2
                signals.append("MACD: Bearish crossover — SELL signal")
            elif macd_val > macd_sig:
                score += 1
                signals.append("MACD: Above signal line — Bullish")
            else:
                score -= 1
                signals.append("MACD: Below signal line — Bearish")
    
    # ---- Moving Average Signal ----
    sma50 = latest.get("SMA_50")
    sma200 = latest.get("SMA_200")
    
    if not pd.isna(sma50) and not pd.isna(sma200):
        if sma50 > sma200:
            score += 1
            signals.append(f"Golden Cross: 50 SMA (₹{sma50:.0f}) > 200 SMA (₹{sma200:.0f}) — Bullish")
        else:
            score -= 1
            signals.append(f"Death Cross: 50 SMA (₹{sma50:.0f}) < 200 SMA (₹{sma200:.0f}) — Bearish")
    
    if not pd.isna(sma50):
        if price > sma50:
            score += 1
            signals.append(f"Price (₹{price:.0f}) above 50-SMA (₹{sma50:.0f}) — Bullish")
        else:
            score -= 1
            signals.append(f"Price (₹{price:.0f}) below 50-SMA (₹{sma50:.0f}) — Bearish")
    
    # ---- Bollinger Band Signal ----
    bb_upper = latest.get("BB_Upper")
    bb_lower = latest.get("BB_Lower")
    
    if not pd.isna(bb_upper) and not pd.isna(bb_lower):
        if price <= bb_lower:
            score += 2
            signals.append(f"Bollinger: Price at LOWER band (₹{bb_lower:.0f}) — Oversold, potential bounce")
        elif price >= bb_upper:
            score -= 2
            signals.append(f"Bollinger: Price at UPPER band (₹{bb_upper:.0f}) — Overbought, may pull back")
        else:
            signals.append(f"Bollinger: Price within bands")
    
    # ---- Volume Signal ----
    if "Volume" in df.columns:
        avg_vol = df["Volume"].tail(20).mean()
        today_vol = latest["Volume"]
        if today_vol > avg_vol * 1.5:
            signals.append(f"Volume SPIKE: {today_vol/avg_vol:.1f}x average — Confirms move")
            score += 1 if score > 0 else -1  # Confirms existing direction
    
    # ---- Support & Resistance ----
    recent = df.tail(60)
    support = recent["Low"].min()
    resistance = recent["High"].max()
    
    pct_from_support = ((price - support) / support) * 100
    pct_from_resistance = ((resistance - price) / price) * 100
    
    signals.append(f"Support: ₹{support:.0f} ({pct_from_support:.1f}% above)")
    signals.append(f"Resistance: ₹{resistance:.0f} ({pct_from_resistance:.1f}% below)")
    
    # ---- ADX (Trend Strength) ----
    adx_val = latest.get("ADX")
    if not pd.isna(adx_val) if adx_val is not None else False:
        if adx_val > 25:
            signals.append(f"ADX ({adx_val:.0f}): STRONG trend in place")
        else:
            signals.append(f"ADX ({adx_val:.0f}): Weak/no trend — Range-bound")
    
    # ---- ATR for Stop Loss ----
    atr_val = latest.get("ATR")
    if not pd.isna(atr_val) if atr_val is not None else False:
        suggested_sl = price - (2 * atr_val)
        signals.append(f"ATR-based Stop Loss: ₹{suggested_sl:.0f} (2x ATR = ₹{2*atr_val:.0f})")
    
    # ---- Final Signal ----
    if score >= 4:
        signal = "STRONG BUY"
    elif score >= 2:
        signal = "BUY"
    elif score >= 1:
        signal = "WEAK BUY"
    elif score <= -4:
        signal = "STRONG SELL"
    elif score <= -2:
        signal = "SELL"
    elif score <= -1:
        signal = "WEAK SELL"
    else:
        signal = "HOLD / NEUTRAL"
    
    return {
        "symbol": symbol.replace(".NS", ""),
        "price": round(price, 2),
        "signal": signal,
        "score": score,
        "details": signals,
        "support": round(support, 2),
        "resistance": round(resistance, 2),
        "rsi": round(latest.get("RSI", 0), 1) if not pd.isna(latest.get("RSI")) else None,
        "atr_sl": round(price - (2 * atr_val), 2) if (atr_val is not None and not pd.isna(atr_val)) else None,
    }


# ============================================
# STEP 4: Simple Backtest
# ============================================

def backtest_rsi_strategy(df, buy_threshold=35, sell_threshold=65):
    """
    Tests if the RSI strategy would have made money historically.
    Rules: Buy when RSI < buy_threshold, Sell when RSI > sell_threshold.
    """
    
    if "RSI" not in df.columns:
        return None
    
    trades = []
    position = None  # None = no position, dict = active trade
    
    for i in range(50, len(df)):
        row = df.iloc[i]
        rsi = row.get("RSI")
        price = row["Close"]
        date = row["Date"] if "Date" in df.columns else df.index[i]
        
        if pd.isna(rsi):
            continue
        
        # Buy signal
        if position is None and rsi < buy_threshold:
            position = {"buy_price": price, "buy_date": date}
        
        # Sell signal
        elif position is not None and rsi > sell_threshold:
            pnl_pct = ((price - position["buy_price"]) / position["buy_price"]) * 100
            trades.append({
                "buy_date": str(position["buy_date"])[:10],
                "buy_price": round(position["buy_price"], 2),
                "sell_date": str(date)[:10],
                "sell_price": round(price, 2),
                "pnl_pct": round(pnl_pct, 2),
            })
            position = None
    
    if not trades:
        return {"total_trades": 0, "message": "No trades triggered in this period"}
    
    wins = [t for t in trades if t["pnl_pct"] > 0]
    losses = [t for t in trades if t["pnl_pct"] <= 0]
    avg_pnl = sum(t["pnl_pct"] for t in trades) / len(trades)
    
    return {
        "total_trades": len(trades),
        "winning_trades": len(wins),
        "losing_trades": len(losses),
        "win_rate": round(len(wins) / len(trades) * 100, 1),
        "avg_return_per_trade": round(avg_pnl, 2),
        "best_trade": round(max(t["pnl_pct"] for t in trades), 2),
        "worst_trade": round(min(t["pnl_pct"] for t in trades), 2),
        "total_return": round(sum(t["pnl_pct"] for t in trades), 2),
        "recent_trades": trades[-3:],  # Last 3 trades
    }


# ============================================
# STEP 5: AI Trade Plan
# ============================================

def get_ai_trade_plan(signal_data, backtest_data=None):
    """
    AI generates a specific trade plan based on technical signals.
    """
    
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        return None
    
    signal_json = json.dumps(signal_data, indent=2, default=str)
    bt_text = ""
    if backtest_data:
        bt_text = f"\nBACKTEST RESULTS (RSI strategy, last 6 months):\n{json.dumps(backtest_data, indent=2, default=str)}\n"
    
    prompt = f"""You are a swing trading expert with 15 years of experience trading Indian stocks 
on NSE. You specialize in technical analysis and have a proven track record.

Here is the technical analysis for a stock:

{signal_json}
{bt_text}

Based on this data, provide a SPECIFIC trade plan:

📈 TRADE PLAN: {signal_data.get('symbol', 'STOCK')}
━━━━━━━━━━━━━━━━━━━━━━

🎯 SIGNAL: {signal_data.get('signal', 'N/A')}

📊 TECHNICAL SUMMARY:
[Summarize what the indicators are saying in 2-3 plain sentences]

🔵 IF SIGNAL IS BUY:
- Entry Price: ₹[specific price]
- Entry Strategy: [limit order? market order? scale in?]
- Stop Loss: ₹[specific price] ([X]% risk)
- Target 1: ₹[price] ([X]% upside) — Book 50% here
- Target 2: ₹[price] ([X]% upside) — Book remaining
- Holding period: [X days/weeks]
- Position size: [X]% of portfolio
- Risk-Reward ratio: [X:Y]

🔴 IF SIGNAL IS SELL:
- Exit strategy: [immediate? trailing stop? scale out?]
- Re-entry level: ₹[price to consider buying again]

⚠️ RISK MANAGEMENT:
- Maximum loss per trade: [amount or %]
- What could go wrong: [specific scenario]
- Hedge suggestion: [if any]

💡 SWING TRADER'S NOTE:
[One key insight a professional swing trader would add]

Be specific with numbers. Use the actual indicator values provided.
"""

    try:
        headers = {
            "x-api-key": api_key,
            "content-type": "application/json",
            "anthropic-version": "2023-06-01"
        }
        
        body = {
            "model": "claude-sonnet-4-20250514",
            "max_tokens": 1500,
            "messages": [{"role": "user", "content": prompt}]
        }
        
        response = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers=headers,
            json=body,
            timeout=60
        )
        
        if response.status_code == 200:
            return response.json()["content"][0]["text"]
        else:
            return None
            
    except:
        return None


# ============================================
# MAIN — Run Trading Analysis
# ============================================

def scan_watchlist():
    """Scans all stocks in watchlist and generates signals."""
    
    print()
    print("╔" + "═" * 58 + "╗")
    print("║" + " 📈 SWING TRADING STRATEGIST — Phase 4 ".center(58) + "║")
    print("║" + f" {datetime.now().strftime('%I:%M %p, %d %b %Y')} ".center(58) + "║")
    print("╚" + "═" * 58 + "╝")
    print()
    
    all_signals = []
    buy_signals = []
    sell_signals = []
    
    for symbol in WATCHLIST:
        clean = symbol.replace(".NS", "")
        print(f"━━━ Scanning {clean} ", end="")
        
        # Fetch data
        df = fetch_price_history(symbol)
        if df is None:
            print("— ❌ No data")
            continue
        
        # Calculate indicators
        df = calculate_indicators(df)
        
        # Generate signal
        signal = generate_signals(df, symbol)
        all_signals.append(signal)
        
        # Categorize
        icon = "🟢" if "BUY" in signal["signal"] else "🔴" if "SELL" in signal["signal"] else "⚪"
        print(f"— {icon} {signal['signal']} (Score: {signal['score']:+d})")
        
        if "BUY" in signal["signal"]:
            buy_signals.append(signal)
        elif "SELL" in signal["signal"]:
            sell_signals.append(signal)
        
        # Backtest
        signal["backtest"] = backtest_rsi_strategy(df)
    
    # ---- Summary ----
    print()
    print("=" * 55)
    print("📋 SIGNAL SUMMARY")
    print("=" * 55)
    
    if buy_signals:
        print()
        print("  🟢 BUY SIGNALS:")
        for s in sorted(buy_signals, key=lambda x: x["score"], reverse=True):
            print(f"    → {s['symbol']:<15} ₹{s['price']:<10} "
                  f"Signal: {s['signal']} | RSI: {s.get('rsi', 'N/A')} | "
                  f"SL: ₹{s.get('atr_sl', 'N/A')}")
    
    if sell_signals:
        print()
        print("  🔴 SELL SIGNALS:")
        for s in sorted(sell_signals, key=lambda x: x["score"]):
            print(f"    → {s['symbol']:<15} ₹{s['price']:<10} "
                  f"Signal: {s['signal']} | RSI: {s.get('rsi', 'N/A')}")
    
    neutral = [s for s in all_signals if "BUY" not in s["signal"] and "SELL" not in s["signal"]]
    if neutral:
        print()
        print("  ⚪ NEUTRAL / HOLD:")
        for s in neutral:
            print(f"    → {s['symbol']:<15} ₹{s['price']:<10}")
    
    # ---- AI Trade Plans for top signals ----
    print()
    top_signals = sorted(all_signals, key=lambda x: abs(x["score"]), reverse=True)[:3]
    
    for sig in top_signals:
        print(f"\n{'━' * 55}")
        print(f"  🤖 AI TRADE PLAN: {sig['symbol']}")
        print(f"{'━' * 55}")
        
        plan = get_ai_trade_plan(sig, sig.get("backtest"))
        if plan:
            print(plan)
        else:
            # Show basic plan without AI
            print(f"\n  Signal: {sig['signal']} (Score: {sig['score']:+d})")
            print(f"  Price: ₹{sig['price']}")
            print(f"  Support: ₹{sig['support']}")
            print(f"  Resistance: ₹{sig['resistance']}")
            if sig.get("atr_sl"):
                print(f"  Stop Loss (2x ATR): ₹{sig['atr_sl']}")
            print()
            for detail in sig["details"]:
                print(f"    • {detail}")
    
    # Save results
    try:
        results = [{
            "symbol": s["symbol"],
            "price": s["price"],
            "signal": s["signal"],
            "score": s["score"],
            "rsi": s.get("rsi"),
            "support": s.get("support"),
            "resistance": s.get("resistance"),
        } for s in all_signals]
        
        pd.DataFrame(results).to_csv("data/trading_signals.csv", index=False)
        print(f"\n💾 Signals saved to data/trading_signals.csv")
    except:
        pass
    
    print()
    print("⚠️ REMEMBER: Paper trade first! Don't risk real money")
    print("   until signals prove profitable over 4+ weeks.")


if __name__ == "__main__":
    scan_watchlist()
