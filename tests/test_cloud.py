"""The free cloud deployment on Streamlit Community Cloud (P-30, F24).

The cloud app reads the node's readings from Firebase itself, so the laptop is not needed. These
tests use no network: Firebase, Telegram and the scheduler are fakes.
"""

import gzip
import re
import sqlite3
import sys
import threading
from pathlib import Path

import pytest

from backend import store
from cloud import runtime

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def fresh_runtime():
    runtime._reset_for_tests()
    yield
    runtime._reset_for_tests()


# --- secrets -------------------------------------------------------------------------------------


def test_root_level_secrets_become_environment_variables_without_overwriting():
    environ = {"LLM_PROVIDER": "already-set"}
    copied = runtime.copy_secrets(
        {
            "TELEGRAM_TOKEN": "t",
            "LLM_PROVIDER": "gemini",
            "TELEGRAM_TEST_GROUP_ID": -5,
            "a": {"x": 1},
        },
        environ,
    )
    assert environ == {
        "LLM_PROVIDER": "already-set",
        "TELEGRAM_TOKEN": "t",
        "TELEGRAM_TEST_GROUP_ID": "-5",
    }
    assert sorted(copied) == [
        "TELEGRAM_TEST_GROUP_ID",
        "TELEGRAM_TOKEN",
    ]  # names only, never values


def test_the_firebase_key_can_come_from_a_secret(monkeypatch):
    import firebase_admin
    from firebase_admin import credentials

    from backend.ingest import source

    seen = {}
    monkeypatch.setattr(credentials, "Certificate", lambda info: ("certificate", info))
    monkeypatch.setattr(
        firebase_admin,
        "initialize_app",
        lambda cred=None, options=None, name=None: seen.update(cred=cred, options=options),
    )
    monkeypatch.setenv("FIREBASE_DATABASE_URL", "https://example.firebaseio.com")
    monkeypatch.setenv(
        "FIREBASE_SERVICE_ACCOUNT_JSON", '{"type": "service_account", "project_id": "p"}'
    )
    source.create_app_from_env(name="test-app")
    assert seen["cred"] == ("certificate", {"type": "service_account", "project_id": "p"})
    assert seen["options"]["databaseURL"] == "https://example.firebaseio.com"


# --- the synthetic demo --------------------------------------------------------------------------


def test_the_demo_is_unpacked_once(tmp_path):
    packed, target = tmp_path / "demo.sqlite.gz", tmp_path / "out" / "demo.sqlite"
    packed.write_bytes(gzip.compress(b"SQLite format 3\x00demo"))
    assert runtime.unpack_demo(packed, target) is True
    assert target.read_bytes().startswith(b"SQLite format 3")
    target.write_bytes(b"changed")
    assert runtime.unpack_demo(packed, target) is False and target.read_bytes() == b"changed"


def test_the_packaged_demo_is_synthetic_only():
    """It is committed to the repository: no real chat ID or calibration may be in it (§8)."""
    packed = REPO_ROOT / "cloud" / "demo.sqlite.gz"
    assert packed.exists(), "build it with: python -m cloud.package_demo"
    raw = gzip.decompress(packed.read_bytes())
    path = REPO_ROOT / "data" / "synthetic" / "_packaged_check.sqlite"
    path.write_bytes(raw)
    try:
        conn = sqlite3.connect(path)
        chats = [r[0] for r in conn.execute("SELECT chat_id FROM subscribers")]
        operators = {
            r[0] for r in conn.execute("SELECT DISTINCT operator FROM calibration_history")
        }
        forecasts = conn.execute("SELECT COUNT(*) FROM forecasts").fetchone()[0]
        llm_calls = conn.execute("SELECT COUNT(*) FROM llm_log").fetchone()[0]
        conn.close()
    finally:
        path.unlink()
    assert chats and all(c.startswith("demo-") for c in chats)
    assert operators and all(o.startswith("SYNTHETIC") for o in operators)
    assert forecasts > 0  # the Forecasting page shows the stored synthetic forecasts
    assert llm_calls == 0  # a freshly built demo, not one that evaluations or the bot have used


