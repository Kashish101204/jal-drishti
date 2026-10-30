"""Security-rules tests on the Realtime Database emulator (F02, blueprint §4.3).

Blueprint §4.3: devices write only under their own path, the backend reads everything, and the
database is never in public test mode. Every record here is synthetic.
"""

import pytest

DEVICE = "jd-node-01"
OTHER = "jd-node-02"
TS = "1793340000"

# A valid record in the exact blueprint §4.1 shape.
RECORD = {
    "pH": 6.4,
    "pH_mV": 1100.0,
    "TDS_ppm": 920.0,
    "tds_mV": 800.0,
    "temp_C": 29.0,
    "turb_pct": 6.5,
    "turb_mV": 2000.0,
    "q": 0,
}
OK, DENIED = 200, 401


# --- No public access -------------------------------------------------------


@pytest.mark.parametrize("path", ["", "readings", f"readings/{DEVICE}", f"devices/{DEVICE}/meta"])
def test_anonymous_read_denied(rtdb, path):
    assert rtdb.request("GET", path)[0] == DENIED


def test_anonymous_write_denied(rtdb):
    assert rtdb.request("PUT", f"readings/{DEVICE}/{TS}", RECORD)[0] == DENIED


def test_signed_in_account_without_device_claim_denied(rtdb):
    token = rtdb.device_token(None)
    assert rtdb.request("PUT", f"readings/{DEVICE}/{TS}", RECORD, token=token)[0] == DENIED


# --- A device writes only under its own path --------------------------------


def test_device_writes_its_own_reading(rtdb):
    token = rtdb.device_token(DEVICE)
    assert rtdb.request("PUT", f"readings/{DEVICE}/{TS}", RECORD, token=token)[0] == OK
    assert rtdb.request("GET", f"readings/{DEVICE}/{TS}", admin=True)[1] == RECORD


def test_device_cannot_write_another_device(rtdb):
    token = rtdb.device_token(DEVICE)
    assert rtdb.request("PUT", f"readings/{OTHER}/{TS}", RECORD, token=token)[0] == DENIED


def test_device_cannot_delete_history(rtdb):
    token = rtdb.device_token(DEVICE)
    rtdb.request("PUT", f"readings/{DEVICE}/{TS}", RECORD, token=token)
    assert rtdb.request("DELETE", f"readings/{DEVICE}/{TS}", token=token)[0] == DENIED
    assert rtdb.request("DELETE", f"readings/{DEVICE}", token=token)[0] == DENIED


def test_device_cannot_read_readings(rtdb):
    """Readings are write-only for devices; only the backend (admin) reads them."""
    token = rtdb.device_token(DEVICE)
    assert rtdb.request("GET", f"readings/{DEVICE}", token=token)[0] == DENIED


def test_device_reads_only_its_own_device_node(rtdb):
    rtdb.request("PUT", f"devices/{DEVICE}/meta", {"area_id": "area-01"}, admin=True)
    rtdb.request("PUT", f"devices/{OTHER}/meta", {"area_id": "area-02"}, admin=True)
    token = rtdb.device_token(DEVICE)
    assert rtdb.request("GET", f"devices/{DEVICE}/meta", token=token) == (
        OK,
        {"area_id": "area-01"},
    )
    assert rtdb.request("GET", f"devices/{OTHER}/meta", token=token)[0] == DENIED


@pytest.mark.parametrize("node", ["meta", "calib"])
def test_device_cannot_change_meta_or_calibration(rtdb, node):
    token = rtdb.device_token(DEVICE)
    assert rtdb.request("PUT", f"devices/{DEVICE}/{node}", {"x": 1}, token=token)[0] == DENIED


def test_device_updates_its_latest_tile(rtdb):
    token = rtdb.device_token(DEVICE)
    latest = {**RECORD, "ts": int(TS)}
    assert rtdb.request("PUT", f"devices/{DEVICE}/latest", latest, token=token)[0] == OK
    assert rtdb.request("PUT", f"devices/{OTHER}/latest", latest, token=token)[0] == DENIED
    assert (
        rtdb.request("PUT", f"devices/{DEVICE}/latest", RECORD, token=token)[0] == DENIED
    )  # no ts


# --- Malformed records are refused ------------------------------------------


@pytest.mark.parametrize(
    "key, record",
    [
        (TS, {k: v for k, v in RECORD.items() if k != "TDS_ppm"}),  # missing field
        (TS, {**RECORD, "pH": "6.4"}),  # text instead of number
        (TS, {**RECORD, "extra": 1}),  # unknown field
        (TS, {**RECORD, "q": -1}),  # negative bit field
        (TS, {**RECORD, "q": 1.5}),  # fractional bit field
        ("abc", RECORD),  # key is not a timestamp
        ("179334000", RECORD),  # 9 digits: would sort wrongly as a string key
    ],
)
def test_malformed_record_denied(rtdb, key, record):
    token = rtdb.device_token(DEVICE)
    assert rtdb.request("PUT", f"readings/{DEVICE}/{key}", record, token=token)[0] == DENIED


# --- The backend reads everything -------------------------------------------


def test_backend_admin_reads_everything(rtdb):
    rtdb.request("PUT", f"readings/{DEVICE}/{TS}", RECORD, token=rtdb.device_token(DEVICE))
    rtdb.request("PUT", f"readings/{OTHER}/{TS}", RECORD, token=rtdb.device_token(OTHER))
    status, data = rtdb.request("GET", "readings", admin=True)
    assert status == OK and set(data) == {DEVICE, OTHER}
