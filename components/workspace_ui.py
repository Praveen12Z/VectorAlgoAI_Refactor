"""UI primitives for the VectorAlgoAI strategy research workspace."""
from __future__ import annotations

from html import escape
import streamlit as st
from core.data_loader import history_year_limit


STAGES = (
    ("thesis", "01", "Idea", "✦"),
    ("blueprint", "02", "Rules", "◇"),
    ("evidence", "03", "Backtest", "◫"),
    ("diagnosis", "04", "Diagnosis", "⌁"),
    ("readiness", "05", "Readiness", "↗"),
)

WORKSPACE_ITEMS = (
    ("home", ":material/dashboard:", "Dashboard"),
    ("thesis", ":material/add_circle:", "Strategy builder"),
    ("library", ":material/auto_stories:", "Strategy Library"),
    ("indicators", ":material/candlestick_chart:", "Indicator Lab"),
    ("mnq", ":material/ssid_chart:", "MNQ EMA Reclaim"),
)

INTELLIGENCE_ITEMS = (
    ("journal", ":material/receipt_long:", "Trade Journal"),
    ("regimes", ":material/monitoring:", "Market Regimes"),
    ("experiments", ":material/science:", "Experiments"),
)


def inject_workspace_styles() -> None:
    """Apply the quiet, permanent-shell product design."""
    st.markdown("""
    <style>
      :root { --bg:#f4f7fb; --sidebar:#f9fbfe; --surface:#fff; --surface-2:#edf3f8;
        --line:#dbe4ee; --line-soft:#e9eff5; --text:#10233f; --muted:#5c6f86;
        --faint:#8a9aaf; --blue:#2563eb; --blue-strong:#1d4ed8; --blue-bg:#eaf1ff;
        --teal:#0f9f9a; --teal-strong:#0b7f7b; --teal-bg:#e7f8f6;
        --green:#168568; --green-bg:#eaf8f2; --amber:#b7791f; --amber-bg:#fff7e6;
        --red:#c24156; --red-bg:#fff0f2; }
      .stApp { background:linear-gradient(135deg,#f8fbff 0%,var(--bg) 46%,#f2f8f8 100%); color:var(--text); }
      /* Keep Streamlit's host controls available, but do not let their header
         create a second, empty product header above the workspace. */
      [data-testid="stHeader"] { background:transparent; height:0 !important; min-height:0 !important; }
      [data-testid="stHeader"] [data-testid="stToolbar"] { top:.45rem; right:.55rem; }
      /* Streamlit owns sidebar width and the collapsed offset. */
      [data-testid="stSidebar"] { background:linear-gradient(180deg,#fbfdff 0%,var(--sidebar) 58%,#f3f8fa 100%); border-right:1px solid var(--line); }
      [data-testid="stSidebar"] [data-testid="stSidebarContent"] { padding:.85rem .65rem 1rem; display:flex; flex-direction:column; min-height:100%; }
      [data-testid="stSidebar"] .stButton { margin:.08rem 0; }
      [data-testid="stMainBlockContainer"] { width:100%; max-width:1680px; margin-inline:0; box-sizing:border-box; padding:0 clamp(16px, 2.5vw, 40px) 4rem !important; }
      h1,h2,h3 { color:var(--text); letter-spacing:-.035em; }
      .va-brand-wrap { display:flex; align-items:center; gap:.6rem; padding:.15rem .5rem .75rem; }
      .va-mark { width:34px; height:34px; display:grid; place-items:center; color:#7f92f2; flex:0 0 34px; }
      .va-mark svg { width:100%; height:100%; display:block; }
      .va-brand { font-size:1rem; font-weight:760; color:var(--text); letter-spacing:-.025em; }
      .va-brand b { color:var(--blue); font-weight:760; }
      .va-brand-sub { display:block; color:var(--faint); font-size:.61rem; font-style:italic; letter-spacing:.07em; margin-top:.14rem; }
      .va-side-label { color:#71839b; font-size:.68rem; font-weight:780; letter-spacing:.11em; text-transform:uppercase; margin:1.15rem .58rem .42rem; }
      .va-side-separator { border-top:1px solid var(--line-soft); margin:1.28rem .55rem 0; }
      .va-research-card { background:#f8fafc; border:1px solid var(--line); border-radius:8px; padding:.68rem .75rem; margin:0 .5rem .35rem; }
      .va-research-name { color:var(--text); font-size:.76rem; font-weight:650; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
      .va-research-meta { color:var(--faint); font-size:.68rem; margin-top:.22rem; }
      [class*="st-key-nav_"] button { border:0 !important; background:transparent !important; text-align:left; box-shadow:none !important; color:#42546b !important; min-height:2.7rem; padding:.36rem .6rem; font-size:.86rem; font-weight:600; border-radius:9px; }
      [class*="st-key-nav_"] button:hover { background:#edf4fb !important; color:var(--text) !important; }
      [class*="st-key-nav_"] button[kind="primary"] { background:linear-gradient(90deg,var(--blue-bg),#edf8fa) !important; color:#1e4fae !important; box-shadow:inset 3px 0 0 var(--blue) !important; outline:0; }
      [class*="st-key-nav_"] button { justify-content:flex-start; gap:.65rem; }
      [class*="st-key-nav_"] button [data-testid="stIconMaterial"] {
        display:inline-grid; place-items:center; flex:0 0 1.8rem;
        width:1.8rem; height:1.8rem; border-radius:7px;
        background:#eaf0f8; color:#405b81; font-size:1.14rem;
      }
      [class*="st-key-nav_"] button[kind="primary"] [data-testid="stIconMaterial"] {
        background:#dbe8ff; color:#1d4ed8;
      }
      .va-topbar { display:flex; align-items:center; justify-content:space-between; gap:1rem; min-height:72px; padding:0; border-bottom:1px solid var(--line); }
      .va-topbar-left{display:flex;align-items:center;gap:1rem;min-width:0}.va-main-brand{display:flex;align-items:center;gap:.55rem;flex:0 0 auto}.va-main-brand-mark{display:grid;place-items:center;width:31px;height:31px;color:#788df0}.va-main-brand-mark svg{width:31px;height:31px;display:block}.va-main-brand-copy{color:var(--text);font-size:.88rem;font-weight:780;letter-spacing:-.025em;white-space:nowrap}.va-main-brand-copy b{color:var(--blue)}.va-top-divider{width:1px;height:24px;background:var(--line)}
      .va-crumb { color:var(--muted); font-size:.86rem; overflow:hidden;text-overflow:ellipsis;white-space:nowrap; } .va-crumb b { color:var(--text); font-weight:700; }
      .va-top-actions { display:flex; align-items:center; gap:.55rem; }
      .va-draft { color:#475467; background:#f2f4f7; border-radius:999px; padding:.2rem .5rem; font-size:.63rem; margin-left:.35rem; }
      .va-top-status { color:#667085; background:transparent; border:0; padding:.22rem; font-size:.66rem; white-space:nowrap; }
      .va-top-status i { display:inline-block; width:6px; height:6px; border-radius:50%; background:var(--teal); box-shadow:0 0 0 3px var(--teal-bg); margin-right:.42rem; vertical-align:1px; }
      .va-page-kicker { display:inline-flex; align-items:center; gap:.38rem; color:var(--blue-strong); background:var(--blue-bg); border:1px solid #cfe0ff; border-radius:999px; padding:.25rem .58rem; font-size:.63rem; font-weight:760; letter-spacing:.09em; text-transform:uppercase; margin-top:1.45rem; }
      .va-page-kicker::before { content:""; width:6px; height:6px; border-radius:50%; background:var(--teal); box-shadow:0 0 0 3px rgba(15,159,154,.12); }
      .va-title { font-size:1.72rem; font-weight:570; line-height:1.13; letter-spacing:-.04em; margin:.34rem 0 .35rem; }
      .va-subtitle { color:var(--muted); font-size:.91rem; max-width:720px; line-height:1.55; margin:0 0 1.35rem; }
      .va-workflow { display:flex; align-items:center; gap:0; margin:1.05rem 0 1.8rem; overflow-x:auto; }
      .va-step { display:flex; align-items:center; color:var(--faint); font-size:.72rem; white-space:nowrap; }
      .va-step-dot { display:grid; place-items:center; width:22px; height:22px; border:1px solid var(--line); border-radius:50%; margin-right:.38rem; font-size:.62rem; font-weight:700; }
      .va-step.active { color:var(--blue); } .va-step.active .va-step-dot { border-color:var(--blue); background:var(--blue-bg); color:var(--blue); }
      .va-step.done { color:var(--teal-strong); } .va-step.done .va-step-dot { border-color:#72c9c3; background:var(--teal-bg); color:var(--teal-strong); }
      .va-step-line { width:34px; height:1px; background:var(--line); margin:0 .58rem; }
      .va-step-line.done { background:#72c9c3; }
      .va-workflow-row { margin:0 0 .1rem; height:0; }
      [class*="st-key-workflow_"] { margin-top:-.18rem !important; }
      [class*="st-key-workflow_"] button { min-height:2rem !important; height:2rem !important; padding:0 .18rem !important; border:0 !important; border-bottom:1px solid var(--line) !important; border-radius:0 !important; background:transparent !important; color:var(--faint) !important; font-size:.67rem !important; text-align:center; box-shadow:none !important; white-space:nowrap; }
      [class*="st-key-workflow_"] button:hover { background:transparent !important; color:var(--text) !important; border-bottom-color:#9db8e8 !important; }
      [class*="st-key-workflow_"] button[kind="primary"] { background:transparent !important; color:#174ea6 !important; border-bottom-color:var(--blue) !important; }
      .va-card { position:relative; overflow:hidden; background:linear-gradient(180deg,#fff 0%,#fbfdff 100%); border:1px solid var(--line); border-radius:12px; padding:1.05rem; min-height:108px; box-shadow:0 7px 22px rgba(34,66,105,.06); }
      .va-card::after { content:""; position:absolute; inset:0 auto 0 0; width:3px; background:#b8cdf0; }
      .va-card-blue { background:linear-gradient(145deg,#fff 25%,#eef4ff); border-color:#cdddf7; }.va-card-blue::after{background:var(--blue)}
      .va-card-teal { background:linear-gradient(145deg,#fff 25%,#eaf9f7); border-color:#c8e7e3; }.va-card-teal::after{background:var(--teal)}
      .va-card-amber { background:linear-gradient(145deg,#fff 25%,#fff7e8); border-color:#f0dfbd; }.va-card-amber::after{background:#d99a2b}
      .va-composer { background:transparent; padding:0; }
      .va-composer-head { display:flex; gap:.7rem; align-items:flex-start; margin-bottom:.8rem; }
      .va-ai-orb { display:grid; place-items:center; flex:0 0 34px; width:34px; height:34px; border-radius:9px; background:linear-gradient(135deg,var(--blue-bg),var(--teal-bg)); color:var(--teal-strong); box-shadow:inset 0 0 0 1px rgba(15,159,154,.15); }
      .va-panel-title { color:var(--text); font-size:.92rem; font-weight:620; margin-bottom:.15rem; }
      .va-panel-copy { color:var(--muted); font-size:.73rem; line-height:1.45; }
      .va-panel-badge { display:inline-flex; align-items:center; color:var(--teal-strong); background:var(--teal-bg); border:1px solid #c1e7e2; border-radius:999px; padding:.18rem .45rem; font-size:.61rem; font-weight:720; margin-bottom:.65rem; }
      .va-chip { display:inline-block; border:1px solid #cfe1ea; background:#f1f8fa; color:#31657a; padding:.18rem .46rem; border-radius:999px; font-size:.65rem; margin:.35rem .28rem 0 0; }
      .va-card-title { color:var(--faint); font-size:.66rem; font-weight:760; letter-spacing:.1em; text-transform:uppercase; margin-bottom:.48rem; }
      .va-card-value { color:var(--text); font-size:.88rem; line-height:1.5; font-weight:560; }
      .va-dashboard-hero { display:flex; align-items:center; justify-content:space-between; gap:1.5rem; padding:1.25rem 1.35rem; margin:1.25rem 0 1rem; background:linear-gradient(120deg,#102a56 0%,#173f78 62%,#0f766e 140%); border-radius:14px; color:#fff; box-shadow:0 16px 38px rgba(20,52,92,.16); }
      .va-dashboard-eyebrow { color:#8ee0d8; font-size:.64rem; font-weight:760; letter-spacing:.12em; text-transform:uppercase; }
      .va-dashboard-hero h1 { color:#fff; font-size:1.55rem; margin:.28rem 0 .35rem; }
      .va-dashboard-hero p { color:#dbe8f7; max-width:650px; margin:0; font-size:.84rem; line-height:1.5; }
      .va-dashboard-pill { flex:0 0 auto; color:#d9f8f4; border:1px solid rgba(142,224,216,.45); background:rgba(15,159,154,.18); border-radius:999px; padding:.45rem .7rem; font-size:.68rem; font-weight:700; }
      .va-dashboard-strip { display:grid; grid-template-columns:repeat(3,1fr); gap:.8rem; margin:0 0 1rem; }
      .va-pipeline-card { background:#fff; border:1px solid var(--line); border-radius:12px; padding:1rem; box-shadow:0 7px 22px rgba(34,66,105,.05); }
      .va-pipeline-step { color:var(--blue); font-size:.63rem; font-weight:760; letter-spacing:.08em; text-transform:uppercase; }
      .va-pipeline-title { color:var(--text); font-size:.92rem; font-weight:680; margin:.3rem 0; }
      .va-pipeline-copy { color:var(--muted); font-size:.74rem; line-height:1.45; }
      @media(max-width:700px){.va-dashboard-hero{align-items:flex-start;flex-direction:column}.va-dashboard-strip{grid-template-columns:1fr}}
      .va-section-title { color:var(--text); font-size:1.06rem; font-weight:700; margin:2.1rem 0 .22rem; letter-spacing:-.02em; }
      .va-section-copy { color:var(--muted); font-size:.86rem; line-height:1.5; margin-bottom:1rem; }
      .va-evidence-banner { background:linear-gradient(110deg,var(--blue-bg),#f7fbff 54%,var(--teal-bg)); border:1px solid #c8dbea; border-left:3px solid var(--teal); border-radius:8px; padding:1rem 1.1rem; margin:.8rem 0 1.35rem; }
      .va-evidence-kicker { color:var(--teal-strong); font-size:.66rem; font-weight:760; letter-spacing:.1em; text-transform:uppercase; }
      .va-evidence-title { color:var(--text); font-size:.98rem; font-weight:690; margin:.24rem 0; } .va-evidence-meta { color:var(--muted); font-size:.8rem; }
      .va-status { display:inline-block; background:linear-gradient(90deg,var(--blue-bg),var(--teal-bg)); border:1px solid #badbdc; color:var(--teal-strong); padding:.23rem .52rem; border-radius:999px; font-size:.68rem; font-weight:700; }
      div[data-testid="stMetric"] { position:relative; overflow:hidden; background:linear-gradient(145deg,#fff,#eff5ff); border:1px solid #d5e1f2; border-top:3px solid var(--blue); border-radius:11px; padding:.9rem .92rem; box-shadow:0 6px 18px rgba(34,66,105,.055); }
      div[data-testid="stMetric"]::after { content:""; position:absolute; width:54px; height:54px; border-radius:50%; right:-22px; bottom:-28px; background:rgba(15,159,154,.11); }
      div[data-testid="stMetricLabel"] { color:var(--muted); font-size:.7rem; } div[data-testid="stMetricValue"] { color:var(--text); font-size:1.22rem; }
      .stButton > button { min-height:2.35rem; border-radius:7px; font-weight:650; border-color:#cfd7e3; background:#fff; color:#344054; }
      .stButton > button:hover { border-color:#8eb2f0; color:#174ea6; background:#f7faff; }
      .stButton > button[kind="primary"] { background:var(--blue); border-color:var(--blue); color:white; }.stButton > button[kind="primary"]:hover { background:var(--blue-strong); }
      [data-testid="stTextArea"] textarea, [data-testid="stTextInput"] input, [data-testid="stSelectbox"] div[data-baseweb="select"] > div { background:#fff !important; border-color:#cfd7e3 !important; color:var(--text) !important; border-radius:7px !important; }
      [data-testid="stTextArea"] textarea::placeholder, [data-testid="stTextInput"] input::placeholder { color:#98a2b3 !important; opacity:1; }
      [data-testid="stSelectbox"] svg { fill:#667085 !important; }
      [data-testid="stWidgetLabel"] p, .stMarkdown p, label { color:var(--muted); }
      .stTabs [data-baseweb="tab-list"] { gap:1.2rem; border-bottom:1px solid var(--line); }.stTabs [data-baseweb="tab"] { color:var(--muted); padding:.55rem .1rem; }.stTabs [aria-selected="true"] { color:var(--text); border-bottom-color:var(--blue) !important; }
      .stDataFrame { border:1px solid var(--line-soft); border-radius:8px; overflow:hidden; }
      [data-testid="stAlert"] { border-radius:9px; border-width:1px; }
      [data-testid="stAlert"] [data-testid="stMarkdownContainer"] p { color:inherit; }
      div[data-testid="stVerticalBlockBorderWrapper"] { border-color:#cfdeee !important; border-radius:13px !important; background:linear-gradient(180deg,#fff 0%,#fbfdff 100%); box-shadow:0 8px 24px rgba(34,66,105,.055); }
      div[data-testid="stVerticalBlockBorderWrapper"] > div { padding:1.05rem 1.08rem .9rem; }
      .va-panel-accent-blue { height:4px; margin:-1.05rem -1.08rem 1rem; border-radius:13px 13px 0 0; background:linear-gradient(90deg,var(--blue),#5b8def); }
      .va-panel-accent-teal { height:4px; margin:-1.05rem -1.08rem 1rem; border-radius:13px 13px 0 0; background:linear-gradient(90deg,var(--teal),#55c6be); }
      /* Authenticated product shell */
      [data-testid="stSidebar"] [data-testid="stSidebarContent"] { position:relative; padding-bottom:1.5rem !important; }
      .st-key-account_panel { position:static; }
      .st-key-account_panel [data-testid="stExpander"] { border:1px solid var(--line) !important; border-radius:9px !important; background:#fff !important; box-shadow:none !important; }
      .st-key-account_panel details summary { min-height:2.25rem; font-size:.72rem; color:#475467; }
      .st-key-account_panel [data-testid="stAlert"] { padding:.45rem !important; font-size:.66rem !important; }
      .st-key-account_panel [data-testid="stCaptionContainer"] p { font-size:.64rem !important; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
      .va-crumb b { font-size:.88rem; letter-spacing:-.01em; }
      .va-dashboard-head { position:relative;overflow:hidden;display:flex; align-items:center; justify-content:space-between; gap:2rem; padding:1.55rem clamp(1.1rem, 3vw, 2rem); margin:.85rem 0 1rem; border-radius:20px; background:linear-gradient(120deg,#102a56 0%,#17477b 60%,#137d7a 145%); box-shadow:0 20px 52px rgba(24,55,96,.18); }
      .va-dashboard-head::after{content:"";position:absolute;width:280px;height:280px;border-radius:50%;right:-105px;top:-155px;background:rgba(103,232,221,.10);border:1px solid rgba(180,244,238,.16)}
      .va-dashboard-head h1 { position:relative;z-index:1;margin:0; color:#fff;font-size:2.4rem; font-weight:760; letter-spacing:-.045em; }
      .va-dashboard-head p { position:relative;z-index:1;margin:.55rem 0 0; color:#d9e7f5; font-size:1.02rem;line-height:1.55;max-width:720px; }
      .va-dashboard-status { position:relative;z-index:1;display:flex; align-items:center; gap:.48rem; color:#e4fffb; background:rgba(11,127,123,.28); border:1px solid rgba(150,231,222,.48); border-radius:999px; padding:.62rem .9rem; font-size:.78rem; font-weight:720; white-space:nowrap; }
      .va-dashboard-status::before { content:""; width:7px; height:7px; border-radius:50%; background:#12a594; }
      .va-command-card { background:#fff; border:1px solid var(--line); border-radius:14px; box-shadow:0 10px 28px rgba(27,54,93,.07); overflow:hidden; }
      .va-command-main { padding:1.65rem 1.75rem 1.4rem; }
      .va-command-label { color:var(--blue); font-size:.72rem; font-weight:790; letter-spacing:.1em; text-transform:uppercase; }
      .va-command-title { color:var(--text); font-size:1.42rem; font-weight:740; margin:.42rem 0 .3rem; }
      .va-command-copy { color:var(--muted); font-size:.91rem; line-height:1.55; }
      .va-stage-track { display:grid; grid-template-columns:repeat(5,1fr); border-top:1px solid var(--line-soft); background:#fbfcfe; }
      .va-track-item { position:relative; padding:1.05rem .9rem 1rem; border-right:1px solid var(--line-soft); }
      .va-track-item:last-child { border-right:0; }
      .va-track-number { color:var(--faint); font-size:.67rem; font-weight:790; letter-spacing:.08em; }
      .va-track-name { color:#42546b; font-size:.82rem; font-weight:680; margin-top:.22rem; }
      .va-track-item.active { background:#edf4ff; box-shadow:inset 0 3px 0 var(--blue); }
      .va-track-item.active .va-track-number,.va-track-item.active .va-track-name { color:#174ea6; }
      .va-summary-grid { display:grid; grid-template-columns:repeat(3,1fr); gap:1rem; margin-bottom:1.25rem; }
      .va-summary-card { position:relative;overflow:hidden;background:linear-gradient(145deg,#fff,#f8fbff); border:1px solid #d7e2ee; border-radius:15px; padding:1.35rem 1.4rem; min-height:122px;box-shadow:0 10px 28px rgba(30,59,98,.065); }
      .va-summary-card::before{content:"";position:absolute;inset:0 auto 0 0;width:4px;background:linear-gradient(var(--blue),var(--teal))}
      .va-summary-label { color:#71839b; font-size:.69rem; font-weight:790; letter-spacing:.1em; text-transform:uppercase; }
      .va-summary-value { color:var(--text); font-size:1.36rem; font-weight:750; margin:.48rem 0 .18rem; }
      .va-summary-meta { color:var(--muted); font-size:.82rem;line-height:1.4; }
      .va-empty-record { display:flex; align-items:center; justify-content:space-between; gap:1rem; background:linear-gradient(100deg,#fff,#f7fbff); border:1px solid var(--line); border-radius:14px; padding:1.3rem 1.4rem; }
      .va-empty-record strong { display:block; color:var(--text); font-size:.96rem; margin-bottom:.24rem; }
      .va-empty-record span { color:var(--muted); font-size:.84rem; }
      .va-empty-badge { color:#667085; background:#f2f4f7; border-radius:999px; padding:.28rem .55rem; font-size:.62rem; white-space:nowrap; }
      .va-section-title { margin:1.85rem 0 .55rem;font-size:1.22rem; }
      @media(max-width:700px){.va-dashboard-head{align-items:flex-start;flex-direction:column}.va-stage-track{grid-template-columns:1fr}.va-track-item{border-right:0;border-bottom:1px solid var(--line-soft)}.va-summary-grid{grid-template-columns:1fr}.va-empty-record{align-items:flex-start;flex-direction:column}.st-key-account_panel{position:static}[data-testid="stSidebar"] [data-testid="stSidebarContent"]{padding-bottom:1rem!important}}
      @media(max-width:700px){[data-testid="stMainBlockContainer"]{padding:0 14px 3rem!important}.va-topbar{min-height:58px}.va-main-brand-copy,.va-top-divider{display:none}.va-dashboard-head{padding:1.6rem 1.35rem;align-items:flex-start;flex-direction:column}.va-dashboard-head h1{font-size:2rem}.va-draft{display:none}[class*="st-key-workflow_"] button{font-size:0!important}[class*="st-key-workflow_"] button::first-letter{font-size:.7rem}}
          [data-testid="stMainBlockContainer"]{max-width:1390px!important;margin-inline:auto!important}
      .st-key-account_panel{position:static!important;padding:.65rem;background:#f2f6ff;border-radius:14px}
      .st-key-account_panel [data-testid="stCaptionContainer"] p{font-size:.77rem!important;white-space:normal!important;overflow-wrap:anywhere}
      [data-testid="stSidebar"] [data-testid="stSidebarContent"]{padding-bottom:1.5rem!important}
      [class*="st-key-route_"]{background:#fff;border-radius:16px!important;box-shadow:0 6px 18px #13336108}
      .va-choice span{display:inline-grid;place-items:center;width:36px;height:36px;border-radius:12px;background:#e6eeff;color:#2154cd;font-weight:750;font-size:.87rem}
      .st-key-route_custom .va-choice span{background:#d9f7f1;color:#006f66}
      .st-key-route_practice .va-choice span{background:#f0eaff;color:#7042c4}
      .va-choice b{display:block;color:#112950;font-size:1.18rem;letter-spacing:-.025em;margin:.7rem 0 .25rem}
      .va-choice p{font-size:.94rem;color:#475f7e;line-height:1.5;min-height:3.3em;margin:0}
      .va-lab-banner{display:flex;align-items:center;gap:20px;justify-content:space-between;background:radial-gradient(circle at 90% 130%,#165581,transparent 55%),#0d2248;border-radius:20px;padding:clamp(20px,3vw,40px);margin-top:8px}
      .va-lab-banner > div > span{font-size:.7rem;font-weight:750;letter-spacing:.15em;color:#66ede0}
      .va-lab-banner [role="heading"]{font-weight:750;color:white!important;letter-spacing:-.045em;font-size:clamp(1.7rem,2.7vw,2.5rem);line-height:1.13;padding:0;margin:10px 0}
      .va-lab-banner p{color:#d5e5fc;line-height:1.55;margin:0;max-width:590px}
      .va-lab-banner svg{width:26%;max-width:275px;flex-shrink:0}
      @media(prefers-reduced-motion:no-preference){.va-lab-banner path{stroke-dasharray:400;animation:drawpath 1.4s ease-out}@keyframes drawpath{from{stroke-dashoffset:400}to{stroke-dashoffset:0}}
      [class*="st-key-route_"]{transition:transform .18s ease,box-shadow .18s ease}
      [class*="st-key-route_"]:hover{transform:translateY(-2px);box-shadow:0 10px 24px #1a477510}}
      @media(max-width:850px){.va-lab-banner svg{display:none}.va-choice p{min-height:0}.va-top-actions{display:none!important}}
      [data-testid="stSidebar"]{background:#0d2040!important;border-right:1px solid #1b385d!important}
      [data-testid="stSidebarUserContent"]{padding:0 .45rem .6rem!important}
      [data-testid="stSidebarUserContent"] > div, [data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"]{gap:.35rem!important}
      [data-testid="stSidebar"] .va-brand-wrap{padding:.3rem .6rem 1rem;margin-bottom:.3rem;border-bottom:1px solid #284262}
      [data-testid="stSidebar"] .va-brand{color:white;font-size:1.15rem}
      [data-testid="stSidebar"] .va-brand b{color:#8babff}
      [data-testid="stSidebar"] .va-brand-sub{color:#a7bbda}
      [data-testid="stSidebar"] .va-side-label{color:#8faed6;font-size:.67rem;letter-spacing:.14em;margin:.9rem .65rem .28rem}
      [data-testid="stSidebar"] .va-side-separator{border-color:#284262;margin:.7rem 0 .45rem}
      [data-testid="stSidebar"] [class*="st-key-nav_"] button{color:#dbe8ff!important;display:flex!important;justify-content:flex-start!important;width:100%;padding:.46rem .65rem;min-height:44px;transition:background .16s ease}
      [data-testid="stSidebar"] [class*="st-key-nav_"] button > div{justify-content:flex-start!important}
      [data-testid="stSidebar"] [class*="st-key-nav_"] button p{color:inherit!important;font-size:.9rem;font-weight:550}
      [data-testid="stSidebar"] [class*="st-key-nav_"] button:hover{background:#193458!important}
      [data-testid="stSidebar"] [class*="st-key-nav_"] button[kind="primary"]{background:linear-gradient(110deg,#2357cf,#24619e)!important;color:white!important;box-shadow:inset 3px 0 #57e6d4!important}
      [data-testid="stSidebar"] [class*="st-key-nav_"] button [data-testid="stIconMaterial"]{color:#b6d3ff;background:#ffffff0d;border-radius:9px}
      [data-testid="stSidebar"] [class*="st-key-nav_"] button[kind="primary"] [data-testid="stIconMaterial"]{color:#fff;background:#ffffff1a}
      [data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button{color:#ccdefa!important}
      [data-testid="stSidebar"] [data-testid="stVerticalBlock"] > div:has(> .st-key-account_panel),
      [data-testid="stSidebar"] .st-key-account_panel{order:10}
      [data-testid="stSidebar"] .st-key-account_panel{padding:0;background:transparent;margin-top:1rem}
      [data-testid="stSidebar"] [data-testid="stExpander"]{border-radius:11px;background:white;color:#10233f}
      [data-testid="stSidebar"] [data-testid="stWidgetLabel"] p,[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p{color:#d6e5ff}
      [data-testid="stSidebar"] details [data-testid="stWidgetLabel"] p,[data-testid="stSidebar"] details [data-testid="stCaptionContainer"] p{color:#334967!important}
      [data-testid="stSidebar"] [data-testid="stSlider"] [data-testid="stTickBar"]{color:#d6e5ff}
      [data-testid="stSidebar"] [data-testid="stSidebarHeader"] button span{color:#c3d7fa!important}
      [data-testid="stSidebar"] details [data-testid="stSlider"] [data-testid="stTickBar"]{color:#334967!important}
      [data-testid="stMain"] [data-testid="stCaptionContainer"] p{color:#526784!important}
      [data-testid="stSidebar"] [class*="st-key-nav_"] button:focus-visible{outline:2px solid #70ebd9!important}
      [data-testid="stSidebar"] [data-testid="stSidebarHeader"]{height:3rem;min-height:3rem;padding-block:0}
      [data-testid="stSidebar"] .va-side-label{margin:.85rem .65rem .65rem}
      .desk-title{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:3.3rem 0 1.15rem}
      .desk-tag{font-size:.69rem;color:#2459cd;font-weight:780;letter-spacing:.15em}
      .desk-title h1{color:#102648!important;font-size:clamp(1.95rem,3vw,2.6rem)!important;letter-spacing:-.045em!important;margin:4px 0 0!important;padding:0!important;line-height:1.12}
      .desk-count{background:white;border:1px solid #d5e0f1;display:flex;align-items:center;gap:4px;padding:10px 14px;border-radius:24px;color:#23436d;font-size:.86rem}
      .desk-count i{display:block;width:8px;height:8px;background:#d1daeb;border-radius:50%}.desk-count i.available{background:#0baa98}.desk-count b{margin-left:5px;font-weight:650}
      [class*="st-key-route_"], .st-key-desk_brief,.st-key-desk_empty{border:1px solid #d9e3f1!important;border-radius:18px!important;box-shadow:0 6px 18px #14366d08!important;background:white!important;padding:clamp(16px,1.65vw,25px)!important;margin:0 0 10px}
      .st-key-route_starter{background:radial-gradient(ellipse at 115% 0%,#235594,transparent 65%),#0e2853!important;border-color:#153663!important}
      .desk-option{display:grid;grid-template-columns:42px 1fr;align-items:center;gap:14px 12px}
      .desk-option b,.desk-heading{font-size:1.24rem;line-height:1.23;color:#0c2448;letter-spacing:-.025em;font-weight:720}
      .desk-icon{display:grid;place-items:center;background:#e2edff;color:#255dd8;border-radius:13px;width:42px;height:42px}
      .desk-icon svg{width:24px;height:24px}
      .st-key-route_practice .desk-icon{background:#dff7f2;color:#04796b}
      .st-key-route_starter .desk-icon{background:#ffffff18;color:#8ef7e1}
      .desk-option p{grid-column:1/-1;color:#4a607d!important;font-size:.97rem;line-height:1.5;min-height:3.2em;margin:0 0 .4rem}
      .st-key-route_starter .desk-option b{color:#fff}.st-key-route_starter .desk-option p{color:#daebff!important}
      [class*="st-key-route_"] button{min-height:42px!important;border-radius:10px!important;font-weight:650}
      .desk-empty{display:grid;grid-template-columns:repeat(4,1fr);background:#f6f9fe;border-radius:12px;padding:14px 0;margin-top:3px}
      .desk-empty div{display:grid;gap:4px;padding:0 20px;border-left:1px solid #dee6f1}
      .desk-empty div:first-child{border:0}.desk-empty span{color:#465f80;font-size:.88rem}.desk-empty b{font-size:1.32rem;color:#778fae}
      @media(max-width:1050px){.desk-option{display:block}.desk-icon{margin-bottom:10px}.desk-option p{margin-top:8px;min-height:4.7em}}
      @media(max-width:700px){.desk-empty{grid-template-columns:1fr 1fr;row-gap:14px}.desk-empty div:nth-child(3){border:0}.desk-option{display:grid}.desk-option p{margin:0 0 .45rem;min-height:0}.desk-icon{margin-bottom:0}.desk-count{font-size:.72rem;padding:8px}.desk-count i{display:none}.desk-title{padding:3.5rem 0 .65rem}}
    </style>
    """, unsafe_allow_html=True)


