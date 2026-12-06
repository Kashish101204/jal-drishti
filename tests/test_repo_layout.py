"""Tests that the repo skeleton matches blueprint §12.1 and that secrets are git-ignored (F00)."""

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

# Folders required by blueprint §12.1, plus data/synthetic and the legacy folders
# (Project rules §8, F00).
REQUIRED_DIRS = [
    "firmware",
    "backend/ingest",
    "backend/calibration",
    "backend/qc",
    "backend/chemistry",
    "backend/compliance",
    "backend/wqi",
    "backend/ml/anomaly",
    "backend/ml/classify",
    "backend/ml/attribution",
    "backend/ml/forecast",
    "backend/ml/models",
    "backend/genai/rag",
    "backend/alerts/channels",
    "backend/reports/templates",
    "backend/reports/fonts",
    "backend/api",
    "bot",
    "dashboard",
    "data/raw",
    "data/raw/legacy",
    "data/cleaned",
    "data/labelled",
    "data/public",
    "data/synthetic",
    "config",
    "tests",
    "docs/blueprint",
    "firmware/legacy",
]

REQUIRED_FILES = [
    "docs/project_rules.md",
    "architecture.md",
    "decisions.md",
    ".gitignore",
    ".env.example",
    "requirements.txt",
    "firmware/platformio.ini",
    "firmware/include/config.example.h",
    "scripts/check_setup.py",
    ".github/workflows/ci.yml",
    "firebase.json",
    "config/database.rules.json",
]


@pytest.mark.parametrize("rel", REQUIRED_DIRS)
def test_required_dir_exists(rel: str):
    assert (ROOT / rel).is_dir(), f"missing folder {rel} (blueprint §12.1)"


@pytest.mark.parametrize("rel", REQUIRED_FILES)
def test_required_file_exists(rel: str):
    assert (ROOT / rel).is_file(), f"missing file {rel}"


def _git_ignores(rel: str) -> bool:
    proc = subprocess.run(
        ["git", "check-ignore", "-q", "--no-index", rel], cwd=ROOT, capture_output=True
    )
    return proc.returncode == 0


@pytest.mark.parametrize(
    "rel",
    [
        ".env",
        ".env.local",
        "firmware/include/config.h",
        "jal-drishti-firebase-adminsdk-abc12.json",
        "serviceAccountKey.json",
        "data/jal_drishti.sqlite",
    ],
)
def test_secret_files_are_ignored(rel: str):
    assert _git_ignores(rel), f"{rel} must be git-ignored (project rules §7)"


@pytest.mark.parametrize("rel", [".env.example", "firmware/include/config.example.h"])
def test_templates_are_not_ignored(rel: str):
    assert not _git_ignores(rel), f"{rel} is a template and must be committed"


def test_env_example_has_no_values():
    """The template lists names only; every variable is left blank."""
    for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            name, _, value = line.partition("=")
            assert value.strip() == "", f"{name} has a value in .env.example"
