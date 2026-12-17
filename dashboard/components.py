"""Reusable visual components and styling for the Streamlit dashboard."""

from html import escape

import streamlit as st


GLOBAL_STYLES = """
<style>
:root {
  --ss-bg: #0B1020;
  --ss-sidebar: #0E1528;
  --ss-card: #151D30;
  --ss-card-raised: #1A2540;
  --ss-border: rgba(163, 181, 216, .13);
  --ss-text: #F3F6FC;
  --ss-muted: #94A3B8;
  --ss-blue: #6366F1;
  --ss-blue-soft: rgba(99, 102, 241, .15);
  --ss-green: #10B981;
  --ss-red: #F87171;
}

html, body, [class*="css"] {
  font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont,
               "Segoe UI", sans-serif;
}
.stApp, [data-testid="stAppViewContainer"] { background: var(--ss-bg); color: var(--ss-text); }
[data-testid="stHeader"] { background: rgba(11, 16, 32, .92); }
[data-testid="stSidebar"] {
  background: var(--ss-sidebar);
  border-right: 1px solid var(--ss-border);
}
[data-testid="stSidebar"] > div:first-child { padding-top: 1.1rem; }
.block-container { max-width: 1440px; padding-top: 1.35rem; padding-bottom: 3rem; }
[data-testid="stMarkdownContainer"] p, [data-testid="stCaptionContainer"] { color: #B8C3D6; }
h1, h2, h3, h4 { color: var(--ss-text) !important; letter-spacing: -.025em; }
[data-testid="stMetric"] {
  background: var(--ss-card);
  border: 1px solid var(--ss-border);
  border-radius: 16px;
  padding: 1rem 1.1rem;
}
[data-testid="stMetricLabel"] { color: var(--ss-muted) !important; }
[data-testid="stMetricValue"] { color: var(--ss-text) !important; }
[data-testid="stVerticalBlockBorderWrapper"] {
  background: var(--ss-card);
  border-color: var(--ss-border) !important;
  border-radius: 16px !important;
}
div[data-testid="stChatMessage"] {
  background: transparent;
  border: 0;
  padding: .35rem .15rem;
}
[data-testid="stChatInput"] textarea,
[data-testid="stTextInput"] input,
[data-testid="stSelectbox"] > div > div {
  background: #111A2D !important;
  border-color: var(--ss-border) !important;
  color: var(--ss-text) !important;
  border-radius: 12px !important;
}
[data-testid="stChatInput"] { border-color: rgba(99, 102, 241, .45) !important; }
[data-testid="stChatInput"] button {
  color: #fff !important;
  background: linear-gradient(140deg, #6366F1, #7C3AED) !important;
  border: 1px solid rgba(165, 167, 255, .3) !important;
  border-radius: 11px !important;
}
button[kind="primary"] {
  background: var(--ss-blue) !important;
  border: 1px solid rgba(165, 167, 255, .3) !important;
  border-radius: 11px !important;
  color: white !important;
}
button[kind="secondary"] {
  background: #17223A !important;
  border: 1px solid var(--ss-border) !important;
  border-radius: 11px !important;
  color: #E5EAF4 !important;
}
button:hover { border-color: rgba(99, 102, 241, .75) !important; }
[data-testid="stRadio"] label { color: #C7D0E0 !important; }
[data-testid="stExpander"] {
  background: var(--ss-card);
  border: 1px solid var(--ss-border);
  border-radius: 14px;
  margin-bottom: .55rem;
}
[data-testid="stAlert"] { border-radius: 14px; }
hr { border-color: var(--ss-border) !important; }

.ss-brand { display:flex; align-items:center; gap:.75rem; padding:.4rem .2rem 1.05rem; }
.ss-brand-mark {
  display:flex; align-items:center; justify-content:center; width:40px; height:40px;
  border-radius:13px; color:#fff; font-size:1.1rem; font-weight:800;
  background:linear-gradient(145deg,#818CF8,#4F46E5);
  box-shadow:0 8px 24px rgba(99,102,241,.28);
}
.ss-brand-title { color:#F5F7FC; font-size:1.05rem; font-weight:750; line-height:1.15; }
.ss-brand-caption { color:#7F8EA8; font-size:.75rem; margin-top:.22rem; }
.ss-topbar {
  display:flex; justify-content:space-between; align-items:center; gap:1rem;
  padding:.35rem 0 1.2rem; margin-bottom:.4rem;
}
.ss-eyebrow { color:#818CF8; font-size:.72rem; letter-spacing:.13em; font-weight:750; text-transform:uppercase; }
.ss-page-title { color:#F3F6FC; font-size:1.85rem; font-weight:760; letter-spacing:-.04em; margin:.2rem 0 .25rem; }
.ss-page-subtitle { color:#94A3B8; font-size:.92rem; }
.ss-session-pill {
  display:inline-flex; align-items:center; gap:.45rem; padding:.5rem .75rem;
  border-radius:999px; color:#C7D2FE; background:rgba(99,102,241,.12);
  border:1px solid rgba(99,102,241,.24); font-size:.78rem; white-space:nowrap;
}
.ss-session-dot { width:7px; height:7px; border-radius:50%; background:var(--ss-green); }
.ss-kpi-card {
  background:linear-gradient(145deg,#18233B,#131B2D); border:1px solid var(--ss-border);
  border-radius:17px; padding:1rem 1.1rem; min-height:116px;
  box-shadow:0 8px 26px rgba(0,0,0,.12);
}
.ss-kpi-head { display:flex; align-items:center; justify-content:space-between; gap:.5rem; }
.ss-kpi-label { color:#A5B1C6; font-size:.78rem; font-weight:600; }
.ss-kpi-icon { color:#A5A8FF; background:var(--ss-blue-soft); border-radius:10px; padding:.3rem .48rem; }
.ss-kpi-value { color:#F5F7FC; font-size:1.8rem; font-weight:760; margin-top:.65rem; letter-spacing:-.04em; }
.ss-welcome {
  max-width:820px; border:1px solid rgba(99,102,241,.22); border-radius:24px;
  padding:2.4rem 2rem 2rem; text-align:center; margin:7vh auto 1.5rem;
  background:radial-gradient(ellipse at 50% 0%,rgba(99,102,241,.2),transparent 52%),
             linear-gradient(145deg,#131C32,#10182A);
  box-shadow:0 24px 70px rgba(0,0,0,.2);
}
.ss-welcome-mark {
  display:flex; align-items:center; justify-content:center; width:54px; height:54px;
  margin:0 auto 1.15rem; border-radius:18px; color:#fff; font-size:1.45rem;
  background:linear-gradient(145deg,#818CF8,#5B5FEF 55%,#7C3AED);
  box-shadow:0 10px 32px rgba(99,102,241,.32);
}
.ss-welcome-title { color:#F5F7FC; font-size:2rem; font-weight:760; margin:.45rem 0 .55rem; letter-spacing:-.045em; }
.ss-welcome-copy { color:#A9B5C9; font-size:1rem; line-height:1.6; }
.ss-welcome-session { color:#72819B; font-size:.73rem; margin-top:1.1rem; letter-spacing:.025em; }
.ss-suggestion-title { color:#8492AA; text-align:center; font-size:.78rem; margin:.15rem 0 .65rem; }
.ss-chat-row { display:flex; align-items:flex-end; gap:.7rem; width:100%; max-width:900px; margin:0 auto 1.1rem; }
.ss-chat-user { justify-content:flex-end; }
.ss-chat-assistant { justify-content:flex-start; }
.ss-chat-avatar {
  flex:0 0 30px; display:flex; align-items:center; justify-content:center; width:30px; height:30px;
  border-radius:10px; color:#E0E7FF; font-size:.85rem; background:linear-gradient(145deg,#4F46E5,#7C3AED);
}
.ss-user-bubble, .ss-assistant-bubble {
  max-width:min(78%,720px); padding:.85rem 1.05rem; border-radius:18px;
  color:#E8EDF8; line-height:1.65; white-space:pre-wrap; overflow-wrap:anywhere;
}
.ss-user-bubble {
  background:linear-gradient(135deg,rgba(99,102,241,.26),rgba(79,70,229,.18));
  border:1px solid rgba(129,140,248,.25); border-bottom-right-radius:6px;
}
.ss-assistant-bubble {
  background:linear-gradient(145deg,#151F34,#131C2E);
  border:1px solid var(--ss-border); border-bottom-left-radius:6px;
}
.ss-response-card {
  color:#E8EDF8; background:linear-gradient(145deg,#172239,#141D30);
  border:1px solid rgba(99,102,241,.2); border-radius:15px; padding:1rem 1.1rem;
  white-space:pre-wrap; line-height:1.65;
}
.ss-agent-title { color:#F3F6FC; font-size:.98rem; font-weight:700; }
.ss-agent-meta { color:#8493AC; font-size:.75rem; margin-top:.22rem; }
.ss-status {
  display:inline-flex; align-items:center; padding:.28rem .58rem; border-radius:999px;
  font-size:.7rem; font-weight:700; white-space:nowrap; border:1px solid transparent;
}
.ss-status-success { color:#6EE7B7; background:rgba(16,185,129,.12); border-color:rgba(16,185,129,.22); }
.ss-status-warning { color:#FCD34D; background:rgba(245,158,11,.11); border-color:rgba(245,158,11,.22); }
.ss-status-error { color:#FCA5A5; background:rgba(248,113,113,.11); border-color:rgba(248,113,113,.22); }
.ss-status-neutral { color:#B5C0D3; background:rgba(148,163,184,.1); border-color:var(--ss-border); }
.ss-sidebar-section { color:#72819B; font-size:.68rem; letter-spacing:.13em; font-weight:750; text-transform:uppercase; margin:.35rem 0 .5rem; }
.ss-history-item { color:#9EABC0; font-size:.74rem; padding:.25rem .1rem; line-height:1.35; }
.ss-empty { border:1px dashed rgba(148,163,184,.28); border-radius:16px; padding:1.4rem; color:#94A3B8; background:rgba(21,29,48,.55); }

@media (max-width: 900px) {
  .block-container { padding:1rem 1rem 2rem; }
  .ss-topbar { align-items:flex-start; }
  .ss-page-title { font-size:1.55rem; }
  .ss-session-pill { font-size:.7rem; }
  .ss-welcome { margin-top:4vh; padding:2rem 1.35rem; }
}
@media (max-width: 640px) {
  .ss-topbar { flex-direction:column; }
  .ss-kpi-value { font-size:1.5rem; }
  .ss-welcome { margin-top:2vh; padding:1.55rem 1rem; border-radius:19px; }
  .ss-welcome-title { font-size:1.55rem; }
  .ss-welcome-copy { font-size:.9rem; }
  .ss-user-bubble, .ss-assistant-bubble { max-width:88%; padding:.75rem .85rem; }
}
</style>
"""


