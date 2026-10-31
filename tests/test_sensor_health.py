"""Sensor-health assistant (F20, blueprint §8.6; P-25). Written before the code.

F20 "Done when": crafted sensor-fault cases (e.g. TDS flatlined at zero) and mocked LLM output
give a checklist drawn only from the knowledge base, and entries are written to the maintenance
log. SYNTHETIC readings only.
"""

import asyncio
import json

import pytest
from pydantic import ValidationError

from backend import store
from backend.alerts import subscribers as subs
from backend.alerts.engine import process_device
from backend.alerts.settings import load_alert_settings
from backend.genai.sensor_health import (
    FIELD,
    SYMPTOM_BITS,
    KnowledgeBase,
    candidates,
    diagnose,
    list_entries,
    load_kb,
    log_checklist,
    make_checklist,
    mark_done,
    render_checklist,
)
from backend.qc.thresholds import load_thresholds
from backend.results import Area
from backend.structured_result import QualityFlag
from tests.alert_helpers import AREA, DEVICE, LIMITS, STEP, T0, FakeChannel, no_sleep, run
from tests.genai_helpers import ScriptedClient

KB = load_kb()
TH = load_thresholds()
LIVE = load_alert_settings(TH).model_copy(update={"test_mode": False})
PILOT = Area(AREA, "Test tank", (DEVICE,))


@pytest.fixture
def conn():
    connection = store.connect(":memory:")
    yield connection
    connection.close()


def calibrated(conn, ts):
    for parameter in ("ph", "tds"):
        conn.execute(
            "INSERT INTO calibration_history (device_id, parameter, ts, coefficients) "
            "VALUES (?, ?, ?, '{}')",
            (DEVICE, parameter, ts),
        )
    conn.commit()


def tds_stuck_at_zero(conn) -> int:
    last = run(conn, 30)
    return run(conn, 20, start=last + STEP, tds=0.0, flag=int(QualityFlag.TDS_FLATLINE))


def case_for(cases, sensor):
    return next(c for c in cases if c.sensor == sensor)


# --- the knowledge base ------------------------------------------------------------------------


def test_knowledge_base_is_valid_and_marked_as_a_draft_for_the_team():
    assert KB.draft is True  # HT-29: the team reviews it
    assert len({e.id for e in KB.entries}) == len(KB.entries)
    tds_zero = {e.id for e in KB.entries if {"flatline", "reads_zero"} <= set(e.symptoms)}
    assert {"tds_probe_dry", "tds_signal_wire", "tds_module_power"} <= tds_zero  # §8.6 example


def test_every_symptom_the_diagnosis_can_report_has_a_check():
    d = KB.diagnosis
    possible = {
        sensor: set(SYMPTOM_BITS[sensor])
        | {"low_health", "drift"}
        | ({"reads_zero"} if column in d.reads_zero_max else set())
        | ({"calibration_old"} if sensor in d.calibration_max_age_days else set())
        for sensor, column in FIELD.items()
    }
    possible["node"] = {"no_data", "not_assessable", "adc_saturated"}
    for sensor, symptoms in possible.items():
        for symptom in symptoms:
            assert any(e.sensor == sensor and symptom in e.symptoms for e in KB.entries), (
                sensor,
                symptom,
            )


def test_knowledge_base_refuses_unknown_symptoms_and_sensors():
    entry = {
        "id": "x",
        "sensor": "tds",
        "symptoms": ["haunted"],
        "priority": 1,
        "title": "t",
        "steps": ["s"],
    }
    data = KB.model_dump()
    with pytest.raises(ValidationError):
        KnowledgeBase.model_validate({**data, "entries": [entry]})
    with pytest.raises(ValidationError):
        KnowledgeBase.model_validate(
            {**data, "entries": [{**entry, "symptoms": ["flatline"], "sensor": "cod"}]}
        )


# --- diagnosis from QC flags, health and calibration age ----------------------------------------


