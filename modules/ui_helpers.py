"""Shared Streamlit presentation helpers used by every page."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from .config import REAL_MODE, RISK_COLORS, SEVERITY_COLORS, SIMULATION_MODE

THEME_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&display=swap');
:root {
  --bg: #050914; --panel: rgba(12,22,43,.78); --panel-2: rgba(18,34,62,.82);
  --border: rgba(87,212,255,.22); --text: #edf7ff; --muted: #9ab1cc;
  --green: #39e6b0; --yellow: #ffc857; --red: #ff5876; --blue: #59d8ff;
}
html, body, [class*="css"] { font-family: 'Manrope', sans-serif; }
.stApp {
  color: var(--text);
  background:
    radial-gradient(ellipse at 12% 8%, rgba(22,104,177,.26), transparent 34%),
    radial-gradient(ellipse at 88% 18%, rgba(105,44,180,.22), transparent 32%),
    radial-gradient(ellipse at 55% 100%, rgba(0,180,166,.13), transparent 38%),
    #050914;
  background-size: 140% 140%;
  animation: auroraShift 18s ease-in-out infinite alternate;
}
@keyframes auroraShift { 0% { background-position: 0% 0%; } 100% { background-position: 100% 80%; } }
.stApp:before {
  content:""; position:fixed; inset:0; pointer-events:none; z-index:0; opacity:.23;
  background-image: linear-gradient(rgba(94,180,255,.07) 1px, transparent 1px),
                    linear-gradient(90deg, rgba(94,180,255,.07) 1px, transparent 1px);
  background-size: 42px 42px;
  mask-image: linear-gradient(to bottom, black, transparent 92%);
}
.stApp:after {
  content:""; position:fixed; width:420px; height:420px; border-radius:50%;
  right:-170px; top:18%; pointer-events:none; z-index:0;
  border:1px solid rgba(78,210,255,.12);
  box-shadow: 0 0 90px rgba(31,166,255,.08), inset 0 0 70px rgba(31,166,255,.06);
  animation: orbitFloat 13s ease-in-out infinite alternate;
}
@keyframes orbitFloat { from { transform:translateY(-22px) scale(.94); } to { transform:translateY(34px) scale(1.08); } }
[data-testid="stAppViewContainer"] > .main { position:relative; z-index:1; }
.stApp header { background:rgba(5,9,20,.38); backdrop-filter:blur(14px); }
h1,h2,h3,h4 { color:var(--text)!important; letter-spacing:-.035em; }
h1 { font-weight:800!important; }
.stCaption, .stMarkdown p { color:var(--muted); }
[data-testid="stSidebar"] {
  background:linear-gradient(165deg, rgba(9,22,43,.98), rgba(5,10,23,.98));
  border-right:1px solid rgba(89,216,255,.16);
}
[data-testid="stSidebar"] h2,[data-testid="stSidebar"] h3 { color:#effaff; }
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p { color:#a9c0d9; }
[data-testid="stMetric"] {
  position:relative; overflow:hidden;
  background:linear-gradient(145deg, rgba(19,39,69,.88), rgba(8,18,36,.9));
  border:1px solid var(--border); border-radius:18px; padding:16px 18px;
  box-shadow:0 12px 34px rgba(0,0,0,.22), inset 0 1px 0 rgba(255,255,255,.04);
  transition:transform .25s ease,border-color .25s ease,box-shadow .25s ease;
  animation:cardRise .65s ease both;
}
[data-testid="stMetric"]:hover {
  transform:translateY(-4px); border-color:rgba(89,216,255,.58);
  box-shadow:0 16px 38px rgba(0,0,0,.3),0 0 22px rgba(52,190,255,.10);
}
@keyframes cardRise { from { opacity:0; transform:translateY(12px); } to { opacity:1; transform:translateY(0); } }
[data-testid="stMetricLabel"] { color:#9ab1cc!important; font-size:.82rem; }
[data-testid="stMetricValue"] { color:#f5fbff!important; font-size:1.65rem; font-weight:800; }
[data-testid="stMetricDelta"] { color:var(--blue)!important; }
div[data-testid="stExpander"] {
  background:rgba(12,25,47,.55); border:1px solid var(--border)!important;
  border-radius:14px; transition:border-color .2s ease;
}
div[data-testid="stExpander"]:hover { border-color:rgba(89,216,255,.55)!important; }
.stButton>button,.stDownloadButton>button,[data-testid="stFormSubmitButton"] button {
  border-radius:12px; border:1px solid rgba(89,216,255,.4);
  background:linear-gradient(110deg,rgba(24,104,153,.9),rgba(65,67,155,.9));
  color:white; font-weight:800; letter-spacing:.01em;
  box-shadow:0 6px 20px rgba(0,139,220,.12);
  transition:transform .22s ease,box-shadow .22s ease,filter .22s ease;
}
.stButton>button:hover,.stDownloadButton>button:hover,[data-testid="stFormSubmitButton"] button:hover {
  transform:translateY(-2px); filter:brightness(1.14);
  box-shadow:0 10px 26px rgba(0,180,255,.22); border-color:#69e4ff;
}
.stTextInput input,.stNumberInput input,.stSelectbox div[data-baseweb="select"] {
  background:rgba(7,16,32,.82)!important; color:#f2f8ff!important;
  border-color:rgba(89,216,255,.28)!important; border-radius:11px!important;
}
.stProgress > div > div { background:linear-gradient(90deg,#20d6bd,#56c8ff,#a879ff); }
hr { border-color:rgba(89,216,255,.16)!important; }
.pill { display:inline-block; padding:5px 12px; border-radius:999px; font-size:.75rem;
  font-weight:800; letter-spacing:.06em; color:#fff; margin-bottom:.4rem;
  border:1px solid rgba(255,255,255,.12); }
.pill-sim { background:linear-gradient(90deg,#713bd4,#315bd8); }
.pill-real { background:linear-gradient(90deg,#087f70,#087ca8); }
.pill-off { background:#475569; }
.card {
  background:linear-gradient(145deg,rgba(17,37,66,.88),rgba(8,19,37,.88));
  border:1px solid var(--border); border-radius:17px; padding:18px; margin-bottom:13px;
  box-shadow:0 12px 28px rgba(0,0,0,.2); transition:transform .25s ease,border-color .25s ease;
}
.card:hover { transform:translateY(-3px); border-color:rgba(89,216,255,.48); }
.card h3 { margin-top:0; }
.small { font-size:.82rem; color:var(--muted); }
.alert-critical { border-left:5px solid var(--red); }
.alert-warning { border-left:5px solid var(--yellow); }
.alert-info { border-left:5px solid var(--blue); }
[data-testid="stPlotlyChart"] { border:1px solid rgba(89,216,255,.12); border-radius:16px; overflow:hidden; background:rgba(7,16,32,.24); }
[data-testid="stDataFrame"] { border:1px solid rgba(89,216,255,.18); border-radius:14px; overflow:hidden; }
div[data-testid="stTabs"] button { font-weight:700; }
.tech-eyebrow { color:#63dcff; font:700 .72rem 'DM Mono',monospace; letter-spacing:.2em; text-transform:uppercase; }
.tech-banner {
  position:relative; overflow:hidden; border:1px solid rgba(89,216,255,.25); border-radius:20px;
  padding:22px 24px; margin:4px 0 22px;
  background:linear-gradient(110deg,rgba(15,44,76,.88),rgba(31,29,76,.68),rgba(8,37,54,.82));
  box-shadow:0 16px 42px rgba(0,0,0,.24),inset 0 1px 0 rgba(255,255,255,.06);
}
.tech-banner:after { content:""; position:absolute; top:-80%; left:-35%; width:28%; height:260%;
  background:linear-gradient(90deg,transparent,rgba(118,229,255,.12),transparent);
  transform:rotate(22deg); animation:scanSweep 7s ease-in-out infinite; }
@keyframes scanSweep { 0%,25% { left:-40%; } 75%,100% { left:125%; } }
.tech-banner-title { font-size:clamp(1.35rem,3vw,2rem); font-weight:800; color:#f3fbff; }
.tech-banner-sub { color:#a9c5df; font-size:.9rem; margin-top:5px; }
.status-dot { display:inline-block; width:8px; height:8px; border-radius:50%; background:#39e6b0;
  box-shadow:0 0 12px #39e6b0; margin-right:8px; animation:pulseDot 1.8s infinite; }
@keyframes pulseDot { 50% { opacity:.35; box-shadow:0 0 2px #39e6b0; } }
@media (prefers-reduced-motion:reduce) {
  *,*:before,*:after { animation-duration:.01ms!important; animation-iteration-count:1!important; transition-duration:.01ms!important; }
}
</style>
"""


