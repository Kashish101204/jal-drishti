"""Structured result schema (F03): the single source of truth for every output.

Blueprint §2: "STRUCTURED RESULT (JSON) <-- verdict and numbers are FINAL here".
The dashboard, Telegram alerts, PDF reports and every GenAI text may only show numbers
copied from a `StructuredResult` (project rules §2, blueprint §8.2).

The schema enforces these rules, each covered by tests/test_structured_result.py:

* `extra="forbid"`: no field outside this schema can be added (for example an invented
  "cod_mg_l"), so a measurement cannot be made up.
* `frozen=True` plus tuples instead of lists: a result cannot be changed after it is built.
* NaN and infinity are rejected.
* The overall verdict must equal the worst per-parameter status (§6.1). It is
  NOT_ASSESSABLE when no parameter could be assessed (P-1, decisions.md D-015).
* Every compliance value is exactly the number in the reading it judges, so nothing can
  be rounded or altered on the way to the verdict.
* Relative turbidity can never receive an IS 10500 status (§6.1). Only estimated NTU can.
* The not-assessed list ("requires laboratory testing") is never empty.

The schema does NOT decide the compliance limits or the comparison itself; the IS 10500
engine (F07) does that. The schema only refuses results that contradict themselves.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import IntFlag, StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

# Bump the major part when a change could break a reader of older results.
# 1.1.0 (F05, P-8): backend quality_flag bits from 64 up; JSON shape unchanged.
SCHEMA_VERSION = "1.1.0"

# The standard every verdict refers to (blueprint §6.1).
IS10500_STANDARD = "IS 10500:2012"

# UTC epoch seconds (project rules §6: timestamps stored as UTC, displayed in IST).
EpochSeconds = Annotated[int, Field(ge=0, description="UTC epoch seconds")]


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class QualityFlag(IntFlag):
    """quality_flag bits. 1-32: firmware, blueprint §3.2 (unchanged). 64 and up: backend QC (F05,
    P-8, decisions.md D-036), one bit per parameter per check, so later stages know WHICH sensor
    is suspect. The backend range check on calibrated values also sets bits 1, 2 and 4.
    """

    # --- firmware, §3.2 ---
    PH_OUT_OF_RANGE = 1
    TDS_OUT_OF_RANGE = 2
    TURBIDITY_OUT_OF_RANGE = 4
    TEMP_SENSOR_ERROR = 8
    ADC_SATURATED = 16
    SD_ERROR_RECOVERED = 32
    # --- backend QC, F05 / §5.2 ---
    TEMP_OUT_OF_RANGE = 64  # outside 0-50 C (§5.2)
    TDS_UNCORRECTED = 128  # no TDS reference fit yet: indicative only (§3.3)
    TURBIDITY_NTU_EXTRAPOLATED = 256  # outside the turbidity curve's valid range (§5.1)
    PH_SPIKE = 512  # Hampel filter (§5.2)
    TDS_SPIKE = 1024
    TURBIDITY_SPIKE = 2048
    TEMP_SPIKE = 4096
    PH_FLATLINE = 8192  # SD near zero for N samples (§5.2)
    TDS_FLATLINE = 16384
    TURBIDITY_FLATLINE = 32768
    PH_RATE = 65536  # implausible change per minute (§5.2)
    TDS_RATE = 131072
    TURBIDITY_RATE = 262144
    TEMP_RATE = 524288
    TEMP_IMPLAUSIBLE = 1048576  # outside the plausible water range (P-9 cross-check)


class DataSource(StrEnum):
    """Where the data came from (project rules §8: real, public and synthetic never mix)."""

    REAL = "real"
    SYNTHETIC = "synthetic"
    PUBLIC = "public"


class Parameter(StrEnum):
    """Parameters that have IS 10500 limits and are measured by the node (§6.1)."""

    PH = "ph"
    TDS = "tds"
    TURBIDITY = "turbidity"


class ParameterStatus(StrEnum):
    """Per-parameter compliance status (§6.1)."""

    ACCEPTABLE = "ACCEPTABLE"
    PERMISSIBLE_ONLY = "PERMISSIBLE_ONLY"
    EXCEEDED = "EXCEEDED"
    # §6.1: relative turbidity "cannot assess (relative scale)". Also used when no valid
    # reading exists for the parameter.
    CANNOT_ASSESS = "CANNOT_ASSESS"


class Verdict(StrEnum):
    """Overall IS 10500 verdict: worst of the parameter statuses (§6.1), plus P-1."""

    ACCEPTABLE = "ACCEPTABLE"
    PERMISSIBLE_ONLY = "PERMISSIBLE_ONLY"
    EXCEEDED = "EXCEEDED"
    # P-1 (approved 2026-10-30): no parameter could be assessed. Never treated as safe.
    NOT_ASSESSABLE = "NOT_ASSESSABLE"


class DerivedName(StrEnum):
    """The only derived quantities allowed (blueprint §5.3). Nothing else may be 'derived'."""

    EC = "ec_us_cm"
    SALINITY = "salinity_ppt"
    DO_SATURATION = "do_saturation_mg_l"  # theoretical maximum, NOT measured DO
    PH_TEMP_COMPENSATED = "ph_temp_compensated"


class WQIClass(StrEnum):
    """WQI class labels, blueprint §6.2."""

    EXCELLENT = "Excellent"
    GOOD = "Good"
    POOR = "Poor"
    VERY_POOR = "Very poor"
    UNFIT = "Unfit for drinking"


class EventType(StrEnum):
    """Event types, blueprint §4.2 events table."""

    SPIKE = "spike"
    DRIFT = "drift"
    CHANGE_POINT = "change-point"
    FAULT = "fault"


class CauseConfidence(StrEnum):
    """Confidence levels of the source-attribution signature table, blueprint §7.3."""

    LOW = "low"
    LOW_TO_MEDIUM = "low to medium"
    MEDIUM = "medium"
    HIGH = "high"


# Which reading field each compliance parameter is judged on. Turbidity is judged only on
# estimated NTU; the relative value (turb_rel) has no IS 10500 limit (§6.1).
READING_FIELD: dict[Parameter, str] = {
    Parameter.PH: "ph",
    Parameter.TDS: "tds_ppm",
    Parameter.TURBIDITY: "turb_ntu_est",
}

# Display units for the compliance table (IS 10500 uses mg/L for TDS and NTU for turbidity).
COMPLIANCE_UNITS: dict[Parameter, str] = {
    Parameter.PH: "",
    Parameter.TDS: "mg/L",
    Parameter.TURBIDITY: "NTU",
}

# Severity order used by worst_of (§6.1: EXCEEDED > PERMISSIBLE_ONLY > ACCEPTABLE).
_STATUS_RANK: dict[ParameterStatus, int] = {
    ParameterStatus.ACCEPTABLE: 0,
    ParameterStatus.PERMISSIBLE_ONLY: 1,
    ParameterStatus.EXCEEDED: 2,
}


def overall_verdict(statuses: Iterable[ParameterStatus]) -> Verdict:
    """Return the worst status as the overall verdict (§6.1).

    CANNOT_ASSESS statuses are ignored: an unmeasured parameter never makes the verdict
    better or worse. If nothing could be assessed, the verdict is NOT_ASSESSABLE (P-1).
    """
    assessed = [s for s in statuses if s in _STATUS_RANK]
    if not assessed:
        return Verdict.NOT_ASSESSABLE
    worst = max(assessed, key=lambda s: _STATUS_RANK[s])
    return Verdict(worst.value)


# ---------------------------------------------------------------------------
# Building blocks
# ---------------------------------------------------------------------------


class _Frozen(BaseModel):
    """Base for every part of the result: read-only, no unknown fields, no NaN/infinity."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class TimeWindow(_Frozen):
    """The period of data this result describes. A single reading has start_ts == end_ts."""

    start_ts: EpochSeconds
    end_ts: EpochSeconds

    @model_validator(mode="after")
    def _ordered(self) -> TimeWindow:
        if self.start_ts > self.end_ts:
            raise ValueError("start_ts must be <= end_ts")
        return self


