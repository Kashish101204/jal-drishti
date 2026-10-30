"""Which quality_flag bits belong to which sensor (F05, P-8), and helpers used by later stages.

Blueprint §5.2: flagged rows are excluded from ML training and cannot, on their own, trigger a
resident alert. Because bits are per sensor, a TDS problem never blocks a pH alert.
"""

from __future__ import annotations

from collections.abc import Iterable

from backend.structured_result import QualityFlag as Q

PARAMETERS = ("ph", "tds", "turbidity", "temperature")

# Every bit that makes a sensor's value suspect. ADC_SATURATED (firmware) affects the three analog
# sensors; the DS18B20 is digital. SD_ERROR_RECOVERED is a storage event: values are still fine.
PARAMETER_MASK: dict[str, int] = {
    "ph": Q.PH_OUT_OF_RANGE | Q.ADC_SATURATED | Q.PH_SPIKE | Q.PH_FLATLINE | Q.PH_RATE,
    "tds": Q.TDS_OUT_OF_RANGE
    | Q.ADC_SATURATED
    | Q.TDS_UNCORRECTED
    | Q.TDS_SPIKE
    | Q.TDS_FLATLINE
    | Q.TDS_RATE,
    "turbidity": Q.TURBIDITY_OUT_OF_RANGE
    | Q.ADC_SATURATED
    | Q.TURBIDITY_NTU_EXTRAPOLATED
    | Q.TURBIDITY_SPIKE
    | Q.TURBIDITY_FLATLINE
    | Q.TURBIDITY_RATE,
    "temperature": Q.TEMP_SENSOR_ERROR
    | Q.TEMP_OUT_OF_RANGE
    | Q.TEMP_SPIKE
    | Q.TEMP_RATE
    | Q.TEMP_IMPLAUSIBLE,
}

# Bits that describe calibration status, not a faulty sensor. They do not lower a health score.
CALIBRATION_STATUS_BITS = Q.TDS_UNCORRECTED | Q.TURBIDITY_NTU_EXTRAPOLATED


def _mask(parameter: str) -> int:
    if parameter not in PARAMETER_MASK:
        raise ValueError(f"unknown parameter {parameter!r}; use one of {PARAMETERS}")
    return int(PARAMETER_MASK[parameter])


def parameter_flagged(quality_flag: int, parameter: str) -> bool:
    """True if this sensor's value in the reading is suspect."""
    return bool(quality_flag & _mask(parameter))


def fault_flagged(quality_flag: int, parameter: str) -> bool:
    """True if a sensor FAULT check fired (calibration-status bits ignored). Used for health."""
    return bool(quality_flag & _mask(parameter) & ~int(CALIBRATION_STATUS_BITS))


def usable_for_ml(quality_flag: int, parameters: Iterable[str] = PARAMETERS) -> bool:
    """True if none of the given sensors is flagged, so the row may be used for ML training."""
    return not any(parameter_flagged(quality_flag, p) for p in parameters)
