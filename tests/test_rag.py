"""Retrieval-augmented guidance (F19, G4, blueprint §8.5). Written before the code.

No model download and no network: a small fake embedder stands in for the sentence-transformer, and
a scripted LLM stands in for Claude. ChromaDB is the real one, in a temporary folder. The PDFs used
here are made on the spot with ReportLab, because the fetched documents are git-ignored.
"""

import csv
import json
import re
import zlib
from pathlib import Path

import numpy as np
import pytest
from reportlab.pdfgen import canvas

from backend import store
from backend.genai.assistant import NOT_COVERED, answer_question
from backend.genai.client import LLMConfig, load_llm_config
from backend.genai.prompts import LANGUAGES
from backend.genai.rag.chunks import Chunk, chunk_document, count_words
from backend.genai.rag.documents import (
    NOTES_PATH,
    clean_page,
    heading_of,
    load_documents,
    read_notes,
)
from backend.genai.rag.index import (
    GuidanceSearch,
    IndexMismatch,
    build_index,
    default_search,
)
from backend.genai.tools import ToolContext
from backend.qc.thresholds import load_thresholds
from backend.results import Area
from scripts.evaluate_rag import (
    QUESTIONS,
    load_questions,
    score,
    write_groundedness_sheet,
)
from scripts.fetch_public_sources import load_manifest
from tests.alert_helpers import AREA, DEVICE, run
from tests.test_assistant import ScriptedToolClient

SETTINGS = load_llm_config().rag.model_copy(update={"min_similarity": 0.3, "top_k": 2})


class FakeEmbedder:
    """Deterministic bag-of-words vectors: shared words mean a higher cosine similarity."""

    model_id = "fake-embedder"

    def __init__(self):
        self.loaded_queries = []

    def count_tokens(self, text: str) -> int:
        return count_words(text)

    def _vector(self, text: str) -> list[float]:
        v = np.zeros(256)
        for word in re.findall(r"\w+", text.lower()):
            v[zlib.crc32(word.encode()) % 256] += 1
        n = np.linalg.norm(v)
        return (v / n if n else v).tolist()

    def embed_passages(self, texts):
        return [self._vector(t) for t in texts]

    def embed_query(self, text):
        self.loaded_queries.append(text)
        return self._vector(text)


def chunk(text, cid="c1", title="IS 10500:2012", clause="Table 1", page=6):
    return Chunk(
        chunk_id=cid,
        source_id="guidelines/is10500/x.pdf",
        title=title,
        short_name=title,
        clause=clause,
        page_from=page,
        page_to=page,
        text=text,
    )


TDS = "Total dissolved solids acceptable limit is 500 mg per litre and permissible limit is 2000"
TURB = "Turbidity describes cloudiness of water caused by suspended particles such as clay"


@pytest.fixture
def search(tmp_path):
    build_index(
        [chunk(TDS, "a"), chunk(TURB, "b", clause="2. General description", page=3)],
        FakeEmbedder(),
        tmp_path / "chroma",
        SETTINGS,
    )
    return GuidanceSearch(tmp_path / "chroma", FakeEmbedder(), SETTINGS)


# --- cleaning the extracted text ----------------------------------------------------------------


def test_words_broken_across_lines_are_joined():
    assert "alternate sources" in clean_page("in absence of alter-\nnate sources")


def test_real_hyphens_are_kept():
    assert "drinking-water quality" in clean_page("safe drinking-\nwater quality")


def test_known_extraction_glitches_are_fixed():
    text = clean_page("DRINKING W ATER — SPECIFICATION\nPer missible limit")
    assert "DRINKING WATER" in text and "Permissible limit" in text


def test_document_headings_are_not_mistaken_for_running_headers():
    text = clean_page("1. GENERAL DESCRIPTION\nThe pH of a solution is a measure.")
    assert text.startswith("1. GENERAL DESCRIPTION")


def test_contents_page_lines_are_removed():
    assert clean_page("1. GENERAL DESCRIPTION............ 1\nKept line.") == "Kept line."


def test_running_headers_and_page_numbers_are_removed():
    page = (
        "246 247\n10. ACCEPTABILITY ASPECTS: TASTE, ODOUR AND APPEARANCE\n"
        "GUIDELINES FOR DRINKING-WATER QUALITY: FOURTH EDITION\n"
        "INCORPORATING THE FIRST, SECOND AND THIRD ADDENDA\nTurbidity is cloudiness.\n7\n"
        "IS 10500 : 2012\n"
    )
    assert clean_page(page) == "Turbidity is cloudiness."


# --- clause and heading metadata (§8.5 "keep source and clause metadata") --------------------


