"""Splitting documents into chunks (F19, blueprint §8.5: "split into 300 to 500-token chunks with
about 50 tokens overlap, keep source and clause metadata").

Works line by line, so a table row or clause line is not cut in half. A new chunk starts at a
heading once the current one is big enough, so chunks tend to follow the document's structure.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from backend.genai.client import RagSettings
from backend.genai.rag.documents import heading_of

CountTokens = Callable[[str], int]


def count_words(text: str) -> int:
    """A rough token count, for tests. The real one comes from the embedding model's tokenizer."""
    return len(text.split())


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    source_id: str
    title: str
    short_name: str
    clause: str  # the heading in force at the chunk's start, then those inside; "" if none yet
    page_from: int
    page_to: int
    text: str


@dataclass(frozen=True)
class _Line:
    text: str
    page: int
    clause: str
    is_heading: bool
    tokens: int


def _split_long(text: str, count: CountTokens, limit: int) -> list[str]:
    """Cut a line that alone exceeds the limit at word boundaries."""
    parts, current = [], []
    for word in text.split():
        if current and count(" ".join([*current, word])) > limit:
            parts.append(" ".join(current))
            current = []
        current.append(word)
    return [*parts, " ".join(current)] if current else parts


def _lines(pages: Sequence[tuple[int, str]], count: CountTokens, limit: int) -> list[_Line]:
    out: list[_Line] = []
    clause = ""
    for number, text in pages:
        raw = [line for line in text.split("\n") if line.strip()]
        for i, line in enumerate(raw):
            previous = raw[i - 1] if i else ""
            following = raw[i + 1] if i + 1 < len(raw) else ""
            heading = heading_of(line, previous=previous, following=following)
            if heading:
                clause = heading
            for j, part in enumerate(_split_long(line, count, limit)):
                out.append(_Line(part, number, clause, bool(heading) and j == 0, count(part)))
    return out


def chunk_document(
    source_id: str,
    title: str,
    short_name: str,
    pages: Sequence[tuple[int, str]],
    count: CountTokens,
    s: RagSettings,
) -> list[Chunk]:
    lines = _lines(pages, count, s.max_tokens - s.overlap_tokens)
    chunks: list[Chunk] = []
    current: list[_Line] = []
    fresh_from = 0  # lines before this index are overlap copied from the previous chunk

    def size() -> int:
        # Lines are joined by newlines; counting the joined text keeps this honest for tokenizers.
        return count("\n".join(line.text for line in current))

    def flush() -> None:
        nonlocal current, fresh_from
        if not current[fresh_from:]:
            return
        first = current[fresh_from]
        inside = [line.clause for line in current[fresh_from + 1 :] if line.is_heading]
        clause = "; ".join(dict.fromkeys(c for c in [first.clause, *inside] if c))
        text = "\n".join(line.text for line in current)
        digest = hashlib.sha1(f"{source_id}|{len(chunks)}|{text}".encode()).hexdigest()[:16]
        chunks.append(
            Chunk(
                digest,
                source_id,
                title,
                short_name,
                clause,
                current[0].page,
                current[-1].page,
                text,
            )
        )
        tail: list[_Line] = []
        total = 0
        for line in reversed(current):
            if total + line.tokens > s.overlap_tokens:
                break
            tail.insert(0, line)
            total += line.tokens
        current, fresh_from = tail, len(tail)

    for line in lines:
        if line.is_heading and size() >= s.min_tokens:
            flush()
        current.append(line)
        if size() > s.max_tokens:
            current.pop()
            flush()
            current.append(line)
    flush()
    return chunks
