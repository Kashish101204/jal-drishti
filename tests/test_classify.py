"""Rule-based pollution class (F13, blueprint §7.2, P-22). Written before the code.

The class is derived from the IS 10500 verdict first and the WQI class second. It is advisory, for
analytics and as the label generator for ML; it never replaces the verdict (§7.2 safety rule).
"""

from pathlib import Path

import pytest

from backend import store
from backend.ml.classify.rules import (
    CLASS_NOTE,
    NOT_CLASSIFIED,
    class_counts,
    class_series,
    classify,
    classify_result,
    training_labels,
)
from backend.ml.classify.rules import PollutionClass as C
from backend.structured_result import QualityFlag
from backend.structured_result import Verdict as V
from backend.structured_result import WQIClass as W
from tests.alert_helpers import DEVICE, STEP, T0, add, run
from tests.genai_helpers import SCENARIOS, make_result


@pytest.mark.parametrize(
    "verdict, wqi_class, expected",
    [
        (V.ACCEPTABLE, W.EXCELLENT, C.SAFE),
        (V.ACCEPTABLE, W.GOOD, C.SAFE),
        (V.ACCEPTABLE, None, C.SAFE),  # WQI not computable (e.g. TDS uncorrected): verdict decides
        (V.ACCEPTABLE, W.POOR, C.MARGINAL),
        (V.ACCEPTABLE, W.VERY_POOR, C.MARGINAL),
        (V.PERMISSIBLE_ONLY, W.EXCELLENT, C.MARGINAL),
        (V.PERMISSIBLE_ONLY, None, C.MARGINAL),
        (V.PERMISSIBLE_ONLY, W.UNFIT, C.MARGINAL),
        (V.EXCEEDED, W.GOOD, C.POLLUTED),  # the WQI can never make EXCEEDED look better
        (V.EXCEEDED, W.VERY_POOR, C.POLLUTED),
        (V.EXCEEDED, None, C.POLLUTED),
        (V.EXCEEDED, W.UNFIT, C.UNSAFE),
        (V.NOT_ASSESSABLE, None, None),  # never a default class (as P-1 for the verdict)
        (V.NOT_ASSESSABLE, W.GOOD, None),
    ],
)
def test_p22_mapping(verdict, wqi_class, expected):
    assert classify(verdict, wqi_class) is expected


def test_values_as_stored_in_the_database_are_accepted():
    assert classify("EXCEEDED", "Unfit for drinking") is C.UNSAFE
    assert classify("ACCEPTABLE", "Good") is C.SAFE


@pytest.mark.parametrize("verdict, wqi_class", [("SAFE", None), ("ACCEPTABLE", "Great")])
def test_unknown_values_are_refused(verdict, wqi_class):
    with pytest.raises(ValueError):
        classify(verdict, wqi_class)


def test_p14_example_wqi_good_but_verdict_exceeded_is_polluted():
    result = make_result(ph=6.40, tds_ppm=920.0)  # P-14: WQI 42.4 "Good", verdict EXCEEDED
    assert result.verdict == V.EXCEEDED and result.wqi.wqi_class == W.GOOD
    assert classify_result(result) is C.POLLUTED


def test_a_result_that_cannot_be_judged_has_no_class():
    assert classify_result(make_result(**SCENARIOS["NOT_ASSESSABLE"])) is None


def test_the_note_limits_what_safe_means():
    assert "measured parameters" in CLASS_NOTE and "not" in CLASS_NOTE
    assert "IS 10500 verdict" in CLASS_NOTE


# --- label generator over the store (§7.2 "also the label generator") --------------------------


@pytest.fixture
def conn():
    connection = store.connect(":memory:")
    yield connection
    connection.close()


def test_class_series_uses_the_stored_verdict_and_wqi_class(conn):
    last = run(conn, 3)  # ACCEPTABLE
    store.upsert_wqi(conn, DEVICE, T0, 60.0, "Poor")  # first reading: ACCEPTABLE but WQI Poor
    conn.commit()
    add(conn, last + STEP, tds=900)  # PERMISSIBLE_ONLY
    add(conn, last + 2 * STEP, ph=5.8)  # EXCEEDED
    add(conn, last + 3 * STEP, flag=int(QualityFlag.ADC_SATURATED))  # NOT_ASSESSABLE
    series = class_series(conn, DEVICE, T0 - 1, last + 3 * STEP)
    assert [c for _, c, _ in series] == [C.MARGINAL, C.SAFE, C.SAFE, C.MARGINAL, C.POLLUTED, None]
    assert class_counts(series) == {
        "Safe": 2,
        "Marginal": 2,
        "Polluted": 1,
        "Unsafe": 0,
        NOT_CLASSIFIED: 1,
    }


def test_training_labels_leave_out_flagged_and_unclassified_readings(conn):
    last = run(conn, 3)
    add(conn, last + STEP, ph=5.8, flag=int(QualityFlag.PH_SPIKE))  # §5.2: no ML training
    add(conn, last + 2 * STEP, flag=int(QualityFlag.ADC_SATURATED))  # no class
    labels = training_labels(conn, DEVICE, T0 - 1, last + 2 * STEP)
    assert [ts for ts, _ in labels] == [T0, T0 + STEP, T0 + 2 * STEP]
    assert {c for _, c in labels} == {C.SAFE}


def test_the_class_never_reaches_residents():
    """§7.2 safety rule (P-22): Telegram, alerts and GenAI text never use the class."""
    root = Path(__file__).resolve().parents[1]
    for folder in ("backend/alerts", "backend/genai", "bot"):
        for path in (root / folder).rglob("*.py"):
            assert "backend.ml.classify" not in path.read_text(encoding="utf-8"), path