def _set_stage(stage: str) -> None:
    st.session_state["active_workspace_stage"] = stage
    st.session_state["active_workspace_view"] = stage


def render_workspace_header(active_stage: str = "thesis") -> None:
    if active_stage == "home":
        return
    name = escape(st.session_state.get("current_strategy_name") or "Custom strategy")
    result = st.session_state.get("bt_result") or {}
    tested = bool(result.get("metrics")) and not result.get("error")
    reviewed = bool(st.session_state.get("blueprint_approved"))
    built = bool(st.session_state.get("blueprint_schema"))
    state = "Results ready" if tested else "Approved" if reviewed else "Review needed" if built else "Draft"
    unlocked = {"thesis": True, "blueprint": built, "evidence": reviewed or tested,
                "diagnosis": tested, "readiness": tested}
    compact_brand = '<div class="va-main-brand"><div class="va-main-brand-mark"><svg viewBox="0 0 72 72" fill="none" aria-hidden="true"><circle cx="14" cy="15" r="7" fill="currentColor"/><circle cx="28" cy="59" r="5" fill="currentColor"/><circle cx="46" cy="14" r="4" fill="currentColor"/><circle cx="9" cy="39" r="4" fill="currentColor"/><path d="M22 33 38 11" stroke="currentColor" stroke-width="9" stroke-linecap="round"/><path d="M35 42 48 24" stroke="currentColor" stroke-width="9" stroke-linecap="round"/><path d="M40 58 56 36" stroke="currentColor" stroke-width="9" stroke-linecap="round"/><path d="M55 29 66 14" stroke="currentColor" stroke-width="9" stroke-linecap="round"/></svg></div><div class="va-main-brand-copy">Vector Algo<b>AI</b></div></div>'
    if active_stage not in {key for key, _, _, _ in STAGES}:
        section = {"mnq": "MNQ EMA Reclaim", "indicators": "Indicator Lab", "home": "Dashboard", "library": "Strategy library", "settings": "Settings",
                   "journal": "Trade Journal", "regimes": "Market Regimes", "experiments": "Experiments"}.get(active_stage, "Workspace")
        st.markdown(
            f'<div class="va-topbar"><div class="va-topbar-left">{compact_brand}<div class="va-top-divider"></div><div class="va-crumb"><b>{section}</b></div></div>'
            f'<div class="va-top-actions"><div class="va-top-status"><i></i>Workspace active</div></div></div>',
            unsafe_allow_html=True,
        )
        return
    st.markdown(
        f'<div class="va-topbar"><div class="va-topbar-left">{compact_brand}<div class="va-top-divider"></div><div class="va-crumb"><span>Strategy Lab</span> &nbsp;›&nbsp; <b>{name}</b></div></div>'
        f'<div class="va-top-actions"><div class="va-top-status"><i></i>{state}</div></div></div>',
        unsafe_allow_html=True,
    )
    # This is deliberately a compact progress control, not a second navigation bar.

    workflow = st.columns(len(STAGES), gap="small")
    for column, (key, number, label, _) in zip(workflow, STAGES):
        with column:
            if st.button(f"{number}  {label}", key=f"workflow_{key}", use_container_width=True,
                         disabled=not unlocked[key],
                         type="primary" if key == active_stage else "secondary"):
                _set_stage(key)
                st.rerun()



