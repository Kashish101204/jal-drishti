"""The dashboard's design system (S-31, F09): colour tokens, the style sheet and the HTML pieces the
pages are built from. Nothing here computes or decides anything: each function draws what it is
given, and every piece of text passes through `esc`, because readings and notes reach raw HTML here.

Icons are Material Symbols, the font Streamlit already ships, so no new library is needed.
"""

from __future__ import annotations

import html as html_lib
import math
import re
from collections.abc import Iterable
from dataclasses import dataclass

import streamlit as st

# Design tokens. Charts (charts.py) and the style sheet below share these.
NAVY_900 = "#0b1f33"
NAVY_700 = "#14405f"
TEAL_700 = "#0f766e"
TEAL_500 = "#14a098"
AQUA_300 = "#7fe3d8"
MINT_100 = "#dcf5ec"
INK = "#10243a"
MUTED = "#51657a"
LINE = "#dfe7ec"
SURFACE = "#ffffff"
BACKGROUND = "#f4f7f9"
FONT = (
    '"Segoe UI Variable Text", "Segoe UI", "Nirmala UI", "Noto Sans", "Noto Sans Devanagari", '
    '"Noto Sans Gurmukhi", Roboto, Helvetica, Arial, sans-serif'
)

# Tone of a status pill. The label always says the status too, so colour never carries it alone.
TONES = ("good", "warn", "bad", "neutral", "info")

