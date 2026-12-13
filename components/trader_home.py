"""Guided entry into the existing Strategy Lab workflows."""
import math
import streamlit as st
from core.strategy_catalog import CATALOG, load_template


def _open(stage):
    st.session_state.update(active_workspace_stage=stage, active_workspace_view=stage)
    st.rerun()


def _summary(record):
    metrics = record.get("full_metrics") or {}
    st.markdown("#### Latest saved test")
    st.write(record.get("strategy_name") or "Strategy")
    st.caption(" · ".join(str(record.get(k) or "—") for k in
                          ("market", "timeframe", "data_start", "data_end", "validation_status")))
    for col, (key, label, unit) in zip(st.columns(4), [
        ("total_return_pct", "Net return", "%"), ("max_drawdown_pct", "Max drawdown", "%"),
        ("profit_factor", "Profit factor", ""), ("num_trades", "Trades", "")]):
        value = metrics.get(key)
        display = "—"
        if isinstance(value, (float, int)) and math.isfinite(value):
            display = str(int(value)) if key == "num_trades" else f"{value:.2f}{unit}"
        col.metric(label, display)
    if st.button("Inspect saved test", key="latest_saved"):
        st.session_state["open_experiment_record"] = record["record_hash"]
        _open("experiments")


def render_home(saved):
    state = st.session_state
    access = state.get("_test_access", (None, None))[1]
    if isinstance(access, tuple):
        balance = f"{len(access)} of 2 free tests left"
        dots = "".join('<i class="available"></i>' if n < len(access) else '<i></i>' for n in range(2))
    else:
        balance = "Full access" if access == "plan" else "Balance unavailable"
        dots = ""
    st.markdown(f"""
    <div class="desk-title"><div><div class="desk-tag">STRATEGY LAB</div>
    <h1>Dashboard</h1></div><div class="desk-count">{dots}<b>{balance}</b></div></div>
    """, unsafe_allow_html=True)
    result = state.get("bt_result") or {}
    ready = bool(result.get("metrics")) and not result.get("error")
    active = bool(state.get("blueprint_schema") or state.get("ai_text") or
                  state.get("catalog_specification") or result)
    if ready:
        label, stage = "Review results", "evidence"
    elif state.get("blueprint_approved"):
        label, stage = "Check test settings", "evidence"
    elif state.get("blueprint_schema"):
        label, stage = "Review my rules", "blueprint"
    else:
        label, stage = "Resume draft", "thesis"
    if active:
        with st.container(border=True):
            left, right = st.columns([3, 1])
            left.markdown("**Current strategy**")
            left.write(state.get("current_strategy_name") or (state.get("ai_text") or "Custom strategy")[:110])
            if right.button(label, type="primary", use_container_width=True):
                _open(stage)
            with st.expander("Start over with a blank idea"):
                st.caption("This clears the current draft and session result. Saved tests stay available.")
                if st.button("Clear draft and open builder", key="clear_draft"):
                    for key in ("ai_text", "ai_market", "ai_timeframe", "catalog_specification",
                                "blueprint_schema", "blueprint_yaml", "blueprint_approved",
                                "blueprint_assumptions_accepted", "approved_strategy_yaml",
                                "bt_result", "evidence_yaml_editor", "current_strategy_name",
                                "experiment_version", "experiment_hypothesis", "experiment_parent",
                                "strategy_yaml", "show_starters"):
                        state.pop(key, None)
                    _open("thesis")
    a, b, c = st.columns(3, gap="small")
    choices = [
        (a, "M4 5h16v15H4zM4 10h16M9 10v10", "Strategy starters", "Choose a setup and adjust its entry, stop and target.", "starter"),
        (b, "M5 19l4-1L20 7l-4-4L5 14zM13 6l4 4M12 20h8", "Custom strategy", "Write your idea in plain English and review the rules.", "custom"),
        (c, "M6 4v16M4 8h4v7H4zM12 2v17M10 5h4v6h-4zM18 7v15M16 12h4v5h-4z", "Indicator Lab", "Explore 140 studies and combine two without using a test.", "practice"),
    ]
    for col, path, title, copy, key in choices:
        with col, st.container(border=True, key="route_"+key):
            st.markdown(f'<div class="desk-option"><div class="desk-icon"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="{path}"/></svg></div><b>{title}</b><p>{copy}</p></div>', unsafe_allow_html=True)
            if key == "starter":
                if st.button("Close starters" if state.get("show_starters") else "Choose a starter", key="pick_start",
                             type="secondary" if active else "primary", use_container_width=True):
                    state["show_starters"] = not state.get("show_starters")
            elif key == "custom":
                if st.button("Open builder", use_container_width=True):
                    _open("thesis")
            else:
                if st.button("Open Indicator Lab", use_container_width=True):
                    _open("indicators")
    if state.get("show_starters"):
        with st.container(border=True):
            items = [r for r in CATALOG if r.get("prompt") and not r["implementation_gaps"]]
            selected = st.selectbox("Strategy starter", items, format_func=lambda r: r["id"]+" · "+r["name"])
            st.caption(f"{selected['market']} · {selected['timeframe']} · {selected['family']} · Untested example")
            for rule in selected["rules"]:
                st.write("• "+rule)
            replace = not active or st.checkbox("Replace my current draft and session result. Saved tests stay available.")
            if st.button("Use these rules", type="primary", disabled=not replace):
                load_template(state, selected)
                state["show_starters"] = False
                st.rerun()
    if saved:
        with st.container(border=True, key="desk_empty"):
            _summary(saved[0])
        if len(saved) > 1:
            with st.expander("More saved tests"):
                for r in saved[1:6]:
                    if st.button(" · ".join(str(r.get(k) or "—") for k in
                                 ("strategy_name", "market", "timeframe", "data_end")),
                                 key="saved_"+r["record_hash"]):
                        state["open_experiment_record"] = r["record_hash"]
                        _open("experiments")
    elif saved is None:
        st.warning("Saved tests could not be loaded. Try again later.")
    else:
        with st.container(border=True, key="desk_empty"):
            st.markdown('<div class="desk-heading">Backtest results</div>', unsafe_allow_html=True)
            st.caption("Your first saved backtest will appear here. Opening a saved result is always free.")
            st.markdown('<div class="desk-empty">' + "".join(
                f'<div><span>{metric}</span><b>—</b></div>' for metric in
                ("Net return", "Max drawdown", "Profit factor", "Trades")) + '</div>', unsafe_allow_html=True)


def render_dashboard_help():
    with st.expander("How does a strategy test work?"):
        st.write("**1  Define the idea**  ·  Start with an example or describe your own setup.")
        st.write("**2  Review the rules**  ·  Check the market, timeframe and trade conditions. Approval is free.")
        st.write("**3  Run a backtest**  ·  Set history and costs. Every completed run uses one free test, including reruns.")
        st.write("**4  Check the risks**  ·  Review losses and performance on later data before considering a paper test.")
