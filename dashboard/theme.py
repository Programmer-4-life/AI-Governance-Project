"""'Node editor' theme: near-black graphite canvas with a faint dot grid, bordered rounded node cards
with small coloured port dots, white pill buttons and pastel tag chips - a workflow-canvas look.

Chart colours: the categorical order below was validated with the dataviz skill's checker against the
card surface (#161617): lightness band, chroma, CVD separation, normal-vision floor and 3:1 contrast
all PASS. Status colours are fixed and always paired with an icon + label."""
from __future__ import annotations

import streamlit as st

C = dict(bg="#0b0b0c", panel="#161617", panel2="#1f1f21", line="#2b2b2e", text="#ededee",
         muted="#9a9a9f", dim="#6c6c72", accent="#f2a06a",
         good="#0ca30c", warn="#fab219", serious="#ec835a", crit="#d03b3b")
CAT = ["#199e70", "#d95926", "#9085e9", "#c98500", "#d55181", "#008300", "#e66767"]
SEQ = ["#1a1411", "#3a2218", "#6b3a22", "#a2542c", "#d9743a", "#f2a06a", "#fbd0ae"]  # one hue (peach), dark->light
SEV_LOW, SEV_HIGH = CAT[2], CAT[1]
ICON = {"pass": "✔", "fail": "✖", "not_evaluated": "○"}
TAG = {"green": "#86efac", "yellow": "#fde047", "pink": "#f9a8d4", "lav": "#c4b5fd", "peach": "#fdba74"}


def status_color(status: str, severity: str = "critical") -> str:
    if status == "pass":
        return C["good"]
    if status == "not_evaluated":
        return C["dim"]
    return {"critical": C["crit"], "high": C["serious"]}.get(severity, C["warn"])


def on_color(hex_color: str) -> str:
    """Readable text colour on a status fill."""
    return "#ffffff" if hex_color == C["crit"] else "#101012"


def tag(text: str, color: str = "green") -> str:
    return f"<span class='tag' style='background:{TAG.get(color, color)}'>{text}</span>"


