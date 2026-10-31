"""The whitelisted assistant tools (F17, blueprint §8.3). Written before the code.

"The model does not read the database. It calls whitelisted functions" whose arguments the backend
validates. SYNTHETIC readings (tests/alert_helpers.py).
"""

import json

import pytest

from backend import store
from backend.genai.client import ToolCall
from backend.genai.tools import TOOL_NAMES, ToolContext, run_tool, tool_specs
from backend.qc.thresholds import load_thresholds
from backend.results import Area
from backend.structured_result import Event, QualityFlag
from tests.alert_helpers import AREA, DEVICE, STEP, T0, add, run


@pytest.fixture
def ctx():
    conn = store.connect(":memory:")
    run(conn, 30)
    yield ToolContext(
        conn=conn,
        device_id=DEVICE,
        devices=(DEVICE,),
        area=Area(AREA, "Test tank", (DEVICE,)),
        source="synthetic",
        thresholds=load_thresholds(),
    )
    conn.close()


def call(ctx, name, **arguments):
    result = run_tool(ToolCall("c1", name, arguments), ctx)
    return json.loads(result.content), result.is_error


def test_exactly_the_blueprint_tools_with_strict_schemas():
    specs = tool_specs((DEVICE,))
    assert (
        [s.name for s in specs]
        == list(TOOL_NAMES)
        == [
            "get_latest",
            "get_trend",
            "check_compliance",
            "get_events",
            "get_forecast",
            "get_sensor_health",
            "search_guidelines",
        ]
    )
    for s in specs:
        schema = s.parameters
        assert schema["type"] == "object" and schema["additionalProperties"] is False
        assert set(schema["required"]) == set(schema["properties"])  # strict tool use


def test_get_latest(ctx):
    data, error = call(ctx, "get_latest", device_id=DEVICE)
    assert not error and data["verdict"] == "ACCEPTABLE"
    assert data["readings"]["ph"] == 7.5 and data["readings"]["tds_mg_l"] == 200
    assert "IST" in data["reading_time"] and data["data_source"] == "synthetic"


def test_check_compliance_includes_the_lab_list(ctx):
    data, _ = call(ctx, "check_compliance", device_id=DEVICE)
    assert [r["parameter"] for r in data["compliance"]] == ["pH", "TDS", "turbidity"]
    assert "E. coli" in data["not_assessed"]


def test_get_trend_gives_stats_and_slope_of_clean_readings(ctx):
    last = T0 + STEP * 29
    for i in range(1, 61):  # TDS rising 1 mg/L a minute for an hour
        add(ctx.conn, last + STEP * i, tds=200.0 + i)
    add(ctx.conn, last + STEP * 61, tds=900.0, flag=int(QualityFlag.TDS_SPIKE))  # left out
    data, error = call(ctx, "get_trend", parameter="tds_ppm", hours=1)
    # the hour ends at the newest (flagged) reading, so it holds 59 clean rising readings
    assert not error and data["readings"] == 59 and data["max"] == 260
    assert data["slope_per_hour"] == pytest.approx(60, abs=1)


@pytest.mark.parametrize(
    "name, arguments, word",
    [
        ("get_trend", {"parameter": "tds_ppm", "hours": 1000}, "hours"),
        ("get_trend", {"parameter": "cod", "hours": 2}, "parameter"),
        ("get_latest", {"device_id": "someone-else"}, "device"),
        ("get_latest", {"device_id": DEVICE, "sql": "DROP TABLE"}, "sql"),
        ("read_database", {}, "unknown tool"),
    ],
)
def test_arguments_are_validated(ctx, name, arguments, word):
    data, error = call(ctx, name, **arguments)
    assert error and word in data["error"]


def test_get_events(ctx):
    store.replace_events(
        ctx.conn,
        DEVICE,
        0,
        [
            Event(
                type="change-point",
                ts_start=T0 + 600,
                ts_end=T0 + 1200,
                parameters=("tds_ppm",),
                severity="high",
                cause_category="Dissolved-salt input (saline or industrial discharge, "
                "groundwater mixing)",
                cause_confidence="medium",
                explanation="x",
            )
        ],
    )
    ctx.conn.commit()
    data, _ = call(ctx, "get_events", hours=24)
    (event,) = data["events"]
    assert event["likely_cause"].startswith("Dissolved-salt") and event["confidence"] == "medium"


def test_get_sensor_health(ctx):
    last = T0 + STEP * 29
    for i in range(1, 11):
        add(ctx.conn, last + STEP * i, flag=int(QualityFlag.PH_FLATLINE))
    data, _ = call(ctx, "get_sensor_health")
    ph = next(s for s in data["sensors"] if s["sensor"] == "ph")
    assert ph["readings"] == 40 and ph["flagged_percent"] == 25 and ph["health_score"] == 75


@pytest.mark.parametrize(
    "name, arguments",
    [
        ("get_forecast", {"parameter": "tds_ppm", "horizon_hours": 6}),
        ("search_guidelines", {"query": "What does high TDS mean?"}),
    ],
)
def test_tools_of_features_not_built_say_so(ctx, name, arguments):
    data, error = call(ctx, name, **arguments)
    assert not error and data["available"] is False and "not" in data["reason"]


def test_no_data_is_reported_not_invented():
    conn = store.connect(":memory:")
    empty = ToolContext(
        conn=conn,
        device_id=DEVICE,
        devices=(DEVICE,),
        area=Area(AREA, "Test tank", (DEVICE,)),
        source="real",
        thresholds=load_thresholds(),
    )
    data, error = call(empty, "get_latest", device_id=DEVICE)
    assert not error and data["available"] is False
