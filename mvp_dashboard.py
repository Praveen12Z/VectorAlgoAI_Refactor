# mvp_dashboard.py
# VectorAlgoAI – Strategy Crash-Test MVP Dashboard
# (Public MVP mode: website handles signup; saving/accounts disabled for now)
import traceback
import json
from typing import Dict, Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from components.paid_access import can_test, release_test
import yaml

from core.data_loader import describe_coverage, load_ohlcv, get_symbol
from core.indicators import apply_all_indicators
from core.strategy_config import parse_strategy_yaml, StrategyConfig
from core.backtester_adapter import ExecutionCostModel, run_backtest_v2
from core.research_score import calculate_research_score
from core.capital_verdict import get_capital_verdict
from core.risk_report import build_risk_report
from core.strategy_doctor import build_strategy_doctor
from core.root_cause_analyzer import analyze_root_cause
from core.gradecard import build_gradecard
from core.evidence_policy import evidence_is_sufficient, invalidate_stale_research_state, trade_count
from core.strategy_optimizer import optimize_strategy
from core.market_fit_analyzer import analyze_market_fit
from core.strategy_contract import require_approved_strategy_contract
from core.validation_engine import run_chronological_validation
from core.regime_analyzer import analyze_regime_shift
from core.research_record import build_research_record
from components.strategy_catalog_panel import render_strategy_catalog
from components.butler_research_panel import render_butler_research
from components.intraday_tester_panel import render_dashboard_ema_reclaim, render_intraday_tester
from components.monthly_activity_panel import render_monthly_activity
from core.experiment_tracking import annotate
from components.experiment_library_panel import render_experiment_library, render_uploaded_evidence, label as experiment_label
from core.auth import (
    AccessConfigurationError,
    AccessServiceError,
    AuthSession,
    SupabaseAccessClient,
)

from components.research_panel import render_research_panel
from components.doctor_panel import render_doctor_panel
from components.root_cause_panel import render_root_cause_panel
from components.gradecard_panel import render_gradecard_panel
from components.optimizer_panel import render_optimizer_panel
from components.market_fit_panel import render_market_fit_panel
from components.validation_panel import render_validation_panel
from components.regime_panel import render_regime_panel
from components.market_brief import render_market_brief
from components.trade_chart import render_trade_chart
from components.optimizer_panel import render_optimizer_panel
from components.executive_summary_panel import (
    render_executive_summary
)
from core.strategy_mutation_engine import generate_mutations
from core.mutation_evaluator import evaluate_mutations

from components.mutation_panel import (
    render_mutation_panel
)
from core.evolution_lab import run_evolution_lab

from components.evolution_lab_panel import (
    render_evolution_lab
)

from core.strategy_mutation_engine import generate_mutations
from core.mutation_evaluator import evaluate_mutations
from components.mutation_panel import render_mutation_panel
from components.ai_strategy_builder_panel import render_ai_strategy_builder_panel
from components.workspace_ui import (
    inject_workspace_styles,
    render_workspace_header,
    render_workspace_sidebar,
)





DEFAULT_STRATEGY_YAML = """\
name: "NAS100 Momentum v5 – Pullback System"
market: "NAS100"
timeframe: "1h"

indicators:
  - name: ema20
    type: ema
    period: 20
    source: close

  - name: ema50
    type: ema
    period: 50
    source: close

  - name: ema200
    type: ema
    period: 200
    source: close

  - name: rsi14
    type: rsi
    period: 14
    source: close

  - name: atr14
    type: atr
    period: 14

entry:
  long:
    - left: ema20
      op: ">"
      right: ema50

    - left: ema50
      op: ">"
      right: ema200

    - left: close
      op: "<"
      right: ema20

    - left: close
      op: ">"
      right: ema50

    - left: rsi14
      op: "<"
      right: 55

    - left: rsi14
      op: ">"
      right: 40

  short:
    - left: ema20
      op: "<"
      right: ema50

    - left: ema50
      op: "<"
      right: ema200

    - left: close
      op: ">"
      right: ema20

    - left: close
      op: "<"
      right: ema50

    - left: rsi14
      op: ">"
      right: 45

    - left: rsi14
      op: "<"
      right: 60

exit:
  long:
    - type: atr_sl
      atr_col: atr14
      multiple: 2.0

    - type: atr_tp
      atr_col: atr14
      multiple: 3.5

  short:
    - type: atr_sl
      atr_col: atr14
      multiple: 2.0

    - type: atr_tp
      atr_col: atr14
      multiple: 3.5

risk:
  capital: 10000
  risk_per_trade_pct: 1.0
"""


def _research_storage_client() -> tuple[SupabaseAccessClient, AuthSession]:
    session = st.session_state.get("auth_session")
    if not isinstance(session, AuthSession):
        raise AccessServiceError("Sign in before saving a permanent research record.")
    try:
        config = st.secrets["supabase"]
        return SupabaseAccessClient(config["url"], config["anon_key"]), session
    except (AccessConfigurationError, KeyError, TypeError, AttributeError) as exc:
        raise AccessServiceError("Permanent research storage is not configured.") from exc


