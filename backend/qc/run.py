"""Run every QC check over a device's calibrated readings and build each row's quality_flag (F05).

The result for each reading is: firmware bits (kept) OR backend bits (P-8). Checks run on the
calibrated values: pH, TDS (ppm), relative turbidity (%) and temperature (C).
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from backend.calibration.apply import CalibratedReading
from backend.qc.checks import flatline, hampel_spikes, out_of_range, rate_jumps
from backend.qc.thresholds import Thresholds
from backend.structured_result import QualityFlag as Q

# Which bit each check sets, per reading field.
RANGE_BIT = {
    "ph": Q.PH_OUT_OF_RANGE,
    "tds_ppm": Q.TDS_OUT_OF_RANGE,
    "turb_rel": Q.TURBIDITY_OUT_OF_RANGE,
    "temp_c": Q.TEMP_OUT_OF_RANGE,
}
SPIKE_BIT = {
    "ph": Q.PH_SPIKE,
    "tds_ppm": Q.TDS_SPIKE,
    "turb_rel": Q.TURBIDITY_SPIKE,
    "temp_c": Q.TEMP_SPIKE,
}
FLATLINE_BIT = {"ph": Q.PH_FLATLINE, "tds_ppm": Q.TDS_FLATLINE, "turb_rel": Q.TURBIDITY_FLATLINE}
RATE_BIT = {
    "ph": Q.PH_RATE,
    "tds_ppm": Q.TDS_RATE,
    "turb_rel": Q.TURBIDITY_RATE,
    "temp_c": Q.TEMP_RATE,
}


def run_qc(readings: Sequence[CalibratedReading], th: Thresholds) -> list[int]:
    """Return the quality_flag for each reading (same order). Readings must be in time order."""
    if not readings:
        return []
    ts = np.array([r.ts for r in readings])
    if np.any(np.diff(ts) <= 0):
        raise ValueError("readings must be in strictly increasing time order")

    flags = np.array([r.quality_flag for r in readings], dtype=np.int64)

    def set_bit(mask: np.ndarray, bit: int) -> None:
        flags[mask] |= int(bit)

    for field in RANGE_BIT:
        values = np.array([getattr(r, field) for r in readings], dtype=float)
        rng = th.physical_range[field]
        set_bit(out_of_range(values, rng.min, rng.max), RANGE_BIT[field])
        set_bit(
            hampel_spikes(
                values, th.hampel.window, th.hampel.n_sigma, th.hampel.min_deviation[field]
            ),
            SPIKE_BIT[field],
        )
        set_bit(rate_jumps(ts, values, th.max_rate_per_min[field]), RATE_BIT[field])
        if field in FLATLINE_BIT:
            set_bit(
                flatline(values, th.flatline.samples, th.flatline.max_sd[field]),
                FLATLINE_BIT[field],
            )

    temps = np.array([r.temp_c for r in readings], dtype=float)
    plausible = th.temperature_plausible
    set_bit(out_of_range(temps, plausible.min, plausible.max), Q.TEMP_IMPLAUSIBLE)

    set_bit(np.array([not r.tds_corrected for r in readings]), Q.TDS_UNCORRECTED)
    set_bit(
        np.array([r.turb_ntu_in_range is False for r in readings]), Q.TURBIDITY_NTU_EXTRAPOLATED
    )
    return [int(f) for f in flags]
