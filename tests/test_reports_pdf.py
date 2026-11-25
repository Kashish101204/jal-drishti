"""PDF reports in English, Hindi and Punjabi (F22, blueprint §10.2; P-24). Written before the code.

The report is built in two steps: the content (pure, tested here for structure and numbers) and
the PDF drawing (ReportLab with Noto fonts and HarfBuzz shaping). F22 "Done when": all three
languages render correctly (native-speaker reviewed, HT-23) and every number matches the structured
result (tested here).
"""

import re

import pytest

from backend import store
from backend.genai.g1_report import generate_g1_report
from backend.genai.prompts import ist_text, payload_json, prompt_payload
from backend.genai.validator import STANDARD_NUMBERS, extract_numbers
from backend.reports.pdf import (
    FONT_DIR,
    PERIODS,
    all_text,
    build_report,
    main,
    markup,
    paragraph_styles,
    render_pdf,
    report_content,
)
from backend.reports.texts import TEXT
from backend.results import Area
from backend.structured_result import Event
from tests.alert_helpers import AREA, DEVICE, run
from tests.genai_helpers import SCENARIOS, make_result

DEVANAGARI = re.compile("[ऀ-ॿ]")
GURMUKHI = re.compile("[਀-੿]")


def test_period_and_wqi_class_are_in_the_report_language():
    """S-36: Hindi and Punjabi PDFs said "to" in the period and kept the WQI class in English."""
    from backend.alerts.messages import WQI_CLASS_TEXT

    result = make_result()
    english = result.wqi.wqi_class.value
    for lang, word in (("hi", " से "), ("pa", " ਤੋਂ ")):
        content = content_for(result, lang=lang)
        period = next(m for m in content.meta if m.startswith(TEXT[lang]["period"]))
        assert " to " not in period and word in period
        text = all_text(content)
        assert f"({WQI_CLASS_TEXT[lang][english]})" in text and f"({english})" not in text


def content_for(result, lang="en", period="daily"):
    conn = store.connect(":memory:")
    summary = generate_g1_report(result, lang, client=None, conn=conn, area_name="Test tank")
    conn.close()
    return report_content(result, lang=lang, period=period, area_name="Test tank", summary=summary)


# --- structure (§10.2) -----------------------------------------------------------------------


def test_sections_follow_the_blueprint_order():
    content = content_for(make_result())
    assert [s.heading for s in content.sections] == [
        "1. Measured inputs",
        "2. Derived chemistry",
        "3. IS 10500 compliance and verdict",
        "4. Water Quality Index (reduced-parameter)",
        "5. Events and forecasts",
        "6. Requires laboratory testing or additional sensors",
        "7. Plain-language summary",
    ]


@pytest.mark.parametrize("scenario", list(SCENARIOS))
def test_every_number_comes_from_the_structured_result(scenario):
    result = make_result(**SCENARIOS[scenario])
    content = content_for(result)
    allowed = (
        extract_numbers(payload_json(prompt_payload(result, "Test tank")))
        | extract_numbers(" ".join(f"{d.basis} {d.limitation}" for d in result.derived))
        | extract_numbers(ist_text(result.generated_at))
        | STANDARD_NUMBERS
        | {1, 2, 3, 4, 5, 6, 7}  # section numbers
    )
    assert extract_numbers(all_text(content)) <= allowed


def test_compliance_section_puts_the_verdict_first_and_lists_every_parameter():
    content = content_for(make_result(**SCENARIOS["EXCEEDED"]))
    section = content.sections[2]
    assert section.paragraphs[0].startswith("IS 10500 verdict: EXCEEDED")
    rows = {row[0]: row for row in section.table[1:]}
    assert rows["pH"][1] == "6.4" and rows["pH"][2] == "EXCEEDED"
    assert rows["TDS"][1] == "920 mg/L" and rows["turbidity"][1] == "6.5 NTU"