def test_tds_flatlined_at_zero_gives_the_blueprint_checks(conn):
    last = tds_stuck_at_zero(conn)
    calibrated(conn, last)
    case = case_for(diagnose(conn, DEVICE, last + 30, KB, TH), "tds")
    assert {"flatline", "reads_zero"} <= set(case.symptoms)
    assert case.facts["latest_value"] == 0
    assert [e.id for e in candidates(case, KB)][:3] == [
        "tds_probe_dry",
        "tds_signal_wire",
        "tds_module_power",
    ]


def test_no_data_points_to_power_wifi_and_the_worker(conn):
    last = run(conn, 3)
    case = case_for(diagnose(conn, DEVICE, last + 2000, KB, TH), "node")
    assert case.symptoms == ("no_data",)
    assert [e.id for e in candidates(case, KB)] == ["node_power", "node_wifi", "worker_stopped"]


def test_no_readings_at_all(conn):
    (case,) = diagnose(conn, DEVICE, T0, KB, TH)
    assert case.sensor == "node" and case.facts["last_reading"] == "never"


def test_all_analog_channels_saturated(conn):
    last = run(conn, 5, flag=int(QualityFlag.ADC_SATURATED))
    case = case_for(diagnose(conn, DEVICE, last + 30, KB, TH), "node")
    assert {"not_assessable", "adc_saturated"} <= set(case.symptoms)
    assert candidates(case, KB)[0].id == "analog_power"


def test_missing_calibration_is_a_symptom(conn):
    last = run(conn, 30, flag=int(QualityFlag.TDS_UNCORRECTED))
    cases = diagnose(conn, DEVICE, last + 30, KB, TH)
    assert set(case_for(cases, "tds").symptoms) == {"calibration_old", "uncorrected"}
    assert case_for(cases, "ph").facts["last_calibration"] == "never"


def test_a_healthy_calibrated_node_needs_nothing(conn):
    last = run(conn, 30)
    calibrated(conn, last)
    assert diagnose(conn, DEVICE, last + 30, KB, TH) == []


# --- the checklist (G5) ----------------------------------------------------------------------


@pytest.fixture
def tds_case(conn):
    last = tds_stuck_at_zero(conn)
    calibrated(conn, last)
    return case_for(diagnose(conn, DEVICE, last + 30, KB, TH), "tds")


def answer(*items):
    return json.dumps({"checklist": [{"id": i, "reason": r} for i, r in items]})


def test_the_llm_orders_knowledge_base_items(conn, tds_case):
    client = ScriptedClient(
        [
            answer(
                ("tds_module_power", "It reads 0 and is flat."),
                ("tds_probe_dry", "A dry probe also reads 0."),
            )
        ]
    )
    checklist = make_checklist(tds_case, KB, client=client, conn=conn, now_ts=T0)
    assert checklist.source == "llm"
    assert [e.id for e in checklist.items] == ["tds_module_power", "tds_probe_dry"]
    assert checklist.reasons["tds_probe_dry"] == "A dry probe also reads 0."
    row = conn.execute("SELECT task, validation_passed FROM llm_log").fetchone()
    assert tuple(row) == ("G5", 1)


@pytest.mark.parametrize(
    "bad",
    [
        answer(("replace_the_board", "Buy a new board.")),  # not in the knowledge base
        answer(("tds_probe_dry", "It has read 350 for days.")),  # invented number
        answer(("ph_calibration", "Recalibrate pH.")),  # a real entry, but not for this case
        "not json",
    ],
)
def test_anything_outside_the_knowledge_base_falls_back_to_its_order(conn, tds_case, bad):
    checklist = make_checklist(
        tds_case, KB, client=ScriptedClient([bad, bad]), conn=conn, now_ts=T0
    )
    assert checklist.source == "template"
    assert [e.id for e in checklist.items] == [e.id for e in candidates(tds_case, KB)]


def test_without_an_llm_the_knowledge_base_order_is_used(conn, tds_case):
    checklist = make_checklist(tds_case, KB, client=None, conn=conn, now_ts=T0)
    assert checklist.source == "template" and checklist.reasons == {}


def test_rendered_checklist_uses_the_knowledge_base_text(conn, tds_case):
    checklist = make_checklist(tds_case, KB, client=None, conn=conn, now_ts=T0)
    text = render_checklist(checklist, entry_id=7)
    assert text.startswith("[MAINTENANCE] Sensor check: TDS on jd-node-01")
    for entry in checklist.items:
        assert entry.title in text and all(step in text for step in entry.steps)
    assert "flatline" in text and "maintenance log entry #7" in text