def _persist_research_record(record: dict) -> dict:
    try:
        client, session = _research_storage_client()
        saved = client.save_research_record(session, record)
        return {
            "saved": True,
            "record_id": saved.get("id"),
            "record_hash": record["record_hash"],
        }
    except (AccessConfigurationError, AccessServiceError):
        return {
            "saved": False,
            "record_hash": record["record_hash"],
            "message": (
                "Permanent storage is pending database setup. Download this evidence record now; "
                "the backtest result itself remains available in this session."
            ),
        }


def _load_research_records() -> list[dict]:
    client, session = _research_storage_client()
    return [dict(item) for item in client.research_records(session)]


def _render_evidence_intro(bt: Dict[str, Any] | None) -> None:
    """Keep the evidence screen calm: state first, detailed proof second."""
    if bt is None:
        title = "No evidence generated yet"
        copy = "Your approved research contract is ready. Select the historical window in the sidebar, then run the test."
    elif bt.get("error"):
        title = "Evidence test needs attention"
        copy = "The test did not complete. Review the message below, adjust the research contract if needed, then run it again."
    elif bt.get("contract_issues"):
        title = "Research contract needs completion"
        copy = "Complete the missing executable rules in the Blueprint before generating historical evidence."
    else:
        data_range = bt.get("data_range")
        if data_range and len(data_range) == 3:
            start, end, bars = data_range
            title = "Historical evidence generated"
            copy = f"{start} to {end} · {bars:,} bars analysed. This is historical evidence, not a performance forecast."
        else:
            # Cached results from earlier app versions may not include the
            # display-only range metadata. They must never crash the Evidence page.
            title = "Evidence ready to review"
            copy = "Historical results are available. Run the test again to refresh the research record with the selected data window."
    st.markdown(
        f'<div class="va-evidence-banner"><div class="va-evidence-kicker">Research record</div>'
        f'<div class="va-evidence-title">{title}</div><div class="va-evidence-meta">{copy}</div></div>',
        unsafe_allow_html=True,
    )