STYLE = f"""
<style>
:root {{
  --navy-900:{NAVY_900}; --navy-700:{NAVY_700}; --teal-700:{TEAL_700}; --teal-500:{TEAL_500};
  --aqua-300:{AQUA_300}; --mint-100:{MINT_100}; --ink:{INK}; --muted:{MUTED}; --line:{LINE};
  --surface:{SURFACE}; --background:{BACKGROUND}; --radius:14px;
  --shadow:0 1px 2px rgba(11,31,51,.05), 0 6px 18px rgba(11,31,51,.05);
}}
html, body, [data-testid="stAppViewContainer"], [data-testid="stSidebar"],
[data-testid="stMarkdownContainer"], button, input, select, textarea {{ font-family:{FONT}; }}
[data-testid="stAppViewContainer"] {{ background:var(--background); }}
[data-testid="stMainBlockContainer"] {{ max-width:1320px; padding:1.75rem 2.25rem 2rem; }}
[data-testid="stAppDeployButton"], [data-testid="stStatusWidget"] {{ display:none; }}
[data-testid="stHeader"] {{ background:transparent; }}

/* Sidebar */
[data-testid="stSidebar"] {{ background:var(--navy-900); }}
[data-testid="stSidebar"] [data-testid="stNavSectionHeader"] {{
  color:#9fb6c7; font-size:.72rem; font-weight:600; letter-spacing:.06em; text-transform:uppercase;
}}
[data-testid="stSidebarNavLink"] {{ border-radius:9px; margin:1px 0; }}
[data-testid="stSidebarNavLink"] span {{ color:#d7e4ec; }}
[data-testid="stSidebarNavLink"]:hover {{ background:rgba(127,227,216,.10); }}
[data-testid="stSidebarNavLink"][aria-current="page"] {{
  background:rgba(127,227,216,.16); box-shadow:inset 3px 0 0 var(--aqua-300);
}}
[data-testid="stSidebarNavLink"][aria-current="page"] span {{ color:#fff; font-weight:600; }}
[data-testid="stSidebarHeader"] img {{ height:2.6rem; max-width:100%; }}
[data-testid="stSidebar"] label, [data-testid="stSidebar"] label p {{ color:#c6d6e0; }}
[data-testid="stSidebar"] hr {{ border-color:rgba(255,255,255,.12); }}

/* Controls */
.stButton > button, .stDownloadButton > button, [data-testid="stFormSubmitButton"] button {{
  border-radius:9px; border:1px solid var(--line); font-weight:600;
  transition:border-color .15s ease, box-shadow .15s ease, color .15s ease;
}}
.stButton > button:hover, .stDownloadButton > button:hover,
[data-testid="stFormSubmitButton"] button:hover {{
  border-color:var(--teal-700); color:var(--teal-700); box-shadow:0 2px 8px rgba(15,118,110,.14);
}}
:focus-visible {{ outline:2px solid var(--teal-500); outline-offset:2px; }}

/* Streamlit blocks that sit on the page as cards */
[data-testid="stPlotlyChart"], [data-testid="stDataFrame"], [data-testid="stExpander"] {{
  background:var(--surface); border:1px solid var(--line); border-radius:var(--radius);
  box-shadow:var(--shadow); overflow:hidden;
}}
[data-testid="stExpander"] details {{ border:none; }}
[data-testid="stAlert"] {{ border-radius:12px; }}
[data-testid="stText"] {{
  white-space:pre-wrap; overflow-wrap:anywhere; font-family:{FONT}; line-height:1.55; color:var(--ink);
}}
[data-testid="stChatMessage"] {{
  background:var(--surface); border:1px solid var(--line); border-radius:var(--radius);
  box-shadow:var(--shadow); max-width:85%; margin-bottom:.35rem;
}}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {{
  background:var(--mint-100); border-color:#bfe9dc; margin-left:auto;
}}

/* Headings */
[data-testid="stHeading"] h3 {{ font-size:1.16rem; font-weight:650; color:var(--ink); padding:1.4rem 0 .2rem; }}
.jd h1, .jd h2, .jd h3 {{ color:var(--ink); margin:0; padding:0; line-height:1.3; letter-spacing:-.01em; }}
.jd p {{ margin:0; }}
.jd .ms {{
  font-family:"Material Symbols Rounded"; font-weight:400; font-style:normal; line-height:1;
  font-size:1.25rem; display:inline-block; vertical-align:middle; white-space:nowrap;
  font-feature-settings:"liga"; -webkit-font-feature-settings:"liga"; letter-spacing:normal;
  text-transform:none; user-select:none;
}}
.page-head {{ margin:0 0 1.25rem; }}
.page-head h1 {{ font-size:1.75rem; font-weight:650; }}
.page-head p {{ color:var(--muted); margin-top:.3rem; max-width:62rem; line-height:1.55; }}
.eyebrow {{
  color:var(--teal-700); font-size:.76rem; font-weight:700; letter-spacing:.07em;
  text-transform:uppercase; margin-bottom:.3rem;
}}
.section-head {{ margin:1.6rem 0 .75rem; }}
.section-head h2 {{ font-size:1.16rem; font-weight:650; }}
.section-head p {{ color:var(--muted); font-size:.92rem; margin-top:.2rem; line-height:1.5; }}

/* Hero */
.hero {{
  position:relative; overflow:hidden; border-radius:18px; color:#fff; padding:1.9rem 2rem 1.5rem;
  background:linear-gradient(120deg, var(--navy-900) 0%, var(--navy-700) 62%, #0f5c63 100%);
  box-shadow:0 10px 30px rgba(11,31,51,.22); margin-bottom:1.1rem;
}}
.hero .eyebrow {{ color:var(--aqua-300); }}
.hero h1 {{ color:#fff; font-size:1.95rem; font-weight:650; position:relative; }}
.hero p.lede {{ color:#d7e4ec; margin-top:.45rem; max-width:50rem; line-height:1.55; position:relative; }}
.hero svg.waves {{ position:absolute; left:0; right:0; bottom:0; width:100%; height:92px; opacity:.5; }}
.link-grid {{
  position:relative; display:grid; gap:.7rem; margin-top:1.3rem;
  grid-template-columns:repeat(auto-fit, minmax(205px, 1fr));
}}
.link {{
  background:rgba(7,22,37,.46); border:1px solid rgba(255,255,255,.14); border-radius:12px;
  padding:.7rem .85rem; min-width:0;
}}
.link-label {{ color:#b9ccd8; font-size:.78rem; display:flex; align-items:center; gap:.35rem; }}
.link-label .ms {{ font-size:1.05rem; color:var(--aqua-300); }}
.link-value {{ font-weight:650; margin-top:.2rem; display:flex; align-items:center; gap:.4rem; overflow-wrap:anywhere; }}
.link-note {{ color:#b9ccd8; font-size:.78rem; margin-top:.1rem; overflow-wrap:anywhere; }}
.dot {{ width:.56rem; height:.56rem; border-radius:50%; flex:none; background:#94a3b8; }}
.dot.good {{ background:#34d399; }} .dot.bad {{ background:#f87171; }} .dot.info {{ background:var(--aqua-300); }}

/* Cards */
.card {{
  background:var(--surface); border:1px solid var(--line); border-radius:var(--radius);
  box-shadow:var(--shadow); padding:1.1rem 1.25rem; min-width:0;
}}
.card-title {{ font-weight:650; color:var(--ink); display:flex; align-items:center; gap:.45rem; }}
.card-title .ms {{ color:var(--teal-700); }}
.card-body {{ color:var(--muted); font-size:.92rem; line-height:1.55; margin-top:.35rem; }}
.grid {{ display:grid; gap:.9rem; grid-template-columns:repeat(auto-fit, minmax(240px, 1fr)); margin-bottom:.9rem; }}
.grid.tight {{ grid-template-columns:repeat(auto-fit, minmax(170px, 1fr)); }}
.hoverable {{ transition:box-shadow .18s ease, transform .18s ease; }}
.hoverable:hover {{ box-shadow:0 2px 4px rgba(11,31,51,.06), 0 12px 26px rgba(11,31,51,.09); transform:translateY(-1px); }}
@media (prefers-reduced-motion: reduce) {{ .hoverable, .hoverable:hover {{ transition:none; transform:none; }} }}

/* Status pill */
.pill {{
  display:inline-flex; align-items:center; gap:.3rem; border-radius:999px; font-size:.76rem;
  font-weight:650; padding:.16rem .6rem; line-height:1.45; max-width:100%; overflow-wrap:anywhere;
}}
.pill.good {{ background:var(--mint-100); color:#0b5d44; }}
.pill.warn {{ background:#fdf0d7; color:#7a4a00; }}
.pill.bad {{ background:#fbe4e2; color:#8f1d16; }}
.pill.neutral {{ background:#e9eef2; color:#3f5163; }}
.pill.info {{ background:#dff1f6; color:#0d5167; }}

/* Verdict */
.verdict {{
  background:var(--surface); border:1px solid var(--line); border-left:6px solid var(--verdict);
  border-radius:var(--radius); box-shadow:var(--shadow); padding:1.1rem 1.35rem; margin-bottom:1rem;
}}
.verdict-label {{ color:var(--muted); font-size:.82rem; font-weight:650; letter-spacing:.02em; }}
.verdict-word {{ color:var(--verdict); font-size:1.55rem; font-weight:700; margin:.1rem 0 .3rem; line-height:1.3; }}
.verdict-text {{ color:var(--ink); line-height:1.55; max-width:66rem; }}
.verdict-meta {{ color:var(--muted); font-size:.84rem; margin-top:.5rem; }}

/* Sensor cards */
.sensor-grid {{ display:grid; gap:.9rem; grid-template-columns:repeat(auto-fit, minmax(235px, 1fr)); margin-bottom:1rem; }}
.sensor-top {{ display:flex; justify-content:space-between; align-items:flex-start; gap:.5rem; flex-wrap:wrap; }}
.sensor-name {{ font-weight:650; color:var(--ink); display:flex; align-items:center; gap:.4rem; min-width:0; }}
.sensor-name .ms {{ color:var(--teal-700); }}
.sensor-value {{ font-size:2.05rem; font-weight:680; color:var(--ink); margin-top:.5rem; line-height:1.15; font-variant-numeric:tabular-nums; }}
.sensor-value small {{ font-size:.92rem; font-weight:500; color:var(--muted); margin-left:.25rem; }}
.sensor-change {{ color:var(--muted); font-size:.82rem; margin-top:.2rem; font-variant-numeric:tabular-nums; min-height:1.2rem; }}
.sensor-spark {{ margin-top:.5rem; height:38px; }}
.sensor-spark svg {{ width:100%; height:38px; display:block; }}
.sensor-spark .none {{ color:var(--muted); font-size:.78rem; line-height:38px; }}
.sensor-ref {{ border-top:1px solid var(--line); margin-top:.55rem; padding-top:.5rem; color:var(--muted); font-size:.8rem; line-height:1.45; }}

/* WQI */
.wqi-score {{ font-size:1.25rem; font-weight:680; color:var(--ink); }}
.meter {{ margin-top:.75rem; }}
.meter-head {{ display:flex; justify-content:space-between; gap:.6rem; font-size:.86rem; color:var(--ink); flex-wrap:wrap; }}
.meter-head span:last-child {{ color:var(--muted); font-variant-numeric:tabular-nums; }}
.meter-track {{ background:#e9eef2; border-radius:999px; height:.5rem; margin-top:.25rem; overflow:hidden; }}
.meter-fill {{ background:var(--teal-700); height:100%; border-radius:999px; }}
.note {{ color:var(--muted); font-size:.85rem; line-height:1.5; margin-top:.75rem; }}

/* Tables */
.table-wrap {{ overflow-x:auto; background:var(--surface); border:1px solid var(--line); border-radius:var(--radius); box-shadow:var(--shadow); margin-bottom:1rem; }}
.jd table {{ border-collapse:collapse; width:100%; font-size:.9rem; color:var(--ink); }}
.jd th {{ text-align:left; color:var(--muted); font-size:.78rem; font-weight:650; padding:.65rem .9rem; border-bottom:1px solid var(--line); background:#f8fafb; white-space:nowrap; }}
.jd td {{ padding:.62rem .9rem; border-bottom:1px solid #edf1f4; vertical-align:top; line-height:1.45; }}
.jd tr:last-child td {{ border-bottom:none; }}
.jd td .pill {{ white-space:nowrap; }}

/* Activity */
.activity {{ list-style:none; margin:0; padding:0; }}
.activity li {{ display:flex; flex-wrap:wrap; gap:.1rem .7rem; padding:.58rem 0; border-bottom:1px solid #edf1f4; }}
.activity li:last-child {{ border-bottom:none; }}
.activity .ms {{ color:var(--teal-700); margin-top:.05rem; }}
.activity-title {{ color:var(--ink); font-size:.9rem; font-weight:600; }}
.activity-detail {{ color:var(--muted); font-size:.82rem; overflow-wrap:anywhere; }}
.activity-time {{ color:var(--muted); font-size:.78rem; margin-left:auto; white-space:nowrap; padding-left:.5rem; }}
.activity-body {{ flex:1 1 11rem; min-width:0; }}

/* Tiles, documents, report preview, empty state, footer */
.tile-label {{ color:var(--muted); font-size:.8rem; }}
.tile-value {{ color:var(--ink); font-size:1.4rem; font-weight:680; margin-top:.15rem; font-variant-numeric:tabular-nums; overflow-wrap:anywhere; }}
.tile-note {{ color:var(--muted); font-size:.8rem; margin-top:.1rem; line-height:1.4; }}
.doc-meta {{ color:var(--muted); font-size:.8rem; margin-top:.5rem; overflow-wrap:anywhere; }}
.citation {{ color:var(--teal-700); font-weight:650; display:flex; align-items:center; gap:.35rem; margin-top:.7rem; }}
.report-paper {{ background:#fff; border:1px solid var(--line); border-radius:6px; box-shadow:0 8px 28px rgba(11,31,51,.10); padding:2rem 2.2rem; max-width:860px; margin:0 auto 1rem; color:var(--ink); }}
.report-paper h2 {{ font-size:1.3rem; }}
.report-paper h3 {{ font-size:1rem; margin-top:1.15rem; margin-bottom:.35rem; color:var(--navy-700); }}
.report-paper p {{ font-size:.88rem; line-height:1.55; margin-top:.3rem; }}
.report-paper .report-meta {{ color:var(--muted); font-size:.8rem; }}
.report-paper .report-banner {{ background:#fbe4e2; color:#8f1d16; font-weight:650; border-radius:6px; padding:.4rem .7rem; margin:.6rem 0; font-size:.84rem; }}
.report-paper .table-wrap {{ box-shadow:none; margin:.4rem 0; border-radius:6px; }}
.report-paper table {{ font-size:.8rem; }}
.empty {{ text-align:center; padding:2.1rem 1.25rem; }}
.empty .ms {{ font-size:2.4rem; color:var(--teal-700); background:var(--mint-100); border-radius:50%; padding:.7rem; }}
.empty h3 {{ margin-top:.8rem; font-size:1.12rem; }}
.empty p {{ color:var(--muted); max-width:38rem; margin:.35rem auto 0; line-height:1.55; }}
.footer {{ border-top:1px solid var(--line); margin-top:2.2rem; padding-top:1rem; color:var(--muted); font-size:.8rem; line-height:1.6; display:flex; justify-content:space-between; gap:1rem; flex-wrap:wrap; }}
.footer strong {{ color:var(--ink); }}

[data-testid="stPageLink"] p {{ white-space:normal; line-height:1.4; }}
[data-testid="stPageLink"] span {{ white-space:normal; }}

/* The sidebar takes 300 px, so Streamlit's own stacking (below 640 px of screen) comes too late. */
@media (max-width: 1180px) {{
  [data-testid="stMain"] [data-testid="stHorizontalBlock"] {{ flex-wrap:wrap; }}
  [data-testid="stMain"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{ flex:1 1 300px; min-width:min(100%, 300px); }}
}}

@media (max-width: 900px) {{
  [data-testid="stMainBlockContainer"] {{ padding:1.25rem 1rem 1.5rem; }}
  .hero {{ padding:1.4rem 1.2rem 1.2rem; }}
  .hero h1 {{ font-size:1.5rem; }}
  .report-paper {{ padding:1.25rem 1.1rem; }}
  [data-testid="stChatMessage"] {{ max-width:100%; }}
}}
</style>
"""

