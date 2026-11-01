"""Download the public documents and datasets listed in data/public/SOURCES.json.

The files are git-ignored (some are not ours to redistribute), so a fresh clone gets them with:

    python -m scripts.fetch_public_sources           # download what is missing
    python -m scripts.fetch_public_sources --check   # only check what is on disk (no network)

Each file must match the checksum in the manifest; a file that differs is not kept, so a changed
or tampered copy can never silently become a source the assistant cites (F19). Downloads are only
stored and read as data: nothing in them is ever executed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import urllib.request
from collections.abc import Callable
from pathlib import Path, PurePosixPath

from pydantic import BaseModel, ConfigDict, field_validator

REPO_ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DIR = REPO_ROOT / "data" / "public"
MANIFEST = PUBLIC_DIR / "SOURCES.json"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) JAL-DRISHTI academic project"
TIMEOUT_S = 180


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    path: str  # relative to data/public
    title: str
    publisher: str
    url: str
    sha256: str
    retrieved: str
    licence: str
    official_copy: bool  # False: a copy hosted by someone other than the publisher
    use: str  # "F19" (documents the assistant may cite) or "prototyping only" (datasets)
    note: str
    short_name: str = ""  # how an answer cites it (F19 documents)
    blocked_until: str = ""  # not indexed until this HUMAN TASK is done (F19)
    # What of the document is content for F19: not covers, prefaces, reference lists.
    skip_pages: tuple[int, ...] = ()
    start_at: str = ""
    stop_at: str = ""

    @field_validator("path")
    @classmethod
    def _inside_public(cls, value: str) -> str:
        p = PurePosixPath(value)
        if p.is_absolute() or ".." in p.parts or ":" in value or "\\" in value:
            raise ValueError(f"path must stay inside data/public: {value!r}")
        return value

    @field_validator("url")
    @classmethod
    def _https(cls, value: str) -> str:
        if not value.startswith("https://"):
            raise ValueError(f"url must use https: {value!r}")
        return value

    @field_validator("sha256")
    @classmethod
    def _hash(cls, value: str) -> str:
        if not re.fullmatch(r"[0-9a-f]{64}", value):
            raise ValueError("sha256 must be 64 lowercase hex digits")
        return value


def load_manifest(path: Path) -> list[Source]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [Source.model_validate(item) for item in data["sources"]]


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        return response.read()


def _matches(data: bytes, source: Source) -> bool:
    return hashlib.sha256(data).hexdigest() == source.sha256


def fetch(source: Source, directory: Path, *, download: Callable[[str], bytes] = _download) -> str:
    """Make sure one source is on disk. Returns "ok", "downloaded", "checksum mismatch" or
    "download failed: ..."."""
    target = Path(directory) / source.path
    if target.exists() and _matches(target.read_bytes(), source):
        return "ok"
    try:
        data = download(source.url)
    except OSError as exc:  # includes urllib's URLError and timeouts
        return f"download failed: {exc}"
    if not _matches(data, source):
        return "checksum mismatch"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return "downloaded"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch the public documents and datasets.")
    parser.add_argument("--check", action="store_true", help="check only; no network")
    parser.add_argument("--manifest", default=str(MANIFEST))
    parser.add_argument("--dir", default=str(PUBLIC_DIR))
    args = parser.parse_args(argv)
    problems = 0
    for source in load_manifest(Path(args.manifest)):
        target = Path(args.dir) / source.path
        if args.check:
            if not target.exists():
                status = "missing"
            elif _matches(target.read_bytes(), source):
                status = "ok"
            else:
                status = "checksum mismatch"
        else:
            status = fetch(source, Path(args.dir))
        problems += status not in ("ok", "downloaded")
        print(f"{status:20} {source.path}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
