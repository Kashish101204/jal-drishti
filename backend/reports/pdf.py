"""PDF reports in English, Hindi and Punjabi (F22, blueprint §10.2).

    1) measured inputs  2) derived chemistry with the basis of each value  3) compliance table and
    verdict  4) WQI  5) events and forecast summary  6) "requires laboratory or additional sensors"
    7) GenAI plain-language summary with disclaimer

Two steps, so the content can be tested without reading a PDF:

* `report_content()` builds the text of every section from the structured result (numbers in the
  same display precision as the G1 JSON) and the G1 report (the only part from GenAI, §10.2).
* `render_pdf()` draws it with ReportLab. Hindi and Punjabi need text shaping (vowel signs, joined
  letters): ReportLab's `shaping` extra (HarfBuzz) does it, P-24. The Noto fonts in
  `backend/reports/fonts/` (OFL) cover Latin, Devanagari and Gurmukhi; `markup()` switches font at
  each change of script.

    python -m backend.reports.pdf --device jd-node-01 --period daily --lang all
"""

from __future__ import annotations

import argparse
import io
import os
import re
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

from backend.alerts.messages import CAUSE_TEXT, CONFIDENCE_TEXT, class_text
from backend.genai.client import LLMClient, client_from_env
from backend.genai.g1_report import G1Outcome, generate_g1_report, render_text
from backend.genai.prompts import LANGUAGES, ist_text, prompt_payload
from backend.genai.templates import TEXT as G1_TEXT
from backend.genai.templates import VERDICT_MEANING, format_limit
from backend.reports.texts import TEXT, public_text
from backend.results import Area, area_for_device, build_structured_result, load_areas
from backend.structured_result import DataSource, ParameterStatus, StructuredResult
from backend.terms import (
    event_type,
    flag_text,
    lab_name,
    localize_dates,
    status_word,
    translate_basis,
    translate_limitation,
    translate_note,
    translate_wqi_reason,
    verdict_word,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
FONT_DIR = Path(__file__).resolve().parent / "fonts"
OUT_DIR = REPO_ROOT / "data" / "reports"
PERIODS = {"daily": 86_400, "weekly": 7 * 86_400}
LATIN_FONT = "NotoSans"
SCRIPT_FONT = {"deva": "NotoSansDevanagari", "guru": "NotoSansGurmukhi"}
# Characters all three fonts have (digits, basic punctuation): they take the script of their word.
NEUTRAL = set("0123456789.,:;()%-/+=!?'\"")
MISSING_GLYPH = "?"
_ROW_KEY = {"pH": "ph", "TDS": "tds", "turbidity": "turbidity"}


@dataclass(frozen=True)
class Section:
    heading: str
    paragraphs: tuple[str, ...] = ()
    table: tuple[tuple[str, ...], ...] = ()  # first row = column headings
    after: tuple[str, ...] = ()  # paragraphs below the table


@dataclass(frozen=True)
class ReportContent:
    language: str
    title: str
    meta: tuple[str, ...]
    banner: str | None
    sections: tuple[Section, ...]


def all_text(content: ReportContent) -> str:
    parts = [content.title, *content.meta, content.banner or ""]
    for s in content.sections:
        parts += [s.heading, *s.paragraphs, *(c for row in s.table for c in row), *s.after]
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Content (pure)
# ---------------------------------------------------------------------------


def _value(row: dict, t: dict) -> str:
    if row["value"] is None:
        return "–"
    return f"{row['value']} {row['unit']}".strip()


def _limit(limit, unit: str, t: dict, g: dict) -> str:
    if isinstance(limit, str):  # "no relaxation"
        return t["no_relaxation"]
    return f"{format_limit(limit, g)} {unit}".strip()


def report_content(
    result: StructuredResult, *, lang: str, period: str, area_name: str, summary: G1Outcome
) -> ReportContent:
    t, g = TEXT[lang], G1_TEXT[lang]
    p = prompt_payload(result, area_name)  # display precision, shared with G1 (D-075)
    synthetic = result.source != DataSource.REAL
    meta = (
        f"{t['area']}: {area_name}",
        f"{t['device']}: {result.device_id}",
        f"{t['period']}: "
        + localize_dates(
            t["window"].format(
                start=ist_text(result.window.start_ts), end=ist_text(result.window.end_ts)
            ),
            lang,
        ),
        f"{t['latest']}: {localize_dates(p['reading_time'], lang)}",
        f"{t['generated']}: {localize_dates(ist_text(result.generated_at), lang)}",
        f"{t['data']}: {t['data_synthetic'] if synthetic else t['data_real']}",
    )

    # 1. Measured inputs: latest value plus min / mean / max over the period.
    rows = {r["parameter"]: r for r in p["compliance"]}
    latest = {
        "ph": rows["pH"]["value"],
        "tds_ppm": rows["TDS"]["value"],
        "turb_ntu_est": rows["turbidity"]["value"],
        "turb_rel": p.get("turbidity_relative_percent"),
        "temp_c": p["temperature_c"],
    }
    stats = {s["parameter"]: s for s in p["window_stats"]}
    inputs = [t["cols_inputs"]]
    for field in ("ph", "tds_ppm", "turb_ntu_est", "turb_rel", "temp_c"):
        s = stats.get(field)
        if latest[field] is None and s is None:
            continue
        cells = [str(s[k]) for k in ("min", "mean", "max", "readings")] if s else ["–"] * 4
        value = "–" if latest[field] is None else str(latest[field])
        inputs.append((t["fields"][field], value, *cells))
    flags = p["sensor_flags"]
    section1 = Section(
        t["headings"][0],
        (t["inputs_intro"],),
        tuple(inputs),
        (t["flags"].format(flags=flag_text(flags, lang)) if flags else t["no_flags"],),
    )

    # 2. Derived chemistry with the basis of each value (§5.3).
    basis = {d.name.value: translate_basis(public_text(d.basis), lang) for d in result.derived}
    derived = [t["cols_derived"]]
    for d in p["derived"]:
        derived.append(
            (
                t["derived"][d["name"]],
                f"{d['value']} {d['unit']}",
                basis[d["name"]],
                translate_limitation(d["limitation"], lang),
            )
        )
    section2 = Section(t["headings"][1], (t["derived_intro"],), tuple(derived))

    # 3. Compliance table and verdict (the verdict first).
    verdict = result.verdict
    compliance = [t["cols_compliance"]]
    for r in p["compliance"]:
        name = r["parameter"] if lang == "en" else g["labels"][_ROW_KEY[r["parameter"]]]
        compliance.append(
            (
                name,
                _value(r, t),
                status_word(ParameterStatus(r["status"]), lang),
                _limit(r["acceptable_limit"], r["unit"], t, g),
                _limit(r["permissible_limit"], r["unit"], t, g),
                translate_note(r["note"], lang) if r["note"] else "",
            )
        )
    section3 = Section(
        t["headings"][2],
        (
            t["verdict"].format(
                verdict=verdict_word(verdict, lang), meaning=VERDICT_MEANING[lang][verdict]
            ),
        ),
        tuple(compliance),
        (t["limits_version"].format(version=result.limits_version),),
    )

    # 4. WQI, always with its note (P-14).
    w = p["wqi"]
    if "value" in w:
        lines = [t["wqi"].format(value=w["value"], cls=class_text(w["class"], lang))]
        if w.get("rolling_24h_average") is not None:
            lines.append(t["wqi_avg"].format(avg=w["rolling_24h_average"]))
    else:
        lines = [t["wqi_none"].format(reason=translate_wqi_reason(w["reason"], lang))]
    section4 = Section(t["headings"][3], (*lines, t["wqi_note"]))

    # 5. Events (F11/F12) and forecasts (F14), all numbers from the display JSON.
    forecast_fields = {"ph": "ph", "tds": "tds_ppm", "turbidity": "turb_rel"}
    by_parameter: dict[str, list] = {}
    for fc in p.get("forecasts", []):
        by_parameter.setdefault(fc["parameter"], []).append(fc)
    forecast_paragraphs = [
        t["forecast_line"].format(
            param=t["fields"][forecast_fields[name]],
            version=rows[0]["model_version"],
            items="; ".join(
                t["forecast_item"].format(
                    h=fc["hours_ahead"],
                    value=fc["forecast"],
                    low=fc["band_low"],
                    high=fc["band_high"],
                )
                for fc in rows
            ),
        )
        for name, rows in by_parameter.items()
    ]
    if forecast_paragraphs:
        made = p["forecasts"][0]["made_at"]
        forecast_paragraphs.append(t["forecast_note"].format(made=localize_dates(made, lang)))
    else:
        forecast_paragraphs = [t["forecasts"]]
    if p["events"]:
        events = [t["cols_events"]]
        for e in p["events"]:
            cause = e["likely_cause"] or "-"
            if lang != "en":
                cause = CAUSE_TEXT[lang].get(cause, cause)
            confidence = e["cause_confidence"] or "-"
            events.append(
                (
                    localize_dates(e["from"], lang),
                    localize_dates(e["to"], lang),
                    event_type(e["type"], lang),
                    ", ".join(t["fields"].get(f, f) for f in e["parameters"]),
                    cause,
                    CONFIDENCE_TEXT.get(lang, {}).get(confidence, confidence),
                )
            )
        section5 = Section(
            t["headings"][4], (), tuple(events), (t["events_note"], *forecast_paragraphs)
        )
    else:
        section5 = Section(t["headings"][4], (t["no_events"], *forecast_paragraphs))

    # 6. Requires laboratory testing or additional sensors.
    labs = ", ".join(lab_name(name, lang) for name in result.not_assessed)
    section6 = Section(t["headings"][5], (t["lab_intro"], labs))

    # 7. The G1 plain-language summary (validated, or the fixed template) with its disclaimer.
    summary_text = localize_dates(render_text(summary.report, lang), lang)
    summary_lines = [line for line in summary_text.split("\n") if line.strip()]
    if summary.source == "llm":
        source = t["summary_llm"].format(model=summary.model)
    else:
        source = t["summary_template"].format(
            why=t["why_failed"] if summary.attempts else t["why_no_llm"]
        )
    section7 = Section(t["headings"][6], (*summary_lines, source))

    return ReportContent(
        language=lang,
        title=t["title"][period],
        meta=meta,
        banner=t["banner"] if synthetic else None,
        sections=(section1, section2, section3, section4, section5, section6, section7),
    )


# ---------------------------------------------------------------------------
# Drawing (ReportLab, P-24)
# ---------------------------------------------------------------------------


DANDA = {"।", "॥"}  # "।" and "॥": Devanagari block, used by Hindi and Punjabi alike


def _script(ch: str) -> str | None:
    if ch in NEUTRAL:
        return None
    if ch in DANDA:
        return "danda"
    code = ord(ch)
    if 0x0900 <= code <= 0x097F:
        return "deva"
    if 0x0A00 <= code <= 0x0A7F:
        return "guru"
    return "latin"


def _word_runs(word: str, indic: str) -> list[list]:
    """[script, text] runs of one word. Neutral characters take the script of the letter before
    them (or, at the start of the word, of its first letter); an all-neutral word gets None. A
    danda joins a Hindi or Punjabi word, or after a Latin word uses `indic` (the text's last
    Indic script)."""
    scripts = [_script(ch) for ch in word]
    current = next((s for s in scripts if s and s != "danda"), None)
    if current is None and "danda" in scripts:
        current = indic  # e.g. "8.5)।": digits and brackets exist in the Indic fonts too
    runs: list[list] = []
    for ch, script in zip(word, scripts, strict=True):
        if script == "danda":
            script = current if current in SCRIPT_FONT else indic
        current = script or current
        if runs and runs[-1][0] == current:
            runs[-1][1] += ch
        else:
            runs.append([current, ch])
    return runs


def _font(script: str | None) -> str:
    return SCRIPT_FONT.get(script, LATIN_FONT)


def markup(text: str) -> str:
    """ReportLab paragraph markup with one <font> run per script (P-24).

    ReportLab shapes a whole word with a single font, so every word must stay in one script:
    brackets and digits join their word's script, and where a word changes script (e.g.
    "PH_SPIKE।") a space is inserted. Characters missing from the chosen font become "?", because
    a missing glyph stops the shaping. XML special characters are escaped."""
    from reportlab.pdfbase import pdfmetrics

    register_fonts()
    runs: list[list] = []
    indic = "deva"
    for token in re.findall(r"\s+|\S+", text):
        if token.isspace():
            if runs:
                runs[-1][1] += " "
            continue
        for i, (script, chunk) in enumerate(_word_runs(token, indic)):
            indic = script if script in SCRIPT_FONT else indic
            chunk = (" " if i else "") + chunk
            script = script or (runs[-1][0] if runs else "latin")
            if runs and runs[-1][0] == script:
                runs[-1][1] += chunk
            else:
                runs.append([script, chunk])
    out = []
    for script, chunk in runs:
        glyphs = pdfmetrics.getFont(_font(script)).face.charToGlyph
        safe = "".join(ch if ord(ch) in glyphs else MISSING_GLYPH for ch in chunk)
        out.append(f'<font name="{_font(script)}">{escape(safe)}</font>')
    return "".join(out)


_registered = False


def register_fonts() -> None:
    global _registered
    if _registered:
        return
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    for name in (LATIN_FONT, *SCRIPT_FONT.values()):
        pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / f"{name}-Regular.ttf")))
    _registered = True


