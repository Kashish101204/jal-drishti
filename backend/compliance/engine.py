"""IS 10500:2012 compliance engine (F07, blueprint §6.1): the ONLY place a verdict is made.

For each measured parameter (pH, TDS, turbidity):

    value within the acceptable limit           -> ACCEPTABLE
    else within the permissible limit (if any)  -> PERMISSIBLE_ONLY
    else                                        -> EXCEEDED

Limits are inclusive: pH 6.5 and TDS 500 are acceptable (decisions.md D-047). Values are compared
at full precision, never rounded first.

When a parameter cannot be judged (P-13, D-046) it is CANNOT_ASSESS:
* no value: turbidity still on the relative scale, or no valid reading;
* a physically invalid value: range bit, ADC saturated, or NTU outside the calibrated range.
Suspect-but-valid values (spike, jump, flatline, TDS uncorrected) ARE judged, and the row's note
names the flags. The alert engine (F10) uses those flags to demand confirmation.

The overall verdict is the worst status (overall_verdict in the F03 schema), or NOT_ASSESSABLE when
nothing could be judged (P-1). The not-assessed list is always attached. ML and GenAI never change
any of this (project rules §2).
"""

from __future__ import annotations

from dataclasses import dataclass

from backend.compliance.limits import Is10500Limits
from backend.qc.flags import PARAMETER_MASK
from backend.structured_result import (
    ComplianceRow,
    Limit,
    Parameter,
    ParameterStatus,
    Verdict,
    overall_verdict,
)
from backend.structured_result import QualityFlag as Q

# Bits that make a value physically invalid for IS 10500 purposes (P-13).
INVALID_BITS: dict[Parameter, int] = {
    Parameter.PH: Q.PH_OUT_OF_RANGE | Q.ADC_SATURATED,
    Parameter.TDS: Q.TDS_OUT_OF_RANGE | Q.ADC_SATURATED,
    Parameter.TURBIDITY: Q.TURBIDITY_OUT_OF_RANGE | Q.ADC_SATURATED | Q.TURBIDITY_NTU_EXTRAPOLATED,
}

# One fixed English sentence per verdict, shared by every output channel (D-048). Translations
# come later (F10 templates, F16). None of them ever says the water is "safe" (§8.2 rule 3).
VERDICT_TEXT: dict[Verdict, str] = {
    Verdict.ACCEPTABLE: (
        "Meets IS 10500:2012 acceptable limits for the parameters that could be measured. Many "
        "other parameters, including bacteria, still need laboratory testing."
    ),
    Verdict.PERMISSIBLE_ONLY: (
        "Above the IS 10500:2012 acceptable limit for at least one parameter, but within the "
        "permissible limit that applies only when no alternative source exists. Other "
        "parameters, including bacteria, still need laboratory testing."
    ),
    Verdict.EXCEEDED: (
        "Does not meet IS 10500:2012: at least one parameter is beyond its permissible limit; "
        "laboratory confirmation required."
    ),
    Verdict.NOT_ASSESSABLE: (
        "Cannot be assessed against IS 10500:2012 because no parameter had a valid reading; "
        "laboratory testing required."
    ),
}


@dataclass(frozen=True)
class ComplianceOutcome:
    rows: tuple[ComplianceRow, ...]
    verdict: Verdict
    not_assessed: tuple[str, ...]
    limits_version: str


def in_limit(value: float, limit: Limit) -> bool:
    """Inclusive range test; a missing bound means no limit on that side."""
    return (limit.min is None or value >= limit.min) and (limit.max is None or value <= limit.max)


def status_for(value: float, acceptable: Limit, permissible: Limit | None) -> ParameterStatus:
    """The §6.1 `check()` function."""
    if in_limit(value, acceptable):
        return ParameterStatus.ACCEPTABLE
    if permissible is not None and in_limit(value, permissible):
        return ParameterStatus.PERMISSIBLE_ONLY
    return ParameterStatus.EXCEEDED


def _flag_names(bits: int) -> str:
    return ", ".join(f.name for f in Q if bits & f.value)


def _row(
    parameter: Parameter, value: float | None, quality_flag: int, limits: Is10500Limits
) -> ComplianceRow:
    lim = limits.parameters[parameter.value]
    notes = [lim.note] if lim.note else []
    invalid = quality_flag & INVALID_BITS[parameter]

    if value is None:
        status = ParameterStatus.CANNOT_ASSESS
        if parameter == Parameter.TURBIDITY:
            notes.append("Turbidity is on a relative scale (not calibrated to NTU).")
        else:
            notes.append("No valid reading.")
    elif invalid:
        status = ParameterStatus.CANNOT_ASSESS
        if invalid & Q.TURBIDITY_NTU_EXTRAPOLATED:
            notes.append("Estimated NTU is outside the calibrated range.")
        notes.append(f"Value not usable ({_flag_names(invalid)}).")
    else:
        status = status_for(value, lim.acceptable, lim.permissible)
        suspect = quality_flag & PARAMETER_MASK[parameter.value]
        if suspect:
            notes.append(f"QC flags: {_flag_names(suspect)}.")

    return ComplianceRow(
        parameter=parameter,
        value=None if status == ParameterStatus.CANNOT_ASSESS else value,
        status=status,
        limit_acceptable=lim.acceptable,
        limit_permissible=lim.permissible,
        note=" ".join(notes) or None,
    )


def assess(
    ph: float | None,
    tds_ppm: float | None,
    turb_ntu_est: float | None,
    quality_flag: int,
    limits: Is10500Limits,
) -> ComplianceOutcome:
    """IS 10500 compliance for one quality-checked reading."""
    rows = (
        _row(Parameter.PH, ph, quality_flag, limits),
        _row(Parameter.TDS, tds_ppm, quality_flag, limits),
        _row(Parameter.TURBIDITY, turb_ntu_est, quality_flag, limits),
    )
    return ComplianceOutcome(
        rows=rows,
        verdict=overall_verdict(r.status for r in rows),
        not_assessed=limits.not_assessed_list(),
        limits_version=limits.version,
    )
