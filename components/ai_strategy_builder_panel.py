from html import escape

import streamlit as st
from components.market_tools import market_picker
import yaml

from components.strategy_catalog_panel import render_orb_selection

from core.ai_strategy_builder import build_strategy_from_text
from core.schema_to_yaml_compiler import compile_schema_to_yaml
from core.research_contract import strategy_contract_issues
from core.strategy_contract import CONTRACT_VERSION, approve_strategy_contract


def render_ai_strategy_builder_panel(active_stage: str = "thesis"):
    """Render either the thesis editor or the separate blueprint review page."""
    if active_stage == "thesis":
        _render_thesis_editor()
    elif active_stage == "blueprint":
        _render_blueprint()
    else:
        st.info("Use Strategy Brief and Rule Blueprint to define the research contract, then continue to Backtest Results.")


def _render_thesis_editor():
    specification = st.session_state.get("catalog_specification")
    if specification:
        _render_catalog_specification(specification)
        return
    st.markdown('<div class="va-page-kicker">Strategy Brief</div><div class="va-title">Describe your trading setup</div><div class="va-subtitle">Choose a market and timeframe, then write the conditions for entering and exiting. Reviewing rules is free.</div>', unsafe_allow_html=True)
    reset_notice = st.session_state.pop("research_reset_notice", None)
    if reset_notice:
        st.info(reset_notice)
    editor, context = st.columns([1.55, .7], gap="medium")
    with editor:
        with st.container(border=True):
            st.markdown('<div class="va-panel-accent-blue"></div><div class="va-composer"><div class="va-composer-head"><span class="va-ai-orb">✦</span><div><div class="va-panel-badge">YOUR IDEA</div><div class="va-panel-title">When should the strategy trade?</div><div class="va-panel-copy">Include the signal, stop, target and position risk.</div></div></div></div>', unsafe_allow_html=True)
            strategy_text = st.text_area(
                "Strategy idea",
                height=230,
                key="ai_text",
                placeholder="Example: Buy when price crosses above EMA20 and RSI14 is above 50. Use a 1.5 ATR stop and target 2R."
            )
    with context:
        with st.container(border=True):
            st.markdown('<div class="va-panel-accent-teal"></div><div class="va-panel-title">Market & timeframe</div><div class="va-panel-copy">Used for this draft</div><div style="height:.8rem"></div>', unsafe_allow_html=True)
            market = market_picker("ai_market")
            timeframe = st.selectbox("Primary timeframe", ["15m", "1h", "4h", "1d"], index=1, key="ai_timeframe")
            st.markdown('<div class="va-chip">Cost model · explicit</div><div class="va-chip">Hold-out · chronological</div><div class="va-panel-copy" style="margin-top:.9rem">Set costs and history in the Backtest step.</div>', unsafe_allow_html=True)

            if st.button("Explore 140 studies", key="builder_lab", icon=":material/candlestick_chart:"):
                if market:
                    st.session_state["lab_asset"] = market
                    st.session_state["lab_tf"] = timeframe
                st.session_state["active_workspace_stage"] = "indicators"
                st.rerun()
            st.caption("Indicator Lab is free practice. Only supported rules enter the validated backtest.")

    if st.button(
        "Review my rules  →", use_container_width=True, type="primary"
    ):

        if not market:
            st.warning("Choose a valid market before reviewing rules.")
            return
        if not strategy_text.strip():
            st.warning("Please enter a strategy.")
            return

        schema = build_strategy_from_text(
            strategy_text
        )

        if (schema.get("market") and schema["market"] != market) or (
            schema.get("timeframe") and schema["timeframe"] != timeframe
        ):
            st.warning("The strategy specifies a different market or timeframe. Match the selections to the idea before continuing.")
            return
        schema.update(market=market, timeframe=timeframe)
        generated_yaml = _compile_blueprint(schema, market, timeframe)

        # Keep the generated contract separate from the editable Evidence widget.
        # This prevents a stale/blank Streamlit widget value from replacing a new
        # Blueprint between the Thesis and Evidence stages.
        st.session_state.pop("bt_result", None)
        st.session_state["blueprint_yaml"] = generated_yaml
        st.session_state["strategy_yaml"] = generated_yaml
        st.session_state.pop("evidence_yaml_editor", None)
        st.session_state.pop("approved_strategy_yaml", None)
        st.session_state["blueprint_schema"] = schema
        st.session_state.pop("blueprint_assumptions_accepted", None)
        st.session_state["blueprint_approved"] = False
        st.session_state["active_workspace_stage"] = "blueprint"
        st.rerun()