# --- the maintenance log (P-25) --------------------------------------------------------------


def test_maintenance_log_records_and_closes_entries(conn, tds_case):
    checklist = make_checklist(tds_case, KB, client=None, conn=conn, now_ts=T0)
    entry_id = log_checklist(conn, checklist, ts=T0)
    (row,) = list_entries(conn, DEVICE)
    assert (row["id"], row["sensor"], row["status"], row["source"]) == (
        entry_id,
        "tds",
        "open",
        "template",
    )
    assert "flatline" in row["symptoms"] and row["checklist"][0] == "tds_probe_dry"
    assert mark_done(conn, entry_id, note="Probe was out of the water.", done_by="Asha", ts=T0 + 60)
    (row,) = list_entries(conn, DEVICE)
    assert (row["status"], row["note"], row["done_by"]) == (
        "done",
        "Probe was out of the water.",
        "Asha",
    )
    assert mark_done(conn, 999, note="x", done_by="y", ts=T0) is False


# --- with the alert engine (§9.3 MAINTENANCE: "Sensor-health checklist (G5)", admins only) ---


def engine_run(conn, now_ts, **extra):
    channel = FakeChannel()
    sent = asyncio.run(
        process_device(
            conn,
            DEVICE,
            PILOT,
            now_ts,
            channel=channel,
            settings=LIVE,
            thresholds=TH,
            limits=LIMITS,
            admins=("900",),
            test_group=None,
            source="synthetic",
            sleep=no_sleep,
            **extra,
        )
    )
    return [d.rule_id for d in sent], channel.sent


def resident(conn):
    subs.upsert_subscriber(conn, "1", area_id=AREA, language="en", consent_ts=T0)
    conn.commit()


def test_a_data_gap_alert_carries_the_node_checklist(conn):
    resident(conn)
    last = run(conn, 3)
    client = ScriptedClient(
        [
            answer(
                ("node_wifi", "No reading for 33 minutes."), ("node_power", "The node may be off.")
            )
        ]
    )
    rules, sent = engine_run(conn, last + 2000, llm_client=client)
    assert rules == ["data_gap"]
    assert [chat for chat, _, _ in sent] == ["900"]  # one message, admins only
    text = sent[0][1]
    assert text.startswith("[MAINTENANCE]") and "Sensor check: Node on jd-node-01" in text
    assert text.index("Node not on Wi-Fi") < text.index("Node without power")
    (entry,) = list_entries(conn, DEVICE)
    assert (entry["sensor"], entry["source"]) == ("node", "llm")
    assert f"maintenance log entry #{entry['id']}" in text


def test_a_sensor_health_warning_sends_the_checklist_to_admins_only(conn):
    resident(conn)
    last = run(conn, 50)
    last = run(conn, 20, start=last + STEP, tds=0.0, flag=int(QualityFlag.TDS_FLATLINE))
    calibrated(conn, last)
    rules, sent = engine_run(conn, last + 30)
    assert rules == ["sensor_health:tds:2026-10-31"]
    to_resident = [text for chat, text, _ in sent if chat == "1"]
    to_admin = [text for chat, text, _ in sent if chat == "900"]
    assert len(to_resident) == 1 and "Try in this order" not in to_resident[0]
    assert len(to_admin) == 2 and to_admin[1].startswith("[MAINTENANCE] Sensor check: TDS")
    logged = [r[0] for r in conn.execute("SELECT rule_id FROM alerts_log ORDER BY id")]
    assert logged == ["sensor_health:tds:2026-10-31", "checklist:tds"]
    assert [e["sensor"] for e in list_entries(conn, DEVICE)] == ["tds"]


def test_water_quality_alerts_carry_no_checklist(conn):
    resident(conn)
    last = run(conn, 3, ph=5.8)
    rules, sent = engine_run(conn, last + 30)
    assert rules == ["exceeded:ph"]
    assert not any("Try in this order" in text for _, text, _ in sent)
    assert list_entries(conn) == []