_WAVES = (
    '<svg class="waves" viewBox="0 0 1200 92" preserveAspectRatio="none" aria-hidden="true">'
    '<path fill="#14a098" fill-opacity=".20" d="M0 52 C200 16 340 84 600 50 C860 16 1000 78 1200 42'
    ' L1200 92 L0 92 Z"/>'
    '<path fill="#7fe3d8" fill-opacity=".14" d="M0 70 C240 44 400 92 640 68 C880 44 1020 88 1200 62'
    ' L1200 92 L0 92 Z"/></svg>'
)


def inject_style() -> None:
    st.html(STYLE)


def esc(text: object) -> str:
    return html_lib.escape(str(text), quote=True)


def compact(markup: str) -> str:
    """HTML on one line: to Streamlit's Markdown a blank or indented line would end the HTML."""
    return re.sub(r"\s*\n\s*", " ", markup).strip()


def show(markup: str) -> None:
    st.markdown(f'<div class="jd">{compact(markup)}</div>', unsafe_allow_html=True)


def icon(name: str) -> str:
    return f'<span class="ms" aria-hidden="true">{esc(name)}</span>'


def pill(label: str, tone: str = "neutral") -> str:
    return f'<span class="pill {tone}">{esc(label)}</span>'


def page_head(title: str, subtitle: str = "", eyebrow: str = "") -> None:
    top = f'<div class="eyebrow">{esc(eyebrow)}</div>' if eyebrow else ""
    below = f"<p>{esc(subtitle)}</p>" if subtitle else ""
    show(f'<div class="page-head">{top}<h1>{esc(title)}</h1>{below}</div>')