def test_wqi_section_carries_its_note_or_the_reason():
    computable = content_for(make_result(ph=6.40, tds_ppm=920.0)).sections[3]
    assert any("does not replace" in p for p in computable.paragraphs)
    not_computable = content_for(make_result(quality_flag=128)).sections[3]
    assert any("not computable" in p for p in not_computable.paragraphs)


def test_events_and_forecasts_section():
    plain = content_for(make_result()).sections[4]
    assert any("No events" in p for p in plain.paragraphs)
    assert any("Forecasts" in p and "not available" in p for p in plain.paragraphs)
    result = make_result()
    event = Event(
        type="change-point",
        ts_start=result.window.start_ts,
        ts_end=result.reading.ts,
        parameters=("tds_ppm",),
        magnitude=12.0,
        severity="high",
        cause_category="Dissolved-salt input (saline or industrial discharge, "
        "groundwater mixing)",
        cause_confidence="medium",
        explanation="x",
    )
    section = content_for(result.model_copy(update={"events": (event,)})).sections[4]
    assert any("Dissolved-salt input" in cell for row in section.table for cell in row)


def test_laboratory_section_lists_the_not_assessed_parameters():
    section = content_for(make_result()).sections[5]
    assert "E. coli" in " ".join(section.paragraphs)


def test_summary_is_the_g1_report_with_its_disclaimer():
    section = content_for(make_result()).sections[6]
    text = " ".join(section.paragraphs)
    assert "IS 10500 verdict: ACCEPTABLE" in text
    assert "not a substitute for laboratory testing" in text
    assert any("fixed template" in p for p in section.paragraphs)  # says where the text came from


def test_synthetic_data_is_bannered():
    assert "SYNTHETIC" in content_for(make_result()).banner  # make_result is labelled synthetic


@pytest.mark.parametrize("lang, script", [("hi", DEVANAGARI), ("pa", GURMUKHI)])
def test_hindi_and_punjabi_reports(lang, script):
    content = content_for(make_result(), lang=lang)
    assert all(script.search(s.heading) for s in content.sections)
    assert "ACCEPTABLE" in all_text(content)


# --- fonts and shaping (P-24) --------------------------------------------------------------------


def test_markup_switches_fonts_by_script_and_escapes():
    assert markup("pH 7.52 है") == (
        '<font name="NotoSans">pH 7.52 </font><font name="NotoSansDevanagari">है</font>'
    )
    assert markup("ਪਾਣੀ TDS") == (
        '<font name="NotoSansGurmukhi">ਪਾਣੀ </font><font name="NotoSans">TDS</font>'
    )
    assert markup("a < b & c") == '<font name="NotoSans">a &lt; b &amp; c</font>'


def test_markup_keeps_each_word_in_one_font():
    # ReportLab shapes a whole word with one font, so a bracket joins the word it opens ...
    assert markup("तापमान (°C)") == (
        '<font name="NotoSansDevanagari">तापमान </font><font name="NotoSans">(°C)</font>'
    )
    # ... and a script change inside a word gets a space (seen broken in the first rendering).
    assert markup("PH_SPIKE।") == (
        '<font name="NotoSans">PH_SPIKE</font><font name="NotoSansDevanagari"> ।</font>'
    )


def test_the_danda_belongs_to_hindi_and_punjabi_alike():
    # "।" is in the Devanagari block but Punjabi uses it too (seen split in the first rendering).
    assert markup("ਸੀਮਾ।") == '<font name="NotoSansGurmukhi">ਸੀਮਾ।</font>'
    # a word of only digits/brackets before the danda joins the Indic script (no extra space)
    assert markup("ਸੀਮਾ 8.5)।") == '<font name="NotoSansGurmukhi">ਸੀਮਾ 8.5)।</font>'
    assert markup("ਹੈ PH_SPIKE।") == (
        '<font name="NotoSansGurmukhi">ਹੈ </font><font name="NotoSans">PH_SPIKE</font>'
        '<font name="NotoSansGurmukhi"> ।</font>'
    )


