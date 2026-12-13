# VectorAlgoAI Strategy Lab

Use Node 24. From web/ run npm ci, npm test and npm run dev. Run npm run build to export out/ for hosting at the domain root.

The dashboard uses published NAS100 cash-index simulation records from the VectorAlgoAI homepage. VA-003 splits after trade 100. VA-001 rebases recorded holdout net P&L to 25,000 for the selected RSI threshold and cost scenario. Drawdown uses closed trades only. These examples contain no customer records.

Indicator Lab embeds the existing markets/components/indicator_lab.html with injected market data disabled. Practice runs use synthetic bars or CSV data inside the browser. Account login, quotas, payments, saved results and Python backtests remain on Streamlit. Keep production there until the authenticated API passes per-user isolation, quota and result parity checks.

## Trader sign-in

Configure NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY in web/.env.local or in build settings before exporting. Use the same project as Streamlit with a publishable key. Never place private keys in browser environment variables. Without configuration the dashboard links to the live MVP. The email OTP template must include the numeric token. Session storage is scoped to the current tab.

The dashboard reads only the newest 25 records for the verified user. Keep RLS enabled on public.research_records with SELECT for authenticated users restricted to auth.uid() = user_id. Both free-test receipts are excluded. Sign-in has no billing or quota writes. The hosted private preview also requires ChatGPT access before the trader login screen.
