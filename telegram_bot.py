# ============================================
# telegram_bot.py — Your Stock Agent on Telegram
#
# Control your entire AI trading system from your phone.
#
# Commands:
#   /start        — Welcome + command list
#   /scan         — Run quality scanner (BTST + Swing)
#   /btst         — BTST signals only
#   /swing        — Swing signals only
#   /portfolio    — Your Groww holdings + P&L
#   /overview     — Portfolio health check
#   /buy          — Log a paper trade
#   /sell         — Close a paper trade
#   /trades       — Open paper trades
#   /stats        — Paper trading statistics
#   /macro        — Daily macro digest
#   /price SYMBOL — Get live price of any stock
#   /alert        — Set price alerts
#   /help         — All commands
#
# Run: python telegram_bot.py
#
# Install: pip install python-telegram-bot yfinance ta feedparser
# ============================================

import os
import sys
import json
import asyncio
import logging
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()

# Telegram imports
try:
    from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
    from telegram.ext import (
        Application, CommandHandler, CallbackQueryHandler,
        MessageHandler, ContextTypes, filters
    )
    from telegram.constants import ParseMode
except ImportError:
    print("❌ Install telegram library:")
    print("   pip install python-telegram-bot")
    sys.exit(1)

import yfinance as yf
import pandas as pd
from db import db

# ============================================
# CONFIG
# ============================================

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

if not BOT_TOKEN:
    print("❌ TELEGRAM_BOT_TOKEN not found in .env")
    print("   Add: TELEGRAM_BOT_TOKEN=your_token_here")
    sys.exit(1)

# Logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger(__name__)

# Paper trades file
TRADES_FILE = "data/paper_trades.json"
ALERTS_FILE = "data/price_alerts.json"

STARTING_CAPITAL = 100000


# ============================================
# HELPER FUNCTIONS
# ============================================

def load_trades():
    if os.path.exists(TRADES_FILE):
        with open(TRADES_FILE, "r") as f:
            return json.load(f)
    return {"capital": STARTING_CAPITAL, "open": [], "closed": []}

def save_trades(data):
    os.makedirs("data", exist_ok=True)
    with open(TRADES_FILE, "w") as f:
        json.dump(data, f, indent=2)

def load_alerts():
    if os.path.exists(ALERTS_FILE):
        with open(ALERTS_FILE, "r") as f:
            return json.load(f)
    return []

def save_alerts(alerts):
    os.makedirs("data", exist_ok=True)
    with open(ALERTS_FILE, "w") as f:
        json.dump(alerts, f, indent=2)

def get_live_price(symbol):
    """Get live price from Yahoo Finance."""
    try:
        sym = symbol.upper()
        if not sym.endswith(".NS"):
            sym += ".NS"
        stock = yf.Ticker(sym)
        info = stock.info
        price = info.get("currentPrice", info.get("regularMarketPrice"))
        name = info.get("shortName", sym)
        change = info.get("regularMarketChangePercent", 0)
        high = info.get("dayHigh", 0)
        low = info.get("dayLow", 0)
        vol = info.get("volume", 0)
        return {
            "symbol": sym.replace(".NS", ""),
            "name": name,
            "price": price,
            "change_pct": round(change, 2) if change else 0,
            "high": high,
            "low": low,
            "volume": vol,
        }
    except:
        return None

def is_authorized(update):
    """Check if the message is from the authorized user."""
    if CHAT_ID:
        return str(update.effective_chat.id) == str(CHAT_ID)
    return True  # If no CHAT_ID set, allow all