class Reading(_Frozen):
    """One calibrated reading: the values the verdict is based on.

    Values outside physical ranges are KEPT and flagged by QC, never dropped (§5.2), so no
    range limits are placed on them here. Raw millivolts are kept for recalibration (§1.2).
    """

    ts: EpochSeconds
    ph: float | None = None
    ph_mv: float | None = None
    tds_ppm: float | None = None
    tds_mv: float | None = None
    temp_c: float | None = None
    turb_rel: float | None = Field(default=None, description="relative turbidity, percent")
    turb_mv: float | None = None
    turb_ntu_est: float | None = Field(
        default=None, description="estimated NTU; present only once turbidity is calibrated"
    )
    quality_flag: int = Field(default=0, ge=0, description="bit field, blueprint §3.2")

    def flag_names(self) -> list[str]:
        """Names of the firmware quality_flag bits that are set, in bit order (§3.2)."""
        return [flag.name for flag in QualityFlag if self.quality_flag & flag.value]


class ParameterStats(_Frozen):
    """Summary of one reading field over the result window (for trend sentences and PDFs)."""

    parameter: Literal["ph", "tds_ppm", "temp_c", "turb_rel", "turb_ntu_est"]
    n: int = Field(ge=1, description="number of readings in the window")
    min: float
    mean: float
    max: float

    @model_validator(mode="after")
    def _ordered(self) -> ParameterStats:
        if not self.min <= self.mean <= self.max:
            raise ValueError("window stats must satisfy min <= mean <= max")
        return self


