from streamlit.testing.v1 import AppTest


def test_starter_requires_confirmation_before_replacing_draft():
    app = AppTest.from_string("""
import streamlit as st
from components.trader_home import render_home
if st.session_state.get('active_workspace_stage') != 'thesis':
    render_home([])
""")
    app.session_state["ai_text"] = "Existing draft"
    app.run()
    app.button(key="pick_start").click().run()
    assert not app.exception
    assert next(b for b in app.button if b.label == "Use these rules").disabled
    app.checkbox[0].check().run()
    next(b for b in app.button if b.label == "Use these rules").click().run()
    assert app.session_state["active_workspace_stage"] == "thesis"
    assert app.session_state["ai_text"] != "Existing draft"
    assert not app.session_state["blueprint_approved"]


def test_saved_result_opens_by_id_and_preserves_zero():
    app = AppTest.from_string("""
import streamlit as st
from components.trader_home import render_home
if st.session_state.get("active_workspace_stage") != "experiments":
    render_home([{"record_hash":"r1","full_metrics":{"num_trades":0}}])
""").run()
    assert [m.value for m in app.metric] == ["—", "—", "—", "0"]
    app.button(key="latest_saved").click().run()
    assert app.session_state["open_experiment_record"] == "r1"
    assert app.session_state["active_workspace_stage"] == "experiments"