# ============================================
# COMMAND: /start
# ============================================

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        await update.message.reply_text("⛔ Unauthorized.")
        return

    msg = """🤖 *Stock Agent is Online\\!*

Your AI\\-powered trading assistant is ready\\.

*📊 Scanning*
/scan \\— Quality scan \\(BTST \\+ Swing\\)
/btst \\— BTST signals only
/swing \\— Swing signals only

*💼 Portfolio*
/portfolio \\— Groww holdings
/overview \\— Portfolio health

*📝 Paper Trading*
/buy SYMBOL PRICE QTY SL TARGET
/sell SYMBOL PRICE
/trades \\— Open positions
/stats \\— Win rate \\& P\\&L

*📰 Research*
/macro \\— Daily market digest
/price SYMBOL \\— Live stock price

*🔔 Alerts*
/alert SYMBOL PRICE \\— Set price alert
/alerts \\— View active alerts

/help \\— Show all commands"""

    await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN_V2)


# ============================================
# COMMAND: /help
# ============================================

async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return

    msg = """📋 *All Commands:*

🔍 `/scan` — Full quality scanner
🔥 `/btst` — BTST trades only
📈 `/swing` — Swing trades only
💼 `/portfolio` — Your Groww holdings
📊 `/overview` — Portfolio health check
💰 `/price RELIANCE` — Live price
📰 `/macro` — Macro analysis

📝 *Paper Trading:*
`/buy BSE 2973 3 2845 3134` — Buy 3 BSE @ ₹2973, SL ₹2845, Target ₹3134
`/sell BSE 3100` — Sell BSE @ ₹3100
`/trades` — Open trades
`/history` — Closed trades
`/stats` — Performance stats

🔔 *Alerts:*
`/alert RELIANCE 2500` — Alert when RELIANCE hits ₹2500
`/alerts` — View alerts
`/clearalerts` — Remove all alerts"""

    await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)


# ============================================
# COMMAND: /price SYMBOL
# ============================================

async def cmd_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return

    if not context.args:
        await update.message.reply_text("Usage: `/price RELIANCE`", parse_mode=ParseMode.MARKDOWN)
        return

    symbol = context.args[0].upper()
    await update.message.reply_text(f"🔍 Fetching {symbol}...")

    data = get_live_price(symbol)
    if data and data["price"]:
        icon = "🟢" if data["change_pct"] >= 0 else "🔴"
        sign = "+" if data["change_pct"] >= 0 else ""
        msg = f"""{icon} *{data['symbol']}* — {data['name']}

💰 Price: ₹{data['price']:,.2f} ({sign}{data['change_pct']}%)
📈 High: ₹{data['high']:,.2f}
📉 Low: ₹{data['low']:,.2f}
📊 Volume: {data['volume']:,}"""
        await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)
    else:
        await update.message.reply_text(f"❌ Could not fetch {symbol}. Check the symbol.")


# ============================================
# COMMAND: /scan, /btst, /swing
# ============================================

