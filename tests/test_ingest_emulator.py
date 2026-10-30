"""End-to-end ingestion on the emulator (F02, blueprint §4.4 and §11 "Integration").

A synthetic device writes through the security rules, exactly as the firmware will. The
ingestion worker reads through firebase-admin (FirebaseSource), and the rows land in SQLite
with the right units. No real Firebase project and no keys are involved.
"""

import firebase_admin
import pytest

from backend import store
from backend.ingest.source import FirebaseSource
from backend.ingest.worker import ingest_once
from tests.conftest import PROJECT_ID

DEVICE = "jd-node-01"
T0 = 1_793_340_000
STEP = 60


def record(ph: float) -> dict:
    return {
        "pH": ph,
        "pH_mV": 1100.0,
        "TDS_ppm": 920.0,
        "tds_mV": 800.0,
        "temp_C": 29.0,
        "turb_pct": 6.5,
        "turb_mV": 2000.0,
        "q": 2,
    }


class RecordingPipeline:
    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []

    def process(self, device_id: str, from_ts: int) -> None:
        self.calls.append((device_id, from_ts))


@pytest.fixture(scope="module")
def firebase_app(rtdb_emulator):
    with pytest.MonkeyPatch.context() as mp:
        # Route firebase-admin to the emulator; it then needs no credentials at all.
        mp.setenv("FIREBASE_DATABASE_EMULATOR_HOST", "127.0.0.1:9000")
        app = firebase_admin.initialize_app(
            options={"databaseURL": rtdb_emulator.database_url, "projectId": PROJECT_ID},
            name="pytest-ingest",
        )
        yield app
        firebase_admin.delete_app(app)


@pytest.fixture
def conn():
    connection = store.connect(":memory:")
    yield connection
    connection.close()


def _device_upload(rtdb, ts: int, ph: float) -> None:
    status, _ = rtdb.request(
        "PUT", f"readings/{DEVICE}/{ts}", record(ph), token=rtdb.device_token(DEVICE)
    )
    assert status == 200


def test_record_flows_firebase_to_sqlite_with_correct_units(rtdb, firebase_app, conn):
    for i in range(3):
        _device_upload(rtdb, T0 + i * STEP, ph=6.4 + i / 10)
    pipeline = RecordingPipeline()

    report = ingest_once(FirebaseSource(firebase_app), conn, pipeline, now_ts=T0 + 500)

    assert report.total_inserted == 3
    row = dict(conn.execute("SELECT * FROM readings_raw WHERE ts = ?", (T0,)).fetchone())
    assert row == {
        "device_id": DEVICE,
        "ts": T0,
        "ph": 6.4,  # pH units, unchanged
        "ph_mv": 1100.0,  # millivolts, unchanged
        "tds_ppm": 920.0,  # ppm, unchanged
        "tds_mv": 800.0,
        "temp_c": 29.0,  # degrees C
        "turb_rel": 6.5,  # §4.1 turb_pct: relative turbidity in percent
        "turb_mv": 2000.0,
        "quality_flag": 2,
        "ingested_at": T0 + 500,
    }
    assert pipeline.calls == [(DEVICE, T0)]


def test_no_duplicates_and_backfill_in_order(rtdb, firebase_app, conn):
    """§3.4 offline test, software side: outage, back-fill, no duplicates, order preserved."""
    source, pipeline = FirebaseSource(firebase_app), RecordingPipeline()
    _device_upload(rtdb, T0, ph=7.0)
    ingest_once(source, conn, pipeline, now_ts=1)

    for i in range(1, 31):  # 30 minutes recorded offline, uploaded oldest first
        _device_upload(rtdb, T0 + i * STEP, ph=7.0)
    ingest_once(source, conn, pipeline, now_ts=2)
    ingest_once(source, conn, pipeline, now_ts=3)  # nothing new: must not duplicate

    timestamps = [r[0] for r in conn.execute("SELECT ts FROM readings_raw ORDER BY rowid")]
    assert timestamps == [T0 + i * STEP for i in range(31)]
    assert pipeline.calls == [(DEVICE, T0), (DEVICE, T0 + STEP)]


def test_paging_against_firebase(rtdb, firebase_app, conn):
    for i in range(7):
        _device_upload(rtdb, T0 + i * STEP, ph=7.0)
    report = ingest_once(
        FirebaseSource(firebase_app), conn, RecordingPipeline(), now_ts=1, page_size=3
    )
    assert report.total_inserted == 7


def test_empty_database(rtdb, firebase_app, conn):
    report = ingest_once(FirebaseSource(firebase_app), conn, RecordingPipeline(), now_ts=1)
    assert report.devices == []