def apply_theme() -> None:
    st.markdown(THEME_CSS, unsafe_allow_html=True)


def page_header(title: str, subtitle: str = "", icon: str = "🚗") -> None:
    """Render a consistent animated command-center header across all pages."""
    import html

    safe_title = html.escape(str(title))
    safe_subtitle = html.escape(str(subtitle))
    st.markdown(
        f"""
        <div class="tech-banner">
          <div class="tech-eyebrow"><span class="status-dot"></span>Vehicle intelligence / command center</div>
          <div class="tech-banner-title">{icon} {safe_title}</div>
          <div class="tech-banner-sub">{safe_subtitle}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def pill(text: str, kind: str = "sim") -> None:
    class_name = {
        "sim": "pill-sim", "real": "pill-real", "off": "pill-off"
    }.get(kind, "pill-off")
    st.markdown(
        f'<span class="pill {class_name}">{text}</span>', unsafe_allow_html=True
    )


def data_source_banner(source_mode: str, connected: bool = True) -> None:
    mode = str(source_mode or "").upper()
    if not connected:
        st.warning("⚠️ No data source is connected. Start simulation or connect an OBD-II adapter.")
    elif mode == SIMULATION_MODE:
        st.info(
            "🧪 **SIMULATED DATA** — readings are generated locally for demonstration. "
            "They are not measurements from a real vehicle."
        )
    elif mode in {"MANUAL", "MANUAL_SYMPTOMS"}:
        st.info(
            "✍️ **MANUAL INPUT** — values were entered or selected by the user. "
            "They are not measurements from a vehicle."
        )
    elif mode == REAL_MODE:
        st.success("🔌 **REAL SENSOR DATA** — readings come from a connected OBD-II adapter.")
    else:
        st.warning(f"❓ **UNKNOWN SOURCE ({mode or 'unspecified'})** — source could not be verified.")


def risk_badge(level: str) -> str:
    color = RISK_COLORS.get(str(level).upper(), "#64748b")
    return (
        f'<span class="pill" style="background:{color}">{str(level).upper()}</span>'
    )


def severity_badge(level: str) -> str:
    color = SEVERITY_COLORS.get(str(level).upper(), "#64748b")
    return f'<span class="pill" style="background:{color}">{str(level).upper()}</span>'


def plotly_config() -> dict[str, Any]:
    return {
        "displaylogo": False,
        "modeBarButtonsToRemove": ["lasso2d", "select2d"],
        "responsive": True,
    }


def show_chart(figure: go.Figure, height: int = 360) -> None:
    figure.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=40, r=20, t=40, b=40),
        height=height,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
    )
    st.plotly_chart(figure, width="stretch", config=plotly_config())


def csv_download(frame: pd.DataFrame, filename: str, label: str = "⬇️ Download CSV") -> None:
    if frame is None or frame.empty:
        st.info("No data available to download yet.")
        return
    data = frame.to_csv(index=False).encode("utf-8-sig")
    st.download_button(label, data=data, file_name=filename, mime="text/csv")


def empty_state(message: str) -> None:
    st.info(f"ℹ️ {message}")


def card(title: str, body: str, level: str | None = None) -> None:
    css_class = f"alert-{level.lower()}" if level in {"critical", "warning", "info"} else ""
    st.markdown(
        f'<div class="card {css_class}"><h3>{title}</h3><div>{body}</div></div>',
        unsafe_allow_html=True,
    )


# Populated by app.py with st.Page objects so buttons can navigate reliably.
PAGE_REGISTRY: dict[str, Any] = {}


def navigate_to(page_name: str) -> None:
    """Switch pages from a button using Streamlit's page registry."""
    page = PAGE_REGISTRY.get(page_name)
    if page is not None:
        st.switch_page(page)
    st.session_state["nav_page"] = page_name
    st.rerun()