async def cmd_scan(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return
    await _run_scanner(update, "all")

async def cmd_btst(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return
    await _run_scanner(update, "btst")

async def cmd_swing(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return
    await _run_scanner(update, "swing")

async def _run_scanner(update, mode):
    mode_name = {"all": "Full", "btst": "BTST", "swing": "Swing"}[mode]
    await update.message.reply_text(
        f"🔍 Running {mode_name} scanner...\n"
        f"Scanning 100+ stocks through 5 quality layers.\n"
        f"This takes 3-5 minutes. Please wait..."
    )

    try:
        # Run scanner in a thread to not block the bot
        loop = asyncio.get_event_loop()
        trades = await loop.run_in_executor(None, _execute_scanner, mode)

        if not trades:
            await update.message.reply_text(
                "🔍 No trades passed all 5 quality layers today.\n"
                "Patience is a trade too — cash is a position!"
            )
            return

        # Save signals to database
        if db.is_connected():
            db.save_signals_batch(trades)

        # Send each trade
        for i, t in enumerate(trades[:5], 1):
            type_icon = "🔥" if t["type"] == "BTST" else "📈"
            grade_icon = "⭐" if t["quality"] == "A+" else "🟢" if t["quality"] in ["A", "B+"] else "🟡"

            rr = t.get("rr_ratio", 0)
            reward_pct = t.get("reward_pct", 0)
            risk_pct = t.get("risk_pct", 0)
            t2_pct = round((t.get('target2', t['price']) - t['price']) / t['price'] * 100, 1)

            msg = f"""{type_icon} *#{i} {t['type']}: {t['symbol']}* @ ₹{t['price']}
{grade_icon} Quality: {t['quality']} ({t['layers']} layers agree)

💰 *Trade Plan:*
   Entry: ₹{t['entry']}
   Target 1: ₹{t['target1']} (+{reward_pct}%)
   Target 2: ₹{t['target2']} (+{t2_pct}%)
   Stop Loss: ₹{t['stop_loss']} (-{risk_pct}%)
   R:R = 1:{rr}
   Hold: {t['hold']}

📊 RSI: {t.get('rsi', '-')} | Vol: {t.get('vol_ratio', '-')}x | Weekly: {t.get('weekly_trend', '?')}
📰 Sentiment: {t.get('sentiment', 'N/A')}"""

            if t.get("patterns"):
                msg += f"\n📐 Patterns: {', '.join(t['patterns'][:3])}"

            # Add reasons
            reasons = t.get("signals", [])[:3]
            if reasons:
                msg += "\n\n🔍 *Why:*"
                for sig in reasons:
                    indicator, detail, verdict, pts = sig
                    r_icon = "🟢" if pts > 0 else "🔴" if pts < 0 else "⚪"
                    msg += f"\n   {r_icon} [{indicator}] {detail}"

            # Quick buy button
            msg += f"\n\n📝 To paper buy: `/buy {t['symbol']} {t['price']} 10 {t['stop_loss']} {t['target1']}`"

            await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)

        # Summary
        summary = "📋 *Summary:*\n"
        for i, t in enumerate(trades[:5], 1):
            summary += f"{i}. {t['quality']} {t['type']} {t['symbol']} ₹{t['price']} → ₹{t['target1']} (SL: ₹{t['stop_loss']})\n"

        await update.message.reply_text(summary, parse_mode=ParseMode.MARKDOWN)

    except Exception as e:
        await update.message.reply_text(f"❌ Scanner error: {str(e)[:200]}")


def _execute_scanner(mode):
    """Runs the scanner (called in executor thread)."""
    try:
        from realtime_scanner import run_scanner
        # Capture the output
        import io
        from contextlib import redirect_stdout
        f = io.StringIO()
        with redirect_stdout(f):
            trades = run_scanner(mode)
        return trades
    except Exception as e:
        logger.error(f"Scanner error: {e}")
        return []


# ============================================
# COMMAND: /buy SYMBOL PRICE QTY SL TARGET
# ============================================

async def cmd_buy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return

    if len(context.args) < 5:
        await update.message.reply_text(
            "Usage: `/buy SYMBOL PRICE QTY STOPLOSS TARGET`\n"
            "Example: `/buy BSE 2973 3 2845 3134`",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    try:
        symbol = context.args[0].upper()
        price = float(context.args[1])
        qty = int(context.args[2])
        sl = float(context.args[3])
        target = float(context.args[4])
    except (ValueError, IndexError):
        await update.message.reply_text("❌ Invalid format. Use: `/buy BSE 2973 3 2845 3134`", parse_mode=ParseMode.MARKDOWN)
        return

    data = load_trades()
    cost = price * qty
    available = data["capital"] - sum(t["entry_price"] * t["qty"] for t in data["open"])

    if cost > available:
        await update.message.reply_text(
            f"❌ Not enough capital!\n"
            f"Need: ₹{cost:,.0f} | Available: ₹{available:,.0f}"
        )
        return

    risk_pct = round(abs(price - sl) / price * 100, 2)
    reward_pct = round(abs(target - price) / price * 100, 2)
    rr = round(reward_pct / risk_pct, 1) if risk_pct > 0 else 0

    trade = {
        "id": len(data["open"]) + len(data["closed"]) + 1,
        "symbol": symbol,
        "type": "BTST" if (target - price) / price < 0.03 else "SWING",
        "entry_price": price,
        "qty": qty,
        "stop_loss": sl,
        "target": target,
        "risk_pct": risk_pct,
        "reward_pct": reward_pct,
        "rr_ratio": rr,
        "cost": cost,
        "entry_date": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "source": "telegram",
        "reason": "Telegram order",
        "status": "OPEN",
    }

    data["open"].append(trade)
    save_trades(data)

    # Save to Supabase
    if db.is_connected():
        db.save_trade(trade)

    msg = f"""✅ *Paper Trade Logged!*

📊 {symbol}
💰 BUY {qty} shares @ ₹{price}
🎯 Target: ₹{target} (+{reward_pct}%)
🛑 Stop Loss: ₹{sl} (-{risk_pct}%)
⚖️ Risk:Reward = 1:{rr}
💵 Invested: ₹{cost:,.0f}

Open trades: {len(data['open'])}"""

    await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)


# ============================================
# COMMAND: /sell SYMBOL PRICE
# ============================================

async def cmd_sell(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return

    if len(context.args) < 2:
        # Show open trades
        data = load_trades()
        if not data["open"]:
            await update.message.reply_text("ℹ️ No open trades to close.")
            return

        msg = "📂 *Open Trades:*\n\n"
        for t in data["open"]:
            msg += f"• {t['symbol']} — {t['qty']} shares @ ₹{t['entry_price']}\n"
        msg += "\nTo sell: `/sell SYMBOL EXITPRICE`\nExample: `/sell BSE 3100`"
        await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)
        return

    try:
        symbol = context.args[0].upper()
        exit_price = float(context.args[1])
    except (ValueError, IndexError):
        await update.message.reply_text("Usage: `/sell BSE 3100`", parse_mode=ParseMode.MARKDOWN)
        return

    data = load_trades()

    # Find the trade
    trade_idx = None
    for i, t in enumerate(data["open"]):
        if t["symbol"] == symbol:
            trade_idx = i
            break

    if trade_idx is None:
        await update.message.reply_text(f"❌ No open trade found for {symbol}")
        return

    trade = data["open"].pop(trade_idx)

    pnl = (exit_price - trade["entry_price"]) * trade["qty"]
    pnl_pct = round((exit_price - trade["entry_price"]) / trade["entry_price"] * 100, 2)

    hit_target = exit_price >= trade["target"]
    hit_sl = exit_price <= trade["stop_loss"]

    if hit_target:
        result = "TARGET HIT ✅"
    elif hit_sl:
        result = "STOP LOSS HIT ❌"
    elif pnl > 0:
        result = "PROFIT 🟢"
    else:
        result = "LOSS 🔴"

    entry_dt = datetime.strptime(trade["entry_date"], "%Y-%m-%d %H:%M")
    hold_days = (datetime.now() - entry_dt).days

    trade["exit_price"] = exit_price
    trade["exit_date"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    trade["pnl"] = round(pnl, 2)
    trade["pnl_pct"] = pnl_pct
    trade["result"] = result
    trade["hold_days"] = hold_days
    trade["status"] = "CLOSED"

    data["closed"].append(trade)
    data["capital"] += pnl
    save_trades(data)

    # Save to Supabase
    if db.is_connected():
        db.save_trade({
            "symbol": trade["symbol"],
            "type": trade.get("type", ""),
            "entry_price": trade["entry_price"],
            "qty": trade["qty"],
            "stop_loss": trade["stop_loss"],
            "target": trade["target"],
            "source": "telegram",
        })

    icon = "🟢" if pnl > 0 else "🔴"
    sign = "+" if pnl > 0 else ""

    msg = f"""{icon} *Trade Closed — {result}*

📊 {trade['symbol']}
💰 Buy: ₹{trade['entry_price']} → Sell: ₹{exit_price}
{icon} P&L: {sign}₹{pnl:,.2f} ({sign}{pnl_pct}%)
⏱ Held: {hold_days} days
💵 Capital: ₹{data['capital']:,.2f}"""

    await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)


# ============================================
# COMMAND: /trades (open positions)
# ============================================

async def cmd_trades(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return

    data = load_trades()

    if not data["open"]:
        await update.message.reply_text("ℹ️ No open trades. Use /scan to find signals!")
        return

    available = data["capital"] - sum(t["entry_price"] * t["qty"] for t in data["open"])
    invested = sum(t["entry_price"] * t["qty"] for t in data["open"])

    msg = f"""📂 *Open Trades ({len(data['open'])})*

💵 Capital: ₹{data['capital']:,.0f}
📊 Invested: ₹{invested:,.0f}
💸 Available: ₹{available:,.0f}
"""

    for t in data["open"]:
        entry_dt = datetime.strptime(t["entry_date"], "%Y-%m-%d %H:%M")
        days = (datetime.now() - entry_dt).days
        msg += f"\n• *{t['symbol']}* — {t['qty']} @ ₹{t['entry_price']}"
        msg += f"\n   SL: ₹{t['stop_loss']} | Target: ₹{t['target']} | Day {days}"

    msg += f"\n\nTo close: `/sell SYMBOL PRICE`"
    await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)


# ============================================
# COMMAND: /history
# ============================================

async def cmd_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return

    data = load_trades()

    if not data["closed"]:
        await update.message.reply_text("ℹ️ No closed trades yet.")
        return

    msg = "📜 *Trade History:*\n\n"
    for t in data["closed"][-10:]:  # Last 10
        icon = "🟢" if t["pnl"] > 0 else "🔴"
        sign = "+" if t["pnl"] > 0 else ""
        msg += f"{icon} {t['symbol']} — {sign}₹{t['pnl']:,.0f} ({sign}{t['pnl_pct']}%) — {t.get('hold_days', 0)}d\n"

    await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)


# ============================================
# COMMAND: /stats
# ============================================

async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return

    data = load_trades()
    closed = data["closed"]

    if not closed:
        await update.message.reply_text("ℹ️ Need at least 1 closed trade for stats. Start trading!")
        return

    total = len(closed)
    winners = [t for t in closed if t["pnl"] > 0]
    losers = [t for t in closed if t["pnl"] <= 0]
    win_rate = round(len(winners) / total * 100, 1)

    total_pnl = sum(t["pnl"] for t in closed)
    total_profit = sum(t["pnl"] for t in winners) if winners else 0
    total_loss = sum(t["pnl"] for t in losers) if losers else 0

    avg_win = total_profit / len(winners) if winners else 0
    avg_loss = total_loss / len(losers) if losers else 0
    profit_factor = round(abs(total_profit / total_loss), 2) if total_loss != 0 else 999

    icon = "🟢" if total_pnl > 0 else "🔴"
    sign = "+" if total_pnl > 0 else ""
    ret = round(total_pnl / STARTING_CAPITAL * 100, 1)

    if win_rate >= 60:
        verdict = "⭐ EXCELLENT — Ready for real trading!"
    elif win_rate >= 50:
        verdict = "🟢 GOOD — Keep going, build more data"
    elif win_rate >= 40:
        verdict = "🟡 AVERAGE — Review your losing trades"
    else:
        verdict = "🔴 NEEDS WORK — Don't use real money yet"

    msg = f"""📊 *Paper Trading Stats*

{icon} *P&L: {sign}₹{total_pnl:,.0f} ({sign}{ret}%)*
💵 Capital: ₹{data['capital']:,.0f}

🎯 Total Trades: {total}
🟢 Winners: {len(winners)} ({win_rate}%)
🔴 Losers: {len(losers)} ({100-win_rate:.1f}%)

💰 Avg Win: +₹{avg_win:,.0f}
💀 Avg Loss: ₹{avg_loss:,.0f}
⚖️ Profit Factor: {profit_factor}

{verdict}"""

    if total >= 20 and win_rate >= 55 and profit_factor >= 1.5:
        msg += "\n\n✅ *Your stats meet the criteria for real trading!*"
    elif total < 20:
        msg += f"\n\n📌 Need {20-total} more trades for reliable stats."

    await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)


