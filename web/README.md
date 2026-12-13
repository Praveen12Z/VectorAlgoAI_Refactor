# VectorAlgoAI Strategy Lab

Use Node 24. From web/ run npm ci, npm test and npm run dev. Run npm run build to export out/ for hosting at the domain root.

The dashboard uses published NAS100 cash-index simulation records from the VectorAlgoAI homepage. VA-003 splits after trade 100. VA-001 rebases recorded holdout net P&L to 25,000 for the selected RSI threshold and cost scenario. Drawdown uses closed trades only. These examples contain no customer records.

Indicator Lab embeds the existing markets/components/indicator_lab.html with injected market data disabled. Practice runs use synthetic bars or CSV data inside the browser. Account login, quotas, payments, saved results and Python backtests remain on Streamlit. Keep production there until the authenticated API passes per-user isolation, quota and result parity checks.