def _render_workspace_landing(view: str) -> None:
    """Focused product pages for the permanent workspace navigation."""
    if view == "home":
        st.markdown(
            '<div class="va-dashboard-head"><div>'
            '<h1>Research workspace</h1>'
            '<p>Build, test and challenge strategy ideas before they reach capital.</p>'
            '</div><div class="va-dashboard-status">System ready</div></div>',
            unsafe_allow_html=True,
        )
        if st.session_state.pop("open_dashboard_ema_reclaim", False):
            st.session_state["dashboard_view"] = "MNQ EMA Reclaim"
        dashboard_view = st.radio("Dashboard view", ("Overview", "Indicator Lab", "MNQ EMA Reclaim"),
                                  horizontal=True, key="dashboard_view", label_visibility="collapsed")
        if dashboard_view == "Indicator Lab":
            st.subheader("Indicator Lab")
            st.caption(
                "Explore 140 indicators and statistical studies. This browser simulation "
                "runs separately from saved backtests and never changes readiness scores. "
                "Use your own OHLCV file for volume and range studies or try synthetic practice bars."
            )
            lab_url = "https://www.vectoralgoai.com/demo.html"
            st.link_button("Open full screen", lab_url)
            if hasattr(st, "iframe"):
                st.iframe(lab_url + "?embed=1", height=1100)
            else:
                from streamlit.components.v1 import iframe

                iframe(lab_url + "?embed=1", height=1100, scrolling=True)
            return
        if dashboard_view == "MNQ EMA Reclaim":
            render_dashboard_ema_reclaim()
            return

        has_blueprint = bool(st.session_state.get("blueprint_schema"))
        has_evidence = bool(st.session_state.get("bt_result"))
        has_research = has_blueprint or has_evidence or bool(st.session_state.get("strategy_description"))
        stage = "Evidence review" if has_evidence else ("Rule blueprint" if has_blueprint else ("Strategy brief" if has_research else "No active research"))
        try:
            saved = _load_research_records()
            evidence_count = str(len(saved))
        except AccessServiceError:
            saved = None
            evidence_count = "Unavailable"
        capital_state = "Review required" if has_evidence else "Not assessed"

        action, continuation, spacer = st.columns([1.15, 1.45, 2.4])
        with action:
            if st.button("＋  New research", type="primary", use_container_width=True):
                st.session_state["active_workspace_stage"] = "thesis"
                st.rerun()
        with continuation:
            if has_evidence:
                if st.button("Continue evidence review", use_container_width=True):
                    st.session_state["active_workspace_stage"] = "evidence"
                    st.rerun()
            elif has_blueprint:
                if st.button("Continue blueprint", use_container_width=True):
                    st.session_state["active_workspace_stage"] = "blueprint"
                    st.rerun()
            elif has_research:
                if st.button("Continue strategy brief", use_container_width=True):
                    st.session_state["active_workspace_stage"] = "thesis"
                    st.rerun()

        st.markdown(
            f'<div class="va-summary-grid">'
            f'<div class="va-summary-card"><div class="va-summary-label">Active research</div><div class="va-summary-value">{stage}</div><div class="va-summary-meta">Current position in the research workflow</div></div>'
            f'<div class="va-summary-card"><div class="va-summary-label">Evidence records</div><div class="va-summary-value">{evidence_count}</div><div class="va-summary-meta">Recent records, including reviews</div></div>'
            f'<div class="va-summary-card"><div class="va-summary-label">Capital status</div><div class="va-summary-value">{capital_state}</div><div class="va-summary-meta">A verdict requires validated evidence</div></div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        active_index = 2 if has_evidence else (1 if has_blueprint else 0)
        track = [
            ("01", "Strategy brief"),
            ("02", "Rule blueprint"),
            ("03", "Backtest"),
            ("04", "Diagnosis"),
            ("05", "Readiness"),
        ]
        track_html = "".join(
            f'<div class="va-track-item{" active" if index == active_index and has_research else ""}">'
            f'<div class="va-track-number">{number}</div><div class="va-track-name">{label}</div></div>'
            for index, (number, label) in enumerate(track)
        )
        command_title = "Continue current research" if has_research else "Start your first research record"
        command_copy = (
            "Resume from the latest saved stage. Every result stays connected to the exact rules that produced it."
            if has_research else
            "Describe the trading thesis in plain English. Vector AlgoAI will convert it into an explicit rule contract for review."
        )
        st.markdown(
            f'<div class="va-section-title">Research pipeline</div>'
            f'<div class="va-command-card"><div class="va-command-main">'
            f'<div class="va-command-label">Controlled workflow</div>'
            f'<div class="va-command-title">{command_title}</div>'
            f'<div class="va-command-copy">{command_copy}</div></div>'
            f'<div class="va-stage-track">{track_html}</div></div>',
            unsafe_allow_html=True,
        )

        st.subheader("Recent research")
        if saved:
            for record in saved[:5]:
                if st.button(experiment_label(record), key=f"home_{record['record_hash']}"):
                    st.session_state["open_experiment_record"] = record["record_hash"]
                    st.session_state["active_workspace_stage"] = "experiments"
                    st.rerun()
        elif saved is None:
            st.info("Saved research could not be loaded.")
        else:
            st.info("Completed backtests will appear here.")
        render_market_brief("dashboard_brief")
    elif view == "library":
        st.markdown(
            '<div class="va-dashboard-head"><div><h1>Strategy Library</h1>'
            '<p>Browse starter strategies and open one as a research draft.</p></div></div>',
            unsafe_allow_html=True,
        )
        if st.button("Open saved research in Experiments", key="open_experiments_from_library"):
            st.session_state["active_workspace_stage"] = "experiments"
            st.rerun()
        render_strategy_catalog()
    else:
        st.markdown('<div class="va-page-kicker">Settings</div><div class="va-title">Workspace settings</div><div class="va-subtitle">Account and research defaults will be configured here as the MVP grows.</div>', unsafe_allow_html=True)
        st.markdown('<div class="va-card"><div class="va-card-title">Current default</div><div class="va-card-value">NAS100 · 1h research timeframe</div></div>', unsafe_allow_html=True)


def _render_research_tools(stage: str) -> None:
    titles = {"journal": "Trade Journal", "regimes": "Market Regimes", "experiments": "Experiments"}
    if stage == "experiments":
        st.markdown(
            '<div class="va-dashboard-head"><div><h1>Experiments</h1>'
            '<p>Review backtest results, record decisions, and compare runs.</p></div></div>',
            unsafe_allow_html=True,
        )
        if st.button("Browse strategy starters", key="open_library_from_experiments"):
            st.session_state["active_workspace_stage"] = "library"
            st.rerun()
        render_intraday_tester()
        st.markdown("#### Earlier research experiments")
        render_butler_research()
    else:
        st.title(titles[stage])
    if stage == "regimes":
        st.caption("Compare historical market conditions and trade outcomes for a backtest.")
    current = (st.session_state.get("bt_result") or {}).get("research_record")
    try:
        records = {record["record_hash"]: record for record in _load_research_records()}
        storage_available = True
    except AccessServiceError:
        records = {}
        storage_available = False
        st.warning("Saved research storage is unavailable.")

    current_hash = current["record_hash"] if current else None
    if current_hash:
        records.setdefault(current_hash, current)

    def load_record(record_hash):
        if record_hash == current_hash:
            return current
        client, session = _research_storage_client()
        return client.research_record(session, record_hash)

    if not records:
        st.info("Run a backtest to see research here.")
        if stage == "experiments":
            render_uploaded_evidence()
        return
    try:
        if stage == "experiments":
            render_experiment_library(
                list(records.values()), load_record,
                _persist_research_record if storage_available else None,
            )
            return
        selected = st.selectbox("Backtest record", list(records),
                                format_func=lambda h: experiment_label(records[h]),
                                key=f"{stage}_record")
        record = load_record(selected)
    except AccessServiceError:
        st.warning("This saved backtest could not be opened. Please retry.")
        return

    if stage == "regimes":
        st.caption(f"{record['market']} · {record['timeframe']} · {record.get('validation_status', 'Unknown')}")
        analysis = record.get("regime_analysis")
        if analysis:
            render_regime_panel(analysis)
            if analysis.get("status") == "UNAVAILABLE":
                st.caption("Run this strategy again with the updated regime analysis to add historical context to a new record.")
        else:
            st.info("This backtest has no market regime analysis.")
        return

    ledger = pd.DataFrame(record.get("trade_records") or [])
    if ledger.empty:
        st.info("This backtest has no recorded trades.")
        return
    st.caption(f"{record['market']} · {record['timeframe']} · {len(ledger)} recorded trades")
    current_bars = (st.session_state.get("bt_result") or {}).get("df_feat") if selected == current_hash else None
    render_trade_chart(current_bars, ledger, key="journal")
    st.dataframe(ledger, hide_index=True, use_container_width=True)
    st.download_button("Download trades CSV", ledger.to_csv(index=False),
                       f"{selected[:12]}_trades.csv", "text/csv")


def build_ruthless_ai_commentary(metrics: Dict[str, Any], trades_df: pd.DataFrame) -> str:
    grade = metrics.get("grade", "-")
    total_ret = float(metrics.get("total_return_pct", 0.0))
    pf = float(metrics.get("profit_factor", 0.0))
    win_rate = float(metrics.get("win_rate_pct", 0.0))
    num_trades = int(metrics.get("num_trades", 0))

    avg_rr = None
    if isinstance(trades_df, pd.DataFrame) and ("rr" in trades_df.columns):
        rr_series = trades_df["rr"].dropna()
        if not rr_series.empty:
            avg_rr = float(rr_series.mean())

    snapshot = (
        f"**Snapshot:** Grade **{grade}**, Total Return **{total_ret:.2f}%**, "
        f"Profit Factor **{pf:.2f}**, Win Rate **{win_rate:.2f}%**, Trades **{num_trades}**."
    )

    if pf >= 1.05 and total_ret > 0:
        verdict = (
            "The result is positive on this sample, but the edge remains fragile and needs validation across other market conditions."
        )
    elif 0.9 <= pf < 1.05:
        verdict = (
            "The result is close to breakeven. The available evidence does not yet support a claim of a reliable edge."
        )
    else:
        verdict = (
            "The current rule set is losing on this historical sample and requires redesign before further validation."
        )

    issues = []
    if pf < 1.0:
        issues.append("The strategy loses on this sample (PF < 1).")
    elif pf < 1.1:
        issues.append("Profit factor is barely above 1 — any extra friction (slippage, spreads, fees) will erase it.")
    if win_rate < 45:
        issues.append("Win rate is **low (< 45%)**. You are relying heavily on big winners that rarely show up.")
    if num_trades < 20:
        issues.append("Sample size is **small**. Treat conclusions as fragile; this is a preview, not truth.")
    if avg_rr is not None and avg_rr <= 0:
        issues.append(
            f"Average RR is **{avg_rr:.2f}**, meaning you are structured to lose over time — "
            "you risk more on losers than you gain on winners."
        )
    if not issues:
        issues.append("No single catastrophic metric, but nothing here screams *institutional-grade edge* either.")

    issues_md = "\n\n".join([f"• {txt}" for txt in issues])

    actions = [
        "Test stop placement relative to volatility, without changing multiple variables at once.",
        "Test take-profit placement as a controlled experiment, not an assumption.",
        "Introduce a **regime filter** (trend vs chop, low vs high volatility) and *refuse to trade* in the wrong regime.",
        "Add additional confluence at entry instead of firing signals at every EMA touch.",
    ]
    if avg_rr is not None and avg_rr <= 0:
        actions.append("Rebuild the RR structure: your average winner must be **meaningfully larger** than your average loser.")

    actions_md = "\n\n".join([f"• {txt}" for txt in actions])

    return f"""
**Research commentary**

{snapshot}

Capital readiness is based on the evidence available today. {verdict}

### Key Issues Detected
{issues_md}

### Suggested research steps
{actions_md}

**Current conclusion:** Do not increase capital exposure from this test alone. Complete the next validation step before changing the readiness decision.
"""


def run_mvp_dashboard():
    invalidate_stale_research_state(st.session_state)
    if "active_workspace_stage" not in st.session_state:
        st.session_state["active_workspace_stage"] = "home"
    if "strategy_yaml" not in st.session_state:
        st.session_state["strategy_yaml"] = DEFAULT_STRATEGY_YAML
    if "current_strategy_name" not in st.session_state:
        st.session_state["current_strategy_name"] = ""
    if "bt_result" not in st.session_state:
        st.session_state["bt_result"] = None
    if "active_workspace_view" not in st.session_state:
        st.session_state["active_workspace_view"] = "home"

    inject_workspace_styles()
    active_stage = st.session_state.get("active_workspace_stage", "home")
    timeframe = st.session_state.get("ai_timeframe", "1h")
    approved_yaml = st.session_state.get("approved_strategy_yaml")
    if active_stage == "evidence" and approved_yaml:
        timeframe = (yaml.safe_load(approved_yaml) or {}).get("timeframe", timeframe)
    years, show_trade_lines, show_rr_labels, validation_settings = render_workspace_sidebar(timeframe)
    render_workspace_header(active_stage)

    if active_stage in {"home", "library", "settings"}:
        _render_workspace_landing(active_stage)
        return

    if active_stage in {"journal", "regimes", "experiments"}:
        _render_research_tools(active_stage)
        return

    if active_stage in {"thesis", "blueprint"}:
        render_ai_strategy_builder_panel(active_stage)
        return

    if active_stage not in {"evidence", "diagnosis", "readiness"}:
        st.session_state["active_workspace_stage"] = "thesis"
        st.rerun()

    run_clicked = False
    if active_stage == "evidence":
        st.markdown('<div class="va-page-kicker">Backtest Results</div><div class="va-title">Test the approved rules against history</div><div class="va-subtitle">Cost-aware execution with a chronological development and hold-out split.</div>', unsafe_allow_html=True)
        _render_evidence_intro(st.session_state.get("bt_result"))
        if not st.session_state.get("blueprint_approved"):
            st.info("Approve the Rule Blueprint before running the backtest.")
        with st.expander("Experiment details", expanded=True):
            st.text_input("Research name", key="current_strategy_name", placeholder="NAS100 EMA Reclaim")
            st.text_input("Version label", key="experiment_version", placeholder="C")
            st.text_area("Hypothesis / what changed and why", key="experiment_hypothesis")
            try:
                parents = {r['record_hash']: r for r in _load_research_records()}
            except AccessServiceError:
                parents = {}
                st.caption("Saved parents are temporarily unavailable. You can still run independent research.")
            st.selectbox("Parent saved record", [None, *parents], key="experiment_parent",
                         format_func=lambda h: experiment_label(parents[h]) if h in parents else "None — independent research")
        run_clicked = st.button(
            "Run Backtest", use_container_width=False, type="primary",
            disabled=not can_test() or not st.session_state.get("blueprint_approved", False),
        )

        approved_yaml = st.session_state.get("approved_strategy_yaml")
        if not isinstance(approved_yaml, str) or not approved_yaml.strip():
            approved_yaml = st.session_state.get("blueprint_yaml")
        if isinstance(approved_yaml, str) and approved_yaml.strip():
            # Initialize the editable Evidence copy once. A separate widget key
            # prevents a stale blank text area from erasing the approved contract.
            if not isinstance(st.session_state.get("evidence_yaml_editor"), str) or not st.session_state.get("evidence_yaml_editor", "").strip():
                st.session_state["evidence_yaml_editor"] = approved_yaml

        with st.expander("Advanced configuration", expanded=False):
            st.caption("Optional. Inspect or adjust the machine-readable rules before running the test.")
            st.text_area("YAML strategy configuration", height=330, key="evidence_yaml_editor")

    if run_clicked and can_test():
        try:
            evidence_yaml = st.session_state.get("evidence_yaml_editor")
            if not isinstance(evidence_yaml, str) or not evidence_yaml.strip():
                evidence_yaml = st.session_state.get("approved_strategy_yaml") or st.session_state.get("blueprint_yaml")
            evidence_contract = yaml.safe_load(evidence_yaml)
            if not isinstance(evidence_contract, dict):
                raise ValueError("The approved Strategy Contract must be a YAML object.")
            require_approved_strategy_contract(evidence_contract)
            cfg: StrategyConfig = parse_strategy_yaml(evidence_yaml)
            st.session_state["strategy_yaml"] = evidence_yaml
            df_price = load_ohlcv(cfg.market, cfg.timeframe, years)

            if df_price is None or df_price.empty:
                st.session_state["bt_result"] = {"error": "No price data loaded."}
            else:
                df_feat = apply_all_indicators(df_price, cfg)
                cost_model = ExecutionCostModel(
                    spread_points=validation_settings["spread_points"],
                    slippage_points_per_side=validation_settings["slippage_points_per_side"],
                    commission_per_unit_round_turn=validation_settings[
                        "commission_per_unit_round_turn"
                    ],
                )
                validation = run_chronological_validation(
                    df_feat,
                    cfg,
                    cost_model,
                    holdout_pct=validation_settings["holdout_pct"],
                )
                regime_analysis = analyze_regime_shift(df_feat, cfg, validation)
                validation["regime_analysis"] = regime_analysis
                full_result = validation["full"]
                metrics = full_result["metrics"]
                metrics["data_coverage"] = describe_coverage(df_price, cfg.market, cfg.timeframe, years)
                metrics["session_filter"] = {
                    "applied": bool(cfg.raw.get("session_rejection")),
                    "bars_before": len(df_price),
                    "bars_after": len(df_price),
                }
                weaknesses = full_result["weaknesses"]
                suggestions = full_result["suggestions"]
                trades_df = full_result["trades"]
                record = build_research_record(
                    strategy_name=st.session_state.get("current_strategy_name") or cfg.name,
                    strategy_yaml=evidence_yaml,
                    contract=evidence_contract,
                    cfg=cfg,
                    validation=validation,
                )
                record = annotate(record,
                    version=st.session_state.get("experiment_version", ""),
                    hypothesis=st.session_state.get("experiment_hypothesis", ""),
                    parent_record_hash=st.session_state.get("experiment_parent"))
                if not release_test():
                    return
                persistence = _persist_research_record(record)

                st.session_state["bt_result"] = {
                    "cfg": cfg,
                    "df_feat": df_feat,
                    "metrics": metrics,
                    "weaknesses": weaknesses,
                    "suggestions": suggestions,
                    "trades_df": trades_df,
                    "validation": validation,
                    "research_record": record,
                    "persistence": persistence,
                    "data_range": (df_price.index[0].date(), df_price.index[-1].date(), len(df_price)),
                }

        except Exception as e:
            st.session_state["bt_result"] = {"error": str(e), "traceback": traceback.format_exc()}

        # The banner is rendered before the action button. Start a clean pass
        # so it immediately reflects the result generated above.
        st.rerun()

    bt = st.session_state.get("bt_result")
    if bt is None:
        st.info("Run an evidence test to unlock this research stage.")
        return

    if "error" in bt:
        st.error("Error running backtest:")
        st.code(bt["error"])
        if "traceback" in bt:
            st.code(bt["traceback"])
        return

    cfg: StrategyConfig = bt["cfg"]
    df_feat: pd.DataFrame = bt["df_feat"]
    metrics = bt["metrics"]
    weaknesses = bt["weaknesses"]
    suggestions = bt["suggestions"]
    trades_df: pd.DataFrame = bt["trades_df"]
    validation = bt.get("validation", {})
    regime_analysis = validation.get("regime_analysis", {})
    research_record = bt.get("research_record", {})
    persistence = bt.get("persistence", {})
    data_start, data_end, data_bars = bt["data_range"]

    # =====================================================
    # RESEARCH LAYER
# =====================================================

    research = calculate_research_score(metrics)
    verdict = get_capital_verdict(metrics)
    risk = build_risk_report(metrics)

    doctor = build_strategy_doctor(metrics)
    root_cause = analyze_root_cause(metrics)

    optimizer = optimize_strategy(metrics)

    gradecard = build_gradecard(metrics)
    baseline_trades = trade_count(metrics)
    can_compare_markets = evidence_is_sufficient(metrics)

    if active_stage == "diagnosis":
        st.markdown('<div class="va-page-kicker">Strategy Diagnosis</div><div class="va-title">Why this version is not capital-ready</div><div class="va-subtitle">VectorAlgoAI separates observed weaknesses from suggested experiments.</div>', unsafe_allow_html=True)
        market_fit = analyze_market_fit(cfg, years, metrics) if can_compare_markets else []
        render_doctor_panel(doctor)
        render_root_cause_panel(root_cause)
        if regime_analysis:
            render_regime_panel(regime_analysis)
        render_market_fit_panel(market_fit, baseline_trades)
        render_optimizer_panel(optimizer)
        return

    if active_stage == "readiness":
        st.markdown('<div class="va-page-kicker">Deployment Readiness</div><div class="va-title">Should this strategy receive capital?</div><div class="va-subtitle">Capital decisions are gated by evidence—not optimism.</div>', unsafe_allow_html=True)
        market_fit = analyze_market_fit(cfg, years, metrics) if can_compare_markets else []
        render_executive_summary(research, verdict, doctor, gradecard, optimizer, market_fit)
        render_research_panel(cfg, data_start, data_end, data_bars, research, verdict, risk, metrics)
        render_gradecard_panel(gradecard)
        return

    st.markdown('<div class="va-section-title">Cost-aware full-sample evidence</div>', unsafe_allow_html=True)
    st.caption(f"Price source: Yahoo Finance / local cache · {get_symbol(cfg.market)} · {cfg.timeframe}. Cache freshness and missing sessions are not independently verified.")
    if cfg.market == "NAS100":
        st.info("NAS100 currently uses the Nasdaq-100 cash index (^NDX) as a research proxy. It is not a broker CFD or NQ/MNQ futures execution feed.")
    st.markdown('<div class="va-section-copy">This full-window result includes the selected execution-cost assumptions. Deployment still depends on the separate hold-out decision below.</div>', unsafe_allow_html=True)
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Total return", f"{metrics.get('total_return_pct', 0.0):.2f} %")
    m2.metric("Profit factor", f"{metrics.get('profit_factor', 0.0):.2f}")
    m3.metric("Win rate", f"{metrics.get('win_rate_pct', 0.0):.2f} %")
    m4.metric("Max drawdown", f"{metrics.get('max_drawdown_pct', 0.0):.2f} %")
    m5.metric("Trades", int(metrics.get("num_trades", 0)))

    if validation:
        render_validation_panel(validation)
        render_monthly_activity(validation)
    st.caption("Execution: signal on completed bar, entry at next available open; protective exits active immediately. Stop and target anchors follow the approved rules. Costs are deducted as round-trip cash charges. Drawdown uses bar-close equity, not worst intrabar equity. Sizing uses fractional units without broker lot or margin constraints.")
    if persistence.get("saved"):
        st.success(
            f"Permanent evidence record saved · {persistence.get('record_hash', '')[:12]}"
        )
    elif persistence:
        st.warning(persistence.get("message", "Permanent evidence storage is unavailable."))
    if research_record:
        st.download_button(
            "Download immutable evidence record",
            json.dumps(research_record, indent=2, ensure_ascii=False).encode("utf-8"),
            file_name=f"{research_record['record_hash'][:12]}_evidence.json",
            mime="application/json",
        )

    render_trade_chart(df_feat, trades_df, key="evidence")

    diagnostics = metrics.get("signal_diagnostics")
    if diagnostics:
        with st.expander("Why this many trades?", expanded=True):
            st.caption("Counts refer to completed bars, not unique setups. The engine gives long signals priority when both directions qualify. A position open at the next bar's start blocks a new entry, even if it closes later in that bar.")
            coverage = metrics.get("data_coverage")
            if coverage and active_stage == "evidence" and coverage["requested_years"] != years:
                st.info("History selection changed. Click Run Backtest to test the new window. The results shown are from the previous run.")
            if coverage:
                st.caption(
                    f"{coverage['source']} · {coverage['symbol']} · {coverage['bar_interval']} · "
                    f"Timestamp timezone: {coverage['timezone']}"
                )
                st.caption(
                    "Configured download period: "
                    f"{coverage['configured_download_period']}. Loaded: {coverage['first_bar']} through "
                    f"{coverage['last_bar']}."
                )
                st.caption(
                    f"Intervals longer than one bar: {coverage['intervals_longer_than_bar']}. "
                    f"Largest interval: {coverage['largest_interval'] or 'unavailable'}. "
                    "These intervals include scheduled market closures."
                )
                st.dataframe(
                    pd.DataFrame([{"Month": month, "Loaded bars": count}
                                  for month, count in coverage["bars_by_month"].items()]),
                    hide_index=True, use_container_width=True,
                )
            session_filter = metrics.get("session_filter")
            if session_filter and session_filter["applied"]:
                st.caption("New York session rules applied. Entries use complete 09:30–16:00 sessions, "
                           "with one trade per day. Each split needs its own prior-session reference.")
            elif session_filter:
                st.caption(
                    f"No session filter applied · {session_filter['bars_before']} input bars → "
                    f"{session_filter['bars_after']} bars after the session stage."
                )
            counts = {"Bars evaluated by the backtester": "bars_loaded",
                      "Signal bars with a following open": "signal_bars_with_next_open",
                      "Bars passing all entry rules": "qualifying_signal_bars",
                      "Blocked by an existing position": "blocked_open_position",
                      "Blocked by exhausted capital": "blocked_nonpositive_equity",
                      "Blocked by invalid stop at entry": "blocked_invalid_entry_stop",
                      "Entries executed": "entries_executed",
                      "Final-bar signal with no following open": "final_bar_signal_without_next_open"}
            if "blocked_daily_trade_limit" in diagnostics:
                counts["Blocked by daily trade limit"] = "blocked_daily_trade_limit"
            stage_counts = [{"Stage": label, "Count": diagnostics.get(key, 0)}
                            for label, key in counts.items()]
            stage_counts.insert(2, {
                "Stage": "Bars with a following open that failed entry rules",
                "Count": diagnostics["signal_bars_with_next_open"] - diagnostics["qualifying_signal_bars"],
            })
            stage_counts.append({"Stage": "Closed trades", "Count": metrics["num_trades"]})
            st.dataframe(pd.DataFrame(stage_counts),
                         hide_index=True, use_container_width=True)
            rows = [{**rule, "rule": json.dumps(rule["rule"], sort_keys=True)}
                    for rule in diagnostics["rules"]]
            st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
            st.caption("Passed alone evaluates each rule independently; passed cumulatively also requires all preceding rules on that side. Missing indicator history can fail a rule. These counts explain filtering, not profitability or causation. Final-bar signals are separate because no next opening price exists.")
    else:
        st.info("Rerun this strategy to generate signal diagnostics; older evidence remains unchanged.")


    with st.expander("Full backtest chart"):
        fig = go.Figure()
        fig.add_trace(
            go.Candlestick(
                x=df_feat.index,
                open=df_feat["open"],
                high=df_feat["high"],
                low=df_feat["low"],
                close=df_feat["close"],
                name="Price",
                increasing_line_width=2,
                decreasing_line_width=2,
                increasing_line_color="#0f9f9a",
                decreasing_line_color="#d05268",
                increasing_fillcolor="rgba(15,159,154,0.62)",
                decreasing_fillcolor="rgba(208,82,104,0.62)",
            )
        )

        for col, label in [("ema20", "EMA 20"), ("ema50", "EMA 50"), ("ema200", "EMA 200")]:
            if col in df_feat.columns:
                fig.add_trace(go.Scatter(x=df_feat.index, y=df_feat[col], mode="lines", name=label, line=dict(width=1.3)))

        if isinstance(trades_df, pd.DataFrame) and (not trades_df.empty):
            closed = trades_df.dropna(subset=["exit_time"]).copy()
            wins = closed[closed["pnl"] > 0]
            losses = closed[closed["pnl"] <= 0]

            win_long = wins[wins["direction"] == "long"]
            win_short = wins[wins["direction"] == "short"]
            loss_long = losses[losses["direction"] == "long"]
            loss_short = losses[losses["direction"] == "short"]

            entry_size = 9
            exit_size = 8

            if not win_long.empty:
                fig.add_trace(go.Scatter(x=win_long["entry_time"], y=win_long["entry_price"], mode="markers",
                                         marker_symbol="triangle-up", marker_size=entry_size,
                                         marker_color="rgba(15,159,154,0.92)", name="Long Entry (Win)"))
            if not loss_long.empty:
                fig.add_trace(go.Scatter(x=loss_long["entry_time"], y=loss_long["entry_price"], mode="markers",
                                         marker_symbol="triangle-up", marker_size=entry_size,
                                         marker_color="rgba(208,82,104,0.95)", name="Long Entry (Loss)"))
            if not win_short.empty:
                fig.add_trace(go.Scatter(x=win_short["entry_time"], y=win_short["entry_price"], mode="markers",
                                         marker_symbol="triangle-down", marker_size=entry_size,
                                         marker_color="rgba(15,159,154,0.92)", name="Short Entry (Win)"))
            if not loss_short.empty:
                fig.add_trace(go.Scatter(x=loss_short["entry_time"], y=loss_short["entry_price"], mode="markers",
                                         marker_symbol="triangle-down", marker_size=entry_size,
                                         marker_color="rgba(208,82,104,0.95)", name="Short Entry (Loss)"))

            if not wins.empty:
                fig.add_trace(go.Scatter(x=wins["exit_time"], y=wins["exit_price"], mode="markers",
                                         marker_symbol="x", marker_size=exit_size,
                                         marker_color="rgba(15,159,154,0.92)", name="Exit (Win)"))
            if not losses.empty:
                fig.add_trace(go.Scatter(x=losses["exit_time"], y=losses["exit_price"], mode="markers",
                                         marker_symbol="x", marker_size=exit_size,
                                         marker_color="rgba(208,82,104,0.95)", name="Exit (Loss)"))

            if show_trade_lines and not closed.empty:
                closed_for_lines = closed.tail(10)
                wins_for_lines = closed_for_lines[closed_for_lines["pnl"] > 0]
                losses_for_lines = closed_for_lines[closed_for_lines["pnl"] <= 0]

                added_win_legend = False
                added_loss_legend = False

                for _, row in wins_for_lines.iterrows():
                    fig.add_trace(go.Scatter(
                        x=[row["entry_time"], row["exit_time"]],
                        y=[row["entry_price"], row["exit_price"]],
                        mode="lines",
                        line=dict(color="rgba(15,159,154,0.72)", width=1.5),
                        name="Winning Trade" if not added_win_legend else "",
                        showlegend=not added_win_legend,
                    ))
                    added_win_legend = True

                for _, row in losses_for_lines.iterrows():
                    fig.add_trace(go.Scatter(
                        x=[row["entry_time"], row["exit_time"]],
                        y=[row["entry_price"], row["exit_price"]],
                        mode="lines",
                        line=dict(color="rgba(208,82,104,0.78)", width=1.5),
                        name="Losing Trade" if not added_loss_legend else "",
                        showlegend=not added_loss_legend,
                    ))
                    added_loss_legend = True

            if show_rr_labels and ("rr" in closed.columns):
                label_trades = closed.tail(10).copy()
                texts = []
                for rr in label_trades["rr"]:
                    if pd.isna(rr):
                        texts.append("")
                    else:
                        sign = "+" if rr > 0 else ""
                        texts.append(f"RR {sign}{rr:.1f}")

                fig.add_trace(go.Scatter(
                    x=label_trades["exit_time"], y=label_trades["exit_price"],
                    mode="text", text=texts, textposition="top center",
                    textfont=dict(size=9), name="RR", showlegend=False
                ))

        fig.update_layout(
            dragmode="pan",
            hovermode="closest",
            xaxis_rangeslider_visible=False,
            margin=dict(l=0, r=0, t=30, b=0),
            height=520,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="#fbfdff",
            font=dict(color="#5c6f86"),
            colorway=["#2563eb", "#0f9f9a", "#7c8ba1"],
            xaxis=dict(gridcolor="#e9eff5", zerolinecolor="#dbe4ee",
                       range=[df_feat.index[0], df_feat.index[-1]]),
            yaxis=dict(side="right", gridcolor="#e9eff5", zerolinecolor="#dbe4ee"),
        )

        fig.update_traces(hoverinfo="skip", selector={"type": "scatter", "mode": "text"})
        st.plotly_chart(fig, use_container_width=True, config={"scrollZoom": True, "displaylogo": False})

    st.markdown('<div class="va-section-title">Closed-trade cumulative P&L</div>', unsafe_allow_html=True)
    st.caption("This chart shows realized trade P&L. Reported drawdown also includes unrealized losses at bar closes.")
    if trades_df.empty or ("pnl" not in trades_df.columns):
        st.info("No equity curve available (no closed trades).")
    else:
        st.line_chart(trades_df["pnl"].cumsum())

    st.markdown('<div class="va-section-title">Trade record</div>', unsafe_allow_html=True)
    st.caption("signal_time identifies the source candle; the decision uses its completed close. entry_time and exit_time identify execution candles, not exact intrabar timestamps.")
    if trades_df.empty:
        st.warning("No trades generated by this strategy on the selected data.")
    else:
        st.dataframe(trades_df, use_container_width=True)
        csv_bytes = trades_df.to_csv(index=False).encode("utf-8")

        def _safe_name(txt: str) -> str:
            return "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in (txt or "").strip()) or "strategy"

        base_name = _safe_name(st.session_state.get("current_strategy_name") or cfg.name)
        market_tag = _safe_name(cfg.market)

        st.download_button("Download Trades CSV", csv_bytes, f"{base_name}_{market_tag}_trades.csv", "text/csv", use_container_width=True)

        current_yaml = st.session_state.get("strategy_yaml", DEFAULT_STRATEGY_YAML)
        st.download_button("Download Strategy YAML", current_yaml.encode("utf-8"), f"{base_name}_{market_tag}.yaml", "text/yaml", use_container_width=True)

    st.markdown('<div class="va-section-title">Observed weaknesses</div>', unsafe_allow_html=True)
    if not weaknesses:
        st.write("- No major weaknesses detected (on this sample).")
    else:
        for w in weaknesses:
            st.write(f"- {w}")

    st.markdown('<div class="va-section-title">Research next steps</div>', unsafe_allow_html=True)
    if not suggestions:
        st.write("- No specific suggestions (try different parameters).")
    else:
        for s in suggestions:
            st.write(f"- {s}")

    with st.expander("Detailed strategy commentary", expanded=False):
        st.markdown(build_ruthless_ai_commentary(metrics, trades_df))


if __name__ == "__main__":
    from components.paid_access import require_paid_access
    if require_paid_access():
        run_mvp_dashboard()