# ============================================
# COMMAND: /overview
# ============================================

async def cmd_overview(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return

    await update.message.reply_text("📊 Fetching portfolio overview...")

    try:
        from phase2_stock_analyst import MY_STOCKS, PORTFOLIO_SUMMARY

        pnl = PORTFOLIO_SUMMARY['unrealised_pnl']
        pnl_pct = round(pnl / PORTFOLIO_SUMMARY['total_invested'] * 100, 1)
        icon = "🟢" if pnl >= 0 else "🔴"
        sign = "+" if pnl >= 0 else ""

        winners = sorted([s for s in MY_STOCKS if s["pnl_pct"] > 0], key=lambda x: -x["pnl_pct"])
        losers = sorted([s for s in MY_STOCKS if s["pnl_pct"] <= 0], key=lambda x: x["pnl_pct"])

        msg = f"""📊 *Portfolio Overview*

💼 Invested: ₹{PORTFOLIO_SUMMARY['total_invested']:,.0f}
📈 Current: ₹{PORTFOLIO_SUMMARY['current_value']:,.0f}
{icon} P&L: {sign}₹{pnl:,.0f} ({sign}{pnl_pct}%)

🟢 Profitable: {len(winners)} | 🔴 Loss: {len(losers)}

*🏆 Top Winners:*"""

        for s in winners[:5]:
            msg += f"\n   🟢 {s['name'][:20]} {s['pnl_pct']:+.1f}%"

        msg += "\n\n*💀 Top Losers:*"
        for s in losers[:5]:
            msg += f"\n   🔴 {s['name'][:20]} {s['pnl_pct']:+.1f}%"

        await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)

    except Exception as e:
        await update.message.reply_text(f"❌ Error: {str(e)[:200]}")


