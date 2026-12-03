"""What the cloud app runs besides the dashboard (P-30, F24).

On Streamlit Community Cloud there is no laptop and no terminal: the dashboard process itself must
collect the node's readings from Firebase and run the Telegram bot. `start()` does that once per
process (Streamlit re-runs the page script on every click, but imported modules stay loaded):

- the SYNTHETIC demo database is unpacked from cloud/demo.sqlite.gz (forecasts included);
- the collector reads Firebase once, then every 30 s, like `python -m backend.ingest.worker`, but
  without the forecast training jobs (no PyTorch in the slim build);
- the Telegram bot polls in a background thread, unless RUN_BOT=0 (only one copy may run).

When the free app sleeps (no visitors for about 12 hours) all of this stops; the next visit starts
it again and the collector re-reads every reading from Firebase. Secrets are never logged.
"""

from __future__ import annotations

import gzip
import logging
import os
import shutil
import threading
from collections.abc import Callable, Mapping, MutableMapping
from contextlib import closing
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEMO_GZ = Path(__file__).resolve().parent / "demo.sqlite.gz"
DEMO_PATH = REPO_ROOT / "data" / "synthetic" / "demo.sqlite"
DEMO_MODELS = Path(__file__).resolve().parent / "demo_models"  # model descriptions, no weights
DEMO_MODEL_DIR = REPO_ROOT / "data" / "synthetic" / "models"
LIVE_PATH = REPO_ROOT / "data" / "jal_drishti.sqlite"

log = logging.getLogger("jal_drishti.cloud")
_lock = threading.Lock()
_status: dict[str, bool] = {}


def _reset_for_tests() -> None:
    _status.clear()


def copy_secrets(secrets: Mapping, environ: MutableMapping[str, str] | None = None) -> list[str]:
    """Root-level secrets from the app's Secrets box become the environment variables the code
    already reads (.env names). Existing variables win. Returns the names copied, never values."""
    environ = os.environ if environ is None else environ
    copied = []
    for key, value in secrets.items():
        if isinstance(value, str | int | float | bool) and key not in environ:
            environ[key] = str(value)
            copied.append(key)
    return copied


def load_secrets(
    get_secrets: Callable[[], Mapping], environ: MutableMapping[str, str] | None = None
) -> tuple[list[str], str | None]:
    """Copy the Secrets box into the environment. Returns (names in the box, error type or None).
    The names are reported whether or not this call copied them: Streamlit itself already puts
    root-level secrets into the environment when it reads the box. A broken box (for example a
    TOML syntax error) is reported by its error TYPE only: the message can quote a key."""
    try:
        secrets = get_secrets()
        copy_secrets(secrets, environ)
        return [k for k, v in secrets.items() if isinstance(v, str | int | float | bool)], None
    except Exception as exc:
        return [], type(exc).__name__


def unpack_demo(packed: Path | None = None, target: Path | None = None) -> bool:
    """Unpack the SYNTHETIC demo database if it is not there yet. True when it was unpacked."""
    packed = DEMO_GZ if packed is None else packed
    target = DEMO_PATH if target is None else target
    if target.exists() or not packed.exists():
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part")
    with gzip.open(packed, "rb") as src, open(partial, "wb") as dst:
        shutil.copyfileobj(src, dst)
    partial.replace(target)
    return True


def install_demo_models(source: Path | None = None, target: Path | None = None) -> int:
    """Copy the demo's model descriptions (JSON) where the Forecasting page looks for them, so it
    can name each forecast's model. Returns how many were copied."""
    source = DEMO_MODELS if source is None else source
    target = DEMO_MODEL_DIR if target is None else target
    copied = 0
    for meta in sorted(Path(source).glob("*.json")):
        destination = target / meta.name
        if not destination.exists():
            target.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(meta, destination)
            copied += 1
    return copied