def section_head(title: str, subtitle: str = "") -> None:
    below = f"<p>{esc(subtitle)}</p>" if subtitle else ""
    show(f'<div class="section-head"><h2>{esc(title)}</h2>{below}</div>')


@dataclass(frozen=True)
class LinkStatus:
    """One tile of the status row: its label, value and a dot (good, bad, info or neutral)."""

    icon: str
    label: str
    value: str
    note: str
    tone: str = "neutral"


def _links(links: Iterable[LinkStatus]) -> str:
    tiles = "".join(
        f'<div class="link"><div class="link-label">{icon(s.icon)}{esc(s.label)}</div>'
        f'<div class="link-value"><span class="dot {s.tone}"></span>{esc(s.value)}</div>'
        f'<div class="link-note">{esc(s.note)}</div></div>'
        for s in links
    )
    return f'<div class="link-grid">{tiles}</div>'


def hero(eyebrow: str, title: str, lede: str, links: Iterable[LinkStatus]) -> None:
    show(
        f'<section class="hero">{_WAVES}<div class="eyebrow">{esc(eyebrow)}</div>'
        f'<h1>{esc(title)}</h1><p class="lede">{esc(lede)}</p>{_links(links)}</section>'
    )


def verdict_panel(label: str, word: str, colour: str, text: str, meta: str = "") -> None:
    """The IS 10500 verdict, always drawn before any WQI on a page (P-14)."""
    below = f'<div class="verdict-meta">{esc(meta)}</div>' if meta else ""
    show(
        f'<section class="verdict" style="--verdict:{esc(colour)}">'
        f'<div class="verdict-label">{esc(label)}</div>'
        f'<div class="verdict-word">{esc(word)}</div>'
        f'<div class="verdict-text">{esc(text)}</div>{below}</section>'
    )


