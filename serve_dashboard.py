"""
serve_dashboard.py — Serves the performance dashboard on a web port.
Railway exposes PORT env var. Run alongside auto_intelligence.py via Procfile.

Add to Procfile:
  web: python serve_dashboard.py
  worker: python auto_intelligence.py
"""

import os
import json
import requests
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime, date, timedelta
import logging

logger = logging.getLogger(__name__)

SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "")
PORT = int(os.getenv("PORT", 8080))

def _headers():
    return {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
    }

def fetch_recommendations():
    if not SUPABASE_URL or not SUPABASE_KEY:
        return []
    try:
        resp = requests.get(
            f"{SUPABASE_URL}/rest/v1/recommendations?select=*&order=created_at.desc&limit=100",
            headers=_headers(), timeout=10
        )
        return resp.json() if resp.status_code == 200 else []
    except:
        return []

def fetch_portfolio():
    if not SUPABASE_URL or not SUPABASE_KEY:
        return []
    try:
        resp = requests.get(
            f"{SUPABASE_URL}/rest/v1/portfolio?select=*&qty=gt.0",
            headers=_headers(), timeout=10
        )
        return resp.json() if resp.status_code == 200 else []
    except:
        return []

def build_html(recs, portfolio):
    total  = len(recs)
    closed = [r for r in recs if r.get("outcome") not in ("OPEN", None)]
    wins   = [r for r in closed if r.get("outcome") == "TARGET_HIT"]
    losses = [r for r in closed if r.get("outcome") == "SL_HIT"]
    win_rate = round(len(wins)/len(closed)*100, 1) if closed else 0
    avg_ret  = round(sum(float(r.get("return_pct",0)) for r in closed)/len(closed), 2) if closed else 0
    best  = max((float(r.get("return_pct",0)) for r in closed), default=0)
    worst = min((float(r.get("return_pct",0)) for r in closed), default=0)

    rows = ""
    for r in recs[:50]:
        outcome = r.get("outcome","OPEN")
        ret     = r.get("return_pct","—")
        color   = "#22c55e" if outcome=="TARGET_HIT" else "#ef4444" if outcome=="SL_HIT" else "#94a3b8"
        rows += f"""<tr>
          <td>{r.get('date','')}</td>
          <td><b>{r.get('symbol','')}</b></td>
          <td>₹{r.get('entry_price','')}</td>
          <td>₹{r.get('sl','')}</td>
          <td>₹{r.get('target1','')}</td>
          <td>{r.get('trade_type','')}</td>
          <td>{r.get('score','')}</td>
          <td style="color:{color};font-weight:bold">{outcome}</td>
          <td style="color:{color}">{ret}{'%' if ret != '—' else ''}</td>
        </tr>"""

    port_rows = ""
    for h in portfolio:
        port_rows += f"""<tr>
          <td><b>{h.get('symbol','')}</b></td>
          <td>{h.get('name','')}</td>
          <td>{h.get('qty','')}</td>
          <td>₹{h.get('avg_price','')}</td>
          <td>{h.get('source','')}</td>
          <td>{h.get('last_updated','')[:10]}</td>
        </tr>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Market Intelligence Dashboard</title>
<meta http-equiv="refresh" content="300">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #0f172a; color: #e2e8f0; padding: 20px; }}
  h1 {{ color: #38bdf8; font-size: 1.8rem; margin-bottom: 4px; }}
  .sub {{ color: #64748b; font-size: 0.9rem; margin-bottom: 24px; }}
  .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 16px; margin-bottom: 32px; }}
  .card {{ background: #1e293b; border-radius: 12px; padding: 20px; text-align: center; border: 1px solid #334155; }}
  .card .val {{ font-size: 2rem; font-weight: 700; color: #38bdf8; }}
  .card .win {{ color: #22c55e; }}
  .card .loss {{ color: #ef4444; }}
  .card .lbl {{ font-size: 0.8rem; color: #94a3b8; margin-top: 4px; }}
  h2 {{ color: #cbd5e1; font-size: 1.1rem; margin-bottom: 12px; border-bottom: 1px solid #334155; padding-bottom: 8px; }}
  .section {{ margin-bottom: 32px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.85rem; }}
  th {{ background: #1e293b; color: #94a3b8; padding: 10px 12px; text-align: left; position: sticky; top: 0; }}
  td {{ padding: 9px 12px; border-bottom: 1px solid #1e293b; }}
  tr:hover td {{ background: #1e293b; }}
  .badge {{ display: inline-block; padding: 2px 8px; border-radius: 12px; font-size: 0.75rem; }}
  .open {{ background: #1d4ed8; color: #bfdbfe; }}
</style>
</head>
<body>
<h1>📈 Market Intelligence Bot</h1>
<p class="sub">Auto-refreshes every 5 min | {datetime.now().strftime('%d %b %Y %I:%M %p IST')}</p>

<div class="cards">
  <div class="card"><div class="val">{total}</div><div class="lbl">Total Calls</div></div>
  <div class="card"><div class="val win">{len(wins)}</div><div class="lbl">Wins (Target Hit)</div></div>
  <div class="card"><div class="val loss">{len(losses)}</div><div class="lbl">Losses (SL Hit)</div></div>
  <div class="card"><div class="val {'win' if win_rate>=50 else 'loss'}">{win_rate}%</div><div class="lbl">Win Rate</div></div>
  <div class="card"><div class="val {'win' if avg_ret>=0 else 'loss'}">{avg_ret:+.1f}%</div><div class="lbl">Avg Return</div></div>
  <div class="card"><div class="val win">{best:+.1f}%</div><div class="lbl">Best Call</div></div>
  <div class="card"><div class="val loss">{worst:+.1f}%</div><div class="lbl">Worst Call</div></div>
  <div class="card"><div class="val">{len([r for r in recs if r.get('outcome')=='OPEN'])}</div><div class="lbl">Open Positions</div></div>
</div>

<div class="section">
<h2>📋 Recommendations History</h2>
<table>
  <thead><tr><th>Date</th><th>Symbol</th><th>Entry</th><th>SL</th><th>Target</th><th>Type</th><th>Score</th><th>Outcome</th><th>Return</th></tr></thead>
  <tbody>{rows}</tbody>
</table>
</div>

<div class="section">
<h2>💼 Portfolio</h2>
<table>
  <thead><tr><th>Symbol</th><th>Name</th><th>Qty</th><th>Avg Price</th><th>Source</th><th>Updated</th></tr></thead>
  <tbody>{port_rows}</tbody>
</table>
</div>

</body></html>"""

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/", "/dashboard"):
            recs      = fetch_recommendations()
            portfolio = fetch_portfolio()
            html      = build_html(recs, portfolio).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", len(html))
            self.end_headers()
            self.wfile.write(html)
        else:
            self.send_response(404)
            self.end_headers()
    def log_message(self, *args):
        pass  # suppress access logs

if __name__ == "__main__":
    print(f"🌐 Dashboard running on port {PORT}")
    HTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