CSS = f"""
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500;600&display=swap');
html, body, [class*="css"], .stApp {{ font-family: 'Inter', 'Segoe UI', sans-serif; }}
.stApp {{ color:{C['text']}; background-color:{C['bg']};
  background-image:
    radial-gradient(520px 340px at 88% 0%, rgba(242,160,106,.10), transparent 70%),
    radial-gradient(520px 340px at 0% 100%, rgba(144,133,233,.07), transparent 70%),
    radial-gradient(circle, rgba(255,255,255,.075) 1px, transparent 1.2px);
  background-size: auto, auto, 22px 22px; background-attachment: fixed; }}
[data-testid="stHeader"] {{ background: transparent; }}
.block-container {{ padding-top: 1.4rem; max-width: 1280px; }}
h1 {{ font-weight:600 !important; letter-spacing:-.4px; }}
h2,h3 {{ font-weight:600 !important; letter-spacing:-.2px; }}
h2 {{ font-size:1.15rem !important; margin-top:1.3rem; display:flex; align-items:center; gap:10px; }}
h2::before {{ content:''; width:9px; height:9px; border-radius:50%; background:{C['accent']}; box-shadow:0 0 10px {C['accent']}; }}
h3 {{ font-size:.98rem !important; color:{C['muted']}; }}
/* ---- node cards ---- */
[data-testid="stSidebar"] {{ background:#101011 !important; border-right:1px solid {C['line']}; }}
.card, .verdict, .link, [data-testid="stVerticalBlockBorderWrapper"], [data-testid="stDataFrame"],
[data-testid="stExpander"], [data-testid="stAlert"] {{
  background: linear-gradient(180deg, #1b1b1d, {C['panel']}); border:1px solid {C['line']} !important; border-radius:16px;
  box-shadow: 0 8px 28px rgba(0,0,0,.45), inset 0 1px 0 rgba(255,255,255,.06); }}
[data-testid="stSidebar"] .stRadio label p {{ font-family:'JetBrains Mono', monospace; font-size:.82rem; }}
.mono {{ font-family:'JetBrains Mono', monospace; }}
.brand {{ font-size:1.5rem; font-weight:600; letter-spacing:-.5px; color:{C['text']}; display:flex; align-items:center; gap:10px; }}
.brand .word {{ font-weight:700; letter-spacing:2.5px; }}
.brand svg {{ flex:0 0 auto; overflow:visible; }}
.sub {{ color:{C['muted']}; font-size:.72rem; font-family:'JetBrains Mono',monospace; letter-spacing:.6px; text-transform:uppercase; }}
.card {{ padding:14px 18px; height:100%; min-height:112px; box-sizing:border-box; }}
.card .lab {{ color:{C['muted']}; font-size:.7rem; letter-spacing:.7px; text-transform:uppercase; font-family:'JetBrains Mono',monospace;
  display:flex; align-items:center; gap:8px; }}
.card .lab::before {{ content:''; width:7px; height:7px; border-radius:50%; background:var(--port, {C['dim']}); }}
.card .val {{ font-family:'JetBrains Mono',monospace; font-size:1.7rem; font-weight:500; line-height:1.2; margin-top:4px; white-space:nowrap; }}
.card .val.txt {{ font-size:1.25rem; letter-spacing:.5px; padding-top:.35rem; }}
.card .note {{ color:{C['muted']}; font-size:.78rem; }}
.verdict {{ padding:18px 24px; display:flex; align-items:center; gap:24px; border-color:var(--vc) !important;
   box-shadow: 0 8px 30px rgba(0,0,0,.5), 0 0 0 1px var(--vc-bg), 0 0 34px var(--vc-glow), inset 0 1px 0 rgba(255,255,255,.06); }}
.verdict .big {{ font-family:'JetBrains Mono',monospace; font-size:2rem; font-weight:600; color:#fff; letter-spacing:1.5px; }}
.verdict .meta {{ color:{C['muted']}; font-size:.84rem; line-height:1.9; }}
.verdict svg {{ flex:0 0 auto; }}
.tag {{ display:inline-block; border-radius:7px; padding:1px 9px; font-size:.72rem; font-weight:600; color:#101012; margin-right:6px; font-family:'JetBrains Mono',monospace; }}
.pulse {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(52px,1fr)); gap:7px; }}
.cell {{ border-radius:10px; padding:7px 0; text-align:center; font-family:'JetBrains Mono',monospace; font-size:.66rem;
   border:1px solid rgba(255,255,255,.18); font-weight:600; box-shadow: inset 0 1px 0 rgba(255,255,255,.2); }}
.cell i {{ display:block; font-style:normal; font-size:.8rem; }}
.legend {{ display:flex; gap:16px; flex-wrap:wrap; font-size:.76rem; color:{C['muted']}; margin:6px 0 2px; }}
.legend span::before {{ content:''; display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:6px; background:var(--c); vertical-align:0; }}
.chain {{ display:flex; flex-wrap:wrap; align-items:center; gap:6px; }}
.link {{ border-radius:12px; padding:6px 10px; font-family:'JetBrains Mono',monospace; font-size:.7rem; }}
.link small {{ color:{C['muted']}; display:block; }}
.arrow {{ color:{C['accent']}; font-family:'JetBrains Mono',monospace; }}
.pill {{ display:inline-block; border-radius:999px; padding:1px 9px; font-size:.72rem; font-family:'JetBrains Mono',monospace; border:1px solid var(--c); color:var(--c); }}
.stButton>button {{ border-radius:999px; font-weight:600; border:1px solid {C['line']}; background:{C['panel2']}; color:{C['text']}; }}
.stButton>button[kind="primary"] {{ background:#f5f5f6; color:#101012; border-color:#f5f5f6; }}
span[data-baseweb="tag"] {{ background:{C['panel2']} !important; border:1px solid {C['line']}; border-radius:8px !important; }}
span[data-baseweb="tag"], span[data-baseweb="tag"] span, span[data-baseweb="tag"] svg {{ color:{C['text']} !important; fill:{C['text']} !important; }}
[data-baseweb="select"] > div, [data-baseweb="input"] > div {{ background:{C['panel']} !important; border-color:{C['line']} !important; border-radius:12px !important; }}
.statline {{ font-family:'JetBrains Mono',monospace; font-size:.72rem; color:{C['muted']}; line-height:1.6; }}
hr {{ border-color:{C['line']}; }}
/* ---- motion ---- */
@keyframes flow1 {{ 0% {{offset-distance:0%;opacity:0}} 4% {{opacity:1}} 36% {{offset-distance:100%;opacity:1}} 40% {{offset-distance:100%;opacity:0}} 100% {{offset-distance:100%;opacity:0}} }}
@keyframes flow2 {{ 0%,40% {{offset-distance:0%;opacity:0}} 42% {{offset-distance:0%;opacity:1}} 72% {{offset-distance:100%;opacity:1}} 76% {{offset-distance:100%;opacity:0}} 100% {{offset-distance:100%;opacity:0}} }}
@keyframes flow3 {{ 0%,73% {{offset-distance:0%;opacity:0}} 75% {{offset-distance:0%;opacity:1}} 96% {{offset-distance:100%;opacity:1}} 100% {{offset-distance:100%;opacity:0}} }}
.fdot {{ offset-rotate:0deg; opacity:0; animation-duration:5s; animation-iteration-count:infinite; animation-timing-function:cubic-bezier(.45,.05,.55,.95); }}
.fdot.s1 {{ animation-name:flow1; }} .fdot.s2 {{ animation-name:flow2; }} .fdot.s3 {{ animation-name:flow3; }}
@keyframes ring {{ 0% {{transform:scale(1);opacity:.85}} 100% {{transform:scale(3);opacity:0}} }}
.ring {{ transform-box:fill-box; transform-origin:center; animation:ring 2.4s ease-out infinite; }}
@keyframes rise {{ from {{opacity:0; transform:translateY(10px)}} to {{opacity:1; transform:none}} }}
.card, .verdict {{ animation: rise .55s cubic-bezier(.2,.7,.2,1) both; }}
@keyframes pop {{ from {{opacity:0; transform:scale(.6)}} to {{opacity:1; transform:none}} }}
.cell {{ animation: pop .4s cubic-bezier(.2,.8,.3,1.3) both; }}
@keyframes alarm {{ 0%,100% {{box-shadow: inset 0 1px 0 rgba(255,255,255,.2), 0 0 0 rgba(208,59,59,0)}} 50% {{box-shadow: inset 0 1px 0 rgba(255,255,255,.2), 0 0 14px rgba(208,59,59,.9)}} }}
.cell.bad {{ animation: pop .4s cubic-bezier(.2,.8,.3,1.3) both, alarm 1.6s ease-in-out .5s infinite; }}
@keyframes ecg {{ 0% {{stroke-dashoffset:100}} 55% {{stroke-dashoffset:0}} 100% {{stroke-dashoffset:-100}} }}
.ecg-line {{ stroke-dasharray:100; animation: ecg 2.6s linear infinite; filter: drop-shadow(0 0 4px currentColor); }}
@keyframes breathe {{ 0%,100% {{box-shadow: 0 8px 30px rgba(0,0,0,.5), 0 0 0 1px var(--vc-bg), 0 0 20px var(--vc-glow), inset 0 1px 0 rgba(255,255,255,.06)}}
   50% {{box-shadow: 0 8px 30px rgba(0,0,0,.5), 0 0 0 1px var(--vc-bg), 0 0 46px var(--vc-glow), inset 0 1px 0 rgba(255,255,255,.06)}} }}
.verdict {{ animation: rise .55s cubic-bezier(.2,.7,.2,1) both, breathe 3.6s ease-in-out .6s infinite; }}
.card {{ transition: transform .2s ease, border-color .2s ease; }}
.card:hover {{ transform: translateY(-2px); border-color: rgba(255,255,255,.28) !important; }}
@media (prefers-reduced-motion: reduce) {{ *, *::before, *::after {{ animation: none !important; transition: none !important; }} .fdot {{ opacity:1; }} }}
"""