def sparkline(values: Iterable[float], label: str, colour: str = TEAL_700) -> str:
    """A small line of real values as SVG. Missing values split it; under 2 points, no line."""
    points = [float(v) for v in values]
    known = [v for v in points if not math.isnan(v)]
    box_w, box_h, pad = 200.0, 38.0, 3.0
    start = f'<svg viewBox="0 0 200 38" preserveAspectRatio="none" role="img" aria-label="{esc(label)}">'
    if len(known) < 2:
        return f"{start}</svg>"
    low, high = min(known), max(known)
    span = (high - low) or 1.0
    step = box_w / (len(points) - 1)
    runs: list[list[str]] = [[]]
    for i, v in enumerate(points):
        if math.isnan(v):
            runs.append([])
            continue
        y = box_h / 2 if high == low else box_h - pad - (v - low) / span * (box_h - 2 * pad)
        runs[-1].append(f"{i * step:.1f},{y:.1f}")
    lines = "".join(
        f'<polyline fill="none" stroke="{colour}" stroke-width="2" '
        f'vector-effect="non-scaling-stroke" stroke-linejoin="round" points="{" ".join(run)}"/>'
        for run in runs
        if len(run) >= 2
    )
    return f"{start}{lines}</svg>"


@dataclass(frozen=True)
class SensorCard:
    name: str
    icon: str
    value: str
    unit: str
    status: str
    tone: str
    change: str
    spark: str  # SVG from `sparkline`, or "" when there is too little data
    no_spark: str
    reference: str


