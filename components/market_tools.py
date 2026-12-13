"""Shared searchable instrument picker and on-demand Indicator Lab."""
import json
from pathlib import Path
import streamlit as st
from core.market_catalog import GROUPS, SYMBOLS, normalize_market, source_note
from core.data_loader import load_ohlcv, history_year_limit


def market_picker(key, default="NAS100"):
    current = st.session_state.get(key, default)
    categories = {symbol:group for group, items in GROUPS.items() for symbol in items}
    options = list(categories)
    if current and current not in options:
        options.append(current)
    label = "Default market or ticker" if key == "preferred_market" else "Market or ticker"
    selection = st.selectbox(label, options, key=key,
        index=options.index(current) if current in options and key not in st.session_state else 0,
        format_func=lambda k: f"{k}  ·  {categories.get(k, 'Custom')}",
        accept_new_options=True, help="Search by ticker or asset class. Press Enter to add a Yahoo ticker.")
    try:
        symbol = normalize_market(selection)
    except ValueError as exc:
        st.warning(str(exc))
        return None
    st.caption(source_note(symbol))
    return symbol


def lab_page(payload):
    template = Path(__file__).with_name("indicator_lab.html").read_text(encoding="utf-8")
    safe = json.dumps(payload, allow_nan=False, separators=(",",":")).replace("<", r"\u003c")
    return template.replace("__MARKET_DATA__", safe)


def market_payload(frame, symbol, tf):
    if frame.empty or len(frame) < 10:
        raise ValueError("Too few bars. Choose another period or ticker.")
    bars = frame[["close","open","high","low","volume"]].copy()
    if not (bars["volume"] > 0).any():
        bars["volume"] = None
    if bars.close.isna().any() or (bars.close <= 0).any():
        raise ValueError("The simulation requires positive closes.")
    bars.insert(0,"time",[d.isoformat() for d in bars.index])
    return {"label":f"{symbol} · {tf}", "rows":json.loads(bars.to_json(orient="values",double_precision=14)),
            "source":frame.attrs.get("price_source","Yahoo Finance")}


def render_lab():
    st.subheader("Indicator Lab")
    st.caption(f"{len(SYMBOLS)-1} listed markets plus custom tickers · 140 studies · Combine two for free. "
               "Close-based simulations are separate from saved validation tests.")
    a,b,c = st.columns([2,1,1])
    with a:
        symbol = market_picker("lab_asset", st.session_state.get("ai_market") or "NAS100")
    with b:
        tf = st.selectbox("Timeframe", ["15m","1h","4h","1d"], index=1, key="lab_tf")
    with c:
        limit = history_year_limit(tf)
        years = st.selectbox("History", list(range(1,limit+1)), index=min(1,limit-1),
                             format_func=lambda n: "60 days" if tf=="15m" else f"{n}y",key="lab_window_"+tf)
    selection = (symbol,tf,years)
    if st.session_state.get("_lab_selection") != selection:
        st.session_state.pop("_lab_data",None)
    if st.button("Load market history", type="primary", disabled=not symbol, icon=":material/download:"):
        st.session_state.pop("_lab_data",None)
        try:
            with st.spinner("Loading historical bars…"):
                frame = load_ohlcv(symbol,tf,years)
                st.session_state["_lab_data"] = market_payload(frame,symbol,tf)
                st.session_state["_lab_selection"] = selection
        except (RuntimeError, ValueError, OSError):
            st.error("History unavailable for this selection. Try another ticker, a daily timeframe or a CSV.")
    data = st.session_state.get("_lab_data")
    if data:
        rows = data["rows"]
        st.caption(f"Loaded {data['label']} · {data['source']} · {len(rows):,} bars · {rows[0][0]} to {rows[-1][0]}")
        if rows[0][5] is None:
            st.caption("Volume unavailable. Volume studies require a different feed or a CSV with volume.")
    else:
        st.info("Showing practice data. Select Load market history above or choose a CSV below.")
    if hasattr(st, "iframe"):
        st.iframe(lab_page(data), height=1040)
    else:
        from streamlit.components.v1 import html
        html(lab_page(data), height=1040, scrolling=True)
    st.link_button("Open free demo with bundled FX history ↗", "https://www.vectoralgoai.com/demo.html")
