"""Source attribution by signature table (F12, blueprint §7.3).

    Signature (relative to the device's own baseline)        Likely cause category     Confidence
    TDS rises sharply, turbidity flat, pH roughly stable     dissolved-salt input      Medium
    Turbidity rises, TDS roughly normal (after rainfall)     surface runoff/sediment   Low*
    pH falls with turbidity rise                             acidic discharge/decay    Low to medium
    pH rises with TDS rise                                   alkaline/detergent        Low
    Temperature rises abruptly with other changes            thermal/sensor placement  Low
    Flatline or impossible jumps in one channel only         sensor fault              High (by QC)

* Medium in §7.3. P-23 (decisions.md D-089): there is no rainfall data, so the runoff signature is
  reported with Low confidence and the note "rainfall not checked".

The result is a likely category with a confidence level, never a certain diagnosis (§7.3). When
several rows match, the more specific one wins: acidic and alkaline (two conditions each) before
salt and runoff, and thermal last (it needs "other changes" too). Thresholds: `attribution:` in
config/thresholds.yaml (PROVISIONAL).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from backend.qc.flags import fault_flagged
from backend.qc.thresholds import Thresholds, load_thresholds
from backend.structured_result import CauseConfidence

SALT = "Dissolved-salt input (saline or industrial discharge, groundwater mixing)"
RUNOFF = "Surface runoff or sediment"
ACIDIC = "Acidic discharge or organic decay"
ALKALINE = "Alkaline or detergent-type discharge"
THERMAL = "Thermal discharge or sensor placement effect"
SENSOR_FAULT = "Sensor fault, not pollution"
# §7.1 drift detector ("gradual sensor drift vs real change"); not a §7.3 row.
DRIFT = "Possible sensor drift (check the calibration)"

# Reading field -> QC sensor name (backend/qc/flags.py).
_SENSOR = {"ph": "ph", "tds_ppm": "tds", "turb_rel": "turbidity", "temp_c": "temperature"}


class AttributionSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    baseline_hours: float = Field(gt=0)
    tds_sharp_rise_pct: float = Field(gt=0)
    tds_normal_pct: float = Field(gt=0)
    turbidity_rise: float = Field(gt=0)
    turbidity_flat: float = Field(gt=0)
    ph_stable: float = Field(gt=0)
    ph_change: float = Field(gt=0)
    temp_abrupt_c: float = Field(gt=0)


def load_attribution_settings(thresholds: Thresholds | None = None) -> AttributionSettings:
    thresholds = thresholds or load_thresholds()
    if thresholds.attribution is None:
        raise ValueError("config/thresholds.yaml has no `attribution:` section (F12)")
    return AttributionSettings.model_validate(thresholds.attribution)


@dataclass(frozen=True)
class Change:
    """Event median minus baseline median. None where there is not enough clean data."""

    ph: float | None  # pH units
    tds_pct: float | None  # percent of the baseline TDS
    turb: float | None  # percentage points of relative turbidity
    temp_c: float | None  # degrees C


@dataclass(frozen=True)
class Attribution:
    category: str | None
    confidence: CauseConfidence
    explanation: str


def _median_clean(df: pd.DataFrame, field: str) -> float | None:
    clean = [
        v
        for v, flag in zip(df[field], df["quality_flag"], strict=True)
        if not np.isnan(v) and not fault_flagged(int(flag), _SENSOR[field])
    ]
    return float(np.median(clean)) if clean else None


def baseline_change(frame: pd.DataFrame, start_ts: int, end_ts: int, baseline_s: float) -> Change:
    """Median during [start_ts, end_ts] minus median of the `baseline_s` before start_ts, using
    only readings without a fault flag on that sensor."""
    before = frame[(frame["ts"] >= start_ts - baseline_s) & (frame["ts"] < start_ts)]
    during = frame[(frame["ts"] >= start_ts) & (frame["ts"] <= end_ts)]

    def diff(field: str) -> float | None:
        b, d = _median_clean(before, field), _median_clean(during, field)
        return None if b is None or d is None else d - b

    tds_base, tds_now = _median_clean(before, "tds_ppm"), _median_clean(during, "tds_ppm")
    tds_pct = None
    if tds_base and tds_now is not None:
        tds_pct = 100.0 * (tds_now - tds_base) / tds_base
    return Change(diff("ph"), tds_pct, diff("turb_rel"), diff("temp_c"))


def _describe(c: Change) -> str:
    parts = []
    if c.tds_pct is not None:
        parts.append(f"TDS {c.tds_pct:+.0f} %")
    if c.turb is not None:
        parts.append(f"turbidity {c.turb:+.1f} points")
    if c.ph is not None:
        parts.append(f"pH {c.ph:+.2f}")
    if c.temp_c is not None:
        parts.append(f"temperature {c.temp_c:+.1f} C")
    return ", ".join(parts) or "no clean values"


def attribute(change: Change, *, sensor_fault: bool, settings: AttributionSettings) -> Attribution:
    """Apply the §7.3 table to one event."""
    s, c = settings, change
    seen = f"Compared with the device's previous {s.baseline_hours:g} h: {_describe(c)}."
    if sensor_fault:
        return Attribution(
            SENSOR_FAULT,
            CauseConfidence.HIGH,
            f"{seen} A quality check flagged this channel (flatline or impossible jump): "
            "likely a sensor fault, not pollution. This is a likely category, not a certain "
            "diagnosis.",
        )

    def known(*values) -> bool:
        return all(v is not None for v in values)

    tds_up = known(c.tds_pct) and c.tds_pct >= s.tds_sharp_rise_pct
    tds_normal = known(c.tds_pct) and abs(c.tds_pct) < s.tds_normal_pct
    turb_up = known(c.turb) and c.turb >= s.turbidity_rise
    turb_flat = known(c.turb) and abs(c.turb) < s.turbidity_flat
    ph_stable = known(c.ph) and abs(c.ph) < s.ph_stable
    ph_down = known(c.ph) and c.ph <= -s.ph_change
    ph_up = known(c.ph) and c.ph >= s.ph_change
    temp_up = known(c.temp_c) and c.temp_c >= s.temp_abrupt_c
    other_change = tds_up or turb_up or ph_down or ph_up

    rules = [
        (ph_down and turb_up, ACIDIC, CauseConfidence.LOW_TO_MEDIUM, ""),
        (ph_up and tds_up, ALKALINE, CauseConfidence.LOW, ""),
        (tds_up and turb_flat and ph_stable, SALT, CauseConfidence.MEDIUM, ""),
        # P-23: rainfall cannot be checked, so Medium becomes Low.
        (
            turb_up and (tds_normal or c.tds_pct is None),
            RUNOFF,
            CauseConfidence.LOW,
            " (rainfall not checked, so the confidence is lowered)",
        ),
        (temp_up and other_change, THERMAL, CauseConfidence.LOW, ""),
    ]
    for matched, category, confidence, note in rules:
        if matched:
            return Attribution(
                category,
                confidence,
                f"{seen} Likely cause: {category.lower()}, {confidence.value} confidence{note}. "
                "This is a likely category, not a certain diagnosis.",
            )
    return Attribution(
        None,
        CauseConfidence.LOW,
        f"{seen} It matches no signature in the table (no likely cause given); this is not a "
        "certain diagnosis.",
    )