class DerivedValue(_Frozen):
    """A formula-based quantity (§5.3), always with its basis and its limitation."""

    name: DerivedName
    value: float
    unit: str = Field(min_length=1)
    basis: str = Field(min_length=1, description="the formula and constants used")
    limitation: str = Field(min_length=1, description="what this value cannot tell you")


class Limit(_Frozen):
    """A limit range. A missing bound means 'no limit on that side', e.g. TDS max 500 only."""

    min: float | None = None
    max: float | None = None

    @model_validator(mode="after")
    def _valid(self) -> Limit:
        if self.min is None and self.max is None:
            raise ValueError("a limit needs at least one bound")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("limit min must be <= max")
        return self


class ComplianceRow(_Frozen):
    """One row of the IS 10500 compliance table (§6.1, §4.2 compliance table)."""

    parameter: Parameter
    value: float | None = Field(description="the number judged; None when CANNOT_ASSESS")
    status: ParameterStatus
    limit_acceptable: Limit | None = None
    limit_permissible: Limit | None = Field(
        default=None, description="None means no relaxation (permissible = acceptable)"
    )
    note: str | None = None

    @model_validator(mode="after")
    def _consistent(self) -> ComplianceRow:
        if self.status == ParameterStatus.CANNOT_ASSESS:
            if self.value is not None:
                raise ValueError("a CANNOT_ASSESS row carries no value")
        else:
            if self.value is None:
                raise ValueError(f"status {self.status} needs a value")
            if self.limit_acceptable is None:
                raise ValueError(f"status {self.status} needs limit_acceptable")
        return self


class WQIResult(_Frozen):
    """Reduced-parameter Weighted Arithmetic WQI (§6.2). Computed only by F08."""

    # §6.2: "state that it is a reduced-parameter WQI". The label cannot be changed.
    label: Literal["reduced-parameter WQI"] = "reduced-parameter WQI"
    computable: bool
    value: float | None = None
    wqi_class: WQIClass | None = None
    parameters_used: tuple[Parameter, ...] = ()
    rolling_24h_avg: float | None = None
    reason: str | None = Field(default=None, description="why the WQI could not be computed")

    @model_validator(mode="after")
    def _consistent(self) -> WQIResult:
        if self.computable:
            if self.value is None or self.wqi_class is None:
                raise ValueError("a computable WQI needs value and wqi_class")
            if not self.parameters_used:
                raise ValueError("a computable WQI needs parameters_used")
        else:
            if not self.reason:
                raise ValueError("a non-computable WQI needs a reason")
            if self.value is not None or self.wqi_class is not None:
                raise ValueError("a non-computable WQI has no value or wqi_class")
        return self


class Event(_Frozen):
    """An anomaly or change-point event (§7.1, §4.2 events table)."""

    event_id: str | None = None
    type: EventType
    ts_start: EpochSeconds
    ts_end: EpochSeconds
    parameters: tuple[str, ...] = Field(min_length=1)
    magnitude: float | None = None
    severity: str | None = None  # values are defined by the detectors (F11)
    cause_category: str | None = Field(default=None, description="rule-based, §7.3")
    cause_confidence: CauseConfidence | None = None
    explanation: str | None = None

    @model_validator(mode="after")
    def _ordered(self) -> Event:
        if self.ts_end < self.ts_start:
            raise ValueError("ts_end must be >= ts_start")
        return self


