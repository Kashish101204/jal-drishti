"""IS 10500 compliance engine tests (F07, blueprint §6.1; P-12 list, P-13 flag rules).

Expected statuses are worked out by hand from the limits in config/limits_is10500.json.
"""

import pytest

from backend import store
from backend.compliance.engine import VERDICT_TEXT, assess, status_for
from backend.compliance.limits import load_limits
from backend.ingest.records import RawReading
from backend.pipeline import ProcessingPipeline
from backend.qc.thresholds import load_thresholds
from backend.structured_result import Limit, ParameterStatus, StructuredResult, Verdict
from backend.structured_result import QualityFlag as Q

LIMITS = load_limits()
A, P, E, C = (
    ParameterStatus.ACCEPTABLE,
    ParameterStatus.PERMISSIBLE_ONLY,
    ParameterStatus.EXCEEDED,
    ParameterStatus.CANNOT_ASSESS,
)


def statuses(outcome) -> dict:
    return {row.parameter.value: row.status for row in outcome.rows}


def notes(outcome) -> dict:
    return {row.parameter.value: row.note or "" for row in outcome.rows}


# --- the limits file -----------------------------------------------------------


def test_limits_match_blueprint_6_1():
    ph, tds, turb = (LIMITS.parameters[p] for p in ("ph", "tds", "turbidity"))
    assert (ph.acceptable, ph.permissible) == (Limit(min=6.5, max=8.5), None)  # no relaxation
    assert (tds.acceptable.max, tds.permissible.max) == (500, 2000)
    assert (turb.acceptable.max, turb.permissible.max) == (1, 5)
    assert LIMITS.standard == "IS 10500:2012"
    assert isinstance(LIMITS.verified_against_standard, bool)  # flipped to true after HT-18


def test_not_assessed_list_built_from_is10500():
    """P-12: full list; bacteria included; the non-IS 'organic carbon' dropped."""
    items = LIMITS.not_assessed_list()
    for must in (
        "E. coli",
        "total coliform bacteria",
        "total hardness",
        "chloride",
        "sulphate",
        "fluoride",
        "nitrate",
        "total arsenic",
        "lead",
        "trihalomethanes",
    ):
        assert must in items
    assert "organic carbon" not in items
    assert len(items) == len(set(items))
    assert not {"ph", "tds", "turbidity", "temperature"} & {i.lower() for i in items}


# --- status boundaries (inclusive limits) -----------------------------------------


@pytest.mark.parametrize(
    "parameter, value, expected",
    [
        ("ph", 6.5, A),
        ("ph", 8.5, A),
        ("ph", 7.0, A),
        ("ph", 6.49, E),
        ("ph", 8.51, E),
        ("tds", 500.0, A),
        ("tds", 500.1, P),
        ("tds", 2000.0, P),
        ("tds", 2000.1, E),
        ("turbidity", 1.0, A),
        ("turbidity", 1.01, P),
        ("turbidity", 5.0, P),
        ("turbidity", 5.01, E),
    ],
)
def test_status_boundaries(parameter, value, expected):
    lim = LIMITS.parameters[parameter]
    assert status_for(value, lim.acceptable, lim.permissible) == expected


# --- the blueprint §6.1 worked example ----------------------------------------------


def test_blueprint_worked_example():
    """pH 6.40 EXCEEDED, TDS 920 PERMISSIBLE_ONLY, turbidity 6.5 relative -> cannot assess."""
    out = assess(ph=6.40, tds_ppm=920.0, turb_ntu_est=None, quality_flag=0, limits=LIMITS)
    assert statuses(out) == {"ph": E, "tds": P, "turbidity": C}
    assert out.verdict == Verdict.EXCEEDED
    assert "relative scale" in notes(out)["turbidity"]
    assert out.not_assessed == LIMITS.not_assessed_list()


def test_worked_example_if_turbidity_were_calibrated():
    """§6.1: 'turbidity would exceed 5 NTU if it were calibrated NTU'."""
    out = assess(ph=6.40, tds_ppm=920.0, turb_ntu_est=6.5, quality_flag=0, limits=LIMITS)
    assert statuses(out)["turbidity"] == E


def test_acceptable_water_with_relative_turbidity():
    out = assess(ph=7.2, tds_ppm=300.0, turb_ntu_est=None, quality_flag=0, limits=LIMITS)
    assert out.verdict == Verdict.ACCEPTABLE  # turbidity cannot assess: neither better nor worse


# --- P-13: invalid -> cannot assess; suspect -> judged and labelled ------------------


def test_physically_impossible_value_is_not_exceeded_but_unassessable():
    out = assess(
        ph=15.2,
        tds_ppm=300.0,
        turb_ntu_est=None,
        quality_flag=int(Q.PH_OUT_OF_RANGE),
        limits=LIMITS,
    )
    assert statuses(out)["ph"] == C
    assert "PH_OUT_OF_RANGE" in notes(out)["ph"]
    assert out.verdict == Verdict.ACCEPTABLE  # only TDS could be judged, and it is fine


