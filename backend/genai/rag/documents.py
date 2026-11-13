"""The documents the guidance search may cite (F19, blueprint §8.5).

Reads the cleared F19 entries of data/public/SOURCES.json and the team's notes. A document is left
out, and the reason reported, when:
* the manifest has `blocked_until` (the unofficial CPCB copy, until HT-31 compares it);
* the notes are still `draft: true` (not cited until the team reviews them);
* its file is missing (run `python -m scripts.fetch_public_sources`).

Text comes from pypdf (P-26). It reads two-column pages in the right order; the small clean-up
here repairs line breaks and removes running headers, and never changes a word's meaning.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

import yaml
from pypdf import PdfReader

from scripts.fetch_public_sources import MANIFEST, PUBLIC_DIR, load_manifest

REPO_ROOT = Path(__file__).resolve().parents[3]
NOTES_PATH = REPO_ROOT / "docs" / "guidance" / "parameter_notes.md"
NOTES_SOURCE = "docs/guidance/parameter_notes.md"

# pypdf puts a space inside these words of IS 10500 and the WHO scans (P-26, checked by eye). Only
# exact, known cases: a general rule could join words that belong apart.
SPACING_FIXES = {
    "W ATER": "WATER",
    "Per missible": "Permissible",
    "per missible": "permissible",
    "deterg ents": "detergents",
    "T otal": "Total",
}
# A hyphen at a line end is kept when the next line starts with one of these (a real compound).
COMPOUND_WORDS = ("water", "based", "term", "health", "point", "day", "scale", "white", "brown")
_RUNNING_HEADER = re.compile(
    r"^(?:\d{1,4}(?:\s+\d{1,4})?"  # page numbers, alone or as a pair
    r"|IS 10500 ?: ?2012"
    r"|GUIDELINES FOR DRINKING-WATER QUALITY: FOURTH EDITION"
    r"|INCORPORATING THE .*ADDENDA"
    r"|10\. ACCEPTABILITY ASPECTS: TASTE, ODOUR AND APPEARANCE"
    r"|12\. CHEMICAL FACT SHEETS"
    r"|WATER QUALITY AND HEALTH - REVIEW OF TURBIDITY: INFORMATION.*"
    r"|pH IN DRINKING-WATER"
    r"|.*\.{5,}\s*\d*)$"  # a contents-page line with dot leaders
)
# Starts at 1 and needs a real word, so "0.1 M citric acid" and "1.5 M Sodium" are not clauses.
_NUMBERED = re.compile(
    r"^([1-9]\d*(?:\.\d+)+)\s+([A-Z][a-z]{2,}[^—.]{0,70})"
)  # 4.1 Bacteriological
_TOP_LEVEL = re.compile(r"^\d{1,2}\s+[A-Z]{4,}[A-Z ,-]*$")  # 1 SCOPE, but not "5 NTU"
_DOTTED = re.compile(r"^\d{1,2}\. [A-Z][A-Za-z ,-]{2,70}$")  # 2. General description
_TABLE = re.compile(r"^Table \d+\b.{0,80}$")
_ANNEX = re.compile(r"^(?:ANNEX [A-Z]\b.*|[A-Z]-\d+(?:\.\d+)*\s+[A-Z].{0,70})$")
# Total dissolved solids; also a name that starts with a small letter, like pH (S-32)
_PLAIN = re.compile(r"^(?:[A-Z][A-Za-z ,'’-]{2,50}|[a-z][A-Z][A-Za-z ,'’-]{0,49})$")


def clean_page(text: str) -> str:
    """Repair line-end hyphens and known spacing glitches; drop running headers and page numbers."""
    for wrong, right in SPACING_FIXES.items():
        text = text.replace(wrong, right)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    kept = [line for line in lines if line and not _RUNNING_HEADER.fullmatch(line)]
    out: list[str] = []
    for line in kept:
        if out and re.search(r"[a-z]-$", out[-1]) and re.match(r"[a-z]", line):
            first = re.match(r"[a-z]+", line).group(0)
            joiner = "-" if first in COMPOUND_WORDS else ""
            out[-1] = out[-1][:-1] + joiner + line
        else:
            out.append(line)
    return "\n".join(out)


def heading_of(line: str, *, previous: str, following: str) -> str | None:
    """The clause or heading a line starts, or None. Numbered forms are recognised alone; a plain
    heading needs a finished sentence before it and a paragraph after it."""
    m = _NUMBERED.match(line)
    if m:
        return f"{m.group(1)} {m.group(2).strip()}"
    if _TOP_LEVEL.match(line) or _DOTTED.match(line) or _TABLE.match(line) or _ANNEX.match(line):
        return line
    if (
        _PLAIN.match(line)
        and (not previous or previous.rstrip().endswith((".", ":", ")")))
        and len(following) > 40
    ):
        return line
    return None


def citation(p) -> str:
    """How a passage is cited: source, clause (when there is one), page or pages. A passage that
    runs onto the next page shows both, so the page always matches the text shown (S-32)."""
    pages = (
        f"page {p.page_from}" if p.page_to == p.page_from else f"pages {p.page_from}-{p.page_to}"
    )
    return ", ".join(x for x in (p.short_name, p.clause, pages) if x)


@dataclass(frozen=True)
class Document:
    source_id: str  # path in data/public, or the notes file
    title: str
    short_name: str  # how an answer cites it, e.g. "IS 10500:2012"
    pages: tuple[tuple[int, str], ...]  # (PDF page number, cleaned text)


@dataclass(frozen=True)
class Notes:
    draft: bool
    version: str
    sections: dict[str, str]


def read_notes(path: Path) -> Notes:
    """A Markdown file with a small YAML header, one `## Parameter` section per parameter."""
    text = Path(path).read_text(encoding="utf-8")
    _, header, body = text.split("---\n", 2)
    meta = yaml.safe_load(header)
    parts = re.split(r"^## (.+)$", body, flags=re.M)
    sections = {
        name.strip(): content.strip()
        for name, content in zip(parts[1::2], parts[2::2], strict=True)
    }
    return Notes(bool(meta["draft"]), str(meta["version"]), sections)


def read_pdf(
    path: Path, *, skip_pages: tuple[int, ...] = (), start_at: str = "", stop_at: str = ""
) -> tuple[tuple[int, str], ...]:
    """(page number, cleaned text) of the content pages. `start_at` and `stop_at` are exact lines:
    keep what starts at the first and ends before the second, e.g. only one entry of a fact sheet.
    """
    logging.getLogger("pypdf").setLevel(logging.ERROR)  # scans have harmless structure warnings
    pages = []
    started = not start_at
    for number, page in enumerate(PdfReader(str(path)).pages, start=1):
        if number in skip_pages:
            continue
        lines = clean_page(page.extract_text() or "").split("\n")
        if not started:
            if start_at not in lines:
                continue
            lines = lines[lines.index(start_at) :]
            started = True
        stop = stop_at in lines if stop_at else False
        if stop:
            lines = lines[: lines.index(stop_at)]
        text = "\n".join(lines).strip()
        if text:
            pages.append((number, text))
        if stop:
            break
    return tuple(pages)


def load_documents(
    manifest: Path = MANIFEST, public_dir: Path = PUBLIC_DIR, notes_path: Path = NOTES_PATH
) -> tuple[list[Document], list[str]]:
    """The documents to index, and why any were left out."""
    documents, skipped = [], []
    for source in load_manifest(Path(manifest)):
        if source.use != "F19":
            continue
        if source.blocked_until:
            skipped.append(f"{source.path}: blocked until {source.blocked_until}")
            continue
        path = Path(public_dir) / source.path
        if not path.exists():
            skipped.append(f"{source.path}: file missing (run scripts.fetch_public_sources)")
            continue
        pages = read_pdf(
            path,
            skip_pages=source.skip_pages,
            start_at=source.start_at,
            stop_at=source.stop_at,
        )
        documents.append(Document(source.path, source.title, source.short_name, pages))
    if Path(notes_path).exists():
        notes = read_notes(Path(notes_path))
        if notes.draft:
            skipped.append(f"{NOTES_SOURCE}: draft until the team reviews it")
        else:
            pages = tuple(
                (i, f"{name}\n{body}") for i, (name, body) in enumerate(notes.sections.items(), 1)
            )
            documents.append(
                Document(NOTES_SOURCE, f"Team notes {notes.version}", "Team notes", pages)
            )
    return documents, skipped
