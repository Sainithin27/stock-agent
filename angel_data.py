"""
angel_data.py — Live NSE data via Angel One SmartAPI
Falls back to yfinance when ANGEL_* env vars are not set.

Required env vars (add to Railway when ready):
  ANGEL_CLIENT_ID   — e.g. A123456
  ANGEL_API_KEY     — from smartapi.angelbroking.com
  ANGEL_TOTP_KEY    — base32 TOTP secret
  ANGEL_PASSWORD    — Angel One login password
"""

import os
import time
import logging
import pyotp
import yfinance as yf
import pandas as pd

logger = logging.getLogger(__name__)

ANGEL_CLIENT_ID = os.getenv("ANGEL_CLIENT_ID")
ANGEL_API_KEY   = os.getenv("ANGEL_API_KEY")
ANGEL_TOTP_KEY  = os.getenv("ANGEL_TOTP_KEY")
ANGEL_PASSWORD  = os.getenv("ANGEL_PASSWORD")

ANGEL_AVAILABLE = all([ANGEL_CLIENT_ID, ANGEL_API_KEY, ANGEL_TOTP_KEY, ANGEL_PASSWORD])

_angel_session = {"obj": None, "token": None, "ts": 0}

def _get_angel_session():
    """Return authenticated SmartConnect session, refreshing if >6 hours old."""
    global _angel_session
    if not ANGEL_AVAILABLE:
        return None
    if _angel_session["obj"] and time.time() - _angel_session["ts"] < 6*3600:
        return _angel_session["obj"]
    try:
        from SmartApi import SmartConnect
        totp = pyotp.TOTP(ANGEL_TOTP_KEY).now()
        obj  = SmartConnect(api_key=ANGEL_API_KEY)
        data = obj.generateSession(ANGEL_CLIENT_ID, ANGEL_PASSWORD, totp)
        if data["status"]:
            _angel_session = {"obj": obj, "token": data["data"]["jwtToken"], "ts": time.time()}
            logger.info("✅ Angel One session active")
            return obj
        else:
            logger.error(f"Angel One login failed: {data}")
            return None
    except Exception as e:
        logger.error(f"Angel One session error: {e}")
        return None

# NSE symbol → Angel One token map (top 80 stocks)
# Format: "NSE_SYMBOL": "TOKEN"
# Tokens from Angel One scrip master: https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json
ANGEL_TOKEN_MAP = {
    "RELIANCE": "2885", "TCS": "11536", "INFY": "1594", "HDFCBANK": "1333",
    "ICICIBANK": "4963", "SBIN": "3045", "BHARTIARTL": "10604", "ITC": "1660",
    "KOTAKBANK": "1922", "LT": "11483", "AXISBANK": "5900", "MARUTI": "10999",
    "TITAN": "3506", "SUNPHARMA": "3351", "BAJFINANCE": "317", "WIPRO": "3787",
    "HCLTECH": "7229", "ULTRACEMCO": "11532", "NTPC": "11630", "POWERGRID": "14977",
    "ONGC": "2475", "COALINDIA": "20374", "JSWSTEEL": "11723", "TATASTEEL": "3499",
    "TECHM": "13538", "INDUSINDBK": "5258", "HINDUNILVR": "1394", "NESTLEIND": "17963",
    "DRREDDY": "881", "CIPLA": "694", "DIVISLAB": "10940", "APOLLOHOSP": "157",
    "EICHERMOT": "910", "BPCL": "526", "GRASIM": "1232", "BRITANNIA": "547",
    "TATACONSUM": "3432", "HINDALCO": "1363", "ADANIENT": "25", "ADANIPORTS": "15083",
    "TATAPOWER": "3426", "IRFC": "8229", "IREDA": "24611", "SUZLON": "3465",
    "ADANIPOWER": "13", "JSWENERGY": "11924", "PNB": "10666", "ZOMATO": "5097",
    "BSE": "1214", "HAL": "2303", "BEL": "383", "BHEL": "438", "RVNL": "19825",
    "IRCTC": "13611", "NHPC": "13285", "RECLTD": "11302", "PFC": "14299",
    "GAIL": "1102", "VEDL": "3063", "DLF": "14732", "TATATECH": "13403",
    "TATAMOTORS": "3456", "SWIGGY": "6401", "M&M": "2031", "ASIANPAINT": "236",
    "BANKBARODA": "4668", "CHOLAFIN": "3816", "PERSISTENT": "18365",
}

