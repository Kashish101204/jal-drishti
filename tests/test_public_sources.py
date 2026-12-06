"""Public documents and datasets (F19 prerequisite; project rules §8). Written before the code.

No network here: downloads are faked. The files themselves are git-ignored, so these tests check
the manifest and the fetching rules, not the files.
"""

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from scripts.fetch_public_sources import MANIFEST, PUBLIC_DIR, fetch, load_manifest, main

ROOT = Path(__file__).resolve().parent.parent
GOOD = b"%PDF-1.7 synthetic test bytes"
GOOD_SHA = hashlib.sha256(GOOD).hexdigest()


def entry(**changes):
    item = {
        "path": "guidelines/test/doc.pdf",
        "title": "Test document",
        "publisher": "Test",
        "url": "https://example.org/doc.pdf",
        "sha256": GOOD_SHA,
        "retrieved": "2026-11-01",
        "licence": "test",
        "official_copy": True,
        "use": "F19",
        "note": "",
    }
    return {**item, **changes}


def write_manifest(tmp_path, items):
    path = tmp_path / "SOURCES.json"
    path.write_text(json.dumps({"sources": items}), encoding="utf-8")
    return path


def test_the_manifest_covers_what_the_blueprint_names():
    items = load_manifest(MANIFEST)
    paths = [i.path for i in items]
    assert len(set(paths)) == len(paths)
    assert any(p.startswith("guidelines/is10500/") for p in paths)  # §8.5 IS 10500:2012
    assert any(p.startswith("guidelines/who/") for p in paths)  # WHO summaries
    assert any(p.startswith("guidelines/cpcb/") for p in paths)  # CPCB criteria
    assert any(p.startswith("datasets/potability/") for p in paths)  # project rules §8 Kaggle
    for item in items:
        assert item.url.startswith("https://") and len(item.sha256) == 64
        assert item.licence and item.publisher and item.retrieved.startswith("2026-11-")


def test_copies_that_are_not_official_say_so():
    unofficial = [i for i in load_manifest(MANIFEST) if not i.official_copy]
    names = {i.path for i in unofficial}
    assert "guidelines/is10500/is.10500.2012.pdf" in names
    assert "datasets/potability/water_potability.csv" in names
    assert "datasets/kaggle_india_hourly/source.zip" in names
    assert all(i.note for i in unofficial)


def test_datasets_are_labelled_prototyping_only():
    """project rules §8: public datasets are labelled "prototyping only"."""
    for item in load_manifest(MANIFEST):
        if item.path.startswith("datasets/"):
            assert item.use == "prototyping only"


def test_downloaded_files_are_ignored_by_git_but_the_manifest_is_not():
    def ignored(path):
        result = subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT)
        return result.returncode == 0

    for item in load_manifest(MANIFEST):
        assert ignored(f"data/public/{item.path}"), item.path
    assert not ignored("data/public/SOURCES.json") and not ignored("data/public/README.md")


def test_a_good_download_is_kept(tmp_path):
    item = load_manifest(write_manifest(tmp_path, [entry()]))[0]
    assert fetch(item, tmp_path, download=lambda url: GOOD) == "downloaded"
    assert (tmp_path / item.path).read_bytes() == GOOD


def test_a_file_that_differs_is_not_kept(tmp_path):
    """A changed or tampered file must never silently become a source the assistant cites."""
    item = load_manifest(write_manifest(tmp_path, [entry()]))[0]
    assert fetch(item, tmp_path, download=lambda url: b"something else") == "checksum mismatch"
    assert not (tmp_path / item.path).exists()


def test_a_file_already_present_is_not_downloaded_again(tmp_path):
    item = load_manifest(write_manifest(tmp_path, [entry()]))[0]
    target = tmp_path / item.path
    target.parent.mkdir(parents=True)
    target.write_bytes(GOOD)

    def no_download(url):
        raise AssertionError("should not download")

    assert fetch(item, tmp_path, download=no_download) == "ok"


def test_a_failed_download_is_reported(tmp_path):
    item = load_manifest(write_manifest(tmp_path, [entry()]))[0]

    def broken(url):
        raise OSError("no route to host")

    assert fetch(item, tmp_path, download=broken).startswith("download failed")


@pytest.mark.parametrize(
    "bad",
    [
        {"path": "../outside.pdf"},
        {"path": "C:/Windows/outside.pdf"},
        {"url": "http://example.org/doc.pdf"},
        {"sha256": "abc"},
        {"surprise": "field"},
    ],
)
def test_the_manifest_refuses_unsafe_entries(tmp_path, bad):
    with pytest.raises(ValueError):
        load_manifest(write_manifest(tmp_path, [entry(**bad)]))


def test_check_mode_reports_missing_files_without_any_network(tmp_path, capsys):
    manifest = write_manifest(tmp_path, [entry()])
    assert main(["--check", "--manifest", str(manifest), "--dir", str(tmp_path)]) == 1
    assert "missing" in capsys.readouterr().out
    assert PUBLIC_DIR.name == "public"