def render_workspace_sidebar(timeframe: str = "1h") -> tuple[int, bool, bool, dict]:
    years, show_trade_lines, show_rr_labels = 2, False, False
    validation_settings = {
        "holdout_pct": 30,
        "spread_points": 1.0,
        "slippage_points_per_side": 0.5,
        "commission_per_unit_round_turn": 0.0,
    }
    with st.sidebar:
        st.markdown('<div class="va-brand-wrap"><div class="va-mark"><svg viewBox="0 0 72 72" fill="none" aria-hidden="true"><circle cx="14" cy="15" r="7" fill="currentColor"/><circle cx="28" cy="59" r="5" fill="currentColor"/><circle cx="46" cy="14" r="4" fill="currentColor"/><circle cx="9" cy="39" r="4" fill="currentColor"/><path d="M22 33 38 11" stroke="currentColor" stroke-width="9" stroke-linecap="round"/><path d="M35 42 48 24" stroke="currentColor" stroke-width="9" stroke-linecap="round"/><path d="M40 58 56 36" stroke="currentColor" stroke-width="9" stroke-linecap="round"/><path d="M55 29 66 14" stroke="currentColor" stroke-width="9" stroke-linecap="round"/></svg></div><div><div class="va-brand">Vector Algo<b>AI</b></div><div class="va-brand-sub">“Edge Over Ego.”</div></div></div>', unsafe_allow_html=True)
        active = st.session_state.get("active_workspace_stage", "home")
        st.markdown('<div class="va-side-label">Workspace</div>', unsafe_allow_html=True)
        for destination, icon, label in WORKSPACE_ITEMS:
            target = destination
            selected = active == target or (target == "thesis" and active in {"blueprint", "evidence", "readiness", "diagnosis"})
            if st.button(label, icon=icon, key=f"nav_workspace_{destination}", use_container_width=True, type="primary" if selected else "secondary"):
                _set_stage(target)
                st.rerun()
        st.markdown('<div class="va-side-label">Review & analysis</div>', unsafe_allow_html=True)
        for destination, icon, label in INTELLIGENCE_ITEMS:
            if st.button(label, icon=icon, key=f"nav_intelligence_{destination}", use_container_width=True,
                         type="primary" if active == destination else "secondary"):
                _set_stage(destination)
                st.rerun()
        st.markdown('<div class="va-side-separator"></div>', unsafe_allow_html=True)
        if st.button("Settings", icon=":material/settings:", key="nav_settings", use_container_width=True, type="primary" if active == "settings" else "secondary"):
            _set_stage("settings")
            st.rerun()
        if active == "evidence":
            st.markdown('<div class="va-side-label">Test settings</div>', unsafe_allow_html=True)
            try:
                limit = history_year_limit(timeframe)
            except ValueError:
                st.caption("Historical data is unavailable for the approved timeframe.")
            else:
                if limit == 1:
                    years = 1
                    st.caption("History: up to 60 days for 15-minute Yahoo Finance bars.")
                else:
                    years = st.slider("History", 1, limit, 2, format="%d years",
                                      key=f"evidence_history_{limit}")
                    if limit == 2:
                        st.caption("Yahoo Finance history is capped at 2 years for this timeframe.")
            with st.expander("Validation model", expanded=True):
                st.caption("Explicit research assumptions—replace them with broker-specific values when available.")
                validation_settings["holdout_pct"] = st.slider(
                    "Later data for validation", 20, 40, 30, 5, format="%d%%"
                )
                validation_settings["spread_points"] = st.number_input(
                    "Spread (points)", min_value=0.0, value=1.0, step=0.1
                )
                validation_settings["slippage_points_per_side"] = st.number_input(
                    "Slippage per side (points)", min_value=0.0, value=0.5, step=0.1
                )
                validation_settings["commission_per_unit_round_turn"] = st.number_input(
                    "Commission per unit, round turn (account currency)",
                    min_value=0.0,
                    value=0.0,
                    step=0.1,
                )
            with st.expander("Chart options"):
                show_trade_lines = st.checkbox("Trade paths")
                show_rr_labels = st.checkbox("R labels")
    return years, show_trade_lines, show_rr_labels, validation_settings