class Forecast(_Frozen):
    """One forecast point (§7.4, §4.2 forecasts table). Forecasts never change the verdict."""

    # `model_version` is the blueprint's column name; allow it despite Pydantic's "model_" prefix.
    model_config = ConfigDict(_Frozen.model_config, protected_namespaces=())

    parameter: Parameter
    made_at: EpochSeconds
    target_ts: EpochSeconds
    yhat: float
    yhat_lower: float | None = None
    yhat_upper: float | None = None
    model_version: str = Field(min_length=1)

    @model_validator(mode="after")
    def _consistent(self) -> Forecast:
        if self.target_ts <= self.made_at:
            raise ValueError("target_ts must be after made_at")
        if self.yhat_lower is not None and self.yhat_lower > self.yhat:
            raise ValueError("forecast band must satisfy yhat_lower <= yhat")
        if self.yhat_upper is not None and self.yhat > self.yhat_upper:
            raise ValueError("forecast band must satisfy yhat <= yhat_upper")
        return self


# ---------------------------------------------------------------------------
# The structured result
# ---------------------------------------------------------------------------


class StructuredResult(_Frozen):
    """Everything known about one device's water at one point in time, with its verdict."""

    schema_version: Literal["1.1.0"] = SCHEMA_VERSION
    source: DataSource
    device_id: str = Field(min_length=1)
    area_id: str = Field(min_length=1)
    generated_at: EpochSeconds
    window: TimeWindow
    reading: Reading = Field(description="the reading the verdict judges (normally the latest)")
    window_stats: tuple[ParameterStats, ...] = ()
    derived: tuple[DerivedValue, ...] = ()
    standard: Literal["IS 10500:2012"] = IS10500_STANDARD
    limits_version: str = Field(min_length=1, description="version of config/limits_is10500.json")
    compliance: tuple[ComplianceRow, ...]
    verdict: Verdict
    not_assessed: tuple[str, ...] = Field(
        min_length=1, description="parameters that require laboratory testing"
    )
    wqi: WQIResult | None = Field(default=None, description="None until the WQI stage runs")
    events: tuple[Event, ...] = ()
    forecasts: tuple[Forecast, ...] = ()

    @model_validator(mode="after")
    def _self_consistent(self) -> StructuredResult:
        # The judged reading must belong to the window.
        if not self.window.start_ts <= self.reading.ts <= self.window.end_ts:
            raise ValueError("reading.ts must lie inside the window")

        _require_unique([r.parameter for r in self.compliance], "compliance row")
        _require_unique([d.name for d in self.derived], "derived value")
        _require_unique([s.parameter for s in self.window_stats], "window_stats entry")

        # Every compliance number is exactly the number in the reading (project rules §2).
        for row in self.compliance:
            field = READING_FIELD[row.parameter]
            reading_value = getattr(self.reading, field)
            if row.status != ParameterStatus.CANNOT_ASSESS and row.value != reading_value:
                raise ValueError(
                    f"compliance value for {row.parameter} must equal reading.{field} "
                    f"({row.value!r} != {reading_value!r})"
                )

        # The verdict is the worst of the table; nothing downstream may soften it (§6.1, P-1).
        expected = overall_verdict(row.status for row in self.compliance)
        if self.verdict != expected:
            raise ValueError(
                f"verdict {self.verdict} does not match the compliance table (expected {expected})"
            )

        # Measured parameters belong in the compliance table, not in "requires lab testing".
        measured = {p.value for p in Parameter} | {"temperature"}
        overlap = sorted(measured & {name.lower() for name in self.not_assessed})
        if overlap:
            raise ValueError(f"not_assessed must not list measured parameters: {overlap}")
        _require_unique(list(self.not_assessed), "not_assessed entry")

        # The WQI may only use parameters that have a valid (calibrated) reading (§6.2).
        if self.wqi is not None:
            for parameter in self.wqi.parameters_used:
                field = READING_FIELD[parameter]
                if getattr(self.reading, field) is None:
                    raise ValueError(f"WQI uses {parameter} but reading.{field} is missing")
        return self


def _require_unique(items: list, what: str) -> None:
    seen: set = set()
    for item in items:
        if item in seen:
            raise ValueError(f"duplicate {what}: {item}")
        seen.add(item)