# ============================================
# COMMAND: /macro
# ============================================

async def cmd_macro(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return

    await update.message.reply_text("🌍 Fetching global indices and news...\nThis takes 1-2 minutes...")

    try:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, _fetch_macro_data)

        if result:
            # Split long messages
            for i in range(0, len(result), 4000):
                await update.message.reply_text(result[i:i+4000])
        else:
            await update.message.reply_text("⚠️ Could not fetch macro data.")
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {str(e)[:200]}")

def _fetch_macro_data():
    """Fetch indices data."""
    try:
        indices = {
            "NIFTY 50": "^NSEI", "SENSEX": "^BSESN", "S&P 500": "^GSPC",
            "NASDAQ": "^IXIC", "GOLD": "GC=F", "CRUDE OIL": "CL=F", "USD/INR": "USDINR=X",
        }

        msg = f"🌍 *Market Snapshot* — {datetime.now().strftime('%d %b %Y %I:%M %p')}\n\n"

        for name, ticker in indices.items():
            try:
                data = yf.Ticker(ticker)
                hist = data.history(period="2d")
                if len(hist) >= 1:
                    price = hist["Close"].iloc[-1]
                    if len(hist) >= 2:
                        prev = hist["Close"].iloc[-2]
                        chg = round((price - prev) / prev * 100, 2)
                    else:
                        chg = 0
                    icon = "🟢" if chg >= 0 else "🔴"
                    sign = "+" if chg >= 0 else ""
                    msg += f"{icon} *{name}*: {price:,.2f} ({sign}{chg}%)\n"
            except:
                pass

        return msg

    except Exception as e:
        return None