def apply_global_styles() -> None:
    """Apply the shared dark theme using local CSS only."""
    st.markdown(GLOBAL_STYLES, unsafe_allow_html=True)


def render_brand() -> None:
    """Display the consistent sidebar brand lockup."""
    st.markdown(
        '<div class="ss-brand"><div class="ss-brand-mark">S</div>'
        '<div><div class="ss-brand-title">SmartSupport AI</div>'
        '<div class="ss-brand-caption">Intelligent support workspace</div></div></div>',
        unsafe_allow_html=True,
    )


def render_page_header(eyebrow: str, title: str, subtitle: str, context: str = "") -> None:
    """Render a reusable top header; dynamic text is HTML-escaped."""
    context_markup = ""
    if context:
        context_markup = (
            '<div class="ss-session-pill"><span class="ss-session-dot"></span>'
            f"{escape(context)}</div>"
        )
    st.markdown(
        '<div class="ss-topbar"><div>'
        f'<div class="ss-eyebrow">{escape(eyebrow)}</div>'
        f'<div class="ss-page-title">{escape(title)}</div>'
        f'<div class="ss-page-subtitle">{escape(subtitle)}</div>'
        f"</div>{context_markup}</div>",
        unsafe_allow_html=True,
    )


def render_kpi_card(label: str, value: int | str, icon: str) -> None:
    """Render a premium metric card with escaped text."""
    st.markdown(
        '<div class="ss-kpi-card"><div class="ss-kpi-head">'
        f'<span class="ss-kpi-label">{escape(label)}</span>'
        f'<span class="ss-kpi-icon">{escape(icon)}</span></div>'
        f'<div class="ss-kpi-value">{escape(str(value))}</div></div>',
        unsafe_allow_html=True,
    )


def status_class(status: str) -> str:
    """Map a recorded outcome to visual treatment without changing its value."""
    normalized = status.casefold()
    if any(word in normalized for word in ("failed", "error", "unavailable")):
        return "ss-status-error"
    if any(word in normalized for word in ("possible_duplicate", "pending_review")):
        return "ss-status-warning"
    if any(word in normalized for word in ("completed", "answered", "no_duplicate_found", "request_created")):
        return "ss-status-success"
    return "ss-status-neutral"


def render_status(status: str) -> None:
    """Render an escaped status label from actual workflow activity."""
    css_class = status_class(status)
    st.markdown(
        f'<span class="ss-status {css_class}">{escape(status)}</span>',
        unsafe_allow_html=True,
    )
