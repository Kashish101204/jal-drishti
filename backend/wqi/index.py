"""Reduced-parameter Weighted Arithmetic Water Quality Index (F08, §6.2 with the P-14 fixes).

    Qi  = 100 x |Vi - Videal| / (Si - Videal)     Videal = 7 for pH, 0 otherwise   (P-14: |..|)
    Wi  = K / Si,   K = 1 / sum(1 / Si)            Si = ACCEPTABLE limit (P-14)
    WQI = sum(Qi x Wi) / sum(Wi)

Only parameters that are present AND carry no quality flag at all are used (§6.2 "unflagged";
P-15 strict, so uncorrected TDS is excluded). With fewer than 2 usable parameters the WQI is
"not computable" (P-14).

IMPORTANT (P-14, decisions.md D-051): because Wi = K / Si, a parameter with a small limit
dominates. Turbidity (1 NTU) outweighs TDS (500 mg/L) about 500 times, so this index can call
water "Good" that the IS 10500 engine rates EXCEEDED. The WQI is therefore a secondary, labelled
number: every output shows the IS 10500 verdict first and never shows the WQI alone (WQI_NOTE).
"""

from __future__ import annotations

import sqlite3

from backend.compliance.limits import Is10500Limits
from backend.qc.flags import PARAMETER_MASK
from backend.structured_result import Parameter, WQIClass, WQIResult
from backend.structured_result import QualityFlag as Q

# §6.2: Videal = 7 for pH, 0 for the rest.
IDEAL_VALUE: dict[Parameter, float] = {
    Parameter.PH: 7.0,
    Parameter.TDS: 0.0,
    Parameter.TURBIDITY: 0.0,
}
# P-14: below this many usable parameters the index is not computable.
MIN_PARAMETERS = 2
# §6.2 classes, read without gaps (P-14): upper bound (inclusive) -> class; above 100 = unfit.
CLASS_BANDS: tuple[tuple[float, WQIClass], ...] = (
    (25.0, WQIClass.EXCELLENT),
    (50.0, WQIClass.GOOD),
    (75.0, WQIClass.POOR),
    (100.0, WQIClass.VERY_POOR),
)
# §6.2: "rolling 24-hour average for the dashboard badge".
ROLLING_WINDOW_S = 24 * 3600

# P-14 output rule for the dashboard (F09), Telegram (F10) and GenAI (F16), wherever a WQI appears.
WQI_NOTE = (
    "Reduced-parameter WQI (pH, TDS, turbidity only). The WQI does not replace the "
    "IS 10500 verdict, which is shown first."
)

_DISPLAY = {Parameter.PH: "pH", Parameter.TDS: "TDS", Parameter.TURBIDITY: "turbidity"}


def standard_value(parameter: Parameter, limits: Is10500Limits) -> float:
    """Si: the upper ACCEPTABLE limit (P-14): pH 8.5, TDS 500 mg/L, turbidity 1 NTU."""
    upper = limits.parameters[parameter.value].acceptable.max
    if upper is None:
        raise ValueError(f"no acceptable upper limit for {parameter}")
    return upper


def sub_index(value: float, ideal: float, si: float) -> float:
    return 100.0 * abs(value - ideal) / (si - ideal)


def wqi_class(value: float) -> WQIClass:
    for upper, cls in CLASS_BANDS:
        if value <= upper:
            return cls
    return WQIClass.UNFIT


def compute_wqi(
    values: dict[Parameter, float | None], quality_flag: int, limits: Is10500Limits
) -> WQIResult:
    """WQI for one reading. `values` holds pH, TDS (ppm) and turbidity (estimated NTU or None)."""
    usable: list[Parameter] = []
    excluded: list[str] = []
    for p in (Parameter.PH, Parameter.TDS, Parameter.TURBIDITY):
        value = values.get(p)
        bits = quality_flag & PARAMETER_MASK[p.value]
        if value is None:
            reason = "no NTU calibration" if p == Parameter.TURBIDITY else "no valid reading"
            excluded.append(f"{_DISPLAY[p]}: {reason}")
        elif bits:
            names = ", ".join(f.name for f in Q if bits & f.value)
            excluded.append(f"{_DISPLAY[p]}: flagged ({names})")
        else:
            usable.append(p)

    if len(usable) < MIN_PARAMETERS:
        return WQIResult(
            computable=False,
            reason=(
                f"fewer than {MIN_PARAMETERS} usable parameters ({len(usable)}); excluded: "
                + "; ".join(excluded)
            ),
        )

    si = {p: standard_value(p, limits) for p in usable}
    k = 1.0 / sum(1.0 / si[p] for p in usable)
    weights = {p: k / si[p] for p in usable}
    q = {p: sub_index(values[p], IDEAL_VALUE[p], si[p]) for p in usable}
    value = sum(q[p] * weights[p] for p in usable) / sum(weights.values())
    return WQIResult(
        computable=True,
        value=value,
        wqi_class=wqi_class(value),
        parameters_used=tuple(usable),
    )


def rolling_24h_average(conn: sqlite3.Connection, device_id: str, at_ts: int) -> float | None:
    """Mean of the computable WQI values in the 24 h ending at `at_ts` (None if there are none)."""
    row = conn.execute(
        "SELECT AVG(wqi) FROM wqi WHERE device_id = ? AND ts > ? AND ts <= ? AND wqi IS NOT NULL",
        (device_id, at_ts - ROLLING_WINDOW_S, at_ts),
    ).fetchone()
    return row[0]
