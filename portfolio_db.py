"""
portfolio_db.py — Supabase-backed portfolio management + Groww sync.

Supabase table needed (run this SQL in Supabase SQL editor):
  CREATE TABLE IF NOT EXISTS portfolio (
    id SERIAL PRIMARY KEY,
    symbol TEXT NOT NULL,
    name TEXT,
    qty INTEGER DEFAULT 0,
    avg_price DECIMAL(10,2),
    last_updated TIMESTAMP DEFAULT NOW(),
    source TEXT DEFAULT 'manual'
  );

  CREATE TABLE IF NOT EXISTS recommendations (
    id SERIAL PRIMARY KEY,
    date DATE DEFAULT CURRENT_DATE,
    symbol TEXT,
    entry_price DECIMAL(10,2),
    sl DECIMAL(10,2),
    target1 DECIMAL(10,2),
    target2 DECIMAL(10,2),
    trade_type TEXT,
    score INTEGER,
    reasons TEXT,
    outcome_price DECIMAL(10,2),
    outcome_date DATE,
    outcome TEXT,
    return_pct DECIMAL(6,2),
    created_at TIMESTAMP DEFAULT NOW()
  );
"""

import os
import json
import logging
import time
from datetime import datetime, date
import requests

logger = logging.getLogger(__name__)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

SUPABASE_OK = bool(SUPABASE_URL and SUPABASE_KEY)

def _headers():
    return {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }

# ── PORTFOLIO CRUD ────────────────────────────────────────────────

def get_portfolio():
    """Fetch all portfolio holdings from Supabase. Returns list of dicts."""
    if not SUPABASE_OK:
        return []
    try:
        resp = requests.get(
            f"{SUPABASE_URL}/rest/v1/portfolio?select=*&qty=gt.0",
            headers=_headers(), timeout=10
        )
        if resp.status_code == 200:
            return resp.json()
        return []
    except Exception as e:
        logger.error(f"Portfolio fetch error: {e}")
        return []


def upsert_holding(symbol, name, qty, avg_price, source="manual"):
    """Add or update a holding. If qty=0, marks as exited."""
    if not SUPABASE_OK:
        return False
    try:
        payload = {
            "symbol": symbol.upper().replace(".NS", ""),
            "name": name,
            "qty": qty,
            "avg_price": avg_price,
            "last_updated": datetime.utcnow().isoformat(),
            "source": source,
        }
        # Upsert by symbol
        resp = requests.post(
            f"{SUPABASE_URL}/rest/v1/portfolio",
            headers={**_headers(), "Prefer": "resolution=merge-duplicates"},
            json=payload, timeout=10
        )
        return resp.status_code in [200, 201]
    except Exception as e:
        logger.error(f"Upsert holding error: {e}")
        return False


def update_holding_qty(symbol, qty, avg_price=None):
    """Update qty (and optionally avg price) for a symbol."""
    if not SUPABASE_OK:
        return False
    try:
        payload = {"qty": qty, "last_updated": datetime.utcnow().isoformat()}
        if avg_price is not None:
            payload["avg_price"] = avg_price
        resp = requests.patch(
            f"{SUPABASE_URL}/rest/v1/portfolio?symbol=eq.{symbol.upper().replace('.NS','')}",
            headers=_headers(), json=payload, timeout=10
        )
        return resp.status_code in [200, 204]
    except Exception as e:
        logger.error(f"Update holding error: {e}")
        return False


# ── RECOMMENDATIONS TRACKING ──────────────────────────────────────

def save_recommendation(symbol, entry_price, sl, target1, target2, trade_type, score, reasons):
    """Save a trade recommendation for backtesting."""
    if not SUPABASE_OK:
        return None
    try:
        payload = {
            "date": date.today().isoformat(),
            "symbol": symbol,
            "entry_price": entry_price,
            "sl": sl,
            "target1": target1,
            "target2": target2,
            "trade_type": trade_type,
            "score": score,
            "reasons": json.dumps(reasons[:3]) if reasons else "[]",
            "outcome": "OPEN",
        }
        resp = requests.post(
            f"{SUPABASE_URL}/rest/v1/recommendations",
            headers=_headers(), json=payload, timeout=10
        )
        if resp.status_code in [200, 201]:
            data = resp.json()
            return data[0]["id"] if data else None
    except Exception as e:
        logger.error(f"Save recommendation error: {e}")
    return None


