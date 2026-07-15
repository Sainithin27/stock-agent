# 🤖 AI Stock Portfolio Agent

Your personal AI-powered stock market assistant for the Indian market (NSE/BSE).
Built with Groww API + Claude AI + Technical Analysis.

---

## 🤔 What is This?

**AI Stock Portfolio Agent** is a multi-phase, AI-driven investment assistant built for Indian retail investors. It connects to your Groww brokerage account and combines live portfolio data, AI-powered fundamental research, macro-economic analysis, and technical trading signals into a single unified advisor.

**In plain terms:** You point it at your portfolio and it tells you what to buy, hold, or sell — and why.

### Key capabilities:
- **Live portfolio tracking** — Pulls your actual holdings and P&L from Groww in real time
- **AI stock research** — Uses Claude AI to analyze company fundamentals and rate stocks Buy/Hold/Sell
- **Macro awareness** — Monitors news, FII/DII flows, and global indices that affect Indian markets
- **Technical signals** — Computes RSI, MACD, Bollinger Bands and flags swing trade opportunities
- **Master advisor** — Combines all of the above into a single daily recommendation report

Built for the Indian market (NSE/BSE) using Python, with support for both equity and mutual fund portfolios.

---

## 📂 Project Structure

```
stock-agent/
├── .env                          ← Your secret API keys
├── .gitignore                    ← Prevents sharing secrets
├── requirements.txt              ← All dependencies
├── install_all.py                ← One-click installer
├── README.md                     ← This file
│
├── PHASE 0-1: Portfolio Monitor
│   ├── test_setup.py             ← Verify everything works
│   ├── groww_auth.py             ← Groww API login handler
│   ├── portfolio_monitor.py      ← Live stock holdings + P&L
│   ├── mf_tracker.py             ← Mutual fund NAV tracker
│   └── dashboard.py              ← Combined dashboard + auto-refresh
│
├── PHASE 2: Stock Research
│   └── phase2_stock_analyst.py   ← AI fundamental analysis + stock discovery
│
├── PHASE 3: Macro Analysis
│   └── phase3_macro_analyst.py   ← News, FII/DII, global indices + AI analysis
│
├── PHASE 4: Trading Signals
│   └── phase4_trading_strategist.py ← RSI, MACD, Bollinger + swing signals
│
├── PHASE 5: Master Advisor
│   └── phase5_master_advisor.py  ← All agents combined → final recommendations
│
└── data/                         ← Auto-generated reports and CSV files
    ├── portfolio_snapshot.csv
    ├── mf_snapshot.csv
    ├── trading_signals.csv
    ├── research_reports.txt
    └── master_daily_*.txt
```

---

## 🚀 Quick Start

### 1. Install everything
```bash
python install_all.py
```

### 2. Set up your .env file
```
GROWW_API_KEY=your_groww_key
GROWW_API_SECRET=your_groww_secret
ANTHROPIC_API_KEY=your_sk-ant_key
```

### 3. Run any phase
```bash
# Phase 1: See your portfolio
python dashboard.py

# Phase 2: AI stock analysis
python phase2_stock_analyst.py

# Phase 2: Discover new stocks to buy
python phase2_stock_analyst.py --discover

# Phase 3: Daily macro analysis
python phase3_macro_analyst.py

# Phase 4: Technical trading signals
python phase4_trading_strategist.py

# Phase 5: FULL AI advisor (runs everything)
python phase5_master_advisor.py

# Phase 5: Auto-mode (every 15 min during market hours)
python phase5_master_advisor.py --auto

# Phase 5: Quick mode (no AI, just data)
python phase5_master_advisor.py --quick
```

---

## 💰 Monthly Costs

| Service | Cost | Required From |
|---------|------|---------------|
| Groww API | ₹499/mo (or free trial 45 days) | Phase 1 |
| Anthropic AI | ~$10-20/mo (~₹800-1600) | Phase 2 |
| yfinance | Free | Phase 2 |
| MFAPI.in | Free | Phase 1 |
| News feeds | Free (RSS) | Phase 3 |

**Total: ~₹1,500-2,500/month** after free trials

---

## ⚠️ Important Warnings

1. **NOT financial advice** — This is a tool, not a licensed advisor
2. **Paper trade first** — Test signals for 4+ weeks before using real money
3. **Groww daily approval** — Approve your API key at cloud.groww.in each day
4. **API rate limits** — Don't scan more than every 5 minutes
5. **Never share your .env file** — It contains your financial API keys

---

## 🎯 What Each Phase Does

| Phase | Agent | Function |
|-------|-------|----------|
| 1 | Portfolio Monitor | Pulls live holdings from Groww, shows P&L |
| 2 | Research Analyst | AI analyzes fundamentals, gives Buy/Hold/Sell |
| 3 | Macro Analyst | Tracks global events, news impact on your stocks |
| 4 | Trading Strategist | Technical indicators, swing trade signals |
| 5 | Master Advisor | Combines ALL agents, gives final recommendations |

---

Built with ❤️ using Python, Groww API, Claude AI, and open-source libraries.