def test_adc_saturation_makes_every_analog_value_unassessable():
    out = assess(
        ph=7.0, tds_ppm=300.0, turb_ntu_est=0.5, quality_flag=int(Q.ADC_SATURATED), limits=LIMITS
    )
    assert statuses(out) == {"ph": C, "tds": C, "turbidity": C}
    assert out.verdict == Verdict.NOT_ASSESSABLE  # P-1


def test_extrapolated_ntu_is_unassessable():
    flag = int(Q.TURBIDITY_NTU_EXTRAPOLATED)
    out = assess(ph=7.0, tds_ppm=300.0, turb_ntu_est=0.2, quality_flag=flag, limits=LIMITS)
    assert statuses(out)["turbidity"] == C
    assert "outside the calibrated range" in notes(out)["turbidity"]


@pytest.mark.parametrize(
    "flag, expected_note", [(Q.TDS_SPIKE, "TDS_SPIKE"), (Q.TDS_UNCORRECTED, "TDS_UNCORRECTED")]
)
def test_suspect_value_is_judged_and_labelled(flag, expected_note):
    out = assess(ph=7.0, tds_ppm=920.0, turb_ntu_est=None, quality_flag=int(flag), limits=LIMITS)
    assert statuses(out)["tds"] == P
    assert expected_note in notes(out)["tds"]


def test_a_tds_problem_never_changes_the_ph_row():
    out = assess(
        ph=6.40,
        tds_ppm=-5.0,
        turb_ntu_est=None,
        quality_flag=int(Q.TDS_OUT_OF_RANGE),
        limits=LIMITS,
    )
    assert statuses(out) == {"ph": E, "tds": C, "turbidity": C}
    assert out.verdict == Verdict.EXCEEDED


# --- fits the structured result (F03) --------------------------------------------------


def test_outcome_builds_a_valid_structured_result():
    from backend.structured_result import Reading, TimeWindow

    reading = Reading(ts=1_000, ph=6.40, tds_ppm=920.0, temp_c=29.0, turb_rel=6.5)
    out = assess(ph=6.40, tds_ppm=920.0, turb_ntu_est=None, quality_flag=0, limits=LIMITS)
    result = StructuredResult(
        source="synthetic",
        device_id="jd-node-01",
        area_id="area-01",
        generated_at=1_001,
        window=TimeWindow(start_ts=1_000, end_ts=1_000),
        reading=reading,
        limits_version=out.limits_version,
        compliance=out.rows,
        verdict=out.verdict,
        not_assessed=out.not_assessed,
    )
    assert result.verdict == Verdict.EXCEEDED  # the schema's own worst-of check agrees


# --- verdict sentences -----------------------------------------------------------------


def test_one_sentence_per_verdict_and_none_says_safe():
    assert set(VERDICT_TEXT) == set(Verdict)
    for text in VERDICT_TEXT.values():
        assert "safe" not in text.lower()  # §8.2 rule 3 starts here
        assert "IS 10500" in text and "laboratory" in text


# --- pipeline writes the compliance table ---------------------------------------------


def test_pipeline_writes_three_compliance_rows_per_reading():
    conn = store.connect(":memory:")
    rows = [
        RawReading(
            "jd-node-01",
            1_793_340_000 + 60 * i,
            7.0,
            1000.0 + (2 if i % 2 else -2),
            0.0,
            800.0 + (1 if i % 2 else -1),
            25.0,
            3.0 + (0.1 if i % 2 else -0.1),
            2900.0,
            0,
        )
        for i in range(5)
    ]
    store.insert_raw_readings(conn, rows, ingested_at=1)
    conn.commit()
    ProcessingPipeline(conn, load_thresholds()).process("jd-node-01", 0)
    got = conn.execute(
        "SELECT parameter, status, overall_verdict FROM compliance WHERE ts = ?", (rows[0].ts,)
    ).fetchall()
    assert {(r[0], r[1]) for r in got} == {
        ("ph", "ACCEPTABLE"),
        ("tds", "ACCEPTABLE"),
        ("turbidity", "CANNOT_ASSESS"),
    }
    assert {r[2] for r in got} == {"ACCEPTABLE"}
    assert conn.execute("SELECT COUNT(*) FROM compliance").fetchone()[0] == 15


def test_published_example_matches_the_engine():
    """docs/schema/structured_result.example.json must show exactly what the engine produces."""
    import json
    from pathlib import Path

    path = (
        Path(__file__).resolve().parent.parent
        / "docs"
        / "schema"
        / "structured_result.example.json"
    )
    example = StructuredResult.model_validate(json.loads(path.read_text(encoding="utf-8")))
    r = example.reading
    out = assess(r.ph, r.tds_ppm, r.turb_ntu_est, r.quality_flag, LIMITS)
    assert (example.compliance, example.verdict, example.not_assessed) == (
        out.rows,
        out.verdict,
        out.not_assessed,
    )
    assert example.limits_version == LIMITS.version
