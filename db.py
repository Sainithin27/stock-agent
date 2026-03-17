# ============================================
# db.py — Supabase Database Connector
# 
# Connects your entire agent to cloud storage.
# Every signal, trade, and report is saved forever.
#
# Usage in other files:
#   from db import db
#   db.save_signal({...})
#   db.save_trade({...})
#   db.get_trade_stats()
# ============================================

import os
import sys
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

try:
    from supabase import create_client, Client
except ImportError:
    print("❌ Run: pip install supabase")
    sys.exit(1)


class Database:
    def __init__(self):
        url = os.getenv("SUPABASE_URL")
        key = os.getenv("SUPABASE_KEY")
        
        if not url or not key:
            print("⚠️ Supabase not configured. Data will NOT be saved.")
            print("   Add SUPABASE_URL and SUPABASE_KEY to .env")
            self.client = None
            return
        
        try:
            self.client = create_client(url, key)
            print("✅ Connected to Supabase database")
        except Exception as e:
            print(f"❌ Supabase connection failed: {e}")
            self.client = None
    
    def is_connected(self):
        return self.client is not None
    
    # ============================================
    # SIGNALS — Store scanner results
    # ============================================
    
    def save_signal(self, signal):
        """Save a trade signal from the scanner."""
        if not self.client:
            return None
        try:
            data = {
                "symbol": signal.get("symbol", ""),
                "type": signal.get("type", ""),
                "quality": signal.get("quality", ""),
                "price": signal.get("price", 0),
                "target1": signal.get("target1", 0),
                "target2": signal.get("target2", 0),
                "stop_loss": signal.get("stop_loss", 0),
                "rsi": signal.get("rsi"),
                "rr_ratio": signal.get("rr_ratio", 0),
                "reasons": str(signal.get("patterns", [])),
            }
            result = self.client.table("signals").insert(data).execute()
            return result.data
        except Exception as e:
            print(f"  ⚠️ DB save signal error: {e}")
            return None
    
    def save_signals_batch(self, signals):
        """Save multiple signals at once."""
        if not self.client:
            return
        for s in signals:
            self.save_signal(s)
    
    def get_signals(self, limit=50, symbol=None):
        """Get recent signals."""
        if not self.client:
            return []
        try:
            query = self.client.table("signals").select("*").order("created_at", desc=True).limit(limit)
            if symbol:
                query = query.eq("symbol", symbol)
            result = query.execute()
            return result.data
        except Exception as e:
            print(f"  ⚠️ DB get signals error: {e}")
            return []
    
    def get_signals_by_date(self, date_str):
        """Get all signals from a specific date. Format: 2026-03-17"""
        if not self.client:
            return []
        try:
            result = self.client.table("signals") \
                .select("*") \
                .gte("created_at", f"{date_str}T00:00:00") \
                .lte("created_at", f"{date_str}T23:59:59") \
                .order("created_at", desc=True) \
                .execute()
            return result.data
        except Exception as e:
            print(f"  ⚠️ DB error: {e}")
            return []
    
    # ============================================
    # TRADES — Paper + real trade storage
    # ============================================
    
    def save_trade(self, trade):
        """Save a new trade (buy)."""
        if not self.client:
            return None
        try:
            data = {
                "symbol": trade.get("symbol", ""),
                "type": trade.get("type", "SWING"),
                "entry_price": trade.get("entry_price", 0),
                "qty": trade.get("qty", 0),
                "stop_loss": trade.get("stop_loss", 0),
                "target": trade.get("target", 0),
                "status": "OPEN",
                "source": trade.get("source", "telegram"),
            }
            result = self.client.table("trades").insert(data).execute()
            return result.data
        except Exception as e:
            print(f"  ⚠️ DB save trade error: {e}")
            return None
    
    def close_trade(self, trade_id, exit_price, pnl, pnl_pct, result_text):
        """Close an open trade (sell)."""
        if not self.client:
            return None
        try:
            data = {
                "exit_price": exit_price,
                "pnl": pnl,
                "pnl_pct": pnl_pct,
                "status": "CLOSED",
                "result": result_text,
                "exit_date": datetime.now().isoformat(),
            }
            result = self.client.table("trades").update(data).eq("id", trade_id).execute()
            return result.data
        except Exception as e:
            print(f"  ⚠️ DB close trade error: {e}")
            return None
    
    def get_open_trades(self):
        """Get all open trades."""
        if not self.client:
            return []
        try:
            result = self.client.table("trades") \
                .select("*") \
                .eq("status", "OPEN") \
                .order("entry_date", desc=True) \
                .execute()
            return result.data
        except Exception as e:
            print(f"  ⚠️ DB error: {e}")
            return []
    
    def get_closed_trades(self, limit=50):
        """Get closed trades history."""
        if not self.client:
            return []
        try:
            result = self.client.table("trades") \
                .select("*") \
                .eq("status", "CLOSED") \
                .order("exit_date", desc=True) \
                .limit(limit) \
                .execute()
            return result.data
        except Exception as e:
            print(f"  ⚠️ DB error: {e}")
            return []
    
    def get_trade_stats(self):
        """Calculate trading statistics from database."""
        if not self.client:
            return None
        try:
            result = self.client.table("trades") \
                .select("*") \
                .eq("status", "CLOSED") \
                .execute()
            
            closed = result.data
            if not closed:
                return {"total": 0, "message": "No closed trades yet"}
            
            total = len(closed)
            winners = [t for t in closed if t.get("pnl", 0) > 0]
            losers = [t for t in closed if t.get("pnl", 0) <= 0]
            
            total_pnl = sum(t.get("pnl", 0) for t in closed)
            total_profit = sum(t.get("pnl", 0) for t in winners)
            total_loss = sum(t.get("pnl", 0) for t in losers)
            
            win_rate = round(len(winners) / total * 100, 1) if total > 0 else 0
            avg_win = total_profit / len(winners) if winners else 0
            avg_loss = total_loss / len(losers) if losers else 0
            profit_factor = round(abs(total_profit / total_loss), 2) if total_loss != 0 else 999
            
            return {
                "total": total,
                "winners": len(winners),
                "losers": len(losers),
                "win_rate": win_rate,
                "total_pnl": round(total_pnl, 2),
                "avg_win": round(avg_win, 2),
                "avg_loss": round(avg_loss, 2),
                "profit_factor": profit_factor,
            }
        except Exception as e:
            print(f"  ⚠️ DB stats error: {e}")
            return None
    
    # ============================================
    # PORTFOLIO SNAPSHOTS — Daily P&L tracking
    # ============================================
    
    def save_portfolio_snapshot(self, invested, current_value, pnl, pnl_pct):
        """Save daily portfolio snapshot for P&L graph."""
        if not self.client:
            return None
        try:
            data = {
                "total_invested": invested,
                "current_value": current_value,
                "pnl": pnl,
                "pnl_pct": pnl_pct,
            }
            result = self.client.table("portfolio_snapshots").insert(data).execute()
            return result.data
        except Exception as e:
            print(f"  ⚠️ DB snapshot error: {e}")
            return None
    
    def get_portfolio_history(self, days=30):
        """Get portfolio snapshots for charting."""
        if not self.client:
            return []
        try:
            result = self.client.table("portfolio_snapshots") \
                .select("*") \
                .order("snapshot_date", desc=True) \
                .limit(days) \
                .execute()
            return result.data
        except Exception as e:
            print(f"  ⚠️ DB error: {e}")
            return []
    
    # ============================================
    # MACRO REPORTS
    # ============================================
    
    def save_macro_report(self, indices, report_text=""):
        """Save daily macro data."""
        if not self.client:
            return None
        try:
            data = {
                "nifty": indices.get("NIFTY 50", {}).get("price"),
                "nifty_change": indices.get("NIFTY 50", {}).get("change_pct"),
                "sensex": indices.get("SENSEX", {}).get("price"),
                "gold": indices.get("GOLD (USD/oz)", {}).get("price"),
                "oil": indices.get("CRUDE OIL (USD)", {}).get("price"),
                "usd_inr": indices.get("USD/INR", {}).get("price"),
                "report_text": report_text[:5000],
            }
            result = self.client.table("macro_reports").insert(data).execute()
            return result.data
        except Exception as e:
            print(f"  ⚠️ DB macro error: {e}")
            return None
    
    def get_macro_history(self, days=30):
        """Get macro report history."""
        if not self.client:
            return []
        try:
            result = self.client.table("macro_reports") \
                .select("*") \
                .order("created_at", desc=True) \
                .limit(days) \
                .execute()
            return result.data
        except Exception as e:
            return []
    
    # ============================================
    # ALERTS
    # ============================================
    
    def save_alert(self, symbol, target_price, direction):
        """Save a price alert."""
        if not self.client:
            return None
        try:
            data = {
                "symbol": symbol,
                "target_price": target_price,
                "direction": direction,
            }
            result = self.client.table("alerts").insert(data).execute()
            return result.data
        except Exception as e:
            return None
    
    def get_active_alerts(self):
        """Get all untriggered alerts."""
        if not self.client:
            return []
        try:
            result = self.client.table("alerts") \
                .select("*") \
                .eq("triggered", False) \
                .execute()
            return result.data
        except Exception as e:
            return []
    
    def trigger_alert(self, alert_id):
        """Mark an alert as triggered."""
        if not self.client:
            return
        try:
            self.client.table("alerts") \
                .update({"triggered": True}) \
                .eq("id", alert_id) \
                .execute()
        except:
            pass


# ============================================
# GLOBAL INSTANCE — import this in other files
# ============================================

db = Database()
