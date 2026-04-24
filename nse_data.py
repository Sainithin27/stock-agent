"""
nse_data.py — NSE India data scraper
Fetches option chain, PCR, OI buildup, and sector indices.
All data is free from NSE's public JSON API.
"""

import requests
import json
import time
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

# NSE requires browser-like headers and a session cookie
NSE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Referer": "https://www.nseindia.com/",
    "Connection": "keep-alive",
}

_nse_session = {"session": None, "ts": 0}

def _get_nse_session():
    """Get an NSE session with valid cookies (refreshed every 30 min)."""
    global _nse_session
    if _nse_session["session"] and time.time() - _nse_session["ts"] < 1800:
        return _nse_session["session"]
    try:
        s = requests.Session()
        s.headers.update(NSE_HEADERS)
        # Hit the main page first to get cookies
        s.get("https://www.nseindia.com", timeout=10)
        time.sleep(1)
        s.get("https://www.nseindia.com/market-data/live-equity-market", timeout=10)
        _nse_session = {"session": s, "ts": time.time()}
        return s
    except Exception as e:
        logger.warning(f"NSE session error: {e}")
        return None


def get_option_chain(symbol):
    """
    Fetch option chain data for a symbol from NSE.
    Returns dict with pcr, total_call_oi, total_put_oi, max_pain, oi_buildup
    Returns None on failure.
    """
    s = _get_nse_session()
    if not s:
        return None
    try:
        url  = f"https://www.nseindia.com/api/option-chain-equities?symbol={symbol}"
        resp = s.get(url, timeout=15)
        if resp.status_code != 200:
            return None
        data = resp.json()

        records = data.get("records", {}).get("data", [])
        if not records:
            return None

        total_call_oi = 0
        total_put_oi  = 0
        oi_by_strike  = {}

        for rec in records:
            strike = rec.get("strikePrice", 0)
            ce = rec.get("CE", {})
            pe = rec.get("PE", {})

            ce_oi = ce.get("openInterest", 0) or 0
            pe_oi = pe.get("openInterest", 0) or 0

            total_call_oi += ce_oi
            total_put_oi  += pe_oi
            oi_by_strike[strike] = {"ce_oi": ce_oi, "pe_oi": pe_oi}

        pcr = round(total_put_oi / total_call_oi, 3) if total_call_oi > 0 else 1.0

        # Find max pain (strike with max combined OI = resistance)
        max_oi    = 0
        max_pain  = 0
        for strike, oi in oi_by_strike.items():
            combined = oi["ce_oi"] + oi["pe_oi"]
            if combined > max_oi:
                max_oi   = combined
                max_pain = strike

        # OI buildup signal
        # PCR > 1.2 = more puts than calls = bullish (institutions hedging, floor forming)
        # PCR < 0.7 = more calls than puts = bearish (overconfidence or short covering)
        if pcr > 1.5:
            oi_signal = "STRONGLY_BULLISH"
        elif pcr > 1.2:
            oi_signal = "BULLISH"
        elif pcr > 0.9:
            oi_signal = "NEUTRAL"
        elif pcr > 0.7:
            oi_signal = "MILDLY_BEARISH"
        else:
            oi_signal = "BEARISH"

        return {
            "pcr":           pcr,
            "total_call_oi": total_call_oi,
            "total_put_oi":  total_put_oi,
            "max_pain":      max_pain,
            "oi_signal":     oi_signal,
            "symbol":        symbol,
        }
    except Exception as e:
        logger.warning(f"NSE option chain error for {symbol}: {e}")
        return None


def get_nifty_pcr():
    """Get Nifty 50 index PCR — overall market sentiment indicator."""
    s = _get_nse_session()
    if not s:
        return None
    try:
        url  = "https://www.nseindia.com/api/option-chain-indices?symbol=NIFTY"
        resp = s.get(url, timeout=15)
        if resp.status_code != 200:
            return None
        data    = resp.json()
        records = data.get("records", {}).get("data", [])

        total_call_oi = sum(r.get("CE", {}).get("openInterest", 0) or 0 for r in records)
        total_put_oi  = sum(r.get("PE", {}).get("openInterest", 0) or 0 for r in records)

        pcr = round(total_put_oi / total_call_oi, 3) if total_call_oi > 0 else 1.0
        return {"pcr": pcr, "call_oi": total_call_oi, "put_oi": total_put_oi}
    except Exception as e:
        logger.warning(f"Nifty PCR error: {e}")
        return None