# --- background services -------------------------------------------------------------------------


class FakeScheduler:
    def __init__(self):
        self.jobs, self.started = [], False

    def add_job(self, job, trigger, **interval):
        self.jobs.append((trigger, interval))

    def start(self):
        self.started = True


def test_services_start_once_and_the_bot_needs_a_token(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "DEMO_GZ", tmp_path / "missing.gz")
    environ = {
        "FIREBASE_DATABASE_URL": "https://example",
        "DATABASE_URL": f"sqlite:///{(tmp_path / 's.sqlite').as_posix()}",
    }
    schedulers, bots, sources = [], [], []

    def make_scheduler():
        schedulers.append(FakeScheduler())
        return schedulers[-1]

    from tests.test_ingest_worker import FakeSource

    def make_source():
        sources.append(FakeSource())
        return sources[-1]

    for _ in range(3):  # Streamlit re-runs the page script on every click
        status = runtime.start(
            environ,
            source_factory=make_source,
            scheduler_factory=make_scheduler,
            bot_starter=bots.append,
        )
    assert len(schedulers) == len(sources) == 1 and schedulers[0].started
    assert status == {"collector": True, "bot": False}
    assert [interval for _trigger, interval in schedulers[0].jobs] == [
        {"seconds": 30},
        {"seconds": 900},
    ]
    assert bots == []


def test_the_bot_starts_when_a_token_is_set_and_can_be_switched_off(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "DEMO_GZ", tmp_path / "missing.gz")
    bots = []
    status = runtime.start({"TELEGRAM_TOKEN": "t"}, bot_starter=bots.append)
    assert status == {"collector": False, "bot": True} and len(bots) == 1
    runtime._reset_for_tests()
    status = runtime.start({"TELEGRAM_TOKEN": "t", "RUN_BOT": "0"}, bot_starter=bots.append)
    assert status["bot"] is False and len(bots) == 1  # RUN_BOT=0 while the laptop runs the bot


def test_a_firebase_failure_does_not_stop_the_dashboard(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "DEMO_GZ", tmp_path / "missing.gz")

    def broken():
        raise RuntimeError("no network")

    status = runtime.start({"FIREBASE_DATABASE_URL": "https://example"}, source_factory=broken)
    assert status["collector"] is False


def test_the_cloud_collector_leaves_out_forecast_training(tmp_path):
    from backend.ingest.worker import scheduled_jobs
    from backend.qc.thresholds import load_thresholds

    jobs = scheduled_jobs(
        tmp_path / "s.sqlite",
        None,
        load_thresholds(),
        [],
        anomaly_every_s=900,
        forecast_every_s=3600,
        forecasting=False,
    )
    assert [interval for _job, interval in jobs] == [{"seconds": 30}, {"seconds": 900}]


def test_the_bot_can_poll_from_a_background_thread():
    """Signal handlers can only be set in the main thread, and a new thread has no event loop."""
    from bot.main import run_polling

    seen = {}

    class FakeApp:
        def run_polling(self, **kwargs):
            import asyncio

            seen["kwargs"] = kwargs
            seen["loop"] = asyncio.get_event_loop() is not None

    thread = threading.Thread(target=run_polling, args=(FakeApp(),), kwargs={"in_thread": True})
    thread.start()
    thread.join()
    assert seen == {"kwargs": {"stop_signals": None, "close_loop": False}, "loop": True}


# --- the slim build ------------------------------------------------------------------------------


def test_document_search_is_optional(monkeypatch):
    """The cloud build has no ChromaDB: the dashboard and the bot then say search is unavailable."""
    from bot import commands
    from dashboard import views

    monkeypatch.setitem(sys.modules, "backend.genai.rag.index", None)  # importing it now fails
    assert views._guidance() is None
    assert commands.guidance_search() is None


def _pins(path: Path) -> dict[str, str]:
    pins = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([A-Za-z0-9_.\-]+)(\[[^\]]+\])?==(\S+)", line.strip())
        if m:
            pins[m.group(1).lower()] = m.group(3)
    return pins


