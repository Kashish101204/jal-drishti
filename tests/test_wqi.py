"""Reduced-parameter WQI tests (F08, §6.2 with the P-14 fixes and the P-15 strict flag rule).

Hand-worked numbers use Si = acceptable limit (pH 8.5, TDS 500, turbidity 1 NTU), Videal = 7 for pH
and 0 for the rest, and Qi = 100 x |Vi - Videal| / (Si - Videal).
"""

import pytest

from backend import store
from backend.calibration.history import save_calibration
from backend.calibration.tds import fit_tds, tds_polynomial_ppm
from backend.compliance.limits import load_limits
from backend.ingest.records import RawReading
from backend.pipeline import ProcessingPipeline
from backend.qc.thresholds import load_thresholds
from backend.structured_result import (
    Parameter,
    Reading,
    StructuredResult,
    TimeWindow,
    WQIClass,
)
from backend.structured_result import QualityFlag as Q
from backend.wqi.index import (
    WQI_NOTE,
    compute_wqi,
    rolling_24h_average,
    sub_index,
    wqi_class,
)

LIMITS = load_limits()
PH, TDS, TURB = Parameter.PH, Parameter.TDS, Parameter.TURBIDITY
approx = pytest.approx


# --- sub-index (P-14: absolute deviation) -------------------------------------------


@pytest.mark.parametrize(
    "value, ideal, si, expected",
    [
        (6.4, 7.0, 8.5, 40.0),  # 100 x 0.6 / 1.5; as written in §6.2 this was -40
        (7.6, 7.0, 8.5, 40.0),  # symmetric: acidic is no longer "better"
        (7.0, 7.0, 8.5, 0.0),
        (920.0, 0.0, 500.0, 184.0),
        (0.0, 0.0, 500.0, 0.0),
    ],
)
def test_sub_index(value, ideal, si, expected):
    assert sub_index(value, ideal, si) == approx(expected)


# --- class bands (P-14: no gaps) ------------------------------------------------------


@pytest.mark.parametrize(
    "value, expected",
    [
        (0.0, WQIClass.EXCELLENT),
        (25.0, WQIClass.EXCELLENT),
        (25.01, WQIClass.GOOD),
        (50.0, WQIClass.GOOD),
        (50.5, WQIClass.POOR),
        (75.0, WQIClass.POOR),
        (75.2, WQIClass.VERY_POOR),
        (100.0, WQIClass.VERY_POOR),
        (100.01, WQIClass.UNFIT),
    ],
)
def test_class_bands(value, expected):
    assert wqi_class(value) == expected


# --- hand-computed WQIs ---------------------------------------------------------------


def test_blueprint_example_two_parameters():
    """pH 6.40, TDS 920 (both treated as unflagged here).

    K = 1 / (1/8.5 + 1/500) = 8.357915 ; W_pH = 0.983284 ; W_TDS = 0.016716
    WQI = 40 x 0.983284 + 184 x 0.016716 = 42.407 -> Good.
    NOTE: the IS 10500 verdict for this water is EXCEEDED. This weighting is why every output must
    show the verdict first (P-14).
    """
    result = compute_wqi({PH: 6.40, TDS: 920.0, TURB: None}, quality_flag=0, limits=LIMITS)
    assert result.computable and result.parameters_used == (PH, TDS)
    assert result.value == approx(42.407, abs=1e-3)
    assert result.wqi_class == WQIClass.GOOD


def test_three_parameters():
    # Q = 40, 50, 50 ; K = 0.893139 ; W = 0.105075, 0.001786, 0.893139 ; WQI = 48.949
    result = compute_wqi({PH: 7.6, TDS: 250.0, TURB: 0.5}, quality_flag=0, limits=LIMITS)
    assert result.value == approx(48.949, abs=1e-3)
    assert result.parameters_used == (PH, TDS, TURB)