def sensor_cards(cards: Iterable[SensorCard]) -> None:
    show(
        '<div class="sensor-grid">'
        + "".join(
            f'<article class="card hoverable"><div class="sensor-top">'
            f'<span class="sensor-name">{icon(c.icon)}{esc(c.name)}</span>{pill(c.status, c.tone)}'
            f'</div><div class="sensor-value">{esc(c.value)}<small>{esc(c.unit)}</small></div>'
            f'<div class="sensor-change">{esc(c.change)}</div>'
            f'<div class="sensor-spark">'
            f'{c.spark or f"""<span class="none">{esc(c.no_spark)}</span>"""}</div>'
            f'<div class="sensor-ref">{esc(c.reference)}</div></article>'
            for c in cards
        )
        + "</div>"
    )


def tiles(items: Iterable[tuple[str, str, str]], *, tight: bool = True) -> None:
    """A row of (label, value, note) figures."""
    show(
        f'<div class="grid{" tight" if tight else ""}">'
        + "".join(
            f'<div class="card"><div class="tile-label">{esc(label)}</div>'
            f'<div class="tile-value">{esc(value)}</div>'
            f'<div class="tile-note">{esc(note)}</div></div>'
            for label, value, note in items
        )
        + "</div>"
    )


def info_cards(items: Iterable[tuple[str, str, str]], *, tight: bool = False) -> None:
    """A row of (icon, title, text) cards."""
    show(
        f'<div class="grid{" tight" if tight else ""}">'
        + "".join(
            f'<div class="card hoverable"><div class="card-title">{icon(i)}{esc(title)}</div>'
            f'<div class="card-body">{esc(text)}</div></div>'
            for i, title, text in items
        )
        + "</div>"
    )


def table(headers: Iterable[str], rows: Iterable[Iterable[str]], *, raw_cols: tuple = ()) -> str:
    """HTML table in a scrolling wrapper. Cells are escaped except columns named in `raw_cols`,
    which hold markup this module made (status pills)."""
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join(
        "<tr>"
        + "".join(f"<td>{cell if i in raw_cols else esc(cell)}</td>" for i, cell in enumerate(row))
        + "</tr>"
        for row in rows
    )
    return f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def activity_list(items: Iterable[tuple[str, str, str, str]]) -> None:
    """Recent activity as (icon, title, detail, time)."""
    rows = "".join(
        f'<li>{icon(i)}<div class="activity-body"><div class="activity-title">{esc(title)}</div>'
        f'<div class="activity-detail">{esc(detail)}</div></div>'
        f'<span class="activity-time">{esc(when)}</span></li>'
        for i, title, detail, when in items
    )
    show(f'<div class="card"><ul class="activity">{rows}</ul></div>')


def empty_state(symbol: str, title: str, text: str) -> None:
    show(f'<div class="card empty">{icon(symbol)}<h3>{esc(title)}</h3><p>{esc(text)}</p></div>')


def footer(project: str, institute: str, disclaimer: str) -> None:
    show(
        f'<footer class="footer"><div><strong>{esc(project)}</strong><br>{esc(institute)}</div>'
        f'<div style="max-width:34rem">{esc(disclaimer)}</div></footer>'
    )