@pytest.mark.parametrize(
    "line, expected",
    [
        ("4.1 Bacteriological Requirements", "4.1 Bacteriological Requirements"),
        ("3.1 Drinking Water — Drinking water is water", "3.1 Drinking Water"),
        ("1 SCOPE", "1 SCOPE"),
        (
            "Table 1 Organoleptic and Physical Parameters",
            "Table 1 Organoleptic and Physical Parameters",
        ),
        ("ANNEX B", "ANNEX B"),
        ("B-2.1.2 Membrane Filter Assembly", "B-2.1.2 Membrane Filter Assembly"),
        ("2. General description", "2. General description"),
        ("4 NTU and above, a milky-white, muddy, red-brown", None),
        ("5 NTU", None),
        ("0.1 M citric acid with 10.3 ml of 0.2 M", None),
        ("1.5 M Sodium Acetate", None),
        ("500 2 000 Part 16", None),
        ("the water is cloudy", None),
    ],
)
def test_numbered_headings_are_recognised(line, expected):
    assert heading_of(line, previous="", following="") == expected


def test_unnumbered_headings_need_a_paragraph_around_them():
    para = "The palatability of water with a total dissolved solids level of less than about"
    assert (
        heading_of("Total dissolved solids", previous="see section 12.1).", following=para)
        == "Total dissolved solids"
    )
    assert heading_of("Sodium chloride and", previous="mid-sentence text", following=para) is None


def test_a_name_starting_with_a_small_letter_like_ph_is_a_heading():
    """S-32: "pH" was missed because plain headings had to start with a capital, so the team notes
    cited the pH section as "TDS"."""
    para = "pH measures the acid-base balance of water. In IS 10500:2012 the acceptable limit"
    assert heading_of("pH", previous="", following=para) == "pH"
    assert heading_of("pH value", previous="See above.", following=para) == "pH value"
    assert heading_of("the water is cloudy", previous="See above.", following=para) is None
    assert heading_of("pH", previous="mid-sentence text", following=para) is None


# --- chunks (§8.5: 300 to 500 tokens, about 50 overlap) ----------------------------------------


def long_document(lines=400):
    text = "\n".join(f"line {i} of the clause text about water quality here" for i in range(lines))
    return [(1, "1 SCOPE\n" + text), (2, "4.1 Bacteriological Requirements\n" + text)]


def test_chunks_are_within_the_size_limits():
    chunks = chunk_document("s", "Title", "T", long_document(), count_words, SETTINGS)
    assert len(chunks) > 3
    for c in chunks[:-1]:
        assert SETTINGS.min_tokens <= count_words(c.text) <= SETTINGS.max_tokens
    assert count_words(chunks[-1].text) <= SETTINGS.max_tokens


def test_chunks_overlap_by_about_50_tokens():
    chunks = chunk_document("s", "Title", "T", long_document(), count_words, SETTINGS)
    first = chunks[0].text.split("\n")
    second = chunks[1].text.split("\n")
    shared = [line for line in first[-20:] if line in second[:20]]
    assert shared and 0 < sum(count_words(line) for line in shared) <= SETTINGS.overlap_tokens


def test_chunks_keep_their_clause_and_pages():
    chunks = chunk_document("s", "Title", "T", long_document(), count_words, SETTINGS)
    assert chunks[0].clause == "1 SCOPE" and chunks[0].page_from == 1
    last = chunks[-1]
    assert last.clause == "4.1 Bacteriological Requirements" and last.page_to == 2
    assert any(c.page_from == 1 and c.page_to == 2 for c in chunks)


def test_no_text_is_lost():
    pages = long_document(60)
    chunks = chunk_document("s", "Title", "T", pages, count_words, SETTINGS)
    joined = "\n".join(c.text for c in chunks)
    for _, text in pages:
        assert all(line in joined for line in text.split("\n"))


def test_a_very_long_line_is_split():
    pages = [(1, " ".join(f"w{i}" for i in range(2000)))]
    chunks = chunk_document("s", "Title", "T", pages, count_words, SETTINGS)
    assert all(count_words(c.text) <= SETTINGS.max_tokens for c in chunks)
    assert "w1999" in chunks[-1].text


# --- which documents are indexed ----------------------------------------------------------------


def make_pdf(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path))
    for i, line in enumerate(text.split("\n")):
        c.drawString(50, 780 - 14 * i, line)
    c.save()


def write_manifest(tmp_path, entries):
    base = {
        "title": "Doc",
        "publisher": "Pub",
        "url": "https://example.org/x",
        "sha256": "0" * 64,
        "retrieved": "2026-11-01",
        "licence": "test",
        "official_copy": True,
        "use": "F19",
        "note": "",
    }
    path = tmp_path / "SOURCES.json"
    path.write_text(json.dumps({"sources": [{**base, **e} for e in entries]}), encoding="utf-8")
    return path