# ============================================
# COMMAND: /alert SYMBOL PRICE
# ============================================

async def cmd_alert(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return

    if len(context.args) < 2:
        await update.message.reply_text(
            "Usage: `/alert RELIANCE 2500`\n"
            "You'll be notified when RELIANCE hits ₹2500",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    try:
        symbol = context.args[0].upper()
        target_price = float(context.args[1])
    except ValueError:
        await update.message.reply_text("❌ Invalid price.")
        return

    # Get current price to determine direction
    data = get_live_price(symbol)
    if not data or not data["price"]:
        await update.message.reply_text(f"❌ Could not fetch {symbol}")
        return

    direction = "above" if target_price > data["price"] else "below"

    alerts = load_alerts()
    alerts.append({
        "symbol": symbol,
        "target_price": target_price,
        "current_price": data["price"],
        "direction": direction,
        "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "triggered": False,
    })
    save_alerts(alerts)

    await update.message.reply_text(
        f"🔔 *Alert Set!*\n\n"
        f"📊 {symbol}\n"
        f"Current: ₹{data['price']:,.2f}\n"
        f"Alert when: {direction} ₹{target_price:,.2f}\n\n"
        f"I'll notify you when it hits!",
        parse_mode=ParseMode.MARKDOWN
    )


async def cmd_alerts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return

    alerts = load_alerts()
    active = [a for a in alerts if not a["triggered"]]

    if not active:
        await update.message.reply_text("ℹ️ No active alerts. Set one: `/alert RELIANCE 2500`", parse_mode=ParseMode.MARKDOWN)
        return

    msg = "🔔 *Active Alerts:*\n\n"
    for a in active:
        msg += f"• {a['symbol']} — alert when {a['direction']} ₹{a['target_price']:,.0f} (now: ₹{a['current_price']:,.0f})\n"

    await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)


async def cmd_clearalerts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return
    save_alerts([])
    await update.message.reply_text("✅ All alerts cleared.")


# ============================================
# ALERT CHECKER (runs every 5 minutes)
# ============================================

async def check_alerts(context: ContextTypes.DEFAULT_TYPE):
    """Background job that checks price alerts."""
    alerts = load_alerts()
    if not alerts:
        return

    updated = False
    for alert in alerts:
        if alert["triggered"]:
            continue

        data = get_live_price(alert["symbol"])
        if not data or not data["price"]:
            continue

        triggered = False
        if alert["direction"] == "above" and data["price"] >= alert["target_price"]:
            triggered = True
        elif alert["direction"] == "below" and data["price"] <= alert["target_price"]:
            triggered = True

        if triggered:
            alert["triggered"] = True
            updated = True

            msg = (
                f"🔔 *ALERT TRIGGERED!*\n\n"
                f"📊 *{alert['symbol']}* hit ₹{data['price']:,.2f}\n"
                f"Your alert: {alert['direction']} ₹{alert['target_price']:,.2f}\n\n"
                f"Check: `/price {alert['symbol']}`"
            )

            if CHAT_ID:
                await context.bot.send_message(
                    chat_id=CHAT_ID, text=msg, parse_mode=ParseMode.MARKDOWN
                )

    if updated:
        save_alerts(alerts)


# ============================================
# STOP-LOSS & TARGET CHECKER
# ============================================

async def check_open_trades(context: ContextTypes.DEFAULT_TYPE):
    """Background job that monitors open paper trades."""
    data = load_trades()
    if not data["open"]:
        return

    for trade in data["open"]:
        price_data = get_live_price(trade["symbol"])
        if not price_data or not price_data["price"]:
            continue

        current = price_data["price"]

        # Check stop-loss (within 1%)
        if current <= trade["stop_loss"] * 1.01:
            pnl_pct = round((current - trade["entry_price"]) / trade["entry_price"] * 100, 2)
            msg = (
                f"🚨 *STOP-LOSS WARNING!*\n\n"
                f"📊 *{trade['symbol']}* is near your SL!\n"
                f"Current: ₹{current:,.2f}\n"
                f"Stop Loss: ₹{trade['stop_loss']}\n"
                f"P&L: {pnl_pct:+.1f}%\n\n"
                f"Exit now: `/sell {trade['symbol']} {current}`"
            )
            if CHAT_ID:
                await context.bot.send_message(
                    chat_id=CHAT_ID, text=msg, parse_mode=ParseMode.MARKDOWN
                )

        # Check target (within 1%)
        elif current >= trade["target"] * 0.99:
            pnl_pct = round((current - trade["entry_price"]) / trade["entry_price"] * 100, 2)
            msg = (
                f"🎯 *TARGET APPROACHING!*\n\n"
                f"📊 *{trade['symbol']}* is near target!\n"
                f"Current: ₹{current:,.2f}\n"
                f"Target: ₹{trade['target']}\n"
                f"P&L: +{pnl_pct:.1f}%\n\n"
                f"Book profit: `/sell {trade['symbol']} {current}`"
            )
            if CHAT_ID:
                await context.bot.send_message(
                    chat_id=CHAT_ID, text=msg, parse_mode=ParseMode.MARKDOWN
                )


# ============================================
# PORTFOLIO DROP ALERT
# ============================================

async def check_portfolio_alerts(context: ContextTypes.DEFAULT_TYPE):
    """Alerts if any holding drops significantly."""
    try:
        from phase2_stock_analyst import MY_STOCKS

        for stock in MY_STOCKS:
            if stock["pnl_pct"] <= -50:
                # Already very deep loss, only alert once a week
                pass
            elif stock["pnl_pct"] <= -10:
                data = get_live_price(stock["symbol"].replace(".NS", ""))
                if data and data["change_pct"] and data["change_pct"] <= -3:
                    msg = (
                        f"🔴 *Portfolio Alert!*\n\n"
                        f"📊 {stock['name']} dropped {data['change_pct']}% today\n"
                        f"Overall P&L: {stock['pnl_pct']:+.1f}%\n\n"
                        f"Check: `/price {stock['symbol'].replace('.NS', '')}`"
                    )
                    if CHAT_ID:
                        await context.bot.send_message(
                            chat_id=CHAT_ID, text=msg, parse_mode=ParseMode.MARKDOWN
                        )
    except:
        pass


# ============================================
# UNKNOWN COMMAND
# ============================================

async def unknown(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return
    await update.message.reply_text("❓ Unknown command. Type /help for all commands.")


# ============================================
# MAIN — Start the bot
# ============================================

def main():
    print()
    print("╔" + "═" * 48 + "╗")
    print("║" + " 🤖 Stock Agent Telegram Bot ".center(48) + "║")
    print("║" + f" {datetime.now().strftime('%I:%M %p, %d %b %Y')} ".center(48) + "║")
    print("╚" + "═" * 48 + "╝")
    print()
    print("  Bot is starting...")
    print(f"  Token: {BOT_TOKEN[:15]}..." if BOT_TOKEN else "  ❌ No token!")
    print(f"  Chat ID: {CHAT_ID}" if CHAT_ID else "  ⚠️ No chat ID (all users allowed)")
    print()

    # Build the bot
    app = Application.builder().token(BOT_TOKEN).build()

    # Add command handlers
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

    # Unknown commands
    app.add_handler(MessageHandler(filters.COMMAND, unknown))

    # Background jobs (check during market hours)
    job_queue = app.job_queue
    if job_queue:
        # Check price alerts every 5 minutes
        job_queue.run_repeating(check_alerts, interval=300, first=60)
        # Check open trades every 10 minutes
        job_queue.run_repeating(check_open_trades, interval=600, first=120)
        # Check portfolio alerts every 30 minutes
        job_queue.run_repeating(check_portfolio_alerts, interval=1800, first=300)
        print("  ✅ Background monitors active:")
        print("     • Price alerts: every 5 min")
        print("     • Trade SL/Target: every 10 min")
        print("     • Portfolio alerts: every 30 min")

    print()
    print("  ✅ Bot is ONLINE! Open Telegram and send /start")
    print("  Press Ctrl+C to stop")
    print()

    # Start the bot
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
