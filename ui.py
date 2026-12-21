"""Look and feel: one monospace font, a dark palette, square corners, one accent.
Think tmux / a tiling window manager rather than a dashboard."""

from html import escape

import streamlit as st

BG, SURFACE, LINE, INK, MUTED, ACCENT = "#0a0a0a", "#141414", "#2a2a2a", "#e8e8e8", "#7a7a7a", "#ffffff"
RED, YELLOW = "#ffffff", "#ffffff"   # black and white only: emphasis by weight, not colour
FONT = '"JetBrains Mono", "IBM Plex Mono", ui-monospace, monospace'

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700&display=swap');
html, body, .stApp, p, label, input, textarea, select, button, h1, h2, h3, h4, li, td, th,
[data-testid="stMarkdownContainer"], [data-testid="stMetricValue"], [data-baseweb] {{
  font-family: {FONT} !important; }}
.stApp {{ background: {BG}; }}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stToolbar"], [data-testid="stDecoration"], .stDeployButton {{ display: none !important; }}
.block-container {{ padding-top: 2.2rem; max-width: 1320px; }}
h1 {{ font-size: 1.35rem !important; font-weight: 700 !important; letter-spacing: 0; }}
h2, h3 {{ font-size: .95rem !important; font-weight: 500 !important; color: {INK};
  text-transform: lowercase; padding-top: .6rem !important; }}
h2::before, h3::before {{ content: "## "; color: {MUTED}; }}
p, label, li {{ font-size: .86rem; }}
[data-testid="stCaptionContainer"] p {{ color: {MUTED}; font-size: .78rem; }}

/* tabs: a tmux window list */
.stTabs [role="tablist"] {{ gap: 0; border-bottom: 1px solid {LINE}; }}
.stTabs [role="tab"] {{ padding: 6px 14px; margin: 0; border-radius: 0; }}
.stTabs [role="tab"] p {{ font-size: .84rem; color: {MUTED}; }}
.stTabs [role="tab"][aria-selected="true"] {{ background: {ACCENT}; }}
.stTabs [role="tab"][aria-selected="true"] p {{ color: {BG}; font-weight: 700; }}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] {{ display: none; }}

/* boxes, inputs, buttons: 1px lines, no rounding, no shadows */
[data-testid="stForm"], [data-testid="stExpander"] details, [data-testid="stVerticalBlockBorderWrapper"] {{
  border: 1px solid {LINE} !important; border-radius: 0 !important; }}
[data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"], .stNumberInput > div > div {{
  border-radius: 0 !important; background: {SURFACE} !important; }}
.stButton button, .stDownloadButton button, .stFormSubmitButton button {{
  border-radius: 0; border: 1px solid {LINE}; background: transparent; box-shadow: none; }}
.stButton button:hover, .stDownloadButton button:hover, .stFormSubmitButton button:hover {{
  border-color: {ACCENT}; color: {ACCENT}; }}
.stButton button[kind="primary"], .stFormSubmitButton button[kind="primaryFormSubmit"] {{
  background: {ACCENT}; border-color: {ACCENT}; }}
.stButton button[kind="primary"] p, .stFormSubmitButton button[kind="primaryFormSubmit"] p {{
  color: {BG}; font-weight: 700; }}
[data-testid="stAlert"] > div {{ border-radius: 0; background: {SURFACE} !important; border: 1px solid {LINE};
  border-left: 2px solid {ACCENT}; }}
[data-testid="stAlert"] p {{ color: {INK} !important; }}
[data-testid="stAlert"] svg, [data-testid="stAlert"] [data-testid="stIconMaterial"] {{ color: {INK} !important; }}
.stAlert:has([data-testid="stAlertContentError"]) > div {{ border-left-width: 4px; }}
[data-testid="stDataFrame"], [data-testid="stDataFrameResizable"] {{ border-radius: 0; }}

/* status line */
.bar {{ display: flex; flex-wrap: wrap; border: 1px solid {LINE}; background: {SURFACE};
  font-size: .8rem; margin: .2rem 0 1rem; }}
.bar span {{ padding: 6px 14px; border-right: 1px solid {LINE}; color: {MUTED}; }}
.bar b {{ color: {INK}; font-weight: 500; margin-left: 6px; }}
.bar .hd {{ background: {ACCENT}; color: {BG}; font-weight: 700; }}
.bar .warn b {{ color: #fff; font-weight: 700; }}
.bar .bad b {{ color: #fff; font-weight: 700; text-decoration: underline; }}
.prompt {{ color: {MUTED}; font-size: .8rem; margin: -.4rem 0 .4rem; }}
.prompt em {{ color: {ACCENT}; font-style: normal; }}
</style>
"""


def apply():
    st.html(CSS)


def header(title, subtitle):
    st.markdown(f"# {title}")
    st.html(f'<div class="prompt"><em>$</em> {escape(subtitle)}</div>')


def status_bar(items, head=None):
    """items: list of (label, value, level) where level is '', 'warn' or 'bad'."""
    cells = (f'<span class="hd">{escape(head)}</span>' if head else "") + "".join(
        f'<span class="{lvl}">{escape(k)}<b>{escape(str(v))}</b></span>' for k, v, lvl in items)
    st.html(f'<div class="bar">{cells}</div>')


def altair_theme():
    return {"config": {
        "background": "transparent", "view": {"stroke": None},
        "axis": {"labelFont": "JetBrains Mono", "titleFont": "JetBrains Mono", "labelColor": MUTED,
                 "titleColor": MUTED, "gridColor": LINE, "domainColor": LINE, "tickColor": LINE},
        "legend": {"labelFont": "JetBrains Mono", "titleFont": "JetBrains Mono", "labelColor": INK},
    }}