def test_the_cloud_requirements_are_the_tested_versions_without_the_heavy_libraries():
    full, cloud = _pins(REPO_ROOT / "requirements.txt"), _pins(
        REPO_ROOT / "cloud" / "requirements.txt"
    )
    assert cloud, "cloud/requirements.txt lists the packages"
    # The packages pinned in both files have the same (tested) version ...
    shared = {name for name in cloud if name in full}
    assert {name: cloud[name] for name in shared if cloud[name] != full[name]} == {}
    # ... and every line pins an exact version, so the cloud cannot pick a newer, untested one
    # (S-48: an unpinned starlette 1.x made Streamlit 1.60 log server errors).
    lines = [
        line.strip()
        for line in (REPO_ROOT / "cloud" / "requirements.txt")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert lines and all("==" in line for line in lines)
    assert not {"torch", "chromadb", "sentence-transformers", "transformers"} & set(cloud)
    for needed in (
        "streamlit",
        "firebase-admin",
        "python-telegram-bot",
        "google-genai",
        "reportlab",
        "apscheduler",
    ):
        assert needed in cloud


def test_the_store_path_is_absolute_in_the_cloud(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "DEMO_GZ", tmp_path / "missing.gz")
    environ: dict[str, str] = {}
    runtime.start(environ)
    path = store.sqlite_path_from_url(environ["DATABASE_URL"])
    assert Path(str(path)).is_absolute() and str(path).endswith("jal_drishti.sqlite")


def test_the_forecast_models_are_described_in_the_cloud(tmp_path):
    """The Forecasting page names each forecast's model from its JSON description (no weights)."""
    packed = REPO_ROOT / "cloud" / "demo.sqlite.gz"
    path = tmp_path / "demo.sqlite"
    path.write_bytes(gzip.decompress(packed.read_bytes()))
    conn = sqlite3.connect(path)
    versions = {r[0] for r in conn.execute("SELECT DISTINCT model_version FROM forecasts")}
    conn.close()
    shipped = {p.stem for p in (REPO_ROOT / "cloud" / "demo_models").glob("*.json")}
    assert versions and versions <= shipped
    target = tmp_path / "models"
    assert runtime.install_demo_models(target=target) == len(shipped)
    assert runtime.install_demo_models(target=target) == 0  # already there


# --- S-49: say in the log which secrets arrived (names only) or why they could not be read -------


def test_secrets_are_reported_by_name_and_a_broken_box_is_named_not_shown():
    environ = {}
    assert runtime.load_secrets(lambda: {"TELEGRAM_TOKEN": "t"}, environ) == (
        ["TELEGRAM_TOKEN"],
        None,
    )

    def broken():
        raise ValueError("Invalid TOML near line 7: GEMINI_API_KEY = 'abc")  # may quote a secret

    assert runtime.load_secrets(broken, {}) == ([], "ValueError")  # the message is never kept


def test_start_logs_what_is_missing(tmp_path, monkeypatch, caplog):
    import logging

    monkeypatch.setattr(runtime, "DEMO_GZ", tmp_path / "missing.gz")
    caplog.set_level(logging.INFO, logger="jal_drishti.cloud")
    runtime.start({}, secrets_report=([], "ValueError"))
    text = caplog.text
    assert "could not be read (ValueError)" in text
    assert "FIREBASE_DATABASE_URL is not set" in text and "TELEGRAM_TOKEN is not set" in text


def test_names_already_set_by_streamlit_are_still_reported():
    """Locally and on the cloud, Streamlit puts root-level secrets into the environment itself."""
    environ = {"FIREBASE_DATABASE_URL": "already there"}
    names, error = runtime.load_secrets(
        lambda: {"FIREBASE_DATABASE_URL": "x", "a": {"b": 1}}, environ
    )
    assert (names, error) == (["FIREBASE_DATABASE_URL"], None)
    assert environ["FIREBASE_DATABASE_URL"] == "already there"
