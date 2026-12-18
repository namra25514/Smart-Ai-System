"""ShopEase look, plus the Glass Box strip that shows every agent step."""
from html import escape
import streamlit as st

CSS = """<style>
.stApp{background:linear-gradient(180deg,#f3f8f8 0%,#eaf2f3 100%)}
[data-testid="stSidebar"]{background:#14323f}
[data-testid="stSidebar"] *{color:#eaf4f4!important}
[data-testid="stSidebar"] input{color:#14323f!important}
[data-testid="stSidebar"] button,[data-testid="stSidebar"] button *{color:#14323f!important}
.hero{background:linear-gradient(120deg,#14323f,#0f7c74);color:#fff;border-radius:20px;padding:20px 28px;
 border-bottom:6px solid #ffb000;margin-bottom:18px;box-shadow:0 8px 24px rgba(20,50,63,.18)}
.hero b{font-size:1.7rem}.hero span{opacity:.85;display:block;margin-top:4px}
.hero span.pill{display:inline-block;margin-top:8px;background:rgba(255,255,255,.16);border-radius:999px;padding:2px 12px;margin:8px 6px 0 0;font-size:.8rem}
.stButton button{border-radius:999px;font-weight:600}
[data-testid="stChatMessage"]{background:#fff;border-radius:16px;box-shadow:0 2px 10px rgba(20,50,63,.07);padding:10px}
.glass{display:flex;gap:8px;overflow-x:auto;padding:8px 2px;margin:6px 0}
.node{min-width:130px;background:#fff;border:2px solid #cfe0e2;border-radius:14px;padding:8px 10px;font-size:.78rem}
.node.on{border-color:#0f7c74;background:#e8f6f4}.node.bad{border-color:#d64545;background:#fdeeee}
.node b{display:block;color:#14323f}.arrow{align-self:center;color:#0f7c74;font-weight:700}
.chip{display:inline-block;background:#14323f;color:#fff;border-radius:8px;padding:1px 9px;margin:2px 4px 2px 0;font-size:.75rem}
</style>"""

def inject_theme(role, name):
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(f'<div class="hero"><b>ShopEase Support</b><span>Answers from a rulebook, shows its proof, '
                f'hands over to a human when unsure.</span><span class="pill">{escape(role)}</span>'
                f'<span class="pill">{escape(name)}</span><span class="pill">Guarded by code rules</span></div>',
                unsafe_allow_html=True)

def glass_box(trace, meta=None):
    """Return HTML for a left-to-right strip of the agents that handled a message."""
    nodes = [("Customer", "message received", "on")]
    for step, detail in trace:
        bad = step == "Guard" and str(detail) not in ("passed", "switched off")
        nodes.append((step, str(detail)[:60], "bad" if bad else "on"))
    html = '<div class="glass">' + '<span class="arrow">→</span>'.join(
        f'<div class="node {cls}"><b>{escape(n)}</b>{escape(d)}</div>' for n, d, cls in nodes) + "</div>"
    if meta:
        chips = "".join(f'<span class="chip">{escape(str(c))}</span>' for c in meta)
        html += f"<div>{chips}</div>"
    return html
