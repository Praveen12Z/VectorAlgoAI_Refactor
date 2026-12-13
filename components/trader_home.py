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
    a, b, c = st.columns(3, gap="medium")
    choices = [
        (a, "01", "Try a starter", "Choose editable rules for a first backtest.", "starter"),
        (b, "02", "Build your own", "Describe the entry, exit and risk in your own words.", "custom"),
        (c, "03", "Practice for free", "Combine two indicators without using a test.", "practice"),
    ]
    for col, number, title, copy, key in choices:
        with col, st.container(border=True, key="route_"+key):
            st.markdown(f'<div class="va-choice"><span>{number}</span><b>{title}</b><p>{copy}</p></div>', unsafe_allow_html=True)
            if key == "starter":
                if st.button("Choose a starter", key="pick_start", icon=":material/auto_stories:",
                             type="secondary" if active else "primary", use_container_width=True):
                    state["show_starters"] = not state.get("show_starters")
            elif key == "custom":
                if st.button("Open builder", icon=":material/edit_note:", use_container_width=True):
                    _open("thesis")
            else:
                if st.button("Open Indicator Lab", icon=":material/show_chart:", use_container_width=True):
                    state["open_practice"] = True
                    st.rerun()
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
        st.caption("After your first saved test, you’ll see return, drawdown, profit factor and trade count here.")
    with st.expander("How does a strategy test work?"):
        st.write("**1  Define the idea**  ·  Start with an example or describe your own setup.")
        st.write("**2  Review the rules**  ·  Check the market, timeframe and trade conditions. Approval is free.")
        st.write("**3  Run a backtest**  ·  Set history and costs. Every completed run uses one free test, including reruns.")
        st.write("**4  Check the risks**  ·  Review losses and performance on later data before considering a paper test.")