def get_sector_performance():
    """
    Get NSE sector index performance.
    Returns dict: sector_name → {level, change_pct}
    """
    s = _get_nse_session()
    if not s:
        return {}
    try:
        url  = "https://www.nseindia.com/api/allIndices"
        resp = s.get(url, timeout=15)
        if resp.status_code != 200:
            return {}
        data    = resp.json()
        indices = data.get("data", [])

        sector_map = {}
        target_indices = [
            "NIFTY BANK", "NIFTY IT", "NIFTY PHARMA", "NIFTY AUTO",
            "NIFTY ENERGY", "NIFTY FMCG", "NIFTY METAL", "NIFTY REALTY",
            "NIFTY INFRA", "NIFTY PSU BANK", "NIFTY MEDIA",
        ]
        for idx in indices:
            name = idx.get("index", "")
            if name in target_indices:
                sector_map[name] = {
                    "level":      idx.get("last", 0),
                    "change_pct": idx.get("percentChange", 0),
                    "change":     idx.get("change", 0),
                }
        return sector_map
    except Exception as e:
        logger.warning(f"Sector performance error: {e}")
        return {}


# Stock → Sector mapping
STOCK_SECTOR = {
    "HDFCBANK": "NIFTY BANK", "ICICIBANK": "NIFTY BANK", "SBIN": "NIFTY PSU BANK",
    "KOTAKBANK": "NIFTY BANK", "AXISBANK": "NIFTY BANK", "PNB": "NIFTY PSU BANK",
    "BANKBARODA": "NIFTY PSU BANK", "INDUSINDBK": "NIFTY BANK",
    "TCS": "NIFTY IT", "INFY": "NIFTY IT", "WIPRO": "NIFTY IT",
    "HCLTECH": "NIFTY IT", "TECHM": "NIFTY IT", "PERSISTENT": "NIFTY IT",
    "SUNPHARMA": "NIFTY PHARMA", "DRREDDY": "NIFTY PHARMA", "CIPLA": "NIFTY PHARMA",
    "DIVISLAB": "NIFTY PHARMA", "APOLLOHOSP": "NIFTY PHARMA", "BLUEJET": "NIFTY PHARMA",
    "MARUTI": "NIFTY AUTO", "TATAMOTORS": "NIFTY AUTO", "M&M": "NIFTY AUTO",
    "EICHERMOT": "NIFTY AUTO",
    "RELIANCE": "NIFTY ENERGY", "TATAPOWER": "NIFTY ENERGY", "NTPC": "NIFTY ENERGY",
    "POWERGRID": "NIFTY ENERGY", "ADANIPOWER": "NIFTY ENERGY", "ADANIGREEN": "NIFTY ENERGY",
    "SUZLON": "NIFTY ENERGY", "IREDA": "NIFTY ENERGY", "NHPC": "NIFTY ENERGY",
    "JSWENERGY": "NIFTY ENERGY", "ONGC": "NIFTY ENERGY", "BPCL": "NIFTY ENERGY",
    "HINDUNILVR": "NIFTY FMCG", "ITC": "NIFTY FMCG", "NESTLEIND": "NIFTY FMCG",
    "BRITANNIA": "NIFTY FMCG", "TATACONSUM": "NIFTY FMCG",
    "JSWSTEEL": "NIFTY METAL", "TATASTEEL": "NIFTY METAL", "HINDALCO": "NIFTY METAL",
    "VEDL": "NIFTY METAL", "COALINDIA": "NIFTY METAL",
    "DLF": "NIFTY REALTY",
    "LT": "NIFTY INFRA", "BHEL": "NIFTY INFRA", "RVNL": "NIFTY INFRA",
    "HAL": "NIFTY INFRA", "BEL": "NIFTY INFRA",
    "ASIANPAINT": "NIFTY FMCG",
}


def get_stock_sector(symbol_clean):
    """Return the NSE sector index name for a stock."""
    return STOCK_SECTOR.get(symbol_clean.upper())