def get_open_recommendations(days_back=20):
    """Get recommendations that haven't been resolved yet."""
    if not SUPABASE_OK:
        return []
    try:
        resp = requests.get(
            f"{SUPABASE_URL}/rest/v1/recommendations?outcome=eq.OPEN&select=*",
            headers=_headers(), timeout=10
        )
        if resp.status_code == 200:
            return resp.json()
        return []
    except Exception as e:
        logger.error(f"Get open recs error: {e}")
        return []


def resolve_recommendation(rec_id, outcome_price, outcome):
    """Mark a recommendation as resolved (TARGET_HIT / SL_HIT / EXPIRED)."""
    if not SUPABASE_OK:
        return False
    try:
        # Get the original rec to calculate return
        resp = requests.get(
            f"{SUPABASE_URL}/rest/v1/recommendations?id=eq.{rec_id}&select=*",
            headers=_headers(), timeout=10
        )
        if resp.status_code == 200 and resp.json():
            rec = resp.json()[0]
            entry = float(rec.get("entry_price", outcome_price))
            ret_pct = round((outcome_price - entry) / entry * 100, 2) if entry > 0 else 0

            payload = {
                "outcome_price": outcome_price,
                "outcome_date":  date.today().isoformat(),
                "outcome":       outcome,
                "return_pct":    ret_pct,
            }
            patch = requests.patch(
                f"{SUPABASE_URL}/rest/v1/recommendations?id=eq.{rec_id}",
                headers=_headers(), json=payload, timeout=10
            )
            return patch.status_code in [200, 204]
    except Exception as e:
        logger.error(f"Resolve rec error: {e}")
    return False


def get_performance_stats():
    """Calculate win rate and avg return from closed recommendations."""
    if not SUPABASE_OK:
        return None
    try:
        resp = requests.get(
            f"{SUPABASE_URL}/rest/v1/recommendations?outcome=neq.OPEN&select=*",
            headers=_headers(), timeout=10
        )
        if resp.status_code != 200:
            return None
        recs = resp.json()
        if not recs:
            return {"total": 0, "wins": 0, "win_rate": 0, "avg_return": 0}

        total  = len(recs)
        wins   = sum(1 for r in recs if r.get("outcome") == "TARGET_HIT")
        losses = sum(1 for r in recs if r.get("outcome") == "SL_HIT")
        rets   = [float(r["return_pct"]) for r in recs if r.get("return_pct") is not None]

        return {
            "total":      total,
            "wins":       wins,
            "losses":     losses,
            "expired":    total - wins - losses,
            "win_rate":   round(wins / total * 100, 1) if total > 0 else 0,
            "avg_return": round(sum(rets) / len(rets), 2) if rets else 0,
            "best":       max(rets) if rets else 0,
            "worst":      min(rets) if rets else 0,
        }
    except Exception as e:
        logger.error(f"Performance stats error: {e}")
        return None


# ── GROWW SYNC ───────────────────────────────────────────────────

def sync_from_groww():
    """
    Sync portfolio from Groww using groww_auth.py credentials.
    Returns list of holdings synced, or empty list on failure.
    Groww API is unofficial — falls back gracefully if it fails.
    """
    try:
        from groww_auth import GrowwAuth
        import os
        auth = GrowwAuth(
            email=os.getenv("GROWW_EMAIL", ""),
            password=os.getenv("GROWW_PASSWORD", ""),
        )
        holdings = auth.get_holdings()
        if not holdings:
            logger.warning("Groww sync: no holdings returned")
            return []

        synced = []
        for h in holdings:
            symbol   = h.get("tradingsymbol", "").replace("-EQ", "")
            name     = h.get("instrument_name", symbol)
            qty      = int(h.get("quantity", 0))
            avg      = float(h.get("average_price", 0))
            if symbol and qty > 0:
                upsert_holding(symbol, name, qty, avg, source="groww")
                synced.append({"symbol": symbol, "qty": qty, "avg": avg})

        logger.info(f"Groww sync: {len(synced)} holdings updated in Supabase")
        return synced
    except Exception as e:
        logger.warning(f"Groww sync failed (using hardcoded portfolio): {e}")
        return []
