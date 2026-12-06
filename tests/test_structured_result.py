"""Tests for the structured result schema (F03, blueprint §2 and §8.2).

Written before the schema itself (project rules §5). Each test pins one rule that keeps the
structured result the single, trustworthy source of truth for every output.

Most tests start from the example in docs/schema/structured_result.example.json (synthetic,
built from the blueprint §6.1 worked example), change one thing, and check the outcome.
"""

import copy
import json
import math
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.structured_result import (
    SCHEMA_VERSION,
    ParameterStatus,
    Reading,
    StructuredResult,
    Verdict,
    overall_verdict,
)
from scripts.export_schema import render_json_schema

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_PATH = ROOT / "docs" / "schema" / "structured_result.example.json"
SCHEMA_PATH = ROOT / "docs" / "schema" / "structured_result.schema.json"


@pytest.fixture
def example() -> dict:
    return json.loads(EXAMPLE_PATH.read_text(encoding="utf-8"))


def _row(data: dict, parameter: str) -> dict:
    return next(r for r in data["compliance"] if r["parameter"] == parameter)


def _invalid(data: dict, match: str) -> None:
    with pytest.raises(ValidationError, match=match):
        StructuredResult.model_validate(data)


# ---------------------------------------------------------------------------
# The example and the blueprint §6.1 worked example
# ---------------------------------------------------------------------------


def test_example_validates_and_is_labelled_synthetic(example: dict):
    result = StructuredResult.model_validate(example)
    assert result.schema_version == SCHEMA_VERSION == "1.1.0"
    assert result.source == "synthetic"  # project rules §8: synthetic data is always labelled


def test_blueprint_worked_example_verdict(example: dict):
    """§6.1: pH 6.40 EXCEEDED, TDS 920 PERMISSIBLE_ONLY, relative turbidity -> overall EXCEEDED."""
    result = StructuredResult.model_validate(example)
    status = {row.parameter: row.status for row in result.compliance}
    assert result.reading.ph == 6.40 and result.reading.tds_ppm == 920
    assert status == {
        "ph": ParameterStatus.EXCEEDED,
        "tds": ParameterStatus.PERMISSIBLE_ONLY,
        "turbidity": ParameterStatus.CANNOT_ASSESS,
    }
    assert result.verdict == Verdict.EXCEEDED
    assert len(result.not_assessed) > 0


def test_json_round_trip_is_lossless(example: dict):
    result = StructuredResult.model_validate(example)
    again = StructuredResult.model_validate_json(result.model_dump_json())
    assert again == result


# ---------------------------------------------------------------------------
# Overall verdict = worst of the per-parameter statuses (§6.1) + P-1
# ---------------------------------------------------------------------------

A, P, E, C = (
    ParameterStatus.ACCEPTABLE,
    ParameterStatus.PERMISSIBLE_ONLY,
    ParameterStatus.EXCEEDED,
    ParameterStatus.CANNOT_ASSESS,
)


@pytest.mark.parametrize(
    "statuses, expected",
    [
        ([A], Verdict.ACCEPTABLE),
        ([A, P], Verdict.PERMISSIBLE_ONLY),
        ([A, P, E], Verdict.EXCEEDED),
        ([E, C], Verdict.EXCEEDED),
        ([A, C], Verdict.ACCEPTABLE),
        ([C, C], Verdict.NOT_ASSESSABLE),  # P-1: nothing could be assessed
        ([], Verdict.NOT_ASSESSABLE),  # P-1
    ],
)
def test_overall_verdict(statuses, expected):
    assert overall_verdict(statuses) == expected


def test_softened_verdict_is_rejected(example: dict):
    """No later stage (ML, GenAI) can soften the verdict without changing the table."""
    example["verdict"] = "PERMISSIBLE_ONLY"
    _invalid(example, "verdict")


def test_acceptable_verdict_with_nothing_assessed_is_rejected(example: dict):
    for row in example["compliance"]:
        row["status"] = "CANNOT_ASSESS"
        row["value"] = None
    example["verdict"] = "ACCEPTABLE"
    _invalid(example, "verdict")
    example["verdict"] = "NOT_ASSESSABLE"
    assert StructuredResult.model_validate(example).verdict == Verdict.NOT_ASSESSABLE


# ---------------------------------------------------------------------------
# Every compliance number traces back to the reading (project rules §2)
# ---------------------------------------------------------------------------


def test_compliance_value_must_equal_reading(example: dict):
    _row(example, "ph")["value"] = 6.5  # e.g. a "rounded" value that hides the exceedance
    _invalid(example, "must equal")


def test_assessed_status_needs_a_reading(example: dict):
    example["reading"]["tds_ppm"] = None
    _invalid(example, "must equal")


def test_uncalibrated_turbidity_cannot_be_assessed(example: dict):
    """§6.1: relative turbidity has no IS 10500 status until it is calibrated to NTU."""
    turb = _row(example, "turbidity")
    turb["status"] = "ACCEPTABLE"
    turb["value"] = example["reading"]["turb_rel"]
    _invalid(example, "must equal")


def test_calibrated_turbidity_can_be_assessed(example: dict):
    example["reading"]["turb_ntu_est"] = 6.5
    turb = _row(example, "turbidity")
    turb["status"] = "EXCEEDED"
    turb["value"] = 6.5
    assert StructuredResult.model_validate(example).verdict == Verdict.EXCEEDED