def _start_collector(environ: Mapping[str, str], source_factory, scheduler_factory) -> None:
    from backend import store
    from backend.ingest.worker import detect_all, ingest_once, scheduled_jobs
    from backend.ml.anomaly.settings import load_anomaly_settings
    from backend.pipeline import ProcessingPipeline
    from backend.qc.thresholds import load_thresholds
    from backend.results import load_areas

    path = store.sqlite_path_from_url(environ["DATABASE_URL"])
    source = source_factory()
    thresholds = load_thresholds()
    devices = [d for area in load_areas() for d in area.devices]
    with closing(store.connect(path)) as conn:  # the first pass, before the page is drawn
        ingest_once(source, conn, ProcessingPipeline(conn, thresholds))
        detect_all(conn, devices)
    scheduler = scheduler_factory()
    for job, interval in scheduled_jobs(
        path,
        source,
        thresholds,
        devices,
        anomaly_every_s=load_anomaly_settings().run_every_s,
        forecast_every_s=0,
        forecasting=False,
    ):
        scheduler.add_job(job, "interval", **interval)
    scheduler.start()


def _firebase_source():
    from backend.ingest.source import FirebaseSource, create_app_from_env

    return FirebaseSource(create_app_from_env())


def _background_scheduler():
    from apscheduler.schedulers.background import BackgroundScheduler

    return BackgroundScheduler(daemon=True)


def start_bot_thread(environ: Mapping[str, str]) -> threading.Thread:
    """The Telegram bot of `python -m bot.main` (real data, test mode as configured), polling in
    a background thread."""

    def run() -> None:
        try:
            from backend.compliance.limits import load_limits
            from backend.qc.thresholds import load_thresholds
            from bot.main import bot_context, build_application, run_polling, schedule_jobs

            thresholds = load_thresholds()
            ctx = bot_context(demo=False, thresholds=thresholds, environ=environ)
            test_group = (environ.get("TELEGRAM_TEST_GROUP_ID") or "").strip() or None
            app = build_application(environ["TELEGRAM_TOKEN"], ctx, test_group=test_group)
            schedule_jobs(
                app, ctx, test_group=test_group, thresholds=thresholds, limits=load_limits()
            )
            log.info("bot starting on REAL data; test mode %s", ctx.settings.test_mode)
            run_polling(app, in_thread=True)
        except Exception:
            log.exception("the Telegram bot stopped")

    thread = threading.Thread(target=run, name="telegram-bot", daemon=True)
    thread.start()
    return thread


def start(
    environ: MutableMapping[str, str] | None = None,
    *,
    source_factory: Callable | None = None,
    scheduler_factory: Callable | None = None,
    bot_starter: Callable | None = None,
    secrets_report: tuple[list[str], str | None] | None = None,
) -> dict[str, bool]:
    """Start the collector and the bot once per process. Returns what is running. The log says
    which secrets arrived (names only) and what is missing, so a setup mistake is visible."""
    environ = os.environ if environ is None else environ
    with _lock:
        if _status:
            return dict(_status)
        logging.basicConfig(
            level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s"
        )
        logging.getLogger("httpx").setLevel(logging.WARNING)  # Telegram URLs contain the token
        if secrets_report is not None:
            names, error = secrets_report
            if error:
                log.warning(
                    "the app's Secrets could not be read (%s): check the Secrets box "
                    "(quotes, and ''' around the JSON)",
                    error,
                )
            else:
                log.info("secrets received (names only): %s", ", ".join(sorted(names)) or "none")
        for name, part in (("FIREBASE_DATABASE_URL", "collector"), ("TELEGRAM_TOKEN", "bot")):
            if not environ.get(name):
                log.warning("%s is not set: the %s is off (add it to the Secrets box)", name, part)
        environ.setdefault("DATABASE_URL", f"sqlite:///{LIVE_PATH.as_posix()}")
        LIVE_PATH.parent.mkdir(parents=True, exist_ok=True)
        unpack_demo()
        install_demo_models()
        status = {"collector": False, "bot": False}
        if environ.get("FIREBASE_DATABASE_URL"):
            try:
                _start_collector(
                    environ,
                    source_factory or _firebase_source,
                    scheduler_factory or _background_scheduler,
                )
                status["collector"] = True
            except Exception:  # the dashboard still shows what is stored, and the demo
                log.exception("the collector could not start")
        if environ.get("TELEGRAM_TOKEN") and environ.get("RUN_BOT", "1") != "0":
            (bot_starter or start_bot_thread)(environ)
            status["bot"] = True
        _status.update(status)
        log.info("cloud services: %s", status)
        return dict(_status)