def apply() -> None:
    st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)


def style_fig(fig, height: int = 360, legend: bool | None = None):
    """Recessive grid/axes, text in text tokens, transparent surface (the node card shows through)."""
    fig.update_layout(
        height=height, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, Segoe UI, sans-serif", color=C["muted"], size=12),
        margin=dict(l=8, r=12, t=40, b=8), hoverlabel=dict(bgcolor=C["panel2"],
                    bordercolor=C["line"], font=dict(color=C["text"], family="JetBrains Mono")),
        legend=dict(orientation="h", yanchor="bottom", y=1.03, x=0, font=dict(color=C["muted"]),
                    itemsizing="constant", bgcolor="rgba(0,0,0,0)"),
        colorway=CAT, title=dict(text=""))
    fig.update_xaxes(gridcolor="rgba(255,255,255,.07)", zerolinecolor=C["line"], linecolor=C["line"],
                     tickfont=dict(color=C["muted"]))
    fig.update_yaxes(gridcolor="rgba(255,255,255,.07)", zerolinecolor=C["line"], linecolor=C["line"],
                     tickfont=dict(color=C["muted"]))
    if legend is not None:
        fig.update_layout(showlegend=legend)
    return fig


def card(label: str, value: str, note: str = "", color: str | None = None) -> str:
    c = f"color:{color};" if color else ""
    cls = "val txt" if not any(ch.isdigit() for ch in value) else "val"
    port = f"--port:{color};" if color else ""
    return (f"<div class='card' style='{port}'><div class='lab'>{label}</div>"
            f"<div class='{cls}' style='{c}'>{value}</div><div class='note'>{note}</div></div>")


def legend_html(items: list[tuple[str, str]]) -> str:
    return "<div class='legend'>" + "".join(
        f"<span style='--c:{c}'>{t}</span>" for t, c in items) + "</div>"


def logo() -> str:
    """CCARF mark: two interlocking 'C' arcs with a heartbeat pulse through the middle."""
    acc, ink = C["accent"], C["text"]
    return ("<svg width='48' height='36' viewBox='-2 -1 48 36' fill='none' stroke-linecap='round' stroke-linejoin='round'>"
            f"<circle cx='13' cy='17' r='10.5' stroke='{acc}' stroke-width='3.4' stroke-dasharray='40 26' transform='rotate(66 13 17)'/>"
            f"<circle cx='31' cy='17' r='10.5' stroke='{ink}' stroke-width='3.4' stroke-dasharray='40 26' transform='rotate(66 31 17)'/>"
            f"<polyline stroke='{acc}' stroke-width='2' "
            "points='6,17 9.5,17 12,10 15,24 17.5,17 20.5,17'/></svg>")


def ecg(color: str) -> str:
    return (f"<svg width='120' height='46' viewBox='0 0 120 46' style='color:{color}'><polyline class='ecg-line' pathLength='100' fill='none' stroke='{color}' "
            "stroke-width='2' stroke-linejoin='round' stroke-linecap='round' "
            "points='0,26 22,26 30,26 36,8 44,40 50,22 56,26 78,26 86,26 92,14 98,34 104,26 120,26'/></svg>")