def test_duplicate_compliance_rows_rejected(example: dict):
    example["compliance"].append(copy.deepcopy(_row(example, "ph")))
    _invalid(example, "duplicate")


# ---------------------------------------------------------------------------
# Never invent a measurement (project rules §2, blueprint §1.2)
# ---------------------------------------------------------------------------


def test_not_assessed_list_is_never_empty(example: dict):
    example["not_assessed"] = []
    _invalid(example, "not_assessed")


def test_measured_parameter_cannot_be_listed_as_not_assessed(example: dict):
    example["not_assessed"].append("ph")
    _invalid(example, "not_assessed")


def test_unknown_field_is_rejected(example: dict):
    example["cod_mg_l"] = 12.0  # an invented measurement smuggled into the result
    _invalid(example, "cod_mg_l")


def test_unknown_derived_quantity_is_rejected(example: dict):
    example["derived"][0]["name"] = "do_estimate_mg_l"  # §5.3: DO cannot be estimated
    _invalid(example, "name")


def test_derived_value_needs_basis_and_limitation(example: dict):
    example["derived"][0]["limitation"] = ""
    _invalid(example, "limitation")


# ---------------------------------------------------------------------------
# Data integrity
# ---------------------------------------------------------------------------


def test_result_is_read_only(example: dict):
    result = StructuredResult.model_validate(example)
    with pytest.raises(ValidationError):
        result.verdict = Verdict.ACCEPTABLE
    assert isinstance(result.compliance, tuple)  # no .append() either


def test_nan_is_rejected(example: dict):
    example["reading"]["temp_c"] = math.nan
    _invalid(example, "temp_c")


def test_out_of_range_value_is_kept_not_dropped():
    """§5.2: a physically impossible value is flagged by QC, never silently removed."""
    reading = Reading(ts=1_000, ph=15.2, quality_flag=1)
    assert reading.ph == 15.2
    assert reading.flag_names() == ["PH_OUT_OF_RANGE"]


def test_quality_flag_names_follow_blueprint_bits():
    """§3.2: 1 pH, 2 TDS, 4 turbidity, 8 temperature, 16 ADC, 32 SD."""
    reading = Reading(ts=1_000, quality_flag=1 | 8 | 32)
    assert reading.flag_names() == ["PH_OUT_OF_RANGE", "TEMP_SENSOR_ERROR", "SD_ERROR_RECOVERED"]
    with pytest.raises(ValidationError):
        Reading(ts=1_000, quality_flag=-1)


def test_reading_must_lie_inside_window(example: dict):
    example["reading"]["ts"] = example["window"]["end_ts"] + 1
    _invalid(example, "window")


def test_window_start_after_end_rejected(example: dict):
    example["window"]["start_ts"] = example["window"]["end_ts"] + 10
    _invalid(example, "start_ts")


def test_window_stats_must_be_ordered(example: dict):
    stats = example["window_stats"][0]
    stats["min"], stats["max"] = stats["max"], stats["min"]
    _invalid(example, "min <= mean <= max")


# ---------------------------------------------------------------------------
# WQI, events, forecasts
# ---------------------------------------------------------------------------


def _wqi(**overrides) -> dict:
    base = {
        "label": "reduced-parameter WQI",
        "computable": True,
        "value": 60.0,
        "wqi_class": "Poor",
        "parameters_used": ["ph", "tds"],
    }
    return {**base, **overrides}


def test_wqi_computable_needs_value_and_class(example: dict):
    example["wqi"] = _wqi(value=None)
    _invalid(example, "value")


def test_wqi_not_computable_needs_a_reason(example: dict):
    example["wqi"] = _wqi(computable=False, value=None, wqi_class=None, parameters_used=[])
    _invalid(example, "reason")
    example["wqi"]["reason"] = "only one valid parameter"
    assert StructuredResult.model_validate(example).wqi.computable is False


def test_wqi_cannot_use_uncalibrated_turbidity(example: dict):
    example["wqi"] = _wqi(parameters_used=["ph", "tds", "turbidity"])
    _invalid(example, "turbidity")


def test_wqi_is_always_labelled_reduced_parameter(example: dict):
    example["wqi"] = _wqi(label="WQI")
    _invalid(example, "label")


def test_forecast_target_must_be_after_made_at(example: dict):
    forecast = example["forecasts"][0]
    forecast["target_ts"] = forecast["made_at"] - 1
    _invalid(example, "target_ts")


def test_forecast_band_must_contain_yhat(example: dict):
    example["forecasts"][0]["yhat_lower"] = example["forecasts"][0]["yhat"] + 1
    _invalid(example, "yhat_lower")


def test_event_end_before_start_rejected(example: dict):
    event = example["events"][0]
    event["ts_end"] = event["ts_start"] - 1
    _invalid(example, "ts_end")


# ---------------------------------------------------------------------------
# Published JSON Schema stays in sync with the code
# ---------------------------------------------------------------------------


def test_published_json_schema_is_up_to_date():
    assert (
        SCHEMA_PATH.read_text(encoding="utf-8") == render_json_schema()
    ), "docs/schema/structured_result.schema.json is stale: run python -m scripts.export_schema"