def test_page_limits_keep_only_the_real_content(tmp_path):
    from backend.genai.rag.documents import read_pdf

    path = tmp_path / "doc.pdf"
    c = canvas.Canvas(str(path))
    for page in (
        "Cover page text",
        "Toluene entry\nTotal dissolved solids\nThe TDS text.",
        "More TDS text.\nTrichloroacetic acid\nOther chemical.",
    ):
        for i, line in enumerate(page.split("\n")):
            c.drawString(50, 780 - 14 * i, line)
        c.showPage()
    c.save()
    pages = read_pdf(
        path, skip_pages=(1,), start_at="Total dissolved solids", stop_at="Trichloroacetic acid"
    )
    joined = " ".join(text for _, text in pages)
    assert [n for n, _ in pages] == [2, 3]
    assert "The TDS text." in joined and "More TDS text." in joined
    for gone in ("Cover", "Toluene", "Other chemical"):
        assert gone not in joined


def test_only_cleared_f19_documents_are_loaded(tmp_path):
    for name in ("guidelines/a.pdf", "guidelines/b.pdf", "datasets/d.csv"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
    make_pdf(tmp_path / "guidelines/a.pdf", "Cleared document text about water")
    make_pdf(tmp_path / "guidelines/b.pdf", "Blocked document text")
    (tmp_path / "datasets/d.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    manifest = write_manifest(
        tmp_path,
        [
            {"path": "guidelines/a.pdf", "short_name": "A"},
            {"path": "guidelines/b.pdf", "short_name": "B", "blocked_until": "HT-31"},
            {"path": "datasets/d.csv", "use": "prototyping only"},
        ],
    )
    notes = tmp_path / "notes.md"
    notes.write_text("---\ndraft: true\nversion: x\n---\n## pH\nA note.\n", encoding="utf-8")
    docs, skipped = load_documents(manifest, tmp_path, notes)
    assert [d.short_name for d in docs] == ["A"]
    assert "Cleared document" in docs[0].pages[0][1]
    assert any("HT-31" in s for s in skipped) and any("draft" in s for s in skipped)


def test_a_reviewed_notes_file_is_loaded_and_a_missing_pdf_is_reported(tmp_path):
    manifest = write_manifest(tmp_path, [{"path": "guidelines/missing.pdf", "short_name": "M"}])
    notes = tmp_path / "notes.md"
    notes.write_text("---\ndraft: false\nversion: x\n---\n## pH\nA note.\n", encoding="utf-8")
    docs, skipped = load_documents(manifest, tmp_path, notes)
    assert [d.short_name for d in docs] == ["Team notes"]
    assert any("missing" in s for s in skipped)


def test_the_cpcb_document_is_the_official_one():
    from scripts.fetch_public_sources import MANIFEST

    cpcb = next(s for s in load_manifest(MANIFEST) if "cpcb/" in s.path)
    assert cpcb.official_copy and "cpcb.gov.in" in cpcb.url and not cpcb.blocked_until
    assert all(s.short_name for s in load_manifest(MANIFEST) if s.use == "F19")


def test_the_notes_are_approved_and_sourced():
    notes = read_notes(NOTES_PATH)
    assert notes.draft is False  # approved by the team's instruction, D-129
    assert {"pH", "TDS", "Turbidity", "Temperature"} <= set(notes.sections)
    for name, body in notes.sections.items():
        assert "Source:" in body, name
        # §8.5's own example of subtly wrong advice: never from memory.
        assert not re.search(r"\bboil(ing|ed)?\b", body.lower()), name


# --- the index and retrieval (§8.5) ------------------------------------------------------------


def test_the_right_passage_comes_first_with_its_citation(search):
    result = search.search("what is the permissible limit of total dissolved solids")
    assert result.found and result.passages[0].text == TDS
    p = result.passages[0]
    assert (p.short_name, p.clause, p.page_from) == ("IS 10500:2012", "Table 1", 6)
    assert 0 < p.similarity <= 1
    assert len(result.passages) <= SETTINGS.top_k


def test_low_confidence_is_not_found(search):
    result = search.search("zebra mango cricket stadium")
    assert not result.found and result.passages == ()


def test_passages_below_the_threshold_are_left_out(search):
    result = search.search("total dissolved solids limit")
    assert [p.chunk_id for p in result.passages] == ["a"]


def test_exact_words_lift_a_table_row_above_a_loosely_related_passage():
    """§8.5 "optionally re-ranked": the row with the very word wins among close passages."""
    from backend.genai.rag.index import Passage, rerank

    def passage(cid, text, similarity):
        return Passage(cid, text, "s", "t", "n", "c", 1, 1, similarity)

    general = passage("general", "Corrosion of metals in water pipes and treatment", 0.85)
    row = passage("row", "xvi) Nitrate (as NO3), mg/l, Max 45 No relaxation", 0.84)
    ranked = rerank("What is the maximum nitrate level in drinking water?", [general, row], 0.1)
    assert [p.chunk_id for p in ranked] == ["row", "general"]
    assert rerank("कुछ और", [general, row], 0.1)[0].chunk_id == "general"  # no shared words


def test_citations_read_well_with_or_without_a_clause():
    from types import SimpleNamespace

    from backend.genai.rag.documents import citation

    with_clause = SimpleNamespace(
        short_name="IS 10500:2012", clause="Table 1", page_from=6, page_to=6
    )
    without = SimpleNamespace(short_name="IS 10500:2012", clause="", page_from=5, page_to=5)
    assert citation(with_clause) == "IS 10500:2012, Table 1, page 6"
    assert citation(without) == "IS 10500:2012, page 5"


def test_a_passage_over_two_pages_cites_both():
    """S-32: 38 of the 84 indexed passages run onto the next page; citing only the first page
    pointed the reader to half of the text."""
    from types import SimpleNamespace

    from backend.genai.rag.documents import citation

    passage = SimpleNamespace(short_name="WHO TDS fact sheet", clause="", page_from=2, page_to=3)
    assert citation(passage) == "WHO TDS fact sheet, pages 2-3"


def test_the_tool_asks_for_an_english_query():
    """The documents are in English, and direct Hindi or Punjabi retrieval is weak (measured)."""
    from backend.genai.tools import tool_specs

    spec = next(s for s in tool_specs(("x",)) if s.name == "search_guidelines")
    assert "English" in spec.description


def test_query_words_ignore_common_words():
    from backend.genai.rag.index import query_words

    assert query_words("What is the pH of the water?") == {"ph"}
    assert query_words("What is the maximum nitrate level?") == {"maximum", "nitrate", "level"}


def test_notes_sections_are_cited_by_their_own_names():
    """S-32: the passage that starts with the pH notes must not be cited as "TDS" alone."""
    para = "measures part of the water quality and is explained here in a few words. " * 3
    pages = [(1, f"pH\npH {para}"), (2, f"TDS\nTDS {para}")]
    (only,) = chunk_document("s", "Title", "T", pages, count_words, SETTINGS)
    assert only.clause == "pH; TDS" and only.page_from == 1


def test_a_chunk_lists_every_heading_it_contains():
    pages = [(1, "1 SCOPE\nSome scope text.\nTable 1 Physical Parameters\npH value 6.5-8.5")]
    (only,) = chunk_document("s", "Title", "T", pages, count_words, SETTINGS)
    assert only.clause == "1 SCOPE; Table 1 Physical Parameters"


def test_an_index_from_another_embedding_model_is_refused(tmp_path):
    build_index([chunk(TDS)], FakeEmbedder(), tmp_path / "c", SETTINGS)

    class Other(FakeEmbedder):
        model_id = "other-model"

    with pytest.raises(IndexMismatch):
        GuidanceSearch(tmp_path / "c", Other(), SETTINGS).search("x")


def test_rebuilding_replaces_the_index(tmp_path, search):
    path = tmp_path / "again"
    build_index([chunk(TDS, "a"), chunk(TURB, "b")], FakeEmbedder(), path, SETTINGS)
    build_index([chunk(TDS, "a")], FakeEmbedder(), path, SETTINGS)
    result = GuidanceSearch(path, FakeEmbedder(), SETTINGS).search("turbidity cloudiness")
    assert not result.found


def test_no_index_means_no_search(tmp_path):
    assert default_search(tmp_path / "nothing-here") is None


# --- the assistant answers only from retrieved text, with a citation (§8.5) --------------------


def make_ctx(search):
    conn = store.connect(":memory:")
    run(conn, 5)
    return ToolContext(
        conn=conn,
        device_id=DEVICE,
        devices=(DEVICE,),
        area=Area(AREA, "Test tank", (DEVICE,)),
        source="synthetic",
        thresholds=load_thresholds(),
        guidance=search,
    )


QUERY = {"query": "permissible limit of total dissolved solids"}
SEARCH = ("tools", [("search_guidelines", QUERY)])
GOOD = "IS 10500:2012, Table 1 gives a permissible limit of 2000 mg per litre for TDS."


def ask(ctx, script, language="en", question="What is the TDS limit?"):
    client = ScriptedToolClient(script)
    out = answer_question(question, language=language, client=client, ctx=ctx, now_ts=1)
    return out, client


def test_a_cited_answer_from_the_passages_is_accepted(search):
    out, client = ask(make_ctx(search), [SEARCH, ("text", GOOD)])
    assert out.source == "llm" and GOOD in out.text
    assert out.tools_used == ("search_guidelines",)
    results = client.calls[1]["turns"][0].results[0].content
    passage = json.loads(results)["passages"][0]
    assert passage["source"] == "IS 10500:2012" and passage["clause"] == "Table 1"


def test_an_answer_without_a_citation_is_refused(search):
    uncited = "The permissible limit of TDS is 2000 mg per litre."
    out, _ = ask(make_ctx(search), [SEARCH, ("text", uncited), SEARCH, ("text", uncited)])
    assert out.source == "fallback" and any("cite" in e.lower() for e in out.errors)


def test_numbers_that_are_not_in_the_passages_are_refused(search):
    invented = "IS 10500:2012, Table 1 gives a permissible limit of 3500 mg per litre."
    out, _ = ask(make_ctx(search), [SEARCH, ("text", invented), SEARCH, ("text", invented)])
    assert out.source == "fallback" and any("3500" in e for e in out.errors)


@pytest.mark.parametrize("language", sorted(LANGUAGES))
def test_low_confidence_gets_the_fixed_refusal_without_guessing(search, language):
    """§8.5: "answer 'not covered in the guidelines I have' instead of guessing"."""
    script = [("tools", [("search_guidelines", {"query": "zebra mango stadium"})])]
    out, client = ask(make_ctx(search), script, language=language, question="Zebra mango?")
    assert NOT_COVERED[language] in out.text and out.source == "refusal"
    assert len(client.calls) == 1  # the model gets no chance to answer from memory


def test_the_tool_says_when_no_index_exists():
    conn = store.connect(":memory:")
    run(conn, 5)
    ctx = make_ctx(None)
    out, client = ask(ctx, [SEARCH, ("text", "I do not have that information.")])
    data = json.loads(client.calls[1]["turns"][0].results[0].content)
    assert data["available"] is False and "not" in data["reason"]
    assert out.source == "llm"


def test_settings_follow_the_blueprint():
    assert isinstance(load_llm_config(), LLMConfig)
    s = load_llm_config().rag
    assert 300 <= s.min_tokens <= s.max_tokens <= 500 and s.overlap_tokens == 50
    assert 3 <= s.top_k <= 5
    assert "multilingual" in s.embedding_model
    assert s.rerank_candidates > s.top_k and s.rerank_weight > 0


# --- evaluation (§8.5: 30 to 50 questions; hit rate; groundedness sheet) ----------------------


def test_the_question_set_has_30_to_50_questions():
    questions = load_questions(QUESTIONS)
    assert 30 <= len(questions) <= 50
    assert {q.language for q in questions} == {"en", "hi", "pa"}
    assert sum(q.expected is None for q in questions) >= 5  # must be refused
    for q in questions:
        if q.expected:
            assert q.expected.source and q.expected.pages


def test_hit_rate_counts_the_expected_source_and_page(search):
    from scripts.evaluate_rag import Expected, Question

    questions = [
        Question(
            "q1",
            "en",
            "permissible limit of total dissolved solids",
            Expected("IS 10500:2012", (6,)),
        ),
        Question("q2", "en", "total dissolved solids limit", Expected("WHO", (9,))),
        Question("q3", "en", "zebra mango stadium", None),
        Question("q4", "en", "total dissolved solids acceptable limit", None),
    ]
    r = score(questions, search)
    assert r.answerable == 2 and r.hits == 1 and r.hit_rate == 0.5
    assert r.unanswerable == 2 and r.correct_refusals == 1
    assert r.missed == ("q2",) and r.wrongly_answered == ("q4",)


def test_the_groundedness_sheet_is_ready_for_a_person(search, tmp_path):
    from scripts.evaluate_rag import Question

    path = tmp_path / "sheet.csv"
    questions = [Question("q1", "en", "permissible limit of total dissolved solids", None)]
    write_groundedness_sheet(questions, search, path, answers={"q1": "An answer."})
    with open(path, encoding="utf-8-sig", newline="") as f:
        (row,) = list(csv.DictReader(f))
    assert row["id"] == "q1" and row["answer"] == "An answer."
    assert "IS 10500:2012" in row["retrieved_passages"]
    assert row["grounded (yes/partly/no)"] == "" and row["checked_by"] == ""
