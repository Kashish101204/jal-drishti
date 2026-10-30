"""pH calibration (F04, blueprint §5.1) with Nernst temperature compensation (P-5, D-027).

The pH module outputs a voltage that falls as pH rises. Calibration maps that voltage to pH with
straight lines fitted to buffer solutions:

* 2 buffers -> one line:   pH = slope x V + offset
* 3 buffers -> two lines that meet at the middle buffer ("piecewise", §5.1)

The fit holds at the temperature the buffers had. At another temperature the electrode's
sensitivity changes in proportion to absolute temperature (Nernst equation). Around the
isopotential point (pH 7 for a glass electrode, where temperature has no effect) we correct:

    pH_T = 7 + (pH_cal - 7) x (T_cal + 273.15) / (T + 273.15)

This is what a lab meter's automatic temperature compensation (ATC) does.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

# Blueprint §5.1: "The present equation (pH = -5.70 x V + 12.73) becomes the initial value".
INITIAL_PH_SLOPE_PER_V = -5.70
INITIAL_PH_OFFSET = 12.73
# Temperature the initial equation is assumed to hold at. It is unknown, so we use 25 C, the
# reference temperature of standard pH buffers.
DEFAULT_CALIBRATION_TEMP_C = 25.0

# Glass-electrode isopotential point (assumption stated in P-5 / D-027).
ISOPOTENTIAL_PH = 7.0
# Celsius to kelvin.
KELVIN_OFFSET = 273.15
# §5.1: "two or three buffer solutions".
MIN_POINTS, MAX_POINTS = 2, 3


class PhSegment(BaseModel):
    """One straight line pH = slope_per_v x V + offset, used for V up to `v_max` (volts)."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    slope_per_v: float
    offset: float
    v_max: float | None = None  # None: no upper bound (the last segment)


class PhCalibration(BaseModel):
    """Per-device pH calibration. `fitted=False` means the blueprint's initial equation."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    kind: Literal["ph"] = "ph"
    segments: tuple[PhSegment, ...]  # ordered by voltage, low to high
    calibration_temp_c: float
    fitted: bool
    note: str = ""


def initial_ph_calibration() -> PhCalibration:
    return PhCalibration(
        segments=(PhSegment(slope_per_v=INITIAL_PH_SLOPE_PER_V, offset=INITIAL_PH_OFFSET),),
        calibration_temp_c=DEFAULT_CALIBRATION_TEMP_C,
        fitted=False,
        note="blueprint §5.1 initial equation, not fitted to buffers",
    )


def _line(v1: float, ph1: float, v2: float, ph2: float, v_max: float | None) -> PhSegment:
    slope = (ph2 - ph1) / (v2 - v1)
    return PhSegment(slope_per_v=slope, offset=ph1 - slope * v1, v_max=v_max)


def fit_ph(points: Sequence[tuple[float, float]], calibration_temp_c: float) -> PhCalibration:
    """Fit from (ph_mv, buffer_ph) pairs measured at `calibration_temp_c`.

    Raises ValueError for a set that cannot be a calibration: wrong number of points, repeated
    voltages or buffers, or a curve that goes up and then down (a probe or wiring problem).
    """
    if not MIN_POINTS <= len(points) <= MAX_POINTS:
        raise ValueError(f"pH calibration needs {MIN_POINTS} or {MAX_POINTS} buffer points")
    pts = sorted((mv / 1000.0, ph) for mv, ph in points)  # volts, low to high
    volts = [v for v, _ in pts]
    buffers = [ph for _, ph in pts]
    if len(set(volts)) != len(volts):
        raise ValueError("two buffers gave the same voltage")
    if len(set(buffers)) != len(buffers):
        raise ValueError("the same buffer was used twice")

    if len(pts) == 2:
        (v1, p1), (v2, p2) = pts
        segments = (_line(v1, p1, v2, p2, v_max=None),)
    else:
        (v1, p1), (v2, p2), (v3, p3) = pts
        segments = (_line(v1, p1, v2, p2, v_max=v2), _line(v2, p2, v3, p3, v_max=None))
        if (segments[0].slope_per_v > 0) != (segments[1].slope_per_v > 0):
            raise ValueError("pH does not change in one direction with voltage: check the probe")
    return PhCalibration(segments=segments, calibration_temp_c=calibration_temp_c, fitted=True)


def ph_at_calibration_temp(cal: PhCalibration, ph_mv: float) -> float:
    """pH from the fitted line(s), valid at the calibration temperature."""
    v = ph_mv / 1000.0
    for seg in cal.segments:
        if seg.v_max is None or v <= seg.v_max:
            return seg.slope_per_v * v + seg.offset
    raise AssertionError("the last segment has no upper bound")  # unreachable


def compensate_ph(ph_cal: float, calibration_temp_c: float, temp_c: float) -> float:
    """Nernst slope correction from the calibration temperature to the water temperature."""
    ratio = (calibration_temp_c + KELVIN_OFFSET) / (temp_c + KELVIN_OFFSET)
    return ISOPOTENTIAL_PH + (ph_cal - ISOPOTENTIAL_PH) * ratio


def ph_from_mv(cal: PhCalibration, ph_mv: float, temp_c: float | None) -> tuple[float, bool]:
    """Calibrated pH. Returns (pH, temperature_compensated)."""
    ph = ph_at_calibration_temp(cal, ph_mv)
    if temp_c is None:
        return ph, False
    return compensate_ph(ph, cal.calibration_temp_c, temp_c), True