def paragraph_styles() -> dict:
    """All styles shape text with HarfBuzz (P-24)."""
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle

    register_fonts()
    base = dict(fontName=LATIN_FONT, shaping=1)
    return {
        "title": ParagraphStyle("title", fontSize=16, leading=21, spaceAfter=6, **base),
        "meta": ParagraphStyle("meta", fontSize=8.5, leading=11, textColor=colors.grey, **base),
        "banner": ParagraphStyle(
            "banner", fontSize=11, leading=14, textColor=colors.red, spaceBefore=6, **base
        ),
        "heading": ParagraphStyle(
            "heading", fontSize=12.5, leading=16, spaceBefore=10, spaceAfter=4, **base
        ),
        "body": ParagraphStyle("body", fontSize=9.5, leading=13, spaceAfter=3, **base),
        "cell": ParagraphStyle("cell", fontSize=8, leading=10, **base),
    }


def render_pdf(content: ReportContent) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = paragraph_styles()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title=content.title,
        author="JAL-DRISHTI",
    )
    story = [Paragraph(markup(content.title), styles["title"])]
    story += [Paragraph(markup(line), styles["meta"]) for line in content.meta]
    if content.banner:
        story.append(Paragraph(markup(content.banner), styles["banner"]))
    for section in content.sections:
        story.append(Paragraph(markup(section.heading), styles["heading"]))
        story += [Paragraph(markup(text), styles["body"]) for text in section.paragraphs]
        if section.table:
            data = [
                [Paragraph(markup(cell), styles["cell"]) for cell in row] for row in section.table
            ]
            table = Table(data, repeatRows=1, hAlign="LEFT")
            table.setStyle(
                TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ]
                )
            )
            story += [table, Spacer(1, 4)]
        story += [Paragraph(markup(text), styles["body"]) for text in section.after]

    def footer(canvas, document) -> None:
        canvas.saveState()
        canvas.setFont(LATIN_FONT, 7)
        canvas.drawString(15 * mm, 8 * mm, f"JAL-DRISHTI · {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# From the store
# ---------------------------------------------------------------------------


def build_report(
    conn: sqlite3.Connection,
    device_id: str,
    area: Area,
    *,
    lang: str,
    period: str,
    llm_client: LLMClient | None,
    source: str,
    end_ts: int | None = None,
) -> tuple[bytes, ReportContent]:
    """The PDF for one device, language and period (the period ends at the latest reading)."""
    result = build_structured_result(
        conn,
        device_id,
        source=source,
        area_id=area.area_id,
        at_ts=end_ts,
        window_s=PERIODS[period],
    )
    summary = generate_g1_report(result, lang, client=llm_client, conn=conn, area_name=area.name)
    content = report_content(result, lang=lang, period=period, area_name=area.name, summary=summary)
    return render_pdf(content), content


def report_filename(device_id: str, period: str, latest_ts: int, lang: str) -> str:
    day = ist_text(latest_ts).split(",")[0].replace(" ", "-")
    return f"{device_id}_{period}_{day}_{lang}.pdf"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the PDF report(s) (F22).")
    parser.add_argument("--device", default="jd-node-01")
    parser.add_argument("--period", choices=list(PERIODS), default="daily")
    parser.add_argument("--lang", choices=[*LANGUAGES, "all"], default="all")
    parser.add_argument("--db", help="SQLite file (default: DATABASE_URL from .env)")
    parser.add_argument("--out", default=str(OUT_DIR), help="folder for the PDFs")
    parser.add_argument("--template-only", action="store_true", help="no LLM summary (no cost)")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.db is None or not args.template_only:
        from dotenv import load_dotenv

        load_dotenv(REPO_ROOT / ".env")
    from backend import store

    db_path = Path(args.db) if args.db else store.sqlite_path_from_url(os.environ["DATABASE_URL"])
    source = "synthetic" if "synthetic" in db_path.parts else "real"
    client = None if args.template_only else client_from_env()
    area = area_for_device(args.device, load_areas()) or Area(
        "unassigned", args.device, (args.device,)
    )
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    conn = store.connect(db_path)
    try:
        for lang in list(LANGUAGES) if args.lang == "all" else [args.lang]:
            pdf, content = build_report(
                conn,
                args.device,
                area,
                lang=lang,
                period=args.period,
                llm_client=client,
                source=source,
            )
            latest = conn.execute(
                "SELECT MAX(ts) FROM readings_clean WHERE device_id = ?", (args.device,)
            ).fetchone()[0]
            path = out / report_filename(args.device, args.period, latest, lang)
            path.write_bytes(pdf)
            print(f"wrote {path} ({len(pdf) // 1024} KB)")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