def _render_catalog_specification(specification):
    st.caption(f"Strategy Brief · {specification['id']} · v{specification['version']}")
    st.title(specification["name"])
    st.caption(f"{specification['market']} · {specification['timeframe']}")
    st.info(specification["status"])
    st.subheader("Strategy rules")
    for rule in specification["rules"]:
        st.write(rule)
    st.subheader("What the backtest still needs")
    for gap in specification["implementation_gaps"]:
        st.write(f"• {gap}")
    st.caption(specification["source_concept"])
    if st.button("Start a custom strategy draft"):
        st.session_state.pop("catalog_specification", None)
        for key in ("ai_text", "ai_market", "ai_timeframe", "current_strategy_name",
                    "experiment_version", "experiment_hypothesis"):
            st.session_state.pop(key, None)
        st.rerun()
    if specification["id"] == "PR-002":
        render_orb_selection()


def _render_blueprint():
    st.markdown('<div class="va-page-kicker">Rule Blueprint</div><div class="va-title">Confirm exactly what the AI will test</div><div class="va-subtitle">Check each condition against your idea. Use the Idea step to make changes.</div>', unsafe_allow_html=True)
    schema = st.session_state.get("blueprint_schema")
    if not schema:
        st.info("There is no Rule Blueprint yet. Start by describing the strategy in Strategy Brief.")
        return

    # Repair research sessions created before Blueprint YAML was persisted. The
    # schema is the source of truth at this stage, so a blank YAML value must
    # never be displayed or approved.
    generated_yaml = st.session_state.get("blueprint_yaml")
    if not isinstance(generated_yaml, str) or not generated_yaml.strip():
        generated_yaml = _compile_blueprint(
            schema,
            st.session_state.get("ai_market", "NAS100"),
            st.session_state.get("ai_timeframe", "1h"),
        )
        st.session_state["blueprint_yaml"] = generated_yaml

    current_yaml = st.session_state.get("strategy_yaml")
    if not isinstance(current_yaml, str) or not current_yaml.strip():
        st.session_state["strategy_yaml"] = generated_yaml
        current_yaml = generated_yaml

    components = schema.get("components", [])
    assumptions = schema.get("assumptions", [])
    grouped = {}
    for component in components:
        grouped.setdefault(component.get("category", "other").replace("_", " ").title(), []).append(component.get("component", "rule").replace("_", " ").title())

    base = [
        ("Market", schema.get("market", st.session_state.get("ai_market", "NAS100"))),
        ("Timeframe", schema.get("timeframe", st.session_state.get("ai_timeframe", "1h"))),
    ]
    if schema.get("direction"):
        base.append(("Direction", schema["direction"].title()))
    items = base + [(name, ", ".join(values)) for name, values in grouped.items()]
    cols = st.columns(3)
    for index, (label, value) in enumerate(items):
        with cols[index % 3]:
            tone = ("blue", "teal", "amber")[index % 3]
            st.markdown(f'<div class="va-card va-card-{tone}"><div class="va-card-title">{escape(str(label))}</div><div class="va-card-value">{escape(str(value))}</div></div>', unsafe_allow_html=True)

    if not grouped:
        st.warning("The thesis is still too broad to produce explicit rules. Add the market context, entry trigger, confirmation and risk/exit conditions.")
    else:
        parsed_yaml = {}
        try:
            parsed_yaml = yaml.safe_load(current_yaml) or {}
            issues = strategy_contract_issues(parsed_yaml)
        except yaml.YAMLError as exc:
            issues = [f"Generated Blueprint YAML is invalid: {exc}"]

        if issues:
            st.warning("Edit your idea to resolve these rules before testing.")
            if st.button("Edit my idea", key="fix_rules"):
                st.session_state["active_workspace_stage"] = "thesis"
                st.rerun()
            for issue in issues:
                st.caption(f"• {issue}")

        contract = parsed_yaml.get("strategy_contract", {}) if isinstance(parsed_yaml, dict) else {}
        rules = contract.get("rules", []) if isinstance(contract, dict) else []
        if rules:
            st.markdown(
                f'<div class="va-section-title">Strategy Contract v{CONTRACT_VERSION} · capability review</div>',
                unsafe_allow_html=True,
            )
            st.caption("Every material rule must be executable before this contract can be approved for automated testing.")
            status_icons = {
                "executable": "✅",
                "manual": "👤",
                "ambiguous": "❓",
                "unsupported": "⛔",
            }
            for rule in rules:
                status = str(rule.get("status", "unsupported"))
                with st.container(border=True):
                    st.markdown(
                        f"**{status_icons.get(status, '⛔')} {escape(str(rule.get('rule_id', 'Rule')))} · "
                        f"{escape(str(rule.get('statement', 'Unnamed rule')))}**  \n"
                        f"Status: `{escape(status.upper())}` · Domain: {escape(str(rule.get('domain', 'other')).title())}  \n"
                        f"{escape(str(rule.get('reason', 'No capability explanation recorded.')))}"
                    )

        assumptions_accepted = True
        if assumptions:
            st.warning("The interpreter had to infer the values below. They are not facts supplied by you.")
            for assumption in assumptions:
                st.markdown(
                    f"**{escape(str(assumption.get('field', 'Assumption')))}:** "
                    f"{escape(str(assumption.get('value', '')))}  \n"
                    f"{escape(str(assumption.get('reason', '')))}"
                )
            assumptions_accepted = st.checkbox(
                "I have reviewed and accept these inferred values for this research run.",
                key="blueprint_assumptions_accepted",
            )

        st.markdown('<span class="va-status">Review required</span> &nbsp; <span style="color:#94a3b8;font-size:.86rem">Approval opens test settings. Only a completed backtest uses a free test.</span>', unsafe_allow_html=True)
        action, detail = st.columns([1, 2])
        with action:
            if st.button(
                "Approve & set up test →",
                type="primary",
                use_container_width=True,
                disabled=bool(issues) or not assumptions_accepted,
            ):
                # Freeze the reviewed contract. Evidence must consume this exact
                # value instead of relying on a widget-backed session key.
                approved = approve_strategy_contract(parsed_yaml, assumptions_accepted)
                approved_yaml = yaml.safe_dump(approved, sort_keys=False)
                st.session_state["blueprint_yaml"] = approved_yaml
                st.session_state["approved_strategy_yaml"] = approved_yaml
                st.session_state["strategy_yaml"] = approved_yaml
                st.session_state.pop("evidence_yaml_editor", None)
                st.session_state["blueprint_approved"] = True
                st.session_state["active_workspace_stage"] = "evidence"
                st.rerun()
        with detail:
            with st.expander("Machine contract · generated YAML"):
                st.code(current_yaml, language="yaml")


def _compile_blueprint(schema: dict, market: str, timeframe: str) -> str:
    """Compile and verify the non-empty YAML required by the research workflow."""
    generated_yaml = compile_schema_to_yaml(schema, market=market, timeframe=timeframe)
    if not isinstance(generated_yaml, str) or not generated_yaml.strip():
        raise ValueError("The Blueprint compiler did not produce machine-readable YAML.")
    return generated_yaml