def test_acidic_water_scores_worse_than_neutral_water():
    neutral = compute_wqi({PH: 7.0, TDS: 300.0, TURB: None}, 0, LIMITS).value
    acidic = compute_wqi({PH: 5.0, TDS: 300.0, TURB: None}, 0, LIMITS).value
    assert acidic > neutral


def test_never_negative():
    for tenth in range(0, 141):
        assert compute_wqi({PH: tenth / 10, TDS: 300.0, TURB: None}, 0, LIMITS).value >= 0


def test_label_is_always_reduced_parameter():
    assert (
        compute_wqi({PH: 7.0, TDS: 300.0, TURB: None}, 0, LIMITS).label == "reduced-parameter WQI"
    )


# --- only usable parameters; not computable below 2 (P-14, P-15 strict) ---------------


def test_uncorrected_tds_is_excluded_so_wqi_is_not_computable():
    result = compute_wqi({PH: 7.0, TDS: 300.0, TURB: None}, int(Q.TDS_UNCORRECTED), LIMITS)
    assert result.computable is False and result.value is None and result.wqi_class is None
    assert "TDS_UNCORRECTED" in result.reason and "fewer than 2" in result.reason
    assert "no NTU calibration" in result.reason


def test_a_flagged_ph_is_excluded():
    result = compute_wqi({PH: 9.9, TDS: 300.0, TURB: 0.5}, int(Q.PH_SPIKE), LIMITS)
    assert result.parameters_used == (TDS, TURB)


def test_result_fits_the_structured_result_schema():
    wqi = compute_wqi({PH: 6.40, TDS: 920.0, TURB: None}, 0, LIMITS)
    from backend.compliance.engine import assess

    out = assess(6.40, 920.0, None, 0, LIMITS)
    StructuredResult(
        source="synthetic",
        device_id="d",
        area_id="a",
        generated_at=2,
        window=TimeWindow(start_ts=1, end_ts=1),
        reading=Reading(ts=1, ph=6.40, tds_ppm=920.0, temp_c=29.0, turb_rel=6.5),
        limits_version=out.limits_version,
        compliance=out.rows,
        verdict=out.verdict,
        not_assessed=out.not_assessed,
        wqi=wqi,
    )


def test_output_rule_text():
    """P-14: outputs never show the WQI without saying it does not replace the verdict."""
    assert "does not replace" in WQI_NOTE and "IS 10500 verdict" in WQI_NOTE


# --- rolling 24-hour average (§6.2) ---------------------------------------------------


def test_rolling_24h_average():
    conn = store.connect(":memory:")
    now = 1_793_340_000
    for ts, value in [(now - 90_000, 99.0), (now - 3_600, 30.0), (now - 60, None), (now, 40.0)]:
        store.upsert_wqi(conn, "d", ts, value, None if value is None else "Good")
    assert rolling_24h_average(conn, "d", now) == approx(
        35.0
    )  # (30 + 40) / 2; old and NULL ignored
    assert rolling_24h_average(conn, "other", now) is None


# --- in the pipeline --------------------------------------------------------------------


def _raw(i: int) -> RawReading:
    return RawReading(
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


def test_pipeline_wqi_not_computable_until_tds_is_calibrated_then_computed():
    conn = store.connect(":memory:")
    store.insert_raw_readings(conn, [_raw(i) for i in range(5)], ingested_at=1)
    conn.commit()
    pipeline = ProcessingPipeline(conn, load_thresholds())
    pipeline.process("jd-node-01", 0)
    assert {r[0] for r in conn.execute("SELECT wqi FROM wqi")} == {None}  # P-15 strict

    points = [(mv, 25.0, 1.1 * tds_polynomial_ppm(mv, 25.0)[0]) for mv in (300.0, 1500.0)]
    save_calibration(
        conn, "jd-node-01", fit_tds(points), ts=1, reference_values=[], operator="test"
    )
    pipeline.process("jd-node-01", 0)
    rows = conn.execute("SELECT wqi, wqi_class FROM wqi").fetchall()
    assert len(rows) == 5 and all(r[0] is not None for r in rows)  # pH + TDS now usable
