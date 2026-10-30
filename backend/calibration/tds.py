"""TDS conversion and correction (F04, blueprint §3.3 and §5.1).

Step 1, the §3.3 polynomial for analog TDS modules, recomputed here from the raw millivolts:

    v    = tds_mv / 1000                       (volts)
    comp = 1 + 0.02 x (T - 25)                 (temperature compensation)
    vc   = v / comp
    tds  = (133.42 vc^3 - 255.86 vc^2 + 857.39 vc) x k        (ppm, k = 0.5, P-11)

Step 2, a linear correction fitted to reference solutions (§5.1):

    tds_corrected = k x tds + offset

Until k and offset are fitted, k = 1 and offset = 0, and TDS is "indicative only" (§3.3).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict

from backend.chemistry.settings import chemistry_settings

# §3.3 polynomial coefficients ("the widely used polynomial for analog TDS modules").
POLY_A3, POLY_A2, POLY_A1 = 133.42, -255.86, 857.39
# §3.3 temperature compensation 1 + 0.02 x (T - 25).
TEMP_COEFF_PER_C = 0.02
REFERENCE_TEMP_C = 25.0
# §5.1: a standard such as 342 ppm NaCl AND several dilutions, so at least two references.
MIN_REFERENCE_POINTS = 2


class TdsCalibration(BaseModel):
    """Linear correction of the polynomial output (§4.1 calib: tds {k, offset})."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    kind: Literal["tds"] = "tds"
    k: float
    offset: float
    fitted: bool


def initial_tds_calibration() -> TdsCalibration:
    return TdsCalibration(k=1.0, offset=0.0, fitted=False)


def tds_polynomial_ppm(tds_mv: float, temp_c: float | None) -> tuple[float, bool]:
    """§3.3 polynomial. Returns (ppm, temperature_compensated). No temperature: 25 C is used."""
    compensated = temp_c is not None
    comp = 1.0 + TEMP_COEFF_PER_C * (
        (temp_c if compensated else REFERENCE_TEMP_C) - REFERENCE_TEMP_C
    )
    vc = (tds_mv / 1000.0) / comp
    # §3.3 "x 0.5" (EC -> TDS) is the ONE shared factor from config/chemistry.yaml (P-11, D-041),
    # the same k that the EC derivation divides by (§5.3).
    ppm = (POLY_A3 * vc**3 + POLY_A2 * vc**2 + POLY_A1 * vc) * chemistry_settings().ec_tds_factor
    return ppm, compensated


def fit_tds(points: Sequence[tuple[float, float, float]]) -> TdsCalibration:
    """Least-squares fit of reference_ppm = k x polynomial + offset.

    `points` are (tds_mv, temp_c, reference_ppm) for each reference solution.
    """
    if len(points) < MIN_REFERENCE_POINTS:
        raise ValueError(
            f"TDS correction needs at least {MIN_REFERENCE_POINTS} reference solutions"
        )
    x = np.array([tds_polynomial_ppm(mv, t)[0] for mv, t, _ in points])
    y = np.array([ref for _, _, ref in points])
    if np.ptp(x) == 0:
        raise ValueError("all reference solutions gave the same reading")
    k, offset = np.polyfit(x, y, deg=1)
    if k <= 0:
        raise ValueError("TDS falls as the reference rises: check the probe and the solutions")
    return TdsCalibration(k=float(k), offset=float(offset), fitted=True)


def tds_from_mv(cal: TdsCalibration, tds_mv: float, temp_c: float | None) -> tuple[float, bool]:
    """Corrected TDS in ppm. Returns (ppm, temperature_compensated)."""
    ppm, compensated = tds_polynomial_ppm(tds_mv, temp_c)
    return cal.k * ppm + cal.offset, compensated
