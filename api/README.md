# Strategy API

Run from the repository root with Python 3.12. Install with `python -m pip install -r api/requirements.txt`. For tests also install pytest and httpx, then run `python -m pytest api -q`. Test prices and account calls are simulated.

Set SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY to the same project as web/. Set WEB_ORIGIN to the exact Next.js origin without a trailing slash. Use only a publishable key. Start with `python -m uvicorn api.main:app --host 0.0.0.0 --port 8000`. Use a single worker for the in-process concurrency cap and local price cache. Run with an empty writable data directory. Before production, add external rate limiting, a cache freshness policy and worker isolation. The existing price loader may reuse historical files indefinitely.

Set NEXT_PUBLIC_BACKTEST_API to the trusted HTTPS API origin when building web/. For local development use http://localhost:8000. Without it the UI stays in draft mode. /health checks configuration, not upstream availability.

POST /review accepts a named strategy description, market, timeframe, years, spread, slippage, commission and holdout percentage. Review the parsed rules before sending /run with the same idea, the review digest and explicit approval. Both require a Supabase bearer session. Review is free. The database must keep owner RLS and the unique (user_id,record_hash) constraint. A single insert saves both the evidence and any trial receipt. Duplicate evidence returns the matching owned record reference without consuming another slot. Check saved results before retrying an ambiguous network failure.
