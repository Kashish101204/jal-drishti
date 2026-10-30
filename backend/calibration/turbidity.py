"""Turbidity calibration curve (F04, blueprint §5.1).

§5.1: "fit NTU = a x f(V) + b, store the curve and state its valid range". We use f(V) = V, the
module voltage in volts (decisions.md D-028). The valid range is the span of the reference
samples: values outside it are extrapolations and are marked as such.

Without a fitted curve there is NO NTU value at all: the output stays "relative turbidity" (§1.3).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict

MIN_REFERENCE_POINTS = 2


class TurbidityCalibration(BaseModel):
    """NTU = a_ntu_per_v x V + b_ntu, trusted only between valid_min_ntu and valid_max_ntu."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    kind: Literal["turbidity"] = "turbidity"
    a_ntu_per_v: float
    b_ntu: float
    valid_min_ntu: float
    valid_max_ntu: float
    fitted: bool = True  # a turbidity curve only exists once it has been fitted


def fit_turbidity(points: Sequence[tuple[float, float]]) -> TurbidityCalibration:
    """Least-squares fit from (turb_mv, reference_ntu) pairs."""
    if len(points) < MIN_REFERENCE_POINTS:
        raise ValueError(f"turbidity curve needs at least {MIN_REFERENCE_POINTS} reference samples")
    volts = np.array([mv / 1000.0 for mv, _ in points])
    ntu = np.array([ref for _, ref in points])
    if np.ptp(volts) == 0:
        raise ValueError("all reference samples gave the same voltage")
    if np.ptp(ntu) == 0:
        raise ValueError("reference samples must cover a range of turbidity")
    a, b = np.polyfit(volts, ntu, deg=1)
    return TurbidityCalibration(
        a_ntu_per_v=float(a),
        b_ntu=float(b),
        valid_min_ntu=float(ntu.min()),
        valid_max_ntu=float(ntu.max()),
    )


def ntu_from_mv(cal: TurbidityCalibration, turb_mv: float) -> tuple[float, bool]:
    """Estimated NTU. Returns (ntu, inside_valid_range). The value is never clipped."""
    ntu = cal.a_ntu_per_v * (turb_mv / 1000.0) + cal.b_ntu
    return ntu, cal.valid_min_ntu <= ntu <= cal.valid_max_ntu