def get_ltp(symbol_clean):
    """
    Get live last traded price for a stock.
    symbol_clean: e.g. "RELIANCE" (no .NS)
    Returns: float price or None
    Falls back to yfinance if Angel One unavailable.
    """
    # Try Angel One first
    obj = _get_angel_session()
    if obj and symbol_clean in ANGEL_TOKEN_MAP:
        try:
            token = ANGEL_TOKEN_MAP[symbol_clean]
            data  = obj.ltpData("NSE", symbol_clean + "-EQ", token)
            if data["status"]:
                return float(data["data"]["ltp"])
        except Exception as e:
            logger.warning(f"Angel LTP failed for {symbol_clean}: {e}")

    # Fallback: yfinance
    try:
        d = yf.download(symbol_clean + ".NS", period="2d", interval="1d", progress=False)
        if isinstance(d.columns, pd.MultiIndex):
            d.columns = d.columns.get_level_values(0)
        if len(d) >= 1:
            return float(d["Close"].iloc[-1])
    except:
        pass
    return None


def get_quote(symbol_clean):
    """
    Get full quote: ltp, open, high, low, close, volume, delivery_pct.
    Returns dict or None.
    """
    obj = _get_angel_session()
    if obj and symbol_clean in ANGEL_TOKEN_MAP:
        try:
            token = ANGEL_TOKEN_MAP[symbol_clean]
            data  = obj.getCandleData({
                "exchange": "NSE",
                "symboltoken": token,
                "interval": "ONE_DAY",
                "fromdate": pd.Timestamp.now().strftime("%Y-%m-%d 00:00"),
                "todate":   pd.Timestamp.now().strftime("%Y-%m-%d 23:59"),
            })
            if data["status"] and data["data"]:
                row = data["data"][-1]
                # row: [timestamp, open, high, low, close, volume]
                return {
                    "ltp":          float(row[4]),
                    "open":         float(row[1]),
                    "high":         float(row[2]),
                    "low":          float(row[3]),
                    "close":        float(row[4]),
                    "volume":       int(row[5]),
                    "delivery_pct": None,  # requires separate bhavcopy
                    "source":       "angel",
                }
        except Exception as e:
            logger.warning(f"Angel quote failed for {symbol_clean}: {e}")

    # Fallback: yfinance
    try:
        d = yf.download(symbol_clean + ".NS", period="2d", interval="1d", progress=False)
        if isinstance(d.columns, pd.MultiIndex):
            d.columns = d.columns.get_level_values(0)
        if len(d) >= 1:
            r = d.iloc[-1]
            return {
                "ltp":    float(r["Close"]),
                "open":   float(r["Open"]),
                "high":   float(r["High"]),
                "low":    float(r["Low"]),
                "close":  float(r["Close"]),
                "volume": int(r["Volume"]),
                "delivery_pct": None,
                "source": "yfinance",
            }
    except:
        pass
    return None


def get_historical(symbol_clean, days=250):
    """
    Get OHLCV dataframe for technical analysis.
    Always uses yfinance for historical (Angel One better for live only).
    """
    try:
        df = yf.download(symbol_clean + ".NS", period=f"{days}d", interval="1d", progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        return df.reset_index()
    except:
        return pd.DataFrame()


def is_angel_active():
    """Returns True if Angel One session is working."""
    return ANGEL_AVAILABLE and _get_angel_session() is not None


def angel_status_line():
    """One-line status string for startup message."""
    if not ANGEL_AVAILABLE:
        return "⚠️ Angel One: NOT configured (add ANGEL_* env vars) — using yfinance"
    if is_angel_active():
        return "✅ Angel One: LIVE data active"
    return "❌ Angel One: credentials set but login failed — check ANGEL_TOTP_KEY"