def test_event_rows_use_readable_names_and_translated_causes():
    result = make_result()
    event = Event(
        type="fault",
        ts_start=result.window.start_ts,
        ts_end=result.reading.ts,
        parameters=("tds_ppm",),
        severity="low",
        cause_category="Sensor fault, not pollution",
        cause_confidence="high",
    )
    rows = content_for(result.model_copy(update={"events": (event,)}), lang="hi").sections[4].table
    assert rows[1][3] == "TDS (mg/L)" and DEVANAGARI.search(rows[1][4])


def test_markup_never_passes_a_character_the_font_lacks():
    # A glyph missing from the font crashes ReportLab's shaping, so it becomes "?".
    assert markup("x\tก") == '<font name="NotoSans">x ?</font>'


def test_bundled_fonts_and_licence_exist():
    for name in ("NotoSans", "NotoSansDevanagari", "NotoSansGurmukhi"):
        assert (FONT_DIR / f"{name}-Regular.ttf").stat().st_size > 10_000
    assert "Open Font License" in (FONT_DIR / "OFL.txt").read_text(encoding="utf-8")


def test_text_is_shaped_so_vowel_signs_are_placed_correctly():
    import uharfbuzz as hb
    from fontTools.ttLib import TTFont

    path = FONT_DIR / "NotoSansDevanagari-Regular.ttf"
    blob = hb.Blob.from_file_path(str(path))
    font = hb.Font(hb.Face(blob))
    buf = hb.Buffer()
    buf.add_str("कि")  # ka + vowel sign i, written after ka but drawn BEFORE it
    buf.guess_segment_properties()
    hb.shape(font, buf)
    glyph_order = TTFont(path).getGlyphOrder()
    first = glyph_order[buf.glyph_infos[0].codepoint]
    cmap = TTFont(path).getBestCmap()
    # The vowel sign comes first after shaping, often as a width-adjusted variant
    # (e.g. "iMatra-deva.04") so it spans the consonant; unshaped text would start with "ka".
    assert first.startswith(cmap[0x093F]) and first != cmap[ord("क")]
    assert all(style.shaping == 1 for style in paragraph_styles().values())


def test_pdf_is_written_with_the_right_fonts():
    for lang, font in (
        ("en", b"NotoSans"),
        ("hi", b"NotoSansDevanagari"),
        ("pa", b"NotoSansGurmukhi"),
    ):
        pdf = render_pdf(content_for(make_result(**SCENARIOS["EXCEEDED"]), lang=lang))
        assert pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF")
        assert font in pdf  # the font is embedded


# --- from the store, and the command line --------------------------------------------------------


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "report.sqlite"
    conn = store.connect(path)
    run(conn, 30)
    conn.close()
    return path


def test_build_report_for_a_period(db):
    conn = store.connect(db)
    pdf, content = build_report(
        conn,
        DEVICE,
        Area(AREA, "Test tank", (DEVICE,)),
        lang="en",
        period="weekly",
        llm_client=None,
        source="synthetic",
    )
    conn.close()
    assert pdf.startswith(b"%PDF-") and "Weekly" in content.title
    assert PERIODS["weekly"] == 7 * 86_400


def test_command_line_writes_one_pdf_per_language(db, tmp_path, capsys):
    out = tmp_path / "pdfs"
    assert (
        main(
            [
                "--db",
                str(db),
                "--device",
                DEVICE,
                "--lang",
                "all",
                "--period",
                "daily",
                "--out",
                str(out),
                "--template-only",
            ]
        )
        == 0
    )
    files = sorted(p.name for p in out.glob("*.pdf"))
    assert len(files) == 3 and all(DEVICE in f and "daily" in f for f in files)
    assert {f.rsplit("_", 1)[1] for f in files} == {"en.pdf", "hi.pdf", "pa.pdf"}
