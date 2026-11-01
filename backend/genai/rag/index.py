"""The guidance index: embedding, ChromaDB and retrieval (F19, blueprint §8.5).

    python -m backend.genai.rag.index                     # (re)build data/chroma from the documents
    python -m backend.genai.rag.index --search "What does high TDS mean?"

§8.5: "embed with a multilingual sentence-transformer, store in ChromaDB"; "top-k (3 to 5) chunks by
cosine similarity"; "if retrieval confidence is low, answer 'not covered in the guidelines I have'".
Embeddings run on this computer: questions and documents are not sent to any service. The model is
downloaded once from Hugging Face. ChromaDB's telemetry is switched off.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import chromadb
from chromadb.config import Settings as ChromaSettings

from backend.genai.client import RagSettings, load_llm_config
from backend.genai.rag.chunks import Chunk, chunk_document
from backend.genai.rag.documents import citation, load_documents

REPO_ROOT = Path(__file__).resolve().parents[3]
INFO_FILE = "index_info.json"
COLLECTION = "guidelines"


class IndexMismatch(RuntimeError):
    """The index was built with another embedding model; rebuild it."""


class Embedder(Protocol):
    model_id: str

    def count_tokens(self, text: str) -> int: ...

    def embed_passages(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class SentenceTransformerEmbedder:
    """The E5 family expects "passage: " and "query: " before the text (its model card)."""

    def __init__(self, s: RagSettings):
        self.model_id = s.embedding_model
        self._revision = s.embedding_model_revision
        self._loaded = None

    @property
    def _model(self):
        if self._loaded is None:
            os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
            from sentence_transformers import SentenceTransformer  # heavy: only when needed

            try:  # no network at all once the model is on this computer
                self._loaded = SentenceTransformer(
                    self.model_id, revision=self._revision, local_files_only=True
                )
            except OSError:  # first use: downloads it (about 470 MB)
                self._loaded = SentenceTransformer(self.model_id, revision=self._revision)
        return self._loaded

    def count_tokens(self, text: str) -> int:
        return len(self._model.tokenizer.encode(text, add_special_tokens=False))

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        vectors = self._model.encode(
            [f"passage: {t}" for t in texts], normalize_embeddings=True, batch_size=16
        )
        return vectors.tolist()

    def embed_query(self, text: str) -> list[float]:
        return self._model.encode(f"query: {text}", normalize_embeddings=True).tolist()


def _client(path: Path) -> chromadb.ClientAPI:
    return chromadb.PersistentClient(
        path=str(path), settings=ChromaSettings(anonymized_telemetry=False, allow_reset=False)
    )


def build_index(chunks: list[Chunk], embedder: Embedder, path: Path, s: RagSettings) -> int:
    """Replace the index at `path` with these chunks; returns how many were stored."""
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    client = _client(path)
    # Replaced through ChromaDB, not by deleting the folder: on Windows its files stay open.
    if COLLECTION in [c.name for c in client.list_collections()]:
        client.delete_collection(COLLECTION)
    collection = client.create_collection(
        COLLECTION, configuration={"hnsw": {"space": "cosine"}}, embedding_function=None
    )
    if chunks:
        # What is embedded includes the source and clause, so "IS 10500 Table 1" can be found.
        vectors = embedder.embed_passages([f"{c.title}. {c.clause}\n{c.text}" for c in chunks])
        collection.add(
            ids=[c.chunk_id for c in chunks],
            embeddings=vectors,
            documents=[c.text for c in chunks],
            metadatas=[
                {
                    "source_id": c.source_id,
                    "title": c.title,
                    "short_name": c.short_name,
                    "clause": c.clause,
                    "page_from": c.page_from,
                    "page_to": c.page_to,
                }
                for c in chunks
            ],
        )
    info = {"embedding_model": embedder.model_id, "chunks": len(chunks)}
    (path / INFO_FILE).write_text(json.dumps(info), encoding="utf-8")
    return len(chunks)


@dataclass(frozen=True)
class Passage:
    chunk_id: str
    text: str
    source_id: str
    title: str
    short_name: str
    clause: str
    page_from: int
    page_to: int
    similarity: float  # cosine, higher is closer


@dataclass(frozen=True)
class SearchResult:
    found: bool
    passages: tuple[Passage, ...]
    best_similarity: float | None


# Words that say nothing about the topic. Only exact English words can match the documents, so a
# Hindi or Punjabi question is re-ranked on the Latin terms it contains, such as "pH" and "TDS".
_COMMON_WORDS = frozenset(
    "a an and are at be by can do does for from how i in is it many much of on or should the this "
    "to what when where which who why will with water drinking".split()
)


def query_words(query: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9.]+", query.casefold()) if w not in _COMMON_WORDS}


def rerank(query: str, passages: list[Passage], weight: float) -> list[Passage]:
    """§8.5 "optionally re-ranked": cosine similarity plus `weight` x the share of the question's
    words in the passage. Embeddings alone blur short table rows such as "pH value 6.5-8.5"."""
    words = query_words(query)
    if not words:
        return passages

    def score(p: Passage) -> float:
        text = set(re.findall(r"[a-z0-9.]+", p.text.casefold()))
        return p.similarity + weight * len(words & text) / len(words)

    return sorted(passages, key=score, reverse=True)


class GuidanceSearch:
    """Nothing heavy happens until the first search."""

    def __init__(self, path: Path, embedder: Embedder, s: RagSettings):
        self.path, self.embedder, self.s = Path(path), embedder, s
        self._collection = None

    def _open(self):
        if self._collection is None:
            info = json.loads((self.path / INFO_FILE).read_text(encoding="utf-8"))
            if info["embedding_model"] != self.embedder.model_id:
                raise IndexMismatch(
                    f"index built with {info['embedding_model']}, not {self.embedder.model_id}; "
                    "rebuild it with python -m backend.genai.rag.index"
                )
            self._collection = _client(self.path).get_collection(
                COLLECTION, embedding_function=None
            )
        return self._collection

    def nearest(self, query: str, k: int | None = None) -> list[Passage]:
        """The k closest passages, however weak (the evaluation looks at these too)."""
        collection = self._open()
        n = min(k or self.s.top_k, collection.count())
        if n == 0:
            return []
        r = collection.query(
            query_embeddings=[self.embedder.embed_query(query)],
            n_results=n,
            include=["documents", "metadatas", "distances"],
        )
        return [
            Passage(
                chunk_id=i,
                text=doc,
                source_id=m["source_id"],
                title=m["title"],
                short_name=m["short_name"],
                clause=m["clause"],
                page_from=m["page_from"],
                page_to=m["page_to"],
                similarity=1.0 - float(d),  # ChromaDB's cosine distance is 1 - similarity
            )
            for i, doc, m, d in zip(
                r["ids"][0], r["documents"][0], r["metadatas"][0], r["distances"][0], strict=True
            )
        ]

    def search(self, query: str) -> SearchResult:
        """§8.5: top-k above the confidence threshold; nothing above it means "not found"."""
        nearest = self.nearest(query, self.s.rerank_candidates)
        best = nearest[0].similarity if nearest else None
        confident = [p for p in nearest if p.similarity >= self.s.min_similarity]
        top = rerank(query, confident, self.s.rerank_weight)[: self.s.top_k]
        return SearchResult(bool(top), tuple(top), best)


@lru_cache(maxsize=4)
def default_search(path: Path | None = None) -> GuidanceSearch | None:
    """The index for the bot and dashboard, or None when it has not been built. Cached, so the
    model loads once per process; restart the bot after building the index for the first time."""
    s = load_llm_config().rag
    path = Path(path) if path is not None else REPO_ROOT / s.index_dir
    if not (path / INFO_FILE).exists():
        return None
    return GuidanceSearch(path, SentenceTransformerEmbedder(s), s)


def build_from_documents(path: Path | None = None) -> tuple[int, list[str]]:
    s = load_llm_config().rag
    embedder = SentenceTransformerEmbedder(s)
    documents, skipped = load_documents()
    chunks = [
        c
        for d in documents
        for c in chunk_document(
            d.source_id, d.title, d.short_name, d.pages, embedder.count_tokens, s
        )
    ]
    n = build_index(chunks, embedder, Path(path) if path else REPO_ROOT / s.index_dir, s)
    return n, skipped


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build or search the guidance index (F19).")
    parser.add_argument("--search", help="search instead of building")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if args.search:
        search = default_search()
        if search is None:
            print("No index yet: run python -m backend.genai.rag.index")
            return 1
        result = search.search(args.search)
        if not result.found:
            print(f"Not covered in the guidelines I have (best {result.best_similarity:.2f}).")
        for p in result.passages:
            print(f"[{p.similarity:.2f}] {citation(p)}\n{p.text}\n")
        return 0
    n, skipped = build_from_documents()
    print(f"Indexed {n} chunks.")
    for reason in skipped:
        print(f"Left out: {reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
